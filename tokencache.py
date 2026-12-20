"""Keep each runner's Garmin sign-in alive.

Garmin renews the sign-in files every time we use them. The secrets in GitHub hold
only the first copy, which stops working after about a month. So after every run the
renewed files are kept in the encrypted cache (cache/tokens/<id>/), and the next run
uses them instead of the old copy from the secret.

A new copy in the secret (the runner connected again) always wins: the cache remembers
which secret copy it grew from (".source") and is ignored once the secret changes.
"""
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE_TOKENS = HERE / "cache" / "tokens"


def source_hash(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode("utf-8")).hexdigest()


def use_cached(rid, folder, src):
    """After the secret copy was written to folder: swap in the renewed copy if it grew from it."""
    c = CACHE_TOKENS / rid
    try:
        if (c / ".source").read_text().strip() != src:
            return False
        files = [f for f in c.iterdir() if f.is_file() and f.name != ".source"]
        if not files:
            return False
        for f in files:
            shutil.copyfile(f, folder / f.name)
        return True
    except Exception:
        return False


def save(rid, folder, client=None):
    """After a successful run: keep the renewed sign-in files in the cache."""
    folder = Path(folder)
    try:
        if client is not None:
            client.dump(str(folder))
        src = (folder / ".source").read_text().strip()
    except Exception as e:
        print(f"   ({rid}: sign-in not kept: {type(e).__name__})")
        return
    c = CACHE_TOKENS / rid
    c.mkdir(parents=True, exist_ok=True)
    for f in folder.iterdir():
        if f.is_file():
            shutil.copyfile(f, c / f.name)
