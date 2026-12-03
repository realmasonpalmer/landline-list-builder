# Landline List Builder

Builds landline call lists by combining **Apollo company search** (who to call) with a
**Google Maps extractor** (the business's listed main line).

## Pipeline

1. **Apollo search**: every 11–200 employee company for the preset (name, domain, city).
2. **Maps bulk search**: each `maps_queries` × `maps_cities` combo via GMaps Extractor v2 (up to 200 places per search).
3. **Domain join** (local, free): keep Maps places whose website domain is in the Apollo list.
4. **Gap fill** (optional): per-company Maps lookup for Apollo companies the bulk pass missed.
5. **Twilio Lookup** line type, then dedupe against itself and an optional Salesforce export.

Output: `out/<preset>.csv`.

## Install the Mac app

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/realmasonpalmer/landline-list-builder/main/install.sh)
```

This clones the repo into `~/Library/Application Support/LandlineListBuilder`, creates a Python
environment, and adds **Landline List Builder** to /Applications. Opening it starts a local page at
http://127.0.0.1:8765 with Settings, Build, Lists (CSV downloads) and **Check for updates**
(runs `git pull` + reinstalls requirements, then restarts).

## Twilio line-type check

1. Create a Twilio account at twilio.com and add a payment method (trial credit works for testing).
2. Copy the **Account SID** and **Auth Token** from the Console home page.
3. Paste both into the app's Settings.
4. Tick **Landlines only** when building. Each kept phone gets one Lookup v2 `line_type_intelligence`
   request (check Twilio's pricing page for the current per-lookup price).
   Only numbers that pass the Apollo/Maps domain match are looked up, so you pay for nothing else.

## Setup (command line)

```bash
pip install -r requirements.txt
cp .env.example .env   # fill in keys
```

## Run

```bash
python -m src.build --preset portland_core --max-pages 5
python -m src.build --preset law_national_intake --max-pages 20 --exclude salesforce_accounts.csv
```

Presets live in `presets.yaml`. Use `--dry-run` to run Apollo only (no Maps calls).

## Things to confirm before scaling

- **Apollo credits:** check your plan. Apollo documents Organization Search as credit-consuming on some
  plans; run `--max-pages 1` and check your credit balance before a big pull.
- **Maps extractor API:** `src/maps.py` assumes a simple JSON search endpoint. Set `MAPS_API_URL`, and adjust
  `_parse()` to your provider's response fields if they differ.
- **"Verified landline":** Maps gives the *listed* number, not its line type. Set the Twilio keys to
  classify line type; without them the `line_type` column stays blank.

## Calling compliance

- Check numbers against the National DNC registry and your internal DNC list before dialing.
- If an AI voice is used, it must not claim to be a human. AI/artificial-voice calls fall under TCPA rules
  (FCC 2024 ruling). Get legal sign-off on the script before launch.
