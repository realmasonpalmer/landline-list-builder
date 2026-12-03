# Landline List Builder

Builds landline call lists by combining **Apollo company search** (who to call) with a
**Google Maps extractor** (the business's listed main line).

## Pipeline

1. **Apollo search** – filter by location, employee range, industry keywords. Returns name, domain, city.
2. **Maps lookup** – query `"<company name> <city>"` against your Maps extractor; grab phone + website.
3. **Domain match** – keep a row only if the Maps website domain equals Apollo's domain (kills wrong-business hits).
4. **Phone checks** – normalize to E.164; optional line-type lookup (Twilio Lookup) to keep `landline` only.
5. **Dedupe** – by phone and domain, and against an optional Salesforce export CSV (`--exclude`).

Output: `out/<preset>.csv`.

## Setup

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
