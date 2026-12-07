"""
Check that an action on a runner's watch/calendar came from that runner (or the coach).

Runners who set a personal password must sign actions with it (the website does this).
Runners without one are not checked yet. The coach code (checked by the server) also passes.
"""
import hmac
import os
import sys

from runnerkeys import COACH_ID, runner_keys, signature

if os.environ.get("COACH_OK") == "yes":
    print("coach code - ok")
    sys.exit(0)
keys = runner_keys()
msg = f"{os.environ['ACTION']}|{os.environ['RUNNER']}|{os.environ.get('PAYLOAD', '')}"
sig = os.environ.get("SIG", "")
for rid in [x for x in os.environ["RUNNER"].split(",") if x]:
    if rid not in keys:
        continue
    good = [keys[rid]] + ([keys[COACH_ID]] if COACH_ID in keys and COACH_ID != rid else [])
    if not any(hmac.compare_digest(signature(k, msg), sig) for k in good):
        sys.exit(f"{rid}: not signed by the runner or the coach - refused")
print("signature ok")
