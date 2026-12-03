import argparse, csv, os, sys
import yaml
from dotenv import load_dotenv
from . import apollo, maps, phones

FIELDS = ["name", "domain", "city", "state", "employees", "industry", "search_keyword",
          "phone", "line_type", "maps_name", "address", "category", "match", "apollo_id"]


def load_exclusions(path):
    """Domains/phones from a Salesforce export CSV (any columns named Website/Domain/Phone)."""
    doms, nums = set(), set()
    if not path:
        return doms, nums
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            for k, v in row.items():
                kl = (k or "").lower()
                if "website" in kl or "domain" in kl:
                    doms.add(phones.domain(v or ""))
                elif "phone" in kl:
                    nums.add(phones.e164(v or ""))
    doms.discard(""); nums.discard("")
    return doms, nums


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", required=True)
    ap.add_argument("--presets-file", default="presets.yaml")
    ap.add_argument("--max-pages", type=int, default=5)
    ap.add_argument("--exclude", help="Salesforce accounts export CSV to dedupe against")
    ap.add_argument("--dry-run", action="store_true", help="Apollo only, no Maps/phone calls")
    ap.add_argument("--landline-only", action="store_true", help="Drop rows whose line type isn't landline")
    a = ap.parse_args()

    need = ["APOLLO_API_KEY"] + ([] if a.dry_run else ["MAPS_API_KEY"])
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        sys.exit("Missing settings: " + ", ".join(missing) + " (add them under Settings)")
    preset = yaml.safe_load(open(a.presets_file))[a.preset]
    ex_doms, ex_nums = load_exclusions(a.exclude)
    os.makedirs("out", exist_ok=True)
    out_path = f"out/{a.preset}.csv"
    seen_doms, seen_nums = set(ex_doms), set(ex_nums)
    kept = scanned = 0

    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for co in apollo.search(preset, a.max_pages):
            scanned += 1
            if scanned % 25 == 0:
                print(f"... scanned {scanned}, kept {kept}", flush=True)
            if not co["domain"] or co["domain"] in seen_doms:
                continue
            seen_doms.add(co["domain"])
            if a.dry_run:
                w.writerow(co); kept += 1; continue
            try:
                results = maps.lookup(co["name"], co["city"], co["state"])
            except Exception as e:
                print(f"maps error for {co['name']}: {e}", file=sys.stderr); continue
            hit = next((r for r in results if (r["domain"] or phones.domain(r["website"])) == co["domain"]), None)
            if not hit:
                continue  # no Maps listing matching Apollo's domain
            num = phones.e164(hit["phone"])
            if not num or num in seen_nums:
                continue
            seen_nums.add(num)
            lt = phones.line_type(num)
            if a.landline_only and lt != "landline":
                continue
            w.writerow({**co, **hit, "phone": num, "line_type": lt, "match": "domain"})
            kept += 1
            f.flush()
            print(f"+ {co['name']}  {num}  {lt}", flush=True)
    print(f"scanned {scanned} companies, wrote {kept} rows -> {out_path}")


if __name__ == "__main__":
    main()
