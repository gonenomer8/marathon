"""Coach approves or rejects a runner who signed up.

PAYLOAD - base64 JSON {"ok": true|false, "merge": "<old id>"}.
merge: the person who signed up is someone already on the list (connected again from the
phone, or added by hand and never connected). The new Garmin sign-in and personal password
move to the OLD id, so the name, races and history stay where they were, and the new
sign-up entry disappears. Also works for a sign-up that was already approved (clean-up).
"""
import base64
import json
import os
import re
import sys

from join import RUNNERS, secret_map, set_secret, set_status

rid = os.environ.get("RUNNER", "")
if not re.fullmatch(r"[a-z][a-z0-9]{1,19}", rid):
    sys.exit("bad id")
spec = json.loads(base64.b64decode(os.environ["PAYLOAD"]).decode("utf-8"))
ok = bool(spec.get("ok"))
merge = str(spec.get("merge") or "")
runners = json.loads(RUNNERS.read_text(encoding="utf-8"))
me = next((r for r in runners if r["id"] == rid), None)
old = next((r for r in runners if r["id"] == merge and r is not me and not r.get("pending")), None) if merge else None

if not me:
    sys.exit("no such runner")
if not me.get("pending") and not (ok and old and re.fullmatch(r"u[a-z0-9]{5,12}", rid)):
    sys.exit("only a pending sign-up, or a phone sign-up merged into an older entry")

if ok and old:
    for name in ("GARMIN_TOKENS_EXTRA", "RUNNER_KEYS"):
        m = secret_map(name)
        if rid in m:
            m[merge] = m.pop(rid)
            set_secret(name, m)
    runners = [r for r in runners if r is not me]
    races_file = RUNNERS.parent / "races.json"
    if races_file.exists():
        races = json.loads(races_file.read_text(encoding="utf-8"))
        if rid in races:
            moved = races.pop(rid)
            have = {(x.get("name"), x.get("date")) for x in races.get(merge, [])}
            races[merge] = sorted(races.get(merge, []) + [x for x in moved if (x.get("name"), x.get("date")) not in have],
                                  key=lambda x: x.get("date", ""))
            races_file.write_text(json.dumps(races, ensure_ascii=False, indent=2), encoding="utf-8")
    set_status(rid, "approved", "merged:" + merge)
    print(f"{rid}: merged into {merge} (sign-in and password moved)")
elif ok:
    me.pop("pending", None)
    set_status(rid, "approved")
    print(f"{rid}: approved as a new runner")
else:
    runners = [r for r in runners if r["id"] != rid]
    for name in ("GARMIN_TOKENS_EXTRA", "RUNNER_KEYS"):
        m = secret_map(name)
        if rid in m:
            m.pop(rid)
            set_secret(name, m)
    set_status(rid, "rejected")
    print(f"{rid}: rejected")
RUNNERS.write_text(json.dumps(runners, ensure_ascii=False, indent=2), encoding="utf-8")
