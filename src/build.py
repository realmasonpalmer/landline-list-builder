"""Apollo list + Maps bulk search, joined on website domain, then Twilio line type.

Steps:
  1. Apollo: every 11-200 employee company for the preset -> {domain: company}
  2. Maps bulk: each maps_query x each city, up to 200 places per search
  3. Join on domain (free, local) -> company in size range with its Maps phone
  4. Optional gap fill: per-company Maps lookup for Apollo companies not found in step 2
  5. Twilio line type, dedupe, write CSV
"""
import argparse, csv, os, re, sys
import yaml
from dotenv import load_dotenv
from . import apollo, maps, phones, contacts, states

FIELDS = ["name", "domain", "city", "state", "employees", "industry", "phone", "line_type",
          "contact_tier", "contact_first_name", "contact_last_name", "contact_title",
          "contact_email", "email_status", "email_check",
          "maps_name", "address", "category", "found_by", "search_keyword", "apollo_id"]


SF_FIELDS = ["First Name", "Last Name", "Company", "Title", "Phone", "Email", "Website", "Street", "City",
             "State", "Zip", "Country", "Employees", "Industry", "Lead Source", "Lead Source Detail",
             "Status", "Description"]
TIER_LABEL = {1: "1 Owner/Managing Partner", 2: "2 Ops/Admin", 3: "3 Sales/RevOps", 4: "4 Compliance"}


def split_address(addr, fb_city="", fb_state=""):
    """Maps 'street, city, ST 97201, United States' -> (street, city, ST, zip)."""
    parts = [p.strip() for p in (addr or "").split(",") if p.strip()]
    for i, p in enumerate(parts):
        m = re.match(r"^([A-Z]{2})(?:\s+(\d{5})(?:-\d{4})?)?$", p)
        if m and i >= 1:
            return ", ".join(parts[:i - 1]), parts[i - 1], m.group(1), m.group(2) or ""
    return addr or "", fb_city, states.abbr(fb_state) or fb_state, ""


def write_salesforce(path, rows, preset):
    """Lead import file whose headers match this org's Lead fields (checked against the org)."""
    with open(path, "w", newline="") as sf:
        sw = csv.DictWriter(sf, fieldnames=SF_FIELDS); sw.writeheader()
        for r in rows:
            street, city, st_, zp = split_address(r.get("address"), r.get("city", ""), r.get("state", ""))
            sw.writerow({
                "First Name": r.get("contact_first_name", ""), "Last Name": r.get("contact_last_name", ""),
                "Company": r.get("name", ""), "Title": r.get("contact_title", ""), "Phone": r.get("phone", ""),
                "Email": r.get("contact_email", ""), "Website": "https://" + r["domain"] if r.get("domain") else "",
                "Street": street, "City": city, "State": st_, "Zip": zp, "Country": "United States",
                "Employees": r.get("employees", ""), "Industry": preset.get("sf_industry", ""),
                "Lead Source": "Apollo", "Lead Source Detail": "Landline List Builder",
                "Status": "New", "Description": TIER_LABEL.get(r.get("contact_tier"), "")})


def log(msg):
    print(msg, flush=True)


def load_exclusions(path):
    doms, nums = set(), set()
    if not path:
        return doms, nums
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            for k, v in row.items():
                kl = (k or "").lower()
                if "website" in kl or "domain" in kl:
                    doms.add(phones.root_domain(phones.domain(v or "")))
                elif "phone" in kl:
                    nums.add(phones.e164(v or ""))
    doms.discard(""); nums.discard("")
    return doms, nums


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", required=True)
    ap.add_argument("--presets-file", default="presets.yaml")
    ap.add_argument("--max-pages", type=int, default=5, help="Apollo pages per keyword (100/page)")
    ap.add_argument("--maps-pages", type=int, default=10, help="Maps pages per search (20/page, max 10)")
    ap.add_argument("--gap-fill", action="store_true", help="Per-company Maps lookup for unmatched Apollo companies")
    ap.add_argument("--exclude", help="Salesforce export CSV to dedupe against")
    ap.add_argument("--dry-run", action="store_true", help="Apollo only")
    ap.add_argument("--landline-only", action="store_true")
    ap.add_argument("--target", type=int, default=0, help="Stop once this many fully qualified leads are written (0 = no limit)")
    ap.add_argument("--gap-limit", type=int, default=0, help="Max gap-fill lookups (0 = no limit)")
    ap.add_argument("--contacts", action="store_true", help="Require a contact with an email per lead (Apollo people search, free)")
    ap.add_argument("--emails", action="store_true", help="Get each lead's work email (1 Apollo credit, only for leads that already passed Twilio)")
    ap.add_argument("--include-voip", action="store_true", help="With --landline-only, also keep fixed/non-fixed VoIP")
    a = ap.parse_args()

    need = ["APOLLO_API_KEY"] + ([] if a.dry_run else ["MAPS_API_KEY"])
    if a.landline_only:
        need += ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"]
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        sys.exit("Missing settings: " + ", ".join(missing) + " (open Settings in the app)")

    ydata = yaml.safe_load(open(a.presets_file))
    preset = dict(ydata[a.preset])
    blocked = states.load_blocked(ydata)
    ex_doms, ex_nums = load_exclusions(a.exclude)

    # Never search blocked states: drop their cities before anything is called.
    if blocked:
        log("Never searching: " + ", ".join(sorted(blocked)))
        for key in ("locations", "maps_cities"):
            before = preset.get(key) or []
            keep = [x for x in before if states.state_of_location(x) not in blocked]
            if len(keep) < len(before):
                log(f"  skipped {key}: " + ", ".join(x for x in before if x not in keep))
            preset[key] = keep
        if not preset.get("locations"):
            sys.exit("Every location in this preset is in a blocked state. Nothing to search.")

    def in_blocked(*parts):
        return any(states.abbr(p) in blocked or states.state_of_address(p) in blocked for p in parts if p)

    # 1. Apollo
    log("Step 1/4 Apollo company search")
    companies = {}
    skipped = {"apollo": 0, "maps": 0}
    for co in apollo.search(preset, a.max_pages):
        d = phones.root_domain(co["domain"])
        if in_blocked(co.get("state")):
            skipped["apollo"] += 1
            continue
        if d and d not in ex_doms and d not in companies:
            companies[d] = co
            if len(companies) % 100 == 0:
                log(f"  {len(companies)} companies")
    log(f"  {len(companies)} companies in size range (after Salesforce exclusions)")
    if skipped["apollo"]:
        log(f"  dropped {skipped['apollo']} companies in blocked states")
    os.makedirs("out", exist_ok=True)
    with open(f"out/{a.preset}_apollo.csv", "w", newline="") as cf:
        cw = csv.DictWriter(cf, fieldnames=list(next(iter(companies.values()), {}).keys()) or ["name"])
        cw.writeheader(); cw.writerows(companies.values())
    log(f"  saved Apollo list -> out/{a.preset}_apollo.csv")

    os.makedirs("out", exist_ok=True)
    out_path = f"out/{a.preset}.csv"
    f = open(out_path, "w", newline="")
    w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()

    if a.dry_run:
        for co in companies.values():
            w.writerow(co)
        f.close(); log(f"Dry run: wrote {len(companies)} companies -> {out_path}"); return

    # Every Maps place is saved here so paid results are never lost.
    all_path = f"out/{a.preset}_all_maps.csv"
    af = open(all_path, "w", newline="")
    aw = csv.DictWriter(af, fieldnames=["maps_name", "phone", "domain", "address", "category", "query", "matched_apollo"],
                        extrasaction="ignore")
    aw.writeheader()
    seen_places = set()

    # Matches are checked and written the moment they're found, so a run can stop
    # as soon as it has --target good leads, and nothing found is ever lost.
    mf = open(f"out/{a.preset}_matched.csv", "w", newline="")
    mw = csv.DictWriter(mf, fieldnames=FIELDS, extrasaction="ignore"); mw.writeheader()
    matched = {}
    good = []
    st = {"kept": 0, "seen": set(ex_nums), "counts": {}, "twilio_ok": True,
          "no_contact": 0, "bad_email": 0, "credits": 0}
    keep_types = {"landline", "unchecked"} | ({"fixedVoip", "nonFixedVoip"} if a.include_voip else set())

    class Done(Exception):
        pass

    def accept(d, place, found_by):
        """Record a match, check its line type, write it if it qualifies. Raises Done at target."""
        if d in matched or not place["phone"]:
            return False
        if in_blocked(companies[d].get("state"), place["address"]):
            skipped["maps"] += 1
            return False
        matched[d] = {**place, "found_by": found_by}
        num = phones.e164(place["phone"])
        mw.writerow({**companies[d], **matched[d], "phone": num or place["phone"]}); mf.flush()
        if not num or num in st["seen"]:
            return True
        # Free check first: skip firms with no reachable contact before spending anything.
        person = None
        if a.contacts:
            try:
                person = contacts.best_contact(d)
            except Exception as e:
                log(f"  ! contact search {companies[d]['name']}: {e}")
            if not person:
                st["no_contact"] += 1
                return True
        st["seen"].add(num)
        lt = ""
        if st["twilio_ok"]:
            try:
                lt = phones.line_type(num)
            except phones.TwilioError as e:
                st["twilio_ok"] = False
                log(f"  ! Twilio stopped ({e}). Remaining numbers are kept as 'unchecked'.")
        if not st["twilio_ok"]:
            lt = "unchecked"
        st["counts"][lt or "unchecked"] = st["counts"].get(lt or "unchecked", 0) + 1
        if a.landline_only and lt not in keep_types:
            return True
        row = {**companies[d], **matched[d], "phone": num, "line_type": lt}
        if person:
            row.update(person)
            if a.emails:  # paid step, only for firms that already passed everything else
                st["credits"] += 1
                contacts.enrich_emails({person["apollo_person_id"]: row}, {person["apollo_person_id"]: d}, lambda m: None)
                if not (row.get("contact_email") and row.get("contact_last_name")) or row.get("email_check") != "ok":
                    st["bad_email"] += 1
                    return True
        good.append(row)
        w.writerow(row); f.flush()
        st["kept"] += 1
        if st["kept"] % 10 == 0:
            log(f"  {st['kept']} qualified leads so far")
        if a.target and st["kept"] >= a.target:
            raise Done()
        return True

    try:
        # 2-3. Maps bulk + domain join
        log("Step 2/3 Maps bulk search + domain match + line check")
        cities = preset.get("maps_cities") or []
        queries = preset.get("maps_queries") or []
        combos = [f"{q} in {city}" for city in cities for q in queries]
        alive = set(combos)
        # Page 1 of every search first (cheapest per lead), then page 2, and so on.
        for page in range(1, a.maps_pages + 1):
            if not alive:
                break
            n = hits = 0
            for qq in combos:
                if qq not in alive:
                    continue
                try:
                    rows = maps.search(qq, page)
                except Exception as e:
                    log(f"  ! maps error '{qq}' p{page}: {e}"); alive.discard(qq); continue
                if len(rows) < 20:
                    alive.discard(qq)
                for place in rows:
                    if in_blocked(place["address"]):
                        skipped["maps"] += 1
                        continue
                    n += 1
                    d = phones.root_domain(place["domain"] or phones.domain(place["website"]))
                    is_match = d in companies
                    key = place["place_id"] or (place["maps_name"], place["phone"])
                    if key not in seen_places:
                        seen_places.add(key)
                        aw.writerow({**place, "query": qq, "matched_apollo": "yes" if is_match else ""})
                    if is_match and accept(d, place, "bulk"):
                        hits += 1
                af.flush()
            log(f"  page {page}: {n} places, {hits} matched (total {len(matched)}), {st['kept']} qualified leads")
            if a.target and st["kept"] < a.target and page < a.maps_pages and alive:
                log(f"  {a.target - st['kept']} short of {a.target}, going to page {page + 1}")

        # 4. Gap fill
        if a.gap_fill:
            todo = [c for d, c in companies.items() if d not in matched]
            if a.gap_limit:
                todo = todo[:a.gap_limit]
            log(f"Step 3/3 Gap fill: {len(todo)} per-company lookups")
            for i, co in enumerate(todo, 1):
                try:
                    rows = maps.search(" ".join(x for x in (co["name"], co["city"], co["state"]) if x))
                except Exception as e:
                    log(f"  ! {co['name']}: {e}"); continue
                key = phones.root_domain(co["domain"])
                rows = [r for r in rows if not in_blocked(r["address"])]
                for r in rows:
                    k2 = r["place_id"] or (r["maps_name"], r["phone"])
                    if k2 not in seen_places:
                        seen_places.add(k2)
                        m = phones.root_domain(r["domain"] or phones.domain(r["website"])) == key
                        aw.writerow({**r, "query": f"lookup: {co['name']}", "matched_apollo": "yes" if m else ""})
                hit = next((r for r in rows if phones.root_domain(r["domain"] or phones.domain(r["website"])) == key and r["phone"]), None)
                if hit:
                    accept(key, hit, "lookup")
                if i % 25 == 0:
                    af.flush()
                    log(f"  {i}/{len(todo)} looked up, total matched {len(matched)}, {st['kept']} good leads")
        else:
            log("Step 3/3 Gap fill skipped")
    except Done:
        log(f"Reached target of {a.target} good leads. Stopping early.")

    f.close(); af.close(); mf.close()
    log(f"Line types: {st['counts']}")
    if skipped["maps"]:
        log(f"Left out {skipped['maps']} Maps places in blocked states (not saved anywhere)")

    # Phones are final here: the Maps numbers that passed the Twilio check. Keep a copy,
    # and never let any later step change them.
    validated = {r["domain"]: (r["phone"], r["line_type"]) for r in good}
    with open(f"out/{a.preset}_validated.csv", "w", newline="") as vf:
        vw = csv.DictWriter(vf, fieldnames=FIELDS, extrasaction="ignore"); vw.writeheader(); vw.writerows(good)
    log(f"Validated numbers saved -> out/{a.preset}_validated.csv (never modified by Step 5)")

    if a.contacts:
        log(f"Skipped {st['no_contact']} firms with no contact that has an email (free check)")
    if a.emails:
        log(f"Email credits used: {st['credits']} ({st['bad_email']} dropped: no email or email domain differs from firm)")
    if a.target and st["kept"] < a.target:
        log(f"Only {st['kept']} of {a.target} found. Tick gap fill or raise Maps pages, then run again (everything is cached, reruns cost nothing extra).")
    sf_path = f"out/{a.preset}_salesforce.csv"
    write_salesforce(sf_path, good, preset)
    log(f"Salesforce import file ({len(good)} leads) -> {sf_path}")
    log(f"Matches ({len(matched)}) -> out/{a.preset}_matched.csv")
    log(f"All Maps places ({len(seen_places)}) -> {all_path}")
    log(f"Done: {st['kept']} good leads -> {out_path}")


if __name__ == "__main__":
    main()
