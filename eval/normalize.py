"""Pure functions that turn messy CRM text into comparable keys. No I/O, no CRM knowledge.
The vocabulary and fuzzy-name threshold are loaded from matching_rules.json."""
import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

with Path(__file__).with_name("matching_rules.json").open(encoding="utf-8") as rules_file:
    rules = json.load(rules_file)

NICKNAMES = rules["nicknames"]
ROLE_LOCALS = frozenset(rules["shared_email_names"])
TITLE_EXPAND = rules["title_expansions"]
TITLE_ALIASES = rules["title_aliases"]
TITLE_STOP = frozenset(rules["title_stop_words"])
COMPANY_DROP = frozenset(rules["company_suffixes"])
FUZZY_NAME_RATIO = rules["fuzzy_name_ratio"]

# ---------- primitives ----------
def fold(s):
    """Lowercase, strip accents, turn punctuation into spaces. 'José García' -> 'jose garcia'."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", s.casefold()).strip()

def norm_email(e):
    e = (e or "").strip().lower()
    return e if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e) else ""

def is_role_email(e):
    local = re.sub(r"[\d._-]+", "", e.split("@")[0])
    return local in ROLE_LOCALS

def norm_phone(p):
    """Digits only, last 10 digits (US-style). Anything that is not a full 10-digit number is treated as missing."""
    d = re.sub(r"\D", "", p or "")
    if len(d) == 11 and d.startswith("1"): d = d[1:]
    return d if len(d) == 10 else ""

def name_key(first, last):
    """(canonical first name, last name). Middle names/initials dropped, nicknames mapped."""
    f, l = fold(first).split(), fold(last).split()
    first_tok = f[0] if f else ""
    return (NICKNAMES.get(first_tok, first_tok), " ".join(l))

def _ratio(a, b): return SequenceMatcher(None, a, b).ratio()

def name_relation(a, b):
    """'exact' | 'fuzzy' | 'swapped' | 'different' | 'missing' for two name_key tuples."""
    if not (a[0] and a[1] and b[0] and b[1]): return "missing"
    if a == b: return "exact"
    if a[0] == b[1] and a[1] == b[0]: return "swapped"
    if a[1] == b[1] and min(len(a[0]), len(b[0])) >= 3 and (a[0].startswith(b[0]) or b[0].startswith(a[0])): return "fuzzy"
    if _ratio(a[0], b[0]) >= FUZZY_NAME_RATIO and _ratio(a[1], b[1]) >= FUZZY_NAME_RATIO: return "fuzzy"
    return "different"

def company_tokens(name):
    return frozenset(t for t in fold(name).split() if t not in COMPANY_DROP)

def same_company(a, b):
    """True/False, or None when either side is blank. Subset rule: 'Marlow Finch' is inside 'Marlow Finch Legal'."""
    if not a or not b: return None
    return a <= b or b <= a

def title_key(t):
    toks = []
    folded = fold(t)
    for w in TITLE_ALIASES.get(folded, folded).split():
        toks.extend(TITLE_EXPAND.get(w, w).split())
    return tuple(sorted({w for w in toks if w not in TITLE_STOP}))

def same_title(a, b):
    """True/False, or None when either side is blank."""
    if not a or not b: return None
    return a == b

@dataclass(frozen=True)
class NormRec:
    uid: str
    email: str
    phone: str
    name: tuple
    company: frozenset
    title: tuple

def normalize(rec):
    return NormRec(rec.uid, norm_email(rec.email), norm_phone(rec.phone), name_key(rec.first, rec.last),
                   company_tokens(rec.company), title_key(rec.title))
