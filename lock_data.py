"""
Lock each runner's private data in data.js with their personal password.

Private (only the runner and the coach can open it): full sleep details (times, stages,
HRV) and planned workouts. Everyone still sees a sleep summary (hours, score, deep sleep,
resting HR) and everything else.

Per runner: a fresh data key encrypts the private part (AES-GCM); that data key is then
wrapped with the runner's key and with the coach's key. Runners with neither key stay as
they are (nobody set a password yet).
"""
import base64
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from runnerkeys import COACH_ID, raw_key, runner_keys

HERE = Path(__file__).resolve().parent
PUBLIC_SLEEP = ("date", "total", "deep", "score", "rhr")
b64 = lambda b: base64.b64encode(b).decode()


def seal(key, data):
    iv = os.urandom(12)
    return {"iv": b64(iv), "ct": b64(AESGCM(key).encrypt(iv, data, None))}


def main():
    path = HERE / "data.js"
    text = path.read_text(encoding="utf-8")
    head, _, body = text.partition("window.MARATHON_DATA = ")
    data = json.loads(body.strip().rstrip(";"))
    keys = runner_keys()
    coach = keys.get(COACH_ID)
    if coach:
        data["coach"] = {"id": COACH_ID, "salt": coach["salt"]}
    locked = 0
    for r in data["runners"]:
        own = keys.get(r["id"])
        wraps = {}
        dk = os.urandom(32)
        if own:
            wraps["self"] = seal(raw_key(own), dk)
        if coach and r["id"] != COACH_ID:
            wraps["coach"] = seal(raw_key(coach), dk)
        if not wraps:
            continue
        private = {"sleep": r.get("sleep") or [], "planned": r.get("planned") or []}
        r["sleep"] = [{k: n.get(k) for k in PUBLIC_SLEEP} for n in (r.get("sleep") or [])]
        r["planned"] = []
        r["lock"] = {"salt": own["salt"] if own else None, "wraps": wraps,
                     "blob": seal(dk, json.dumps(private, ensure_ascii=False).encode("utf-8"))}
        locked += 1
    path.write_text(head + "window.MARATHON_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n",
                    encoding="utf-8")
    print(f"private data locked for {locked} runner(s)")


if __name__ == "__main__":
    main()
