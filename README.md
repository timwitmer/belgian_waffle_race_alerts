# BWR North Carolina Registration SMS Alert (Twilio)

This kit checks the Belgian Waffle Ride **North Carolina** web pages, BikeReg search, and official socials for keywords indicating **registration is open** and sends you an SMS via **Twilio**.

## What’s included
- `monitor.py` — Python script doing the checks and sending SMS
- `requirements.txt` — dependencies
- `.github/workflows/bwr-alert.yml` — CI to run every 2 hours on GitHub Actions

## Quick start (local)
1. Install Python 3.11+
2. `pip install -r requirements.txt`
3. Set environment variables:
   ```bash
   export TWILIO_ACCOUNT_SID="ACxxxx"
   export TWILIO_AUTH_TOKEN="xxxx"
   export TWILIO_FROM="+1xxxxxxxxxx"
   export ALERT_TO="+1yyyyyyyyyy"
   # optional
   export KEYWORDS="pre-sale, presale, limited slots"
   export LOG_LEVEL="INFO"
   ```
4. `python monitor.py`

## GitHub Actions (recommended)
1. Create a new private repo and commit these files.
2. In **Settings → Secrets and variables → Actions → New repository secret**, add:
   - `TWILIO_ACCOUNT_SID`
   - `TWILIO_AUTH_TOKEN`
   - `TWILIO_FROM` (e.g., `+18475550123`)
   - `ALERT_TO` (your mobile number in E.164 format)
3. Push to `main`. The workflow runs **every 2 hours (UTC)** by default.
   - Adjust schedule in `.github/workflows/bwr-alert.yml` (e.g., run hourly or during Oct “drop week”).
4. You’ll receive an SMS when a “registration open” signal is detected.
   - The script de-duplicates alerts via a cache signature to avoid spam.

## Notes & tuning
- Social sites sometimes block scrapers. We use mobile/HTML pages where possible and trim payloads. If requests are blocked, re-run later or reduce frequency.
- Add/adjust URLs in `URLS` list if BWR changes the NC page(s).
- Add extra phrases via `KEYWORDS`, e.g., `"NC on sale, reg live, link in bio"`.
- The detection is **heuristic**. Once you receive an alert, visit the page to confirm before acting.
- To monitor *only* website + BikeReg, you can comment out the Instagram/Facebook URLs.

## License
MIT
