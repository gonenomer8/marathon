"""
Sign-up from the phone (runs in GitHub Actions, started by the website).

PAYLOAD - base64 JSON {"name", "ek", "iv", "ct"} made in the browser:
  ct = AES-GCM(JSON {"email", "password", "salt", "key"}), ek = RSA-OAEP(AES key).
  The Garmin password is used once to log in and is never stored or printed.
  "salt"/"key" come from the runner's own dashboard password (PBKDF2 in the
  browser) - the password itself never leaves the phone.

Result:
  - Garmin tokens added to the secret GARMIN_TOKENS_EXTRA  {id: {file: text}}
  - salt/key added to the secret RUNNER_KEYS              {id: {salt, key}}
  - runners.json gets {"id", "name", "pending": true}     (the coach approves)
  - join-status.json gets the outcome for this id (no personal details)
"""
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = Path(__file__).resolve().parent
RUNNERS = HERE / "runners.json"
STATUS = HERE / "join-status.json"


def b64d(s):
    return base64.b64decode(s)


def secret_map(name):
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return {}
    try:
        return json.loads(base64.b64decode(raw).decode("utf-8"))
    except Exception:
        return {}


def set_secret(name, obj):
    value = base64.b64encode(json.dumps(obj).encode("utf-8")).decode()
    subprocess.run(["gh", "secret", "set", name], input=value, text=True, check=True,
                   stdout=subprocess.DEVNULL)


def set_status(rid, status, reason=None):
    st = json.loads(STATUS.read_text(encoding="utf-8")) if STATUS.exists() else {}
    st[rid] = {"status": status, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    if reason:
        st[rid]["reason"] = reason
    STATUS.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    rid = os.environ.get("RUNNER", "")
    if not re.fullmatch(r"u[a-z0-9]{5,12}", rid):
        sys.exit("bad id")
    runners = json.loads(RUNNERS.read_text(encoding="utf-8"))
    if any(r["id"] == rid for r in runners):
        sys.exit("id already exists")
    p = json.loads(b64d(os.environ["PAYLOAD"]).decode("utf-8"))
    name = re.sub(r"[<>\"'`\\]", "", str(p.get("name") or "")).strip()[:24]
    if not name:
        set_status(rid, "failed", "name")
        return

    try:
        priv = serialization.load_pem_private_key(os.environ["SIGNUP_PRIVATE_KEY"].encode(), password=None)
        aes = priv.decrypt(b64d(p["ek"]), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                                         algorithm=hashes.SHA256(), label=None))
        secret = json.loads(AESGCM(aes).decrypt(b64d(p["iv"]), b64d(p["ct"]), None).decode("utf-8"))
    except Exception:
        set_status(rid, "failed", "decrypt")
        return

    from garminconnect import Garmin   # recent version: its login copes best with Garmin's protection
    try:
        g = Garmin(email=secret["email"], password=secret["password"], return_on_mfa=True)
        r1, _ = g.client.login(secret["email"], secret["password"], return_on_mfa=True)
        if r1 == "needs_mfa":
            set_status(rid, "failed", "mfa")
            return
        with tempfile.TemporaryDirectory() as d:
            g.client.dump(d)
            files = {f.name: f.read_text(encoding="utf-8") for f in Path(d).iterdir() if f.is_file()}
    except Exception as e:
        text = (type(e).__name__ + " " + str(e)).lower()
        reason = ("blocked" if ("429" in text or "too many" in text or "403" in text or "captcha" in text)
                  else "password" if ("auth" in text or "401" in text or "credential" in text or "password" in text)
                  else "error")
        print(f"login failed: {type(e).__name__}")
        set_status(rid, "failed", reason)
        return
    finally:
        secret["password"] = None

    tokens = secret_map("GARMIN_TOKENS_EXTRA")
    tokens[rid] = files
    set_secret("GARMIN_TOKENS_EXTRA", tokens)
    if secret.get("salt") and secret.get("key"):
        keys = secret_map("RUNNER_KEYS")
        keys[rid] = {"salt": secret["salt"], "key": secret["key"]}
        set_secret("RUNNER_KEYS", keys)

    runners.append({"id": rid, "name": name, "pending": True})
    RUNNERS.write_text(json.dumps(runners, ensure_ascii=False, indent=2), encoding="utf-8")
    set_status(rid, "pending")
    print(f"{rid}: joined, waiting for the coach")


if __name__ == "__main__":
    main()
