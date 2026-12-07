"""Coach approves or rejects a runner who signed up.  PAYLOAD - base64 JSON {"ok": true|false}."""
import base64
import json
import os
import re
import sys

from join import RUNNERS, secret_map, set_secret, set_status

rid = os.environ.get("RUNNER", "")
if not re.fullmatch(r"[a-z][a-z0-9]{1,19}", rid):
    sys.exit("bad id")
ok = bool(json.loads(base64.b64decode(os.environ["PAYLOAD"]).decode("utf-8")).get("ok"))
runners = json.loads(RUNNERS.read_text(encoding="utf-8"))
me = next((r for r in runners if r["id"] == rid), None)
if not me or not me.get("pending"):
    sys.exit("no such pending runner")
if ok:
    me.pop("pending", None)
    set_status(rid, "approved")
else:
    runners = [r for r in runners if r["id"] != rid]
    for name in ("GARMIN_TOKENS_EXTRA", "RUNNER_KEYS"):
        m = secret_map(name)
        if rid in m:
            m.pop(rid)
            set_secret(name, m)
    set_status(rid, "rejected")
RUNNERS.write_text(json.dumps(runners, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"{rid}: {'approved' if ok else 'rejected'}")
