"""Deterministic synthetic data generator for Problem 2.2 (cross-CRM sync).
Hand-authored on purpose: every record exists to trigger one specific behaviour.
All people/companies/domains are fictional (.example TLD is reserved, never resolves).
Run: python generate_data.py
"""
import csv, json, os, copy
from datetime import datetime, timezone
from pathlib import Path

ROOT = os.path.dirname(os.path.abspath(__file__))
def ts(s): return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
def sf_ts(s): return ts(s).strftime("%Y-%m-%dT%H:%M:%S.000+0000")   # Salesforce style
def hs_ts(s): return str(int(ts(s).timestamp() * 1000))             # HubSpot style (epoch ms)

ACCT = {  # name -> (SF AccountId, domain)
 "Northwind Logistics":   ("0015e00000ACC01", "northwind-logistics.example"),
 "Helios Energy Partners":("0015e00000ACC02", "helios-energy.example"),
 "Brightwave Media":      ("0015e00000ACC03", "brightwave.example"),
 "Tessellate Health":     ("0015e00000ACC04", "tessellate-health.example"),
 "Orbital Foods":         ("0015e00000ACC05", "orbital-foods.example"),
 "Kestrel Manufacturing": ("0015e00000ACC06", "kestrel-mfg.example"),
 "Lumen Retail Group":    ("0015e00000ACC07", "lumenretail.example"),
 "Pinecrest Insurance":   ("0015e00000ACC08", "pinecrest-ins.example"),
 "Vantage Cloud Systems": ("0015e00000ACC09", "vantagecloud.example"),
 "Marlow & Finch Legal":  ("0015e00000ACC10", "marlowfinch.example"),
}

def sf(n, truth, first, last, email, phone, title, acct, optout, mod):
    return dict(truth=truth, row=dict(Id=f"0035e00000CON{n:02d}", FirstName=first, LastName=last,
        Email=email, Phone=phone, Title=title, Account_Name=acct, AccountId=ACCT[acct][0],
        HasOptedOutOfEmail=str(optout).lower(), LastModifiedDate=sf_ts(mod)))
def hs(n, truth, first, last, email, phone, title, company, optout, mod):
    return dict(truth=truth, row=dict(hs_object_id=str(510000 + n), firstname=first, lastname=last,
        email=email, phone=phone, jobtitle=title, company=company,
        hs_email_optout=str(optout).lower(), lastmodifieddate=hs_ts(mod)))

SF1 = [
 sf(1,"P01_priya","Priya","Nair","priya.nair@northwind-logistics.example","+1 (415) 555-0134","Head of IT","Northwind Logistics",False,"2026-10-03T14:22:10"),
 sf(2,"P02_robert","Robert","Alvarez","robert.alvarez@helios-energy.example","+1 713 555 0172","VP, Engineering","Helios Energy Partners",False,"2026-09-12T09:10:00"),
 sf(3,"P03_jonathan","Jonathan","Mercer","jonathan.mercer@brightwave.example","+1 212 555 0188","Director, Sales","Brightwave Media",False,"2026-09-20T11:00:00"),
 sf(4,"P04_sam","Sam","Okafor","sam.okafor@tessellate-health.example","+1 617 555 0141","Senior Product Manager","Tessellate Health",False,"2026-10-02T16:45:00"),
 sf(5,"P05_elena","Elena","Voss","elena.voss@kestrel-mfg.example","+1 313 555 0166","Procurement Manager","Kestrel Manufacturing",False,"2026-08-30T08:00:00"),
 sf(6,"DESK_orbital","Orbital","Sales Desk","sales@orbital-foods.example","","","Orbital Foods",False,"2026-07-14T10:00:00"),
 sf(7,"P07_maria","Maria","Santos","maria.santos@orbital-foods.example","+1 305 555 0120","Procurement Director","Orbital Foods",False,"2026-10-05T13:30:00"),
 sf(8,"P08_chen_helios","David","Chen","david.chen@helios-energy.example","+1 713 555 0199","Data Engineer","Helios Energy Partners",False,"2026-09-01T10:00:00"),
 sf(9,"P09_aisha","Aisha","Rahman","aisha.rahman@vantagecloud.example","+1 206 555 0111","CTO","Vantage Cloud Systems",False,"2026-09-15T10:00:00"),
 sf(10,"P11_hannah","Hannah","Brooks","hannah.brooks@pinecrest-ins.example","+1 860 555 0177","Claims Director","Pinecrest Insurance",False,"2026-09-10T10:00:00"),
 sf(11,"P11_hannah","Hanna","Brooks","Hannah.Brooks@pinecrest-ins.example","","Claims Director","Pinecrest Insurance",False,"2026-09-11T10:00:00"),
 sf(12,"P12_greg","Greg","Foster","greg.foster@marlowfinch.example","+1 312 555 0150","Managing Partner","Marlow & Finch Legal",True,"2026-10-01T10:00:00"),
 sf(13,"P13_yuki","Yuki","Tanaka","","+1 646 555 0103","Marketing Lead","Brightwave Media",False,"2026-09-25T10:00:00"),
 sf(14,"CARLA","Carla","Ortiz","carla.ortiz@northwind-logistics.example","+1 415 555 0100","Office Manager","Northwind Logistics",False,"2026-09-02T10:00:00"),
 sf(15,"P15_wei","Wei","Zhang","wei.zhang@helios-energy.example","+1 713 555 0133","Senior Manager, Operations","Helios Energy Partners",False,"2026-08-20T10:00:00"),
]
HS1 = [
 hs(1,"P01_priya","Priya","Nair","Priya.Nair@Northwind-Logistics.example ","415-555-0134","Head Of Information Technology","Northwind Logistics Inc.",False,"2026-10-20T09:00:00"),
 hs(2,"P02_robert","Bob","Alvarez","robert.alvarez@helios-energy.example","","Vice President of Engineering","Helios Energy",False,"2026-10-18T09:00:00"),
 hs(3,"P03_jonathan","Jonathon","Mercer","jonathan.mercer@brightwave.example","+1 212 555 0189","Sales Director","Brightwave Media",False,"2026-10-10T09:00:00"),
 hs(4,"P04_sam","Samuel","Okafor","s.okafor@tessellate-health.example","(617) 555-0141","Senior Product Manager","Tessellate Health",False,"2026-10-12T09:00:00"),
 hs(5,"P05_elena","Elena","Voss","elena.voss@lumenretail.example","+1 313 555 0166","Head of Procurement","Lumen Retail Group",False,"2026-10-22T09:00:00"),
 hs(6,"P07_maria","Maria","Santos","sales@orbital-foods.example","305-555-0120","Director of Procurement","Orbital Foods",False,"2026-10-15T09:00:00"),
 hs(7,"TOM","Tom","Becker","sales@orbital-foods.example","","Account Executive","Orbital Foods",False,"2026-10-16T09:00:00"),
 hs(8,"P08_chen_pinecrest","David","Chen","david.chen@pinecrest-ins.example","+1 860 555 0188","Claims Analyst","Pinecrest Insurance",False,"2026-09-03T09:00:00"),
 hs(9,"P10_lucas","Lucas","Meyer","lucas.meyer@vantagecloud.example","+1 206 555 0122","Dir. of Infra","Vantage Cloud Systems",False,"2026-10-01T09:00:00"),
 hs(10,"P11_hannah","Hannah","Brooks","hannah.brooks@pinecrest-ins.example","860-555-0177","Claims Director","Pinecrest Insurance",False,"2026-10-08T09:00:00"),
 hs(11,"P12_greg","Greg","Foster","greg.foster@marlowfinch.example","+1 312 555 0150","Managing Partner","Marlow and Finch LLP",False,"2026-10-25T09:00:00"),
 hs(12,"P13_yuki","Yuki","Tanaka","yuki.tanaka@brightwave.example","(646) 555-0103","Marketing Lead","Brightwave Media",False,"2026-10-09T09:00:00"),
 hs(13,"DEVON","Devon","Pike","devon.pike@northwind-logistics.example","+1 415 555 0100","Dispatcher","NORTHWIND LOGISTICS",False,"2026-09-05T09:00:00"),
 hs(14,"P15_wei","Wei","Zhang","wei.zhang@helios-energy.example","+1 713 555 0133","Director of Operations","Helios Energy Partners",False,"2026-10-27T09:00:00"),
]

# ---- Run 2: full re-export; only some records have a newer LastModified than the run-1 watermark ----
WATERMARK = "2026-11-01T00:00:00Z"
SF2, HS2 = copy.deepcopy(SF1), copy.deepcopy(HS1)
def upd(lst, rid_key, rid, **kw):
    mod = kw.pop("mod")
    for r in lst:
        if r["row"][rid_key] == rid:
            r["row"].update(kw)
            r["row"]["LastModifiedDate" if rid_key == "Id" else "lastmodifieddate"] = sf_ts(mod) if rid_key == "Id" else hs_ts(mod)
upd(SF2,"Id","0035e00000CON02", Title="VP Eng", mod="2026-11-12T10:00:00")            # 3rd spelling of same title -> no real change
upd(SF2,"Id","0035e00000CON03", Phone="+1 212 555 0189", mod="2026-11-14T10:00:00")    # phone typo fixed -> conflict disappears
upd(HS2,"hs_object_id","510004", jobtitle="Sr. Product Manager", mod="2026-11-16T10:00:00")  # cosmetic only
HS2.append(hs(15,"P09_aisha","Aisha","Rahman","aisha.rahman@vantagecloud.example","(206) 555-0111","Chief Technology Officer","Vantage Cloud Systems",False,"2026-11-15T10:00:00"))  # previously SF-only -> new link
HS2.append(hs(16,"P16_nora","Nora","Lindqvist","nora.lindqvist@lumenretail.example","+1 503 555 0190","Director of Merchandising","Lumen Retail Group",False,"2026-11-18T10:00:00"))
SF2.append(sf(16,"P17_omar","Omar","Haddad","omar.haddad@kestrel-mfg.example","+1 313 555 0177","Plant Manager","Kestrel Manufacturing",False,"2026-11-20T10:00:00"))

def write(run, sfl, hsl):
    d = os.path.join(ROOT, "data", run); os.makedirs(d, exist_ok=True)
    for name, lst in (("salesforce_contacts.csv", sfl), ("hubspot_contacts.csv", hsl)):
        with open(os.path.join(d, name), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(lst[0]["row"].keys())); w.writeheader()
            for r in lst: w.writerow(r["row"])
write("run1", SF1, HS1); write("run2", SF2, HS2)

truth = {}
for lst, key in ((SF2,"Id"),(HS2,"hs_object_id")):
    for r in lst: truth[("sf:" if key=="Id" else "hs:")+r["row"][key]] = r["truth"]
Path(ROOT, "data", "ground_truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")

def sid(n): return f"sf:0035e00000CON{n:02d}"
def hid(n): return f"hs:{510000+n}"
expected_incremental = {
 "watermark_after_run1": WATERMARK,
 "run1_expected_processed": {"salesforce": 15, "hubspot": 14},
 "run2_expected_processed": [sid(2), sid(3), hid(4), hid(15), hid(16), sid(16)],
 "run2_expected_untouched_count": 26,
 "notes": "A changed record forces re-evaluation of its linked partner, but the partner is not counted as 'changed'."
}
Path(ROOT, "data", "expected_incremental.json").write_text(
    json.dumps(expected_incremental, indent=2), encoding="utf-8"
)

# ---- Evaluation set (16 cases). link: match | no_match | review ----
cases = [
 dict(id="E01",run=1,pair=[sid(1),hid(1)],link="match",why="email equal after lowercase+trim; title synonyms & phone formats normalise equal",fields={"title":"no_conflict","phone":"no_conflict"},tags=["easy","normalisation"]),
 dict(id="E02",run=1,pair=[sid(2),hid(2)],link="match",why="email equal; Robert/Bob nickname; title 'VP, Engineering' == 'Vice President of Engineering'",fields={"title":"no_conflict","phone":"fill_gap"},tags=["nickname","title"]),
 dict(id="E03",run=1,pair=[sid(3),hid(3)],link="match",why="email equal despite Jonathan/Jonathon typo",fields={"phone":"review"},tags=["typo","phone_one_digit_off"]),
 dict(id="E04",run=1,pair=[sid(4),hid(4)],link="match",why="emails differ, but phone + Sam/Samuel + same company agree",fields={"email":"suggest_for_review:hs"},tags=["no_email_match"]),
 dict(id="E05",run=1,pair=[sid(5),hid(5)],link="review",why="same name+phone, different company+email: probable job change; never auto-merge across companies",fields={},tags=["job_change","ask_human"]),
 dict(id="E06",run=1,pair=[sid(6),hid(6)],link="no_match",why="shared inbox sales@ is not an identity key; Sales Desk is not Maria",fields={},tags=["shared_inbox","negative"]),
 dict(id="E07",run=1,pair=[sid(7),hid(6)],link="match",why="Maria matched by phone+name+company; HS email is shared inbox so must NOT be adopted as her email",fields={"email":"keep_sf_personal_do_not_adopt_shared"},tags=["shared_inbox","hard"]),
 dict(id="E08",run=1,pair=[sid(6),hid(7)],link="no_match",why="Tom Becker only shares the inbox address with Sales Desk",fields={},tags=["shared_inbox","negative"]),
 dict(id="E09",run=1,pair=[sid(8),hid(8)],link="no_match",why="same name, different company, email, phone",fields={},tags=["homonym","negative"]),
 dict(id="E10",run=1,pair=[sid(10),hid(10)],link="review",why="two SF records (10, 11) compete for one HS record; intra-source duplicate -> human",fields={},tags=["duplicate","ambiguous"]),
 dict(id="E11",run=1,pair=[sid(12),hid(11)],link="match",why="email equal; opt-out=true in SF, false in newer HS -> opt-out wins regardless of recency",fields={"opt_out":"true_wins"},tags=["compliance"]),
 dict(id="E12",run=1,pair=[sid(13),hid(12)],link="match",why="SF has no email; phone+name+company agree; fill missing email from HS",fields={"email":"fill_gap"},tags=["missing_field"]),
 dict(id="E13",run=1,pair=[sid(14),hid(13)],link="no_match",why="company main line shared by different people; phone alone is not a key",fields={},tags=["shared_phone","negative"]),
 dict(id="E14",run=1,pair=[sid(15),hid(14)],link="match",why="email equal; real title conflict (Sr Manager vs Director); newer record is a suggestion for review",fields={"title":"suggest_for_review:hs"},tags=["conflict","recency"]),
 dict(id="E15",run=1,pair=[None,hid(9)],link="no_match",why="HS-only contact: nothing to do (distinct record), must not be force-matched",fields={},tags=["distinct","nothing_to_do"]),
 dict(id="E16",run=2,pair=[sid(9),hid(15)],link="match",why="incremental: Aisha was SF-only in run 1; new HS record in run 2 links by email",fields={"title":"no_conflict"},tags=["incremental"]),
]
Path(ROOT, "eval_cases.json").write_text(json.dumps(cases, indent=2), encoding="utf-8")

# sanity: nothing real
import re
for d in ("run1","run2"):
    for fn in ("salesforce_contacts.csv","hubspot_contacts.csv"):
        txt = Path(ROOT, "data", d, fn).read_text(encoding="utf-8")
        for e in re.findall(r"[\w.+-]+@([\w.-]+)", txt): assert e.strip().endswith(".example"), e
if __name__ == "__main__":
    print("SF1",len(SF1),"HS1",len(HS1),"SF2",len(SF2),"HS2",len(HS2),"cases",len(cases))
