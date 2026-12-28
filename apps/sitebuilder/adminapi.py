"""The admin bridge's server side: what an admin screen (or a dashboard HTML widget) may do
with the site's data, as the signed-in user, through POST /admin/api/data/.

The code in a screen is the owner's (or an AI's) and may be wrong: a loop that asks for
10,000 entries, saves in a tight loop, or deletes everything. Whatever it sends, these
limits hold here, on the server:

  * reading   find: at most 100 entries a call (offset up to 100,000); count / get / forms
  * writing   create / update: validated exactly like the admin's entry form
  * deleting  at most 10 entries a call; every delete is in History and can be undone
  * per person, per minute: 300 reads, 60 creates/updates, 20 deletes
  * per site, per minute:   1,200 reads, 200 creates/updates, 30 deletes
  * per person, per day:    2,000 creates/updates, 200 deletes
  * one call: at most 64 KB sent, 2 MB answered, 5 s of database time; a call that fails
    changes nothing (one transaction)
"""
import json
import time

from django.db import DatabaseError, connection, transaction

from .algorithms import MAX_FIND, OpError, _form, _int, run_op
from .formbuilder import entry_uses

MAX_BODY = 64 * 1024
MAX_ANSWER = 2 * 1024 * 1024
STATEMENT_TIMEOUT_MS = 5000
DELETE_PER_CALL = 10

READ_OPS = {"forms", "find", "count", "get"}
WRITE_OPS = {"create", "update"}
OPS = READ_OPS | WRITE_OPS | {"delete"}

# (what, per person per minute, per site per minute, per person per day)
LIMITS = {
    "read": (300, 1200, None),
    "write": (60, 200, 2000),
    "delete": (20, 30, 200),
}


class Limited(Exception):
    """Too many calls: the message says when to try again."""


def take(key, window_seconds, limit, amount=1):
    """Counts `amount` against `limit` for this window. Returns False (and counts nothing) when over.

    One SQL upsert, so it holds across every server process and can't be raced."""
    now = int(time.time())
    window = now - now % window_seconds
    with connection.cursor() as c:
        c.execute(
            "INSERT INTO sitebuilder_usagecounter (key, \"window\", n) VALUES (%s, %s, %s) "
            "ON CONFLICT (key, \"window\") DO UPDATE SET n = sitebuilder_usagecounter.n + EXCLUDED.n "
            "WHERE sitebuilder_usagecounter.n + EXCLUDED.n <= %s RETURNING n",
            [key, window, amount, limit])
        ok = c.fetchone() is not None
        if ok and amount > limit:  # a first call bigger than the limit
            ok = False
        if now % 60 == 0:  # now and then: forget old windows
            c.execute('DELETE FROM sitebuilder_usagecounter WHERE "window" < %s', [now - 2 * 86400])
    return ok


def _check_limits(kind, user, amount=1):
    per_user, per_site, per_day = LIMITS[kind]
    words = {"read": "reads", "write": "saves", "delete": "deletes"}[kind]
    if not take(f"api:{kind}:user:{user}", 60, per_user, amount):
        raise Limited(f"Too many {words}: at most {per_user} a minute per person. Try again in a minute.")
    if not take(f"api:{kind}:site", 60, per_site, amount):
        raise Limited(f"The site is busy: at most {per_site} {words} a minute for everyone. Try again in a minute.")
    if per_day and not take(f"api:{kind}:day:{user}", 86400, per_day, amount):
        raise Limited(f"Daily limit reached: at most {per_day:,} {words} a day per person from admin screens.")


def _delete(msg):
    site_form = _form(msg.get("form"))
    ids = msg.get("ids")
    if isinstance(ids, int) and not isinstance(ids, bool):
        ids = [ids]
    if not isinstance(ids, list) or not ids:
        raise OpError("delete needs entry ids.")
    if len(ids) > DELETE_PER_CALL:
        raise OpError(f"At most {DELETE_PER_CALL} entries per delete.")
    ids = [_int(i, "id", 1, 2**62) for i in ids]
    entries = list(site_form.entries.filter(pk__in=ids))
    for e in entries:
        n = entry_uses(site_form, e.pk)
        if n:
            raise OpError(f"Entry {e.pk} is used by {n} other entr{'y' if n == 1 else 'ies'}: not deleted.")
    for e in entries:
        e.delete()
    return len(entries)


def handle(body, user_email):
    """(status, payload). Never raises for anything the caller sent."""
    if len(body) > MAX_BODY:
        return 413, {"ok": False, "error": f"Too much data in one call (at most {MAX_BODY // 1024} KB)."}
    try:
        msg = json.loads(body or b"{}")
    except ValueError:
        return 400, {"ok": False, "error": "Not valid JSON."}
    if not isinstance(msg, dict) or msg.get("op") not in OPS:
        return 400, {"ok": False, "error": f"Unknown operation. Use one of: {', '.join(sorted(OPS))}."}
    op = msg["op"]
    # asking for more than allowed is an error, not silently fewer: the code should page
    if op == "find" and msg.get("limit") is not None:
        lim = msg.get("limit")
        if isinstance(lim, int) and not isinstance(lim, bool) and lim > MAX_FIND:
            return 400, {"ok": False, "error": f"At most {MAX_FIND} entries per find: page with offset."}
    kind = "read" if op in READ_OPS else "write" if op in WRITE_OPS else "delete"
    amount = 1
    if op == "delete" and isinstance(msg.get("ids"), list):
        amount = max(1, min(len(msg["ids"]), DELETE_PER_CALL))
    try:
        # counted before (and outside) the work, so calls that fail count too
        _check_limits(kind, user_email, amount)
        with transaction.atomic():
            with connection.cursor() as c:  # only for this call
                c.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
            result = _delete(msg) if op == "delete" else run_op(msg, actor=user_email, visitor=False)
            answer = json.dumps({"ok": True, "result": result}, default=str)
            if len(answer) > MAX_ANSWER:
                raise OpError("The answer is too big (over 2 MB): ask for fewer entries at a time.")
    except Limited as e:
        return 429, {"ok": False, "error": str(e)}
    except OpError as e:
        return 400, {"ok": False, "error": str(e)}
    except DatabaseError as e:
        if "statement timeout" in str(e) or "canceling statement" in str(e):
            return 504, {"ok": False, "error": "That took too long (over 5 seconds): use fewer or simpler filters."}
        return 400, {"ok": False, "error": "That couldn't be done with these values."}
    return 200, answer
