"""Turn one mail record into one event. Records hold metadata and a short snippet;
events keep only id, account, date, event, company, role and why. No text is kept."""
import html
import re
from . import rules

EVENTS = ("offer", "final", "interview", "assessment", "rejected", "probable_rejected",
          "action_needed", "applied", "noise", "other")
SELF_DOMAINS = set()          # set by scan.py --self, e.g. your own business domains
_SUFFIX2 = {"co.uk", "co.in", "com.au", "co.jp", "com.br", "co.nz", "ac.uk", "org.uk", "com.sg",
            "co.za", "com.mx", "co.il", "com.cn"}


def _domain(addr):
    return addr.split("@")[-1].lower().strip("> ") if "@" in (addr or "") else ""


def org(addr_or_domain):
    """The organisation part of a domain: careers.covista.com -> covista, x.co.uk -> x."""
    d = _domain(addr_or_domain) if "@" in addr_or_domain else addr_or_domain.lower()
    p = [x for x in d.split(".") if x]
    if len(p) >= 3 and ".".join(p[-2:]) in _SUFFIX2:
        return p[-3]
    return p[-2] if len(p) >= 2 else (p[0] if p else "")


def is_ats(addr):
    d = _domain(addr)
    return any(d == a or d.endswith("." + a) for a in rules.ATS_DOMAINS)


def is_generic(addr):
    local = (addr or "").split("@")[0].lower()
    return any(local.startswith(g) for g in rules.GENERIC_LOCALPARTS) or "+" in local


def not_employer(addr):
    return org(addr) in rules.NOT_EMPLOYER


def is_hiring_sender(rec):
    s, name = rec.get("sender", ""), rec.get("sender_name", "") or ""
    return bool(is_ats(s) or rules.HIRING_LOCAL.match(s.split("@")[0])
                or rules.HIRING_SUBDOMAIN.search(_domain(s) + ".")
                or (rules.HIRING_NAME.search(name) and not not_employer(s)))


def is_bulk(rec):
    return bool(rec.get("bulk")) or rec.get("category") in ("promotions", "social", "forums")


def is_self(rec):
    s = (rec.get("sender") or "").lower()
    return bool(s) and (s == (rec.get("account") or "").lower() or _domain(s) in SELF_DOMAINS)


def classify(rec):
    """Return (event, reason)."""
    sender = rec.get("sender", "")
    text = html.unescape(f"{rec.get('subject', '')} \n {rec.get('snippet', '')}")
    d = _domain(sender)
    if is_self(rec):
        return "other", "your own mail"
    if any(d == n or d.endswith("." + n) for n in rules.NOISE_DOMAINS):
        return "noise", f"noise sender {d}"
    hiring = is_hiring_sender(rec)
    # A hiring sender (ATS or careers address) can name a loan product, a ticketing team or a
    # conference in a real job mail. Programs (fellowships, accelerators, cohorts) stay noise.
    nw = rules.NOISE_WORDS.search(text)
    if nw and not (hiring and not rules.PROGRAM_WORDS.search(text)):
        return "noise", "noise word: " + nw.group(0).lower()
    receiptish = rules.APPLIED.search(text) or rules.REJECT_STRONG.search(text)
    if is_bulk(rec) and not hiring and not receiptish:
        return "noise", "newsletter or marketing mail"
    m = rules.OFFER.search(text)
    if m and hiring and not is_bulk(rec):
        return "offer", m.group(0).lower()
    for name, rx in (("rejected", rules.REJECT_STRONG), ("final", rules.FINAL),
                     ("interview", rules.INTERVIEW), ("assessment", rules.ASSESSMENT),
                     ("action_needed", rules.VERIFY)):
        m = rx.search(text)
        if m:
            if name in ("final", "interview", "assessment") and not hiring and not rules.JOB_CONTEXT.search(text) \
                    and (is_bulk(rec) or is_generic(sender) or (not_employer(sender) and org(sender) not in _PERSONAL)):
                continue
            return name, m.group(0).lower()
    # A person (not a robot or a mailing list) writing about a job with a question wants a reply.
    if (not is_ats(sender) and not is_generic(sender) and not is_bulk(rec)
            and "?" in rec.get("snippet", "") and rules.JOB_CONTEXT.search(text)
            and (org(sender) not in rules.NOT_EMPLOYER or org(sender) in _PERSONAL)):
        return "action_needed", "person asked a question"
    weak = rules.REJECT_WEAK.search(text)
    applied = rules.APPLIED.search(text)
    if weak and not re.search(r"received your application|will (?:review|be in touch)|currently reviewing|is in review|review it (?:right away|promptly|shortly)", text, re.I):
        return "probable_rejected", weak.group(0).lower()
    if applied:
        return "applied", applied.group(0).lower()
    return "other", "no rule matched"


_PERSONAL = {"gmail", "googlemail", "yahoo", "outlook", "hotmail", "icloud", "me", "aol", "proton", "protonmail"}
_TEAM = re.compile(r"^(?:recruiting team at|careers at|jobs at)\s+(.+?)$|^(.+?)\s+(?:hiring team|recruiting team|recruiting|careers|talent acquisition|talent team|people team)$", re.I)
PLATFORMS = {"workable", "clera", "greenhouse", "ashby", "lever", "rippling", "gem", "gomry",
             "icims", "workday", "smartrecruiters", "teamtailor", "breezy", "jobvite", "jazzhr",
             "paylocity", "adp", "ukg", "recruitee", "modernloop", "goodtime"}
_CO = r"([A-Z][\w&.'’\- ]{1,40}?)"
_AT_CO = re.compile(r"(?:role|position|job|opening|lead|manager|engineer|marketer|strategist|director|specialist|\))(?: here)? (?:at|with)\s+" + _CO + r"(?=[.!,]|\s+(?:and|we|our|after|is|has|was)\b|$)")
_SUBJ_CO = [
    re.compile(r"^(.+?)\s+-\s+.+?\s+application (?:update|received|confirmation)", re.I),
    re.compile(r"applying for (.+?)'s\b", re.I),
    re.compile(r"(?:thank(?:s| you)(?: so much)? for applying|thanks for applying)\s+(?:to|at|with)\s+(.+?)(?:'s\b|!|\.|\s+-\s+|\s+\||$)", re.I),
    re.compile(r"(?:update from|application with|interest in|regarding your application to|your application to|application at)\s+(.+?)(?:,|!|\.|\s+-\s+|\s+\||$)", re.I),
    re.compile(r"^(.+?)\s+(?:-\s+)?application (?:update|confirmation|received)", re.I),
    re.compile(r"application (?:for .+? )?(?:-|at|with)\s+(.+?)$", re.I),
    re.compile(r"^(?:welcome to|joining)\s+(?:team\s+)?(.+?)(?:!|\.|$)", re.I),
]
_SNIP_CO = re.compile(r"(?:role|position|job) (?:at|with)\s+" + _CO + r"(?:[.!,]|\s+(?:and|we|our|after)\b)|"
                      r"(?:interest in|applying to|apply to|joining(?: team)?)\s+" + _CO + r"(?:[.!,]|\s+(?:and|for|is|as)\b)")
_ROLE = [
    re.compile(r"following role:\s*(.{3,80}?)(?:\.\s|\.$|$)", re.I),
    re.compile(r"applying to (?:our|the) ?(.{3,80}?)\s+(?:role|position|job|opening)\b", re.I),
    re.compile(r"(?:for|to|regarding) the (?:role of |position of )?(.{3,80}?)\s+(?:role|position|job|opening)\b", re.I),
    re.compile(r"\w's (.{3,80}?)\s+(?:role|position)\b", re.I),
    re.compile(r"the (?:position|role) of (.{3,80}?)\s+(?:at|with|has)\b", re.I),
    re.compile(r"application for (?:the )?(.{3,80}?)(?:,? and\b|\s+(?:at|with|position|role)\b|\.\s|$)", re.I),
    re.compile(r"applying for the (.{3,80}?)\s+at\b", re.I),
    re.compile(r"apply for (?:the )?(.{3,80}?)\s*(?:\s\.|\.\s|\.$|,\s+and|!|\s+at\b)", re.I),
    re.compile(r"interest in (?:the )?(.{3,80}?)(?:,\s+spanning|!)", re.I),
    re.compile(r"applying to [^-|]+? - (.{3,80}?)$", re.I),
    re.compile(r"^(?:your )?application for (.{3,80}?) - ", re.I),
    re.compile(r"^[^-]+ - (.{3,80}?)\s+application (?:update|received)", re.I),
]
_BAD_ROLE = re.compile(r"\byou\b| and for |your application|our team|our company|time and effort|"
                       r"^(?:our|this|the|a) (?:role|position|opportunity)$|^following(?: position)?$|"
                       r"^this opportunity$|^joining\b|please share|has been received|^the$|feedback", re.I)
_BAD_CO = {"our company", "us", "our team", "the team", "the role", "this role", "the position",
           "job", "jobs", "confirmation of", "following up", "your application", "application"}
_ROLEISH = re.compile(r"\b(?:manager|director|specialist|engineer|lead|head of|analyst|strategist|"
                      r"coordinator|consultant|senior|sr\.?|vp|associate)\b", re.I)


def _clean(s):
    s = html.unescape(s or "")
    if " - " in s and s.split(" - ")[0].strip().lower() == s.split(" - ")[-1].strip().lower():
        s = s.split(" - ")[0]
    s = re.sub(r"[^\w\s&.,'’()/:+|#\-]", "", s)          # emoji and symbols
    s = re.sub(r":-?\)", "", s)
    s = s.strip(" .,!-:\"'")
    s = re.sub(r"\s+", " ", s)
    return s


def _ok_company(c):
    c = re.sub(r"\s+for\s+(?:sr|senior|the|a|an)\b.*$", "", c, flags=re.I).strip()
    if not c or c.lower() in _BAD_CO or re.search(r"[@_]|no-?reply", c, re.I) or len(c) > 45 or _ROLEISH.search(c):
        return ""
    if c.lower() in rules.NOT_EMPLOYER:
        return ""
    return c


def _subject(rec):
    return re.sub(r"^(?:(?:re|fwd?|fw)\s*:\s*)+", "", html.unescape(rec.get("subject", "")), flags=re.I)


def extract_company(rec):
    name = _clean(rec.get("sender_name", ""))
    sender = rec.get("sender", "")
    m = _TEAM.match(name) if name else None
    if m:
        c = _ok_company(_clean(re.split(r",| and ", m.group(1) or m.group(2))[0]))
        if c:
            return c, "sender name"
    snip = html.unescape(rec.get("snippet", ""))
    m = _AT_CO.search(snip)
    if m and _ok_company(_clean(m.group(1))):
        return _ok_company(_clean(m.group(1))), "snippet"
    if name and is_ats(sender) and name.lower().split(",")[0].split()[0] not in PLATFORMS and \
            (len(name.split()) == 1 or re.search(r"\b(?:inc|llc|ltd|corp)\b", name, re.I)) and _ok_company(name.split(" via ")[0]):
        return _ok_company(_clean(name.split(" via ")[0])), "sender name"
    subj = _subject(rec)
    for rx in _SUBJ_CO:
        m = rx.search(subj)
        if m and len(m.group(1)) < 50 and _ok_company(_clean(m.group(1))):
            return _ok_company(_clean(m.group(1))), "subject"
    m = _SNIP_CO.search(snip)
    if m and _ok_company(_clean(m.group(1) or m.group(2))):
        return _ok_company(_clean(m.group(1) or m.group(2))), "snippet"
    if sender and not is_ats(sender) and not not_employer(sender):
        o = org(sender)
        if o and o not in ("mail", "email", "careers", "jobs"):
            return o, "sender domain"
    if name and not is_generic(sender) and not is_ats(sender) and not not_employer(sender) and _ok_company(name):
        return name, "sender name"
    if not_employer(sender):
        return "", "unknown (mail provider or platform sender)"
    return "", "unknown (ATS or generic sender)"


def extract_role(rec, company=""):
    parts = [html.unescape(rec.get("snippet", "")), _subject(rec)]
    for rx in _ROLE:
        for t in parts:
            for m in rx.finditer(t):
                role = _clean(m.group(1))
                role = re.sub(r"^the(?=[A-Z])", "", role)          # "theWeb Strategy" typo in some ATS mail
                if 2 < len(role) < 80 and not _BAD_ROLE.search(role) and norm(role) != norm(company):
                    return role
    return ""


def norm(s):
    s = re.sub(r"[^a-z0-9]+", " ", (s or "").lower())
    s = re.sub(r"\b(?:inc|corp|corporation|co|llc|ltd|company|the|hiring|team)\b", " ", s)
    return " ".join(dict.fromkeys(s.split()))


def to_event(rec):
    event, why = classify(rec)
    company, src = extract_company(rec) if event not in ("noise",) else ("", "")
    role = extract_role(rec, company) if event != "noise" else ""
    if event == "offer" and not role:
        # Offer wording from a hiring sender, but no role named: surface it, don't count it.
        event, why = "action_needed", "offer wording but no role named, check by hand"
    return {
        "id": rec.get("id"), "thread_id": rec.get("thread_id") or rec.get("id"),
        "account": rec.get("account", ""), "date": (rec.get("date") or "")[:10],
        "event": event, "why": why, "company": company, "company_source": src, "role": role,
        "ats_sender": is_ats(rec.get("sender", "")),
    }
