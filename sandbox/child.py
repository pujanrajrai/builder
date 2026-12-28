"""Runs ONE owner-written algorithm. Started fresh for every run by runner.py, as an
unprivileged user with CPU / memory / process / file limits, an empty environment and
no network access beyond what the audit hook below allows (none).

Talks to the runner over stdin/stdout (one JSON object per line):
  in : {"code": ..., "request": {...}}            the job
  out: {"op": "find", ...}  ->  in: {"ok": true, "result": ...}   data operations
  out: {"done": true, "result": ..., "logs": ..., "error": ...}    the end

The code never touches the database: data operations are requests that the web app
checks and runs inside this site's own data only.
"""
import sys

# ---------------------------------------------------------------- safe modules, loaded before the lock
import base64
import bisect
import collections
import datetime
import decimal
import fractions
import functools
import hashlib
import heapq
import html
import itertools
import json
import math
import operator
import random
import re
import statistics
import string
import textwrap
import time
import unicodedata
import urllib.parse
import uuid
import _strptime  # noqa: F401 - used by datetime.strptime
import encodings.idna  # noqa: F401

sys.path.insert(0, __file__.rpartition("/")[0])  # -I leaves the script's folder out: policy.py lives beside it
from policy import PolicyError, check, name_ok  # noqa: E402
del sys.path[0]

ALLOWED_MODULES = {
    m.__name__: m for m in (base64, bisect, collections, datetime, decimal, fractions, functools, hashlib, heapq,
                            html, itertools, json, math, operator, random, re, statistics, string, textwrap,
                            time, unicodedata, uuid)
}
ALLOWED_MODULES["urllib.parse"] = urllib.parse
INTERNAL_IMPORTS = {"_strptime"}

_in, _out = sys.stdin, sys.stdout
MAX_LOG = 64 * 1024
MAX_RESULT = 1024 * 1024


class DataError(Exception):
    """A data operation was refused (bad field, too many deletes, …)."""


class _Logs:
    def __init__(self):
        self.parts, self.size = [], 0

    def write(self, s):
        if self.size < MAX_LOG:
            s = str(s)[: MAX_LOG - self.size]
            self.parts.append(s)
            self.size += len(s)
        return len(s)

    def flush(self):
        pass

    def text(self):
        return "".join(self.parts)


def _plain(v):
    """Dates, decimals and ids become text in the result; anything else is an error."""
    if isinstance(v, (datetime.date, datetime.time, decimal.Decimal, uuid.UUID, fractions.Fraction)):
        return str(v)
    if isinstance(v, (tuple, frozenset)):
        return list(v)
    raise TypeError(f"{type(v).__name__} is not JSON data")


def _send(obj):
    _out.write(json.dumps(obj, default=str) + "\n")
    _out.flush()


def _call(op, **kw):
    _send({"op": op, **kw})
    line = _in.readline()
    if not line:
        raise SystemExit(1)
    resp = json.loads(line)
    if not resp.get("ok"):
        raise DataError(resp.get("error") or "Refused.")
    return resp.get("result")


class Collection:
    """One form's entries: data["blog-posts"]."""

    def __init__(self, slug):
        self._slug = str(slug)

    def __repr__(self):
        return f"<entries of {self._slug!r}>"

    def find(self, order=None, limit=20, offset=0, **where):
        """Entries matching field=value filters, e.g. find(category=3, title__contains="nepal")."""
        return _call("find", form=self._slug, where=where, order=order, limit=limit, offset=offset)

    def count(self, **where):
        return _call("count", form=self._slug, where=where)

    def get(self, id):
        return _call("get", form=self._slug, id=id)

    def first(self, order=None, **where):
        rows = self.find(order=order, limit=1, **where)
        return rows[0] if rows else None

    def create(self, public=False, **values):
        return _call("create", form=self._slug, values=values, public=public)

    def update(self, id, public=None, **values):
        return _call("update", form=self._slug, id=id, values=values, public=public)

    def delete(self, *ids):
        """Delete by id: at most 10 per call (and 10 per minute for the whole site)."""
        if len(ids) == 1 and isinstance(ids[0], (list, tuple)):
            ids = tuple(ids[0])
        return _call("delete", form=self._slug, ids=list(ids))


class Data:
    def __getitem__(self, slug):
        return Collection(slug)

    def forms(self):
        return _call("forms")

    def __repr__(self):
        return "<site data>"


class _ModuleView:
    """A module's public functions, classes and constants, without its imports (no way from
    json to json.decoder to re to … os)."""

    def __init__(self, module):
        import types

        for k, v in vars(module).items():
            if not k.startswith("_") and not isinstance(v, types.ModuleType):
                object.__setattr__(self, k, v)
        object.__setattr__(self, "__name__", module.__name__)

    def __setattr__(self, name, value):
        raise AttributeError("modules can't be changed")

    def __repr__(self):
        return f"<module {self.__name__!r}>"


def _exact(name):
    """An attribute name as a plain str: a str subclass (class S(str) with its own __str__,
    split, __eq__ or __hash__) could pass the check as one name and be used as another."""
    if not isinstance(name, str):
        raise TypeError("attribute name must be a string")
    name = str.__str__(name)
    if type(name) is not str:
        raise TypeError("attribute name must be a string")
    return name


def _checked_name(name, dotted=False):
    name = _exact(name)
    if not all(name_ok(p) for p in (str.split(name, ".") if dotted else [name])):
        raise PermissionError(f"attribute {name!r} is not allowed")
    return name


def _attrgetter(*names):
    return operator.attrgetter(*[_checked_name(n, dotted=True) for n in names])


def _methodcaller(name, *args, **kwargs):
    return operator.methodcaller(_checked_name(name), *args, **kwargs)


def _update_wrapper(wrapper, wrapped, *args, **kwargs):
    # its assigned=/updated= copy attributes named in strings (e.g. "__globals__")
    if args or kwargs:
        raise PermissionError("functools.update_wrapper/wraps take no options in algorithms")
    return functools.update_wrapper(wrapper, wrapped)


def _wraps(wrapped, *args, **kwargs):
    if args or kwargs:
        raise PermissionError("functools.update_wrapper/wraps take no options in algorithms")
    return functools.wraps(wrapped)


# helpers that reach attributes by a name in a string get the same check as getattr();
# string.Formatter (str.format by another name) is left out
_REPLACE = {"operator": {"attrgetter": _attrgetter, "methodcaller": _methodcaller},
            "functools": {"update_wrapper": _update_wrapper, "wraps": _wraps}}
_DROP = {"string": {"Formatter"}}

_VIEWS = {}


def _view(name):
    if name not in _VIEWS:
        view = _ModuleView(ALLOWED_MODULES[name])
        for k, v in _REPLACE.get(name, {}).items():
            object.__setattr__(view, k, v)
        for k in _DROP.get(name, ()):
            object.__delattr__(view, k)
        _VIEWS[name] = view
    return _VIEWS[name]


def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level == 0 and name in ALLOWED_MODULES:
        if "." in name and not fromlist:  # import urllib.parse -> binds "urllib" with .parse
            top = type("pkg", (), {})()
            for full in ALLOWED_MODULES:
                if full.startswith(name.split(".")[0] + "."):
                    setattr(top, full.split(".", 1)[1], _view(full))
            return top
        return _view(name)
    if name in INTERNAL_IMPORTS:  # imported by C code at call time (datetime.strptime); user code can't name it
        return sys.modules[name]
    raise ImportError(f"import of {name!r} is not allowed. Allowed: {', '.join(sorted(ALLOWED_MODULES))}")


import builtins as _b  # noqa: E402

SAFE_BUILTINS = {n: getattr(_b, n) for n in (
    "abs all any ascii bin bool bytearray bytes callable chr classmethod complex dict divmod enumerate filter "
    "float format frozenset getattr hasattr hash hex id int isinstance issubclass iter len list map max min next "
    "object oct ord pow print property range repr reversed round set setattr slice sorted staticmethod str sum "
    "super tuple type zip True False None NotImplemented Ellipsis "
    "Exception ArithmeticError AssertionError AttributeError IndexError KeyError LookupError NameError "
    "NotImplementedError OverflowError RecursionError RuntimeError StopIteration TypeError ValueError "
    "ZeroDivisionError ImportError UnicodeError").split()}


def _getattr(obj, name, *default):
    return getattr(obj, _checked_name(name), *default)


def _hasattr(obj, name):
    name = _exact(name)
    return name_ok(name) and hasattr(obj, name)


def _setattr(obj, name, value):
    setattr(obj, _checked_name(name), value)


_type = type


def _safe_type(*args):
    # type(name, bases, {"__globals__": property(...)}) makes a class whose attribute names
    # never appear in the code; `class` statements are checked like any other code
    if len(args) == 3:
        for k in args[2]:
            if _exact(k) not in ("__module__", "__qualname__", "__doc__") and not name_ok(k):
                raise PermissionError(f"attribute {k!r} is not allowed")
    return _type(*args)


SAFE_BUILTINS.update(getattr=_getattr, hasattr=_hasattr, setattr=_setattr)
SAFE_BUILTINS["__import__"] = _safe_import
SAFE_BUILTINS["type"] = _safe_type
SAFE_BUILTINS["__build_class__"] = _b.__build_class__
SAFE_BUILTINS["DataError"] = DataError

# ---------------------------------------------------------------- the lock: Python audit hook
# CPython raises these events itself (files, processes, sockets, ctypes, imports, frame access …)
# and an audit hook can't be removed. This is the second wall: the first is the operating system
# (unprivileged user, no network at all, read-only files, no new processes, CPU / memory limits).
def _make_hook():
    blocked_prefixes = ("os.", "subprocess.", "socket.", "ctypes.", "shutil.", "glob.", "pty.", "fcntl.",
                        "mmap.", "sqlite3.", "urllib.Request", "http.", "ftplib.", "smtplib.", "webbrowser.",
                        "resource.", "syslog.", "signal.", "pathlib.", "tempfile.", "marshal.", "pickle.",
                        "cpython.", "_posixsubprocess.", "posix.", "sys.remote_exec", "sys.unraisablehook")
    blocked = frozenset({"open", "import", "builtins.input", "builtins.input/result", "sys.addaudithook",
                         "setopencode", "code.__new__", "function.__new__", "sys._getframe",
                         "sys._current_frames", "sys._current_exceptions", "sys.settrace", "sys.setprofile",
                         "gc.get_objects", "gc.get_referrers", "gc.get_referents", "object.__getattr__",
                         "sys.set_asyncgen_hooks", "sys._getframemodulename"})

    def hook(event, args, _blocked=blocked, _prefixes=blocked_prefixes):
        if event in _blocked or event.startswith(_prefixes):
            raise PermissionError(f"not allowed in algorithms: {event}")
    return hook


def main():
    job = json.loads(_in.readline())
    request = job.get("request") or {}
    logs = _Logs()
    try:
        compiled = compile(check(job.get("code") or ""), "<algorithm>", "exec")
    except SyntaxError as e:
        _send({"done": True, "ok": False, "error": f"SyntaxError: {e.msg} (line {e.lineno})", "logs": ""})
        return
    except PolicyError as e:
        where = f" (line {e.line})" if e.line else ""
        _send({"done": True, "ok": False, "error": f"Not allowed: {e}{where}", "logs": ""})
        return
    env = {"__builtins__": SAFE_BUILTINS, "__name__": "algorithm", "data": Data(), "request": request,
           "result": None, "DataError": DataError}
    sys.stdout = sys.stderr = logs  # print() goes to the run's log
    sys.addaudithook(_make_hook())  # from here on, for good
    try:
        exec(compiled, env)  # noqa: S102 - the whole point; see the limits above and in runner.py
        result = env.get("result")
        try:
            text = json.dumps(result, default=_plain)
        except (TypeError, ValueError) as e:
            raise TypeError(f"result must be JSON data (dict, list, str, number, bool, None): {e}") from None
        if len(text) > MAX_RESULT:
            raise ValueError("result is larger than 1 MB")
        _send({"done": True, "ok": True, "result": json.loads(text), "logs": logs.text()})
    except BaseException as e:  # noqa: BLE001 - report every failure, never crash silently
        # the line in the algorithm where it failed (frames themselves are locked: line numbers only)
        tb, line = e.__traceback__, None
        if tb is not None and tb.tb_next is not None:
            line = tb.tb_next.tb_lineno
        msg = str(e)[:400]
        where = f" (line {line})" if line else ""
        _send({"done": True, "ok": False, "error": f"{type(e).__name__}: {msg}{where}" if msg else f"{type(e).__name__}{where}",
               "logs": logs.text()})


if __name__ == "__main__":
    main()
