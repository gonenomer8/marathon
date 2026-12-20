"""
Build a running workout from the website's simple description, upload it to the
runner's Garmin Connect account and schedule it on the chosen date.

Called by .github/workflows/actions.yml with:
  RUNNER   - omer / shai / asido / asaf
  PAYLOAD  - base64 JSON: {"date": "YYYY-MM-DD", "name": "...", "steps": [...]}

Step format (from the website):
  {"kind": "warmup"|"run"|"cooldown"|"recovery", "by": "time"|"distance"|"hr",
   "value": seconds, meters, or (for "hr") the heart rate to drop below,
   "pace": [fast_sec_per_km, slow_sec_per_km] or null}
  {"kind": "repeat", "times": 6, "steps": [ ...steps... ]}
"""
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

from garminconnect import Garmin

STEP_TYPES = {
    "warmup": (1, "warmup"),
    "cooldown": (2, "cooldown"),
    "run": (3, "interval"),
    "recovery": (4, "recovery"),
}
RUNNING = {"sportTypeId": 1, "sportTypeKey": "running"}


def step_json(step, order):
    sid, skey = STEP_TYPES[step["kind"]]
    by = step.get("by", "time")
    out = {
        "type": "ExecutableStepDTO",
        "stepOrder": order,
        "stepType": {"stepTypeId": sid, "stepTypeKey": skey},
        "endCondition": ({"conditionTypeId": 3, "conditionTypeKey": "distance"} if by == "distance"
                         else {"conditionTypeId": 6, "conditionTypeKey": "heart.rate"} if by == "hr"
                         else {"conditionTypeId": 2, "conditionTypeKey": "time"}),
        "endConditionValue": float(step["value"]),
        "targetType": {"workoutTargetTypeId": 1, "workoutTargetTypeKey": "no.target"},
    }
    if by == "hr":
        # step ends when heart rate drops below the value (recovery until HR < X)
        out["endConditionCompare"] = "lt"
    note = str(step.get("note") or "").strip()
    if note:
        out["description"] = note[:100]   # shown on the watch for this step
    pace = step.get("pace")
    if pace and len(pace) == 2 and pace[0] and pace[1]:
        fast, slow = sorted(float(p) for p in pace)
        # Garmin pace targets are speeds in m/s; targetValueOne is the faster one
        out["targetType"] = {"workoutTargetTypeId": 6, "workoutTargetTypeKey": "pace.zone"}
        out["targetValueOne"] = round(1000.0 / fast, 4)
        out["targetValueTwo"] = round(1000.0 / slow, 4)
    return out


def build_steps(steps, counter):
    """stepOrder is one depth-first counter over the whole workout."""
    out = []
    for s in steps:
        counter[0] += 1
        if s["kind"] == "repeat":
            times = int(s["times"])
            if not 1 <= times <= 50:
                raise ValueError("repeat count out of range")
            group = {
                "type": "RepeatGroupDTO",
                "stepOrder": counter[0],
                "stepType": {"stepTypeId": 6, "stepTypeKey": "repeat"},
                "numberOfIterations": times,
                "smartRepeat": False,
                "endCondition": {"conditionTypeId": 7, "conditionTypeKey": "iterations"},
                "endConditionValue": float(times),
            }
            group["workoutSteps"] = build_steps(s["steps"], counter)
            out.append(group)
        else:
            if s["kind"] not in STEP_TYPES:
                raise ValueError(f"unknown step kind {s['kind']}")
            if not 0 < float(s["value"]) <= 200000:
                raise ValueError("step length out of range")
            if s.get("by") == "hr" and not 60 <= float(s["value"]) <= 200:
                raise ValueError("heart rate out of range")
            out.append(step_json(s, counter[0]))
    return out


def remove_old(g, info):
    """Take a workout off the calendar and delete it from the Garmin library."""
    sid, wid = info.get("scheduleId"), info.get("workoutId")
    if sid:
        try:
            g.unschedule_workout(int(sid))
        except Exception as e:
            print("unschedule failed:", type(e).__name__)
    if wid:
        try:
            g.delete_workout(int(wid))
        except Exception as e:
            print("delete failed:", type(e).__name__)


LEVELS = {"קל", "בינוני", "קשה"}


def describe_text(spec):
    """Workout description in Garmin: optional difficulty line, notes, and our tag."""
    parts = []
    level = str(spec.get("level") or "").strip()
    if level in LEVELS:
        parts.append(f"קושי: {level}")
    notes = str(spec.get("notes") or "").strip()
    if notes:
        parts.append(notes[:400])
    parts.append("נבנה בדשבורד המרתון")
    return "\n".join(parts)


def upload_and_schedule(g, spec):
    date = spec["date"]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("bad date")
    name = (spec.get("name") or "אימון")[:60]
    workout = {
        "workoutName": name,
        "description": describe_text(spec),
        "sportType": RUNNING,
        "workoutSegments": [{
            "segmentOrder": 1,
            "sportType": RUNNING,
            "workoutSteps": build_steps(spec["steps"], [0]),
        }],
    }
    result = g.upload_workout(workout)
    wid = result.get("workoutId") if isinstance(result, dict) else None
    if not wid:
        raise RuntimeError("upload failed")
    http = getattr(g, "client", None) or getattr(g, "garth", None)
    resp = http.post("connectapi", f"workout-service/schedule/{wid}", json={"date": date})
    code = getattr(resp, "status_code", 200)
    if not 200 <= code < 300:
        raise RuntimeError(f"schedule failed: HTTP {code}")
    print(f"workout uploaded and scheduled for {date}")


def send_for(runner, spec):
    tokens = Path.home() / f".garminconnect-{runner}"
    if not tokens.exists():
        raise RuntimeError(f"{runner} is not connected to Garmin")
    g = Garmin()
    g.login(str(tokens))
    try:
        _send(g, runner, spec)
    finally:
        import tokencache
        tokencache.save(runner, tokens, g.client)


def _send(g, runner, spec):
    if spec.get("op") == "delete":
        remove_old(g, spec)
        print(f"{runner}: workout removed from the calendar")
        return

    if "plan" in spec:
        plan = spec["plan"]
        if not isinstance(plan, list) or not 1 <= len(plan) <= 16:
            raise ValueError("plan must have 1-16 workouts")
        done = 0
        for w in plan:
            try:
                upload_and_schedule(g, w)
                done += 1
            except Exception as e:
                print(f"{runner} {w.get('date')}: failed ({type(e).__name__}: {str(e)[:120]})")
            time.sleep(2)   # be gentle with Garmin
        print(f"{runner}: plan {done}/{len(plan)} workouts uploaded and scheduled")
        if done == 0:
            raise RuntimeError("nothing was uploaded")
        return

    upload_and_schedule(g, spec)
    print(f"{runner}: workout uploaded and scheduled")
    if spec.get("replace"):
        remove_old(g, spec["replace"])
        print(f"{runner}: old version removed")


def main():
    # RUNNER is one id, or several separated by commas (coach sends to a group)
    runners = [x.strip() for x in os.environ["RUNNER"].split(",") if x.strip()]
    if not 1 <= len(runners) <= 8 or not all(re.fullmatch(r"[a-z][a-z0-9]{1,19}", x) for x in runners):
        sys.exit("bad runner")
    spec = json.loads(base64.b64decode(os.environ["PAYLOAD"]).decode("utf-8"))
    if len(runners) > 1 and (spec.get("op") or spec.get("replace")):
        sys.exit("edit/delete is for one runner at a time")
    failed = []
    for runner in runners:
        try:
            send_for(runner, spec)
        except Exception as e:
            print(f"{runner}: failed ({type(e).__name__}: {str(e)[:160]})")
            failed.append(runner)
        time.sleep(2)
    if failed:
        sys.exit("failed for: " + ", ".join(failed))


if __name__ == "__main__":
    main()
