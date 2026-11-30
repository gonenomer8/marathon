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
