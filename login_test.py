"""
One-off test: can a GitHub Actions server log in to Garmin Connect with an email
and password? (Needed before building sign-up from the phone.)

Reads GARMIN_TEST_EMAIL / GARMIN_TEST_PASSWORD from secrets, tries to log in,
prints ONLY the outcome. Nothing is saved: no tokens, no files.
Delete the two secrets after the test.
"""
import os
import sys
import time

from garminconnect import Garmin

email = os.environ.get("GARMIN_TEST_EMAIL", "").strip()
password = os.environ.get("GARMIN_TEST_PASSWORD", "")
if not email or not password:
    sys.exit("RESULT: missing GARMIN_TEST_EMAIL / GARMIN_TEST_PASSWORD secrets")

t0 = time.time()
try:
    try:
        g = Garmin(email=email, password=password, return_on_mfa=True)
    except TypeError:
        g = Garmin(email, password)
    res = g.login()
    took = round(time.time() - t0)
    if isinstance(res, tuple) and res and res[0] == "needs_mfa":
        print(f"RESULT: MFA_REQUIRED - password accepted, Garmin asks for a code ({took}s)")
    else:
        name = None
        try:
            name = g.get_full_name()
        except Exception:
            pass
        print(f"RESULT: OK - logged in from the server ({took}s){' - profile readable' if name else ''}")
except Exception as e:
    took = round(time.time() - t0)
    kind = type(e).__name__
    text = str(e).lower()
    if "429" in text or "too many" in text or "toomany" in kind.lower():
        print(f"RESULT: BLOCKED_RATE_LIMIT ({kind}, {took}s)")
    elif "403" in text or "captcha" in text or "cloudflare" in text:
        print(f"RESULT: BLOCKED_BY_GARMIN ({kind}, {took}s)")
    elif "auth" in kind.lower() or "401" in text or "credential" in text or "password" in text:
        print(f"RESULT: WRONG_EMAIL_OR_PASSWORD ({kind}, {took}s)")
    else:
        print(f"RESULT: FAILED ({kind}, {took}s)")
    sys.exit(1)
