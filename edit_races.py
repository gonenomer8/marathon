"""Add or remove a race in races.json. Called by .github/workflows/actions.yml.

RUNNER  - runner id
PAYLOAD - base64 JSON: {"op": "add", "race": {"name": "...", "date": "YYYY-MM-DD", "km": 42.2}}
                    or {"op": "delete", "race": {"name": "...", "date": "YYYY-MM-DD"}}
"""
import base64
import json
import os
import re
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parent / "races.json"

runner = os.environ["RUNNER"]
if not re.fullmatch(r"[a-z][a-z0-9]{1,19}", runner):
    sys.exit("bad runner")
p = json.loads(base64.b64decode(os.environ["PAYLOAD"]).decode("utf-8"))
race = p.get("race") or {}
if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", race.get("date", "")):
    sys.exit("bad date")
name = str(race.get("name") or "מרוץ").strip()[:60]

data = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
mine = data.setdefault(runner, [])
if p.get("op") == "add":
    km = race.get("km")
    km = round(float(km), 2) if km not in (None, "") else None
    mine.append({"name": name, "date": race["date"], "km": km})
elif p.get("op") == "delete":
    data[runner] = [r for r in mine if not (r.get("date") == race["date"] and r.get("name") == name)]
else:
    sys.exit("bad op")
data[runner] = sorted(data[runner], key=lambda r: r["date"])
FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"races updated for {runner}")
