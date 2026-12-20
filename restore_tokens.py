"""Recreate ~/.garminconnect-<id> token folders from GitHub Actions secrets.

The runners come from runners.json. Each runner's secret GARMIN_TOKENS_<ID> holds
base64 of a JSON object {filename: file text} made by make-secrets.ps1.
The workflows pass each GARMIN_TOKENS_<ID> secret by name (a new runner needs one
line in update.yml and actions.yml).
A missing or empty secret just means that runner is skipped ("not connected").
"""
import base64
import json
import os
from pathlib import Path

from tokencache import source_hash, use_cached

HERE = Path(__file__).resolve().parent
secrets = json.loads(os.environ.get("ALL_SECRETS") or "{}")

# runners who signed up from the phone: one secret {id: {file: text}}
extra = {}
raw_extra = (os.environ.get("GARMIN_TOKENS_EXTRA") or "").strip()
if raw_extra:
    try:
        extra = json.loads(base64.b64decode(raw_extra).decode("utf-8"))
    except Exception:
        print("GARMIN_TOKENS_EXTRA unreadable - skipped")

for r in json.loads((HERE / "runners.json").read_text(encoding="utf-8")):
    rid = r["id"]
    key = f"GARMIN_TOKENS_{rid.upper()}"
    raw = (secrets.get(key) or os.environ.get(key) or "").strip()
    if rid in extra:          # connected (again) from the phone: newer than a hand-made secret
        files = extra[rid]
    elif not raw:
        print(f"{rid}: no secret - skipped")
        continue
    else:
        files = json.loads(base64.b64decode(raw).decode("utf-8"))
    folder = Path.home() / f".garminconnect-{rid}"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / Path(name).name).write_text(text, encoding="utf-8")
    src = source_hash(files)
    (folder / ".source").write_text(src)
    if use_cached(rid, folder, src):
        print(f"{rid}: restored (renewed sign-in from the cache)")
    else:
        print(f"{rid}: restored {len(files)} file(s) from the secret")
