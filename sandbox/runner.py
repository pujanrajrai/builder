"""Sandbox supervisor: runs owner-written algorithms, one fresh process each.

Listens on a Unix socket shared only with the web container (this container has no
network at all). Per run:
  * a new `python child.py` as its own unprivileged user (one uid per slot), new session
  * limits: CPU seconds, 256 MB memory, no new processes, no file writes, few file handles
  * a wall-clock deadline; the whole process group is killed when it passes
  * at most MAX_OPS data operations, each message at most MAX_LINE bytes
Data operations are passed to the web app, which checks and runs them inside the
calling site's own data. This process holds no database access or site secrets.
"""
import hmac
import json
import os
import resource
import signal
import socketserver
import subprocess
import sys
import threading
import time

SOCKET = os.environ.get("SANDBOX_SOCKET", "/run/sandbox/sandbox.sock")
TOKEN = os.environ.get("SANDBOX_TOKEN", "")
CLIENT_GID = int(os.environ.get("SANDBOX_CLIENT_GID", "1000"))
SLOTS = int(os.environ.get("SANDBOX_SLOTS", "4"))
MAX_TIMEOUT = 20
MAX_OPS = 200
MAX_LINE = 2 * 1024 * 1024
MEMORY = 256 * 1024 * 1024
FIRST_UID = 60001
CHILD = [sys.executable, "-I", "-S", "-B", "-X", "utf8", os.path.join(os.path.dirname(__file__), "child.py")]

_free = list(range(SLOTS))
_lock = threading.Lock()


def _take_slot(wait=3.0):
    end = time.monotonic() + wait
    while time.monotonic() < end:
        with _lock:
            if _free:
                return _free.pop()
        time.sleep(0.05)
    return None


def _give_slot(slot):
    with _lock:
        _free.append(slot)


def _limits(cpu):
    def apply():  # runs in the child, already as the unprivileged user, just before exec
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
        resource.setrlimit(resource.RLIMIT_NPROC, (1, 1))      # no fork / threads beyond itself
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))      # cannot write files
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_MEMLOCK, (0, 0))
        os.umask(0o777)
    return apply


class Handler(socketserver.StreamRequestHandler):
    timeout = MAX_TIMEOUT + 5

    def send(self, obj):
        self.wfile.write((json.dumps(obj) + "\n").encode())
        self.wfile.flush()

    def handle(self):
        line = self.rfile.readline(MAX_LINE + 1)
        try:
            job = json.loads(line)
        except ValueError:
            return self.send({"done": True, "ok": False, "error": "Bad request."})
        if not TOKEN or not hmac.compare_digest(str(job.get("token", "")), TOKEN):
            return self.send({"done": True, "ok": False, "error": "Not allowed."})
        timeout = max(1, min(int(job.get("timeout", 10)), MAX_TIMEOUT))
        slot = _take_slot()
        if slot is None:
            return self.send({"done": True, "ok": False, "error": "The sandbox is busy. Try again in a moment.", "busy": True})
        try:
            self.run(job, timeout, FIRST_UID + slot)
        finally:
            _give_slot(slot)

    def run(self, job, timeout, uid):
        started = time.monotonic()
        proc = subprocess.Popen(
            CHILD, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env={"PYTHONIOENCODING": "utf-8", "LANG": "C.UTF-8"}, cwd="/sandbox/empty", close_fds=True,
            user=uid, group=uid, extra_groups=[], process_group=0, preexec_fn=_limits(timeout))
        killed = {"why": ""}

        def kill(why):
            if not killed["why"]:
                killed["why"] = why
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

        timer = threading.Timer(timeout, kill, args=("time",))
        timer.start()
        ops, done = 0, None
        try:
            proc.stdin.write((json.dumps({"code": job.get("code", ""), "request": job.get("request", {})}) + "\n").encode())
            proc.stdin.flush()
            while True:
                out = proc.stdout.readline(MAX_LINE + 1)
                if not out:
                    break
                if len(out) > MAX_LINE:
                    kill("size")
                    break
                try:
                    msg = json.loads(out)
                except ValueError:
                    kill("protocol")
                    break
                if msg.get("done"):
                    done = msg
                    break
                if "op" not in msg:
                    kill("protocol")
                    break
                ops += 1
                if ops > MAX_OPS:
                    kill("ops")
                    break
                self.send(msg)  # the web app answers this data operation
                answer = self.rfile.readline(MAX_LINE + 1)
                if not answer:
                    kill("client")
                    break
                proc.stdin.write(answer)
                proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass
        finally:
            timer.cancel()
            try:
                proc.wait(timeout=1)  # a finished run exits by itself
            except subprocess.TimeoutExpired:
                pass
            kill("")  # whatever is left of its process group
            proc.wait()
        ms = int((time.monotonic() - started) * 1000)
        if done is None:
            why = killed["why"]
            if why == "time" or proc.returncode in (-signal.SIGXCPU, -signal.SIGKILL) and ms >= timeout * 1000 - 50:
                error = f"Stopped: took longer than {timeout} seconds."
            elif why == "ops":
                error = f"Stopped: more than {MAX_OPS} data operations in one run."
            elif why == "size":
                error = "Stopped: a message was larger than 2 MB."
            else:
                tail = proc.stderr.read(4000).decode(errors="replace").strip().splitlines()
                last = tail[-1] if tail else ""
                error = "Stopped: out of memory (256 MB)." if "MemoryError" in last else f"The run crashed. {last}"[:400]
            done = {"done": True, "ok": False, "error": error, "logs": ""}
        done["ms"], done["ops"] = ms, ops
        try:
            self.send(done)
        except OSError:
            pass


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    if not TOKEN or len(TOKEN) < 32:
        sys.exit("SANDBOX_TOKEN must be set (32+ characters).")
    try:
        os.unlink(SOCKET)
    except FileNotFoundError:
        pass
    os.umask(0o117)
    server = Server(SOCKET, Handler)
    os.chown(SOCKET, 0, CLIENT_GID)  # only root (here) and the web app's group may connect
    os.chmod(SOCKET, 0o660)
    print(f"sandbox ready on {SOCKET} ({SLOTS} slots)", flush=True)
    signal.signal(signal.SIGTERM, lambda *a: (server.shutdown(), sys.exit(0)))
    server.serve_forever()


if __name__ == "__main__":
    main()
