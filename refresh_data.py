"""
Refresh the marathon dashboard data (data.js) from Garmin Connect.

Pulls, for every runner with a token folder (~/.garminconnect-<id>):
  - all activities since START_DATE (runs, football, strength, anything else)
  - per-km laps for runs, sets/reps for strength, time in HR zones for all
  - nightly sleep, resting HR, overnight HRV
  - VO2max on run days, Garmin race predictions

Things that never change after the fact (laps, sets, zones, old nights of sleep)
are kept in cache/ so each update only asks Garmin for what is new.
No passwords are read or stored here.
"""
import datetime as dt
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()

# ---- settings -------------------------------------------------------------
START_DATE = "2026-06-01"          # first day the dashboard shows
RUNNERS = [
    {"id": "omer",  "name": "עומר",  "tokens": HOME / ".garminconnect-omer"},
    {"id": "shai",  "name": "שי",    "tokens": HOME / ".garminconnect-shai"},
    {"id": "asido", "name": "אסידו", "tokens": HOME / ".garminconnect-asido"},
    {"id": "asaf",  "name": "אסף",   "tokens": HOME / ".garminconnect-asaf"},
]
# Races per runner live in races.json (edited from the website, or by hand)
RACES_FILE = HERE / "races.json"
CACHE_DIR = HERE / "cache"
SLEEP_REFRESH_DAYS = 3             # re-ask Garmin for the last N nights
PAUSE = 0.25                       # seconds between uncached Garmin calls
# ---------------------------------------------------------------------------

from garminconnect import Garmin  # installed by uv from garmin_mcp's dependencies


def num(v, nd=1):
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return None


class Cache:
    def __init__(self, name):
        self.path = CACHE_DIR / f"{name}.json"
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.data = {}

    def save(self):
        CACHE_DIR.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")


def call(fn, *args):
    """Garmin call with a small pause and one retry; returns None on failure."""
    for attempt in range(2):
        try:
            time.sleep(PAUSE)
            return fn(*args)
        except Exception as e:
            if attempt == 1:
                print(f"     ({fn.__name__} failed: {type(e).__name__})")
            time.sleep(2)
    return None


def category(type_key):
    t = (type_key or "").lower()
    if "run" in t:
        return "run"
    if "strength" in t or "weight" in t or "hiit" in t or "fitness_equipment" in t:
        return "strength"
    if "soccer" in t or "football" in t:
        return "football"
    if "walk" in t or "hik" in t:
        return "walk"
    if "cycl" in t or "bik" in t:
        return "bike"
    if "swim" in t:
        return "swim"
    return "other"


def laps_for(g, aid, cache):
    key = str(aid)
    if key not in cache.data:
        raw = call(g.get_activity_splits, aid)
        if raw is None:
            return []
        cache.data[key] = [{
            "dist": num(l.get("distance")), "dur": num(l.get("duration")),
            "hr": num(l.get("averageHR"), 0), "maxHr": num(l.get("maxHR"), 0),
            "cad": num(l.get("averageRunCadence")), "power": num(l.get("averagePower"), 0),
            "elev": num(l.get("elevationGain"), 0),
        } for l in (raw or {}).get("lapDTOs", [])]
    return cache.data[key]


def sets_for(g, aid, cache):
    key = str(aid)
    if key not in cache.data:
        raw = call(g.get_activity_exercise_sets, aid)
        if raw is None:
            return []
        out = []
        for s in (raw or {}).get("exerciseSets", []) or []:
            if s.get("setType") != "ACTIVE":
                continue
            ex = (s.get("exercises") or [{}])[0] or {}
            w = s.get("weight")
            out.append({
                "ex": ex.get("name") or ex.get("category") or "UNKNOWN",
                "cat": ex.get("category") or "",
                "reps": s.get("repetitionCount"),
                "kg": round(w / 1000, 1) if isinstance(w, (int, float)) and w > 0 else None,
                "dur": num(s.get("duration"), 0),
            })
        cache.data[key] = out
    return cache.data[key]


def zones_for(g, aid, cache):
    key = str(aid)
    if key not in cache.data:
        raw = call(g.get_activity_hr_in_timezones, aid)
        if raw is None:
            return None
        z = [0, 0, 0, 0, 0]
        for row in raw or []:
            n = row.get("zoneNumber")
            if isinstance(n, int) and 1 <= n <= 5:
                z[n - 1] = num(row.get("secsInZone"), 0) or 0
        cache.data[key] = z
    return cache.data[key]


def sleep_for(g, day, cache, today):
    fresh = (today - dt.date.fromisoformat(day)).days < SLEEP_REFRESH_DAYS
    if day in cache.data and not fresh:
        return cache.data[day]
    raw = call(g.get_sleep_data, day)
    if raw is None:
        return cache.data.get(day)
    d = (raw or {}).get("dailySleepDTO") or {}
    if not d.get("sleepTimeSeconds"):
        rec = None
    else:
        score = ((d.get("sleepScores") or {}).get("overall") or {}).get("value")
        rec = {
            "total": d.get("sleepTimeSeconds"), "deep": d.get("deepSleepSeconds"),
            "light": d.get("lightSleepSeconds"), "rem": d.get("remSleepSeconds"),
            "awake": d.get("awakeSleepSeconds"), "score": score,
            "start": d.get("sleepStartTimestampLocal"), "end": d.get("sleepEndTimestampLocal"),
            "rhr": raw.get("restingHeartRate"), "hrv": raw.get("avgOvernightHrv"),
        }
    cache.data[day] = rec
    return rec


def vo2_for(g, day, cache):
    if day not in cache.data:
        m = call(g.get_max_metrics, day)
        if m is None:
            return None
        if isinstance(m, list):
            m = m[0] if m else {}
        gen = (m or {}).get("generic") or {}
        v = gen.get("vo2MaxPreciseValue") or gen.get("vo2MaxValue")
        cache.data[day] = round(float(v), 1) if v else None
    return cache.data[day]


def predictions_for(g):
    p = call(g.get_race_predictions)
    if isinstance(p, list):
        p = p[-1] if p else {}
    if not p:
        return None
    return {"k5": p.get("time5K"), "k10": p.get("time10K"),
            "half": p.get("timeHalfMarathon"), "marathon": p.get("timeMarathon")}


def hr_zones_for(g):
    try:
        zones = g.connectapi("/biometric-service/heartRateZones")
        z = next((x for x in zones if x.get("sport") == "RUNNING"), None) or zones[0]
        return {"max": z.get("maxHeartRateUsed"), "resting": z.get("restingHeartRateUsed"),
                "floors": [z.get(f"zone{i}Floor") for i in range(1, 6)]}
    except Exception:
        return None


def find_key(obj, key):
    """Depth-first search for the first dict value stored under `key`."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            hit = find_key(v, key)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = find_key(v, key)
            if hit is not None:
                return hit
    return None


def garmin_load_for(g, day):
    """Garmin's own acute/chronic training load, when the watch supports it."""
    raw = call(g.get_training_status, day)
    if not raw:
        return None
    acute = find_key(raw, "acuteTrainingLoadDTO") or {}
    out = {
        "acute": acute.get("dailyTrainingLoadAcute"),
        "chronic": acute.get("dailyTrainingLoadChronic"),
        "ratio": acute.get("dailyAcuteChronicWorkloadRatio"),
        "status": acute.get("acwrStatus"),
        "trainingStatus": find_key(raw, "trainingStatusFeedbackPhrase"),
    }
    return out if out["ratio"] is not None or out["acute"] is not None else None


PR_TYPES = {1: "k1", 3: "k5", 4: "k10", 5: "half", 6: "marathon", 7: "longest"}


def records_for(g):
    raw = call(g.get_personal_record) or []
    out = {}
    for x in raw:
        key = PR_TYPES.get(x.get("typeId"))
        if not key:
            continue
        day = (x.get("actStartDateTimeInGMTFormatted") or x.get("prStartTimeGmtFormatted") or "")[:10]
        if not day and x.get("prStartTimeGmt"):
            day = dt.datetime.fromtimestamp(x["prStartTimeGmt"] / 1000, dt.timezone.utc).date().isoformat()
        out[key] = {"value": x.get("value"), "activityId": x.get("activityId"), "date": day}
    return out


def route_for(g, aid, cache):
    key = str(aid)
    if key not in cache.data:
        raw = call(g.get_activity_details, aid, 2000, 4000)
        if raw is None:
            return []
        pts = (((raw or {}).get("geoPolylineDTO") or {}).get("polyline")) or []
        pts = [(round(p["lat"], 5), round(p["lon"], 5)) for p in pts if p.get("lat") and p.get("lon")]
        step = max(1, len(pts) // 300)
        slim = pts[::step]
        if pts and slim[-1] != pts[-1]:
            slim.append(pts[-1])
        cache.data[key] = slim
    return cache.data[key]


def planned_for(g, today):
    """Workouts scheduled on the Garmin calendar (last week to two months ahead)."""
    start = (today - dt.timedelta(days=7)).isoformat()
    end = (today + dt.timedelta(days=60)).isoformat()
    q = {"query": f'query{{workoutScheduleSummariesScalar(startDate:"{start}", endDate:"{end}")}}'}
    raw = call(g.query_garmin_graphql, q) or {}
    out = []
    for it in ((raw.get("data") or {}).get("workoutScheduleSummariesScalar") or []):
        out.append({"date": it.get("scheduleDate"), "title": it.get("workoutName"),
                    "scheduleId": it.get("scheduledWorkoutId"), "workoutId": it.get("workoutId"),
                    "done": it.get("associatedActivityId") is not None})
    return out


def fetch_runner(r):
    entry = {"id": r["id"], "name": r["name"], "connected": False, "activities": [], "sleep": []}
    if not r["tokens"].exists():
        print(f"- {r['name']}: not connected yet")
        return entry
    print(f"- {r['name']}: connecting...")
    g = Garmin()
    g.login(str(r["tokens"]))
    today = dt.date.today()
    c = {k: Cache(f"{r['id']}-{k}") for k in ("laps", "sets", "zones", "sleep", "vo2", "route")}

    acts = g.get_activities_by_date(START_DATE, today.isoformat()) or []
    out = []
    for a in acts:
        aid = a.get("activityId")
        tkey = (a.get("activityType") or {}).get("typeKey") or "other"
        cat = category(tkey)
        item = {
            "id": aid, "start": a.get("startTimeLocal"),
            "name": a.get("activityName") or "", "type": tkey, "cat": cat,
            "distance": num(a.get("distance")), "duration": num(a.get("duration")),
            "calories": num(a.get("calories"), 0),
            "avgHr": num(a.get("averageHR"), 0), "maxHr": num(a.get("maxHR"), 0),
            "steps": a.get("steps"),
            "elevGain": num(a.get("elevationGain"), 0), "elevLoss": num(a.get("elevationLoss"), 0),
            "cadence": num(a.get("averageRunningCadenceInStepsPerMinute")),
            "power": num(a.get("avgPower"), 0),
            "te": num(a.get("aerobicTrainingEffect")), "load": num(a.get("activityTrainingLoad"), 0),
            "zones": zones_for(g, aid, c["zones"]),
        }
        if cat == "run":
            item["laps"] = laps_for(g, aid, c["laps"])
        if cat == "strength":
            item["sets"] = sets_for(g, aid, c["sets"])
            item["totalSets"] = a.get("totalSets") or len(item["sets"])
            item["totalReps"] = a.get("totalReps")
        out.append(item)

    nights = []
    day = dt.date.fromisoformat(START_DATE)
    while day <= today:
        s = sleep_for(g, day.isoformat(), c["sleep"], today)
        if s:
            nights.append(dict(s, date=day.isoformat()))
        day += dt.timedelta(days=1)

    # GPS route for the 5 most recent outdoor runs
    outdoor = [x for x in out if x["cat"] == "run" and "treadmill" not in x["type"] and "indoor" not in x["type"]]
    outdoor.sort(key=lambda x: x["start"] or "", reverse=True)
    for x in outdoor[:5]:
        x["route"] = route_for(g, x["id"], c["route"])

    run_days = sorted({x["start"][:10] for x in out if x["cat"] == "run" and x["start"]})
    vo2 = [{"date": d, "value": v} for d in run_days if (v := vo2_for(g, d, c["vo2"]))]

    for cc in c.values():
        cc.save()
    entry.update({"connected": True, "activities": out, "sleep": nights, "vo2max": vo2,
                  "predictions": predictions_for(g), "records": records_for(g),
                  "garminLoad": garmin_load_for(g, today.isoformat()),
                  "planned": planned_for(g, today)})
    zones = hr_zones_for(g)
    if zones:
        entry["hrZones"] = zones
    cats = {}
    for x in out:
        cats[x["cat"]] = cats.get(x["cat"], 0) + 1
    print(f"   {len(out)} activities {cats}, {len(nights)} nights of sleep")
    return entry


def main():
    runners = []
    for r in RUNNERS:
        try:
            runners.append(fetch_runner(r))
        except Exception as e:
            print(f"   ERROR for {r['name']}: {type(e).__name__}")
            print("   (the token may have expired - this runner needs to run connect-garmin.cmd again)")
            runners.append({"id": r["id"], "name": r["name"], "connected": False,
                            "activities": [], "sleep": [], "error": True})
    data = {
        "generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "startDate": START_DATE,
        "races": json.loads(RACES_FILE.read_text(encoding="utf-8")) if RACES_FILE.exists() else {},
        "source": "Garmin Connect",
        "runners": runners,
    }
    (HERE / "data.js").write_text(
        "// generated by refresh_data.py - do not edit by hand\nwindow.MARATHON_DATA = "
        + json.dumps(data, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    print("data.js updated.")


if __name__ == "__main__":
    sys.exit(main())
