# Marathon dashboard

Password-protected running dashboard for Omer, Shai and Asido.
GitHub Actions pulls Garmin data twice a day, encrypts the page (StatiCrypt) and publishes it to GitHub Pages.

Secrets (Settings → Secrets and variables → Actions):
- `DASHBOARD_PASSWORD` - the password for the site
- `GARMIN_TOKENS_OMER`, `GARMIN_TOKENS_SHAI`, `GARMIN_TOKENS_ASIDO`, `GARMIN_TOKENS_ASAF` - from make-secrets.ps1

Manual update: Actions → Update dashboard → Run workflow.

## Website actions (send workout to watch, races, refresh now)
- `worker/worker.js` runs on Cloudflare Workers (free). Variables: `DASH_PASSWORD` (secret), `GH_TOKEN` (secret, fine-grained token with Actions: read & write on this repo), `GH_REPO`, `ALLOWED_ORIGIN`.
- Repo variable `API_URL` = the worker URL.
- The worker starts `.github/workflows/actions.yml`, which runs `push_workout.py` / `edit_races.py` and then rebuilds the site.

## Adding a runner

1. The friend runs `connect-garmin.cmd` with a short lowercase id (e.g. `dana`) and sends `garmin-dana.zip`.
2. Extract it to `%USERPROFILE%\.garminconnect-dana`.
3. Add a line to `runners.json`: `{"id": "dana", "name": "דנה"}` and push.
4. Run `make-secrets.ps1`, then `Get-Content "$HOME\Desktop\garmin-secrets-DELETE-ME\GARMIN_TOKENS_DANA.txt" -Raw | gh secret set GARMIN_TOKENS_DANA` and delete the folder.

5. Add `GARMIN_TOKENS_DANA: ${{ secrets.GARMIN_TOKENS_DANA }}` next to the other GARMIN_TOKENS lines in `.github/workflows/update.yml` and `actions.yml` (GitHub blocks workflows that pass all secrets at once).

## Sign-up from the phone

One-time setup: create a fine-grained token (repo `marathon`, permission "Secrets: Read and write"),
save it with `gh secret set ADMIN_TOKEN`, then run `gh workflow run signup-setup.yml --ref main`.
A new runner taps "הצטרפות" on the site; the Garmin login is encrypted in the browser and used once
by `join.py` in GitHub Actions. Tokens go to the secret `GARMIN_TOKENS_EXTRA`; the coach approves on
the "כולם" tab (coach mode). The bot edits `runners.json` and `join-status.json` - do not overwrite them.
