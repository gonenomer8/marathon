"""Recreate ~/.garminconnect-<id> token folders from GitHub Actions secrets.

Each secret GARMIN_TOKENS_<ID> holds base64 of a JSON object {filename: file text}
made by make-secrets.ps1. A missing or empty secret just means that runner is
skipped (shown as "not connected" on the dashboard).
"""
import base64
import json
import os
from pathlib import Path

for rid in ("omer", "shai", "asido", "asaf"):
    raw = os.environ.get(f"GARMIN_TOKENS_{rid.upper()}", "").strip()
    if not raw:
        print(f"{rid}: no secret - skipped")
        continue
    files = json.loads(base64.b64decode(raw).decode("utf-8"))
    folder = Path.home() / f".garminconnect-{rid}"
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / Path(name).name).write_text(text, encoding="utf-8")
    print(f"{rid}: restored {len(files)} file(s)")
