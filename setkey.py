"""
Personal password: set (runner without one) or reset (coach).

ACTION=setkey  PAYLOAD = base64 JSON {"ek","iv","ct"} sealed in the browser around {"salt","key"}
               (the key comes from the password with PBKDF2 in the browser; the password stays there).
               Refused if the runner already has a key - the coach must reset it first.
ACTION=resetkey  removes the runner's key (the server only allows this with the coach code).
"""
import base64
import json
import os
import re
import sys

from join import RUNNERS, secret_map, set_secret

rid = os.environ.get("RUNNER", "")
if not re.fullmatch(r"[a-z][a-z0-9]{1,19}", rid):
    sys.exit("bad id")
if not any(r["id"] == rid for r in json.loads(RUNNERS.read_text(encoding="utf-8"))):
    sys.exit("no such runner")
keys = secret_map("RUNNER_KEYS")

if os.environ["ACTION"] == "resetkey":
    if keys.pop(rid, None) is not None:
        set_secret("RUNNER_KEYS", keys)
    print(f"{rid}: personal password removed")
    sys.exit(0)

if rid in keys:
    sys.exit(f"{rid} already has a personal password - the coach can reset it")
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

p = json.loads(base64.b64decode(os.environ["PAYLOAD"]).decode("utf-8"))
priv = serialization.load_pem_private_key(os.environ["SIGNUP_PRIVATE_KEY"].encode(), password=None)
aes = priv.decrypt(base64.b64decode(p["ek"]), padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                                             algorithm=hashes.SHA256(), label=None))
sec = json.loads(AESGCM(aes).decrypt(base64.b64decode(p["iv"]), base64.b64decode(p["ct"]), None))
if not (sec.get("salt") and sec.get("key") and len(base64.b64decode(sec["key"])) == 32):
    sys.exit("bad key")
keys[rid] = {"salt": sec["salt"], "key": sec["key"]}
set_secret("RUNNER_KEYS", keys)
print(f"{rid}: personal password set")
