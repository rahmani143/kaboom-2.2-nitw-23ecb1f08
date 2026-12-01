"""Decides which Salesforce and HubSpot records are the same person.

Output per pair is 'match' or 'review' (ask a human). A pair with no decision means 'not the same / nothing to do'.
Every decision carries a rule name, a confidence, a reason and evidence strings quoting the raw source values.

Rules (first one that applies wins):
  R1 email_equal        non-shared email equal            -> match (names must not clearly differ)
  R2 phone_name_company phone equal + name agrees + same company -> match
  R3 job_change         phone equal + name agrees + DIFFERENT company -> review (never auto-merge across companies)
  R4 name_company_only  exact name + same company, nothing else corroborates -> review
  After the pairwise pass:
  A1 ambiguous          one record has 2+ candidate partners -> all those pairs become review
  A2 insufficient       record with no name, email or phone -> review (quarantine), never matched
Shared identifiers (role inboxes like sales@, or an email/phone used by clearly different people) are never identity keys.
"""
import itertools, os, sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from .normalize import (normalize, name_relation, same_company, is_role_email)

@dataclass
class Decision:
    sf_id: str | None
    hs_id: str | None
    decision: str                 # "match" | "review"
    rule: str
    confidence: str               # "high" | "medium" | "low"
    reason: str
    evidence: list = field(default_factory=list)
    flags: list = field(default_factory=list)

@dataclass
class MatchResult:
    decisions: list
    unmatched: list               # record uids with no candidate at all: nothing to do
    shared_emails: set
    shared_phones: set
    pair_cache: dict = field(default_factory=dict)
    reused_pairs: int = 0

def _detect_shared(records, normed, attr):
    by = defaultdict(list)
    for r in records:
        v = getattr(normed[r.uid], attr)
        if v: by[v].append(normed[r.uid].name)
    shared = set()
    for v, names in by.items():
        if attr == "email" and is_role_email(v):
            shared.add(v); continue
        if any(name_relation(a, b) == "different" for a, b in itertools.combinations(names, 2)):
            shared.add(v)
    return shared

def _block_keys(n, shared_e, shared_p):
    """Cheap keys so we only compare plausible pairs instead of every SF x HS pair."""
    keys = set()
    if n.email and n.email not in shared_e: keys.add(("e", n.email))
    if n.phone and n.phone not in shared_p: keys.add(("p", n.phone))
    if n.name[0] and n.name[1]:
        keys.add(("n", tuple(sorted((n.name[0][:3], n.name[1][:3])))))   # order-free: also catches swapped names
    return keys

def _pair(s, h, ns, nh, shared_e, shared_p):
    ev, flags = [], []
    email_eq = bool(ns.email and ns.email == nh.email)
    if email_eq and ns.email in shared_e:
        ev.append(f"email {s.email.strip()!r} is a shared inbox: ignored as an identity key"); email_eq = False
    elif email_eq:
        ev.append(f"email equal after normalisation: {s.email!r} vs {h.email!r}")
    elif ns.email and nh.email:
        ev.append(f"emails differ: {s.email!r} vs {h.email!r}")
    phone_eq = bool(ns.phone and ns.phone == nh.phone)
    if phone_eq and ns.phone in shared_p:
        ev.append(f"phone {s.phone!r} is used by different people: ignored as an identity key"); phone_eq = False
    elif phone_eq:
        ev.append(f"phone equal after normalisation: {s.phone!r} vs {h.phone!r}")
    elif ns.phone and nh.phone:
        ev.append(f"phones differ: {s.phone!r} vs {h.phone!r}")
    rel = name_relation(ns.name, nh.name)
    ev.append(f"name {rel}: {s.first} {s.last} vs {h.first} {h.last}")
    comp = same_company(ns.company, nh.company)
    ev.append(f"company {'same' if comp else 'unknown' if comp is None else 'different'}: {s.company!r} vs {h.company!r}")
    if rel in ("fuzzy", "swapped"): flags.append(f"name_{rel}")
    if comp is False: flags.append("company_differs")

    def D(decision, rule, conf, reason):
        return Decision(s.uid, h.uid, decision, rule, conf, reason, ev, flags)

    if email_eq:
        if rel == "different":
            return D("review", "email_equal_names_differ", "low", "Same email but the names clearly differ: could be a shared or reassigned mailbox.")
        if rel == "missing":
            return D("review", "email_equal_missing_name", "low", "Same personal email, but a name is missing.")
        return D("match", "email_equal", "high", "Same personal email and compatible names.")
    if phone_eq and rel in ("exact", "fuzzy", "swapped"):
        if comp is True:
            return D("match", "phone_name_company", "high", "Same non-shared phone, compatible names and same company.")
        if comp is False:
            return D("review", "job_change", "low", "Possible job change.")
        return D("review", "phone_name_no_company", "low", "Phone and name agree but company is unknown on one side.")
    if rel == "exact" and comp is True:
        return D("review", "name_company_only", "low", "Only name and company agree; no email or phone corroborates it.")
    return None

def find_matches(sf, hs, focus=None, excluded_pairs=frozenset(), checkpoint=None):
    """Compare SF vs HS records. `focus` (set of uids) limits work to pairs touching changed records (incremental)."""
    allr = sf + hs
    normed = {r.uid: normalize(r) for r in allr}
    shared_e = _detect_shared(allr, normed, "email")
    shared_p = _detect_shared(allr, normed, "phone")
    sf_emails = Counter(normed[r.uid].email for r in sf)
    hs_emails = Counter(normed[r.uid].email for r in hs)
    reviewable_emails = {
        email for email in shared_e
        if sf_emails[email] == hs_emails[email] == 1 and not is_role_email(email)
    }
    blocked_emails = shared_e - reviewable_emails
    previous = {}
    if checkpoint and checkpoint.shared_emails == shared_e and checkpoint.shared_phones == shared_p:
        previous = checkpoint.pair_cache
    idx = defaultdict(list)
    for h in hs:
        for k in _block_keys(normed[h.uid], blocked_emails, shared_p): idx[k].append(h)
    decisions, seen = [], set()
    pair_cache = {}
    reused_pairs = 0
    for s in sf:
        cands = {}
        for k in _block_keys(normed[s.uid], blocked_emails, shared_p):
            for h in idx.get(k, []): cands[h.uid] = h
        for h in cands.values():
            if (s.uid, h.uid) in excluded_pairs: continue
            if focus is not None and s.uid not in focus and h.uid not in focus: continue
            pair = (s.uid, h.uid)
            if pair in seen: continue
            seen.add(pair)
            if pair in previous and checkpoint.changed.isdisjoint(pair):
                cached = previous[pair]
                d = Decision(**cached) if cached is not None else None
                if d is not None:
                    d.flags = list(d.flags)
                pair_cache[pair] = cached
                reused_pairs += 1
            else:
                d = _pair(s, h, normed[s.uid], normed[h.uid], shared_e, shared_p)
                if checkpoint is not None:
                    pair_cache[pair] = asdict(d) if d is not None else None
            email = normed[s.uid].email
            if d is None and email == normed[h.uid].email and email in reviewable_emails:
                d = Decision(
                    s.uid, h.uid, "review", "email_equal_names_differ", "low",
                    "Same email, different names.",
                    [f"Email: {email}", f"Names: {s.first} {s.last} / {h.first} {h.last}"],
                )
            if d: decisions.append(d)
    # A1: one record with several candidate partners -> never pick silently
    partners = defaultdict(set)
    for d in decisions:
        partners[d.sf_id].add(d.hs_id); partners[d.hs_id].add(d.sf_id)
    for d in decisions:
        crowded = [x for x in (d.sf_id, d.hs_id) if len(partners[x]) > 1]
        if crowded:
            d.decision, d.rule, d.confidence = "review", "ambiguous_candidates", "low"
            d.reason = f"{len(partners[crowded[0]])} records share details."
            d.evidence = [*d.evidence, f"Candidate IDs: {', '.join(sorted(partners[crowded[0]]))}"]
            d.flags.append("ambiguous")
    # A2: records with no usable identity are quarantined
    for r in allr:
        if focus is not None and r.uid not in focus: continue
        n = normed[r.uid]
        if not (n.email or n.phone or (n.name[0] and n.name[1])):
            decisions.append(Decision(r.uid if r.source == "sf" else None, r.uid if r.source == "hs" else None, "review",
                                      "insufficient_identity", "low",
                                      "Record has no usable name, email or phone; it cannot be matched safely.",
                                      [f"raw: name={r.first!r} {r.last!r}, email={r.email!r}, phone={r.phone!r}, company={r.company!r}"]))
    touched = {x for d in decisions for x in (d.sf_id, d.hs_id) if x}
    unmatched = [r.uid for r in allr if (focus is None or r.uid in focus) and r.uid not in touched]
    return MatchResult(decisions, unmatched, shared_e, shared_p, pair_cache, reused_pairs)

if __name__ == "__main__":
    from .records import load_run
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    run = sys.argv[1] if len(sys.argv) > 1 else "run1"
    res = find_matches(*load_run(root, run))
    for d in sorted(res.decisions, key=lambda x: (x.decision, x.rule, x.sf_id or "", x.hs_id or "")):
        print(f"{d.decision.upper():6} {d.rule:26} {d.confidence:6} {d.sf_id or '-':22} {d.hs_id or '-':14} {d.flags}")
    print(f"\nshared emails ignored: {sorted(res.shared_emails)}\nshared phones ignored: {sorted(res.shared_phones)}")
    print(f"no candidate (nothing to do): {len(res.unmatched)} records")
