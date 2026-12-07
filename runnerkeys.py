"""Shared helpers for personal passwords (keys live in the secret RUNNER_KEYS)."""
import base64
import hashlib
import hmac
import json
import os

COACH_ID = os.environ.get("COACH_ID", "omer")


def runner_keys():
    raw = (os.environ.get("RUNNER_KEYS") or "").strip()
    if not raw:
        return {}
    try:
        return json.loads(base64.b64decode(raw).decode("utf-8"))
    except Exception:
        return {}


def raw_key(entry):
    return base64.b64decode(entry["key"])


def signature(entry, message):
    """HMAC that the browser makes with the same key (proves who sent an action)."""
    mac_key = hashlib.sha256(b"mac" + raw_key(entry)).digest()
    return base64.b64encode(hmac.new(mac_key, message.encode("utf-8"), hashlib.sha256).digest()).decode()
