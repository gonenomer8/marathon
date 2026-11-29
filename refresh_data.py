"""
Refresh the marathon dashboard data (data.js) from Garmin Connect.

Runs locally only. Uses the same token folders as the garmin-mcp servers
(~/.garminconnect-omer, ~/.garminconnect-shai, ~/.garminconnect-asido).
No passwords are read or stored here; a runner without a token folder is
shown as "not connected" on the dashboard.

Run via refresh.cmd (double-click), or:
  uv run --python 3.12 --with git+https://github.com/Taxuspt/garmin_mcp@a2ca5fcac34524b83814fe2fcf3d479f8a75983f refresh_data.py
"""
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()

# ---- settings -------------------------------------------------------------
START_DATE = "2026-11-01"          # first day the dashboard shows
RUNNERS = [
    {"id": "omer",  "name": "עומר",  "tokens": HOME / ".garminconnect-omer"},
    {"id": "shai",  "name": "שי",    "tokens": HOME / ".garminconnect-shai"},
    {"id": "asido", "name": "אסידו", "tokens": HOME / ".garminconnect-asido"},
    {"id": "asaf",  "name": "אסף",   "tokens": HOME / ".garminconnect-asaf"},
]
CACHE_FILE = HERE / "splits_cache.json"   # laps never change, so cache them
# ---------------------------------------------------------------------------

from garminconnect import Garmin  # installed by uv from garmin_mcp's dependencies


def num(v, nd=1):
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return None


def load_cache():
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_laps(g, act_id, cache):
    key = str(act_id)
    if key in cache:
        return cache[key]
    raw = g.get_activity_splits(act_id) or {}
    laps = []
    for l in raw.get("lapDTOs", []):
        laps.append({
            "dist": num(l.get("distance")),
            "dur": num(l.get("duration")),
            "hr": num(l.get("averageHR"), 0),
            "maxHr": num(l.get("maxHR"), 0),
            "cad": num(l.get("averageRunCadence")),
            "power": num(l.get("averagePower"), 0),
            "elev": num(l.get("elevationGain"), 0),
        })
    cache[key] = laps
    return laps


def get_predictions(g):
    try:
        p = g.get_race_predictions()
        if isinstance(p, list):
            p = p[-1] if p else {}
        return {
            "k5": p.get("time5K"), "k10": p.get("time10K"),
            "half": p.get("timeHalfMarathon"), "marathon": p.get("timeMarathon"),
        }
    except Exception as e:
        print("   (no race predictions:", e, ")")
        return None


def get_vo2(g, dates):
    out = []
    for d in sorted(set(dates)):
        try:
            m = g.get_max_metrics(d)
            if isinstance(m, list):
                m = m[0] if m else {}
            gen = (m or {}).get("generic") or {}
            v = gen.get("vo2MaxPreciseValue") or gen.get("vo2MaxValue")
            if v:
                out.append({"date": d, "value": round(float(v), 1)})
        except Exception:
            pass
    return out


def get_hr_zones(g):
    try:
        zones = g.connectapi("/biometric-service/heartRateZones")
        z = next((x for x in zones if x.get("sport") == "RUNNING"), None) or zones[0]
        return {"max": z.get("maxHeartRateUsed"), "resting": z.get("restingHeartRateUsed"),
                "floors": [z.get(f"zone{i}Floor") for i in range(1, 6)]}
    except Exception:
        return None


def fetch_runner(r, cache):
    entry = {"id": r["id"], "name": r["name"], "connected": False, "activities": []}
    if not r["tokens"].exists():
        print(f"- {r['name']}: no token folder ({r['tokens']}) - skipped")
        return entry
    print(f"- {r['name']}: connecting...")
    g = Garmin()
    g.login(str(r["tokens"]))
    today = dt.date.today().isoformat()
    acts = g.get_activities_by_date(START_DATE, today, "running") or []
    out = []
    for a in acts:
        aid = a.get("activityId")
        out.append({
            "id": aid,
            "start": a.get("startTimeLocal"),
            "name": a.get("activityName") or "ריצה",
            "type": (a.get("activityType") or {}).get("typeKey", "running"),
            "distance": num(a.get("distance")),
            "duration": num(a.get("duration")),
            "calories": num(a.get("calories"), 0),
            "avgHr": num(a.get("averageHR"), 0),
            "maxHr": num(a.get("maxHR"), 0),
            "steps": a.get("steps"),
            "elevGain": num(a.get("elevationGain"), 0),
            "elevLoss": num(a.get("elevationLoss"), 0),
            "cadence": num(a.get("averageRunningCadenceInStepsPerMinute")),
            "power": num(a.get("avgPower"), 0),
            "laps": get_laps(g, aid, cache),
        })
    entry.update({
        "connected": True,
        "activities": out,
        "predictions": get_predictions(g),
        "vo2max": get_vo2(g, [x["start"][:10] for x in out if x["start"]]),
    })
    zones = get_hr_zones(g)
    if zones:
        entry["hrZones"] = zones
    print(f"   {len(out)} runs")
    return entry


def main():
    cache = load_cache()
    runners = []
    for r in RUNNERS:
        try:
            runners.append(fetch_runner(r, cache))
        except Exception as e:
            print(f"   ERROR for {r['name']}: {e}")
            print("   (the token may have expired - run garmin-mcp-auth again for this runner)")
            runners.append({"id": r["id"], "name": r["name"], "connected": False, "activities": []})
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    data = {
        "generated": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "Garmin Connect",
        "runners": runners,
    }
    (HERE / "data.js").write_text(
        "// generated by refresh_data.py - do not edit by hand\nwindow.MARATHON_DATA = "
        + json.dumps(data, ensure_ascii=False, indent=1) + ";\n",
        encoding="utf-8",
    )
    print("data.js updated.")


if __name__ == "__main__":
    sys.exit(main())
