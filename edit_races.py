"""Add or remove a race in races.json. Called by .github/workflows/actions.yml.

RUNNER  - runner id
PAYLOAD - base64 JSON: {"op": "add", "race": {"name": "...", "date": "YYYY-MM-DD", "km": 42.2, "prep": "YYYY-MM-DD"}}
                    or {"op": "delete", "race": {"name": "...", "date": "YYYY-MM-DD"}}
                    or {"op": "prep", "race": {"name": "...", "date": "YYYY-MM-DD", "prep": "YYYY-MM-DD"}}
"prep" (optional) is the day training for that race started.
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
prep = race.get("prep") or None
if prep is not None and not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", prep) and prep < race["date"]):
    sys.exit("bad prep date")

data = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
mine = data.setdefault(runner, [])
if p.get("op") == "add":
    km = race.get("km")
    km = round(float(km), 2) if km not in (None, "") else None
    entry = {"name": name, "date": race["date"], "km": km}
    if prep:
        entry["prep"] = prep
    mine.append(entry)
elif p.get("op") == "prep":
    hits = [r for r in mine if r.get("date") == race["date"] and r.get("name") == name]
    if not hits:
        sys.exit("race not found")
    for r in hits:
        if prep:
            r["prep"] = prep
        else:
            r.pop("prep", None)
elif p.get("op") == "delete":
    data[runner] = [r for r in mine if not (r.get("date") == race["date"] and r.get("name") == name)]
else:
    sys.exit("bad op")
data[runner] = sorted(data[runner], key=lambda r: r["date"])
FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"races updated for {runner}")
