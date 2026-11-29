# Marathon dashboard

Password-protected running dashboard for Omer, Shai and Asido.
GitHub Actions pulls Garmin data twice a day, encrypts the page (StatiCrypt) and publishes it to GitHub Pages.

Secrets (Settings → Secrets and variables → Actions):
- `DASHBOARD_PASSWORD` - the password for the site
- `GARMIN_TOKENS_OMER`, `GARMIN_TOKENS_SHAI`, `GARMIN_TOKENS_ASIDO`, `GARMIN_TOKENS_ASAF` - from make-secrets.ps1

Manual update: Actions → Update dashboard → Run workflow.
