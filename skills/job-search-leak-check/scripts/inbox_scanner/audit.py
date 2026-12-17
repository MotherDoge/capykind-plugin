"""Group events into applications with the job-search-tracker-audit verdicts.
Statuses attach only to exactly one earlier application for the same company+role."""
import csv
import re
from collections import Counter, defaultdict
from datetime import date
from .classify import norm

STATUS = ("rejected", "probable_rejected", "interview", "assessment", "final", "offer", "action_needed")
RANK = {"interview": 1, "assessment": 2, "final": 3, "offer": 4}


def _d(s):
    try:
        return date.fromisoformat(s[:10])
    except Exception:
        return None


def role_match(a, b):
    """Same role if normalized names are equal, one starts with the other, or 80% of words overlap."""
    x, y = norm(a), norm(b)
    if not x or not y:
        return False
    if x == y or x.startswith(y) or y.startswith(x):
        return True
    sx, sy = set(x.split()), set(y.split())
    return len(sx & sy) / max(len(sx), len(sy)) >= 0.8


def audit(events):
    seen_ids, apps, verdicts = set(), [], Counter()
    for e in sorted(events, key=lambda e: e["date"]):
        if e["event"] != "applied":
            continue
        if e["id"] in seen_ids:
            e["verdict"] = "confirmed_duplicate"
        elif not e["company"] or not e["role"]:
            e["verdict"] = "uncertain"
        else:
            e["verdict"] = "distinct"
            for a in apps:
                if norm(a["company"]) == norm(e["company"]) and role_match(a["role"], e["role"]):
                    gap = abs(((_d(e["date"]) or date.min) - (_d(a["date"]) or date.min)).days)
                    if a["account"] != e["account"]:
                        e["verdict"] = "probable_duplicate_cross_inbox"
                    else:
                        e["verdict"] = "probable_duplicate" if gap <= 3 else "review"
                    break
        seen_ids.add(e["id"])
        verdicts[e["verdict"]] += 1
        if e["verdict"] in ("distinct", "uncertain", "review"):
            apps.append(e)

    attached, unattached = [], []
    for s in (e for e in events if e["event"] in STATUS):
        cands = [a for a in apps if a["company"] and norm(a["company"]) == norm(s["company"])
                 and a["date"] <= s["date"]]
        if s["role"]:
            cands = [a for a in cands if role_match(a["role"], s["role"])]
        s["match"] = "company+role" if s["role"] else "company only"
        if len(cands) == 1:
            cands[0].setdefault("statuses", []).append(s["event"])
            attached.append(s)
        else:
            s["candidates"] = len(cands)
            unattached.append(s)
    return {"apps": apps, "verdicts": verdicts, "attached": attached, "unattached": unattached}


def report(events, result, scope="", stats=None):
    by_acct = defaultdict(Counter)
    for e in events:
        by_acct[e["account"] or "unknown"][e["event"]] += 1
    L = ["# Inbox scan report (read-only)", "", scope, "",
         "Counts are mail evidence, not a proven number of applications. A receipt is not proof "
         "you applied, and no email does not mean no reply.", "", "## Mail by type, per inbox", "",
         "| Inbox | Applied receipts | Rejected | Probably rejected | Interview | Assessment | Final round | Needs action | Offer | Other | Noise |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for acct, c in sorted(by_acct.items()):
        L.append(f"| {acct} | {c['applied']} | {c['rejected']} | {c['probable_rejected']} | {c['interview']} | "
                 f"{c['assessment']} | {c['final']} | {c['action_needed']} | {c['offer']} | {c['other']} | {c['noise']} |")
    v = result["verdicts"]
    L += ["", "## Receipts, grouped by company and role", "",
          f"- Distinct company+role with a receipt: {v['distinct']}",
          f"- Probable duplicates (same company+role within 3 days): {v['probable_duplicate']}",
          f"- Same company+role in both inboxes: {v['probable_duplicate_cross_inbox']}",
          f"- Same company+role more than 3 days apart (resubmission or duplicate, you decide): {v['review']}",
          f"- Missing company or role (uncertain): {v['uncertain']}"
          f" (company known but the mail names no role: {sum(1 for a in result['apps'] if a['verdict'] == 'uncertain' and a['company'])};"
          f" company unknown: {sum(1 for a in result['apps'] if a['verdict'] == 'uncertain' and not a['company'])})",
          f"- Exact duplicates by message id: {v['confirmed_duplicate']}", "",
          "## Outcomes", "",
          f"- Statuses matched to one application: {len(result['attached'])}",
          f"- Statuses not matched (no receipt, or several candidates): {len(result['unattached'])}", ""]
    if stats:
        L += ["## Where the Sankey's applications come from", "",
              f"- Receipts in mail (including ones missing a company or role): {stats['receipts']}",
              f"- Replies with no receipt, counted as their own application: {stats['reply_only']}",
              f"- Tracker rows matched to mail: {stats['tracker_matched']}",
              f"- Tracker rows with no mail: {stats['tracker_only']}", ""]
    needs = [e for e in events if e["event"] in ("action_needed", "interview", "assessment", "final", "offer")]
    if needs:
        L += ["## Mail that may need you", ""]
        for e in sorted(needs, key=lambda e: e["date"], reverse=True):
            L.append(f"- {e['date']} · {e['company'] or '(company unknown)'} · {e['role'] or '(role unknown)'} · {e['event']} ({e['why']})")
        L.append("")
    unc = [a for a in result["apps"] if a["verdict"] == "uncertain"]
    if unc:
        L += ["## Receipts I could not fully identify", ""]
        for e in unc:
            L.append(f"- {e['date']} · company: {e['company'] or '?'} · role: {e['role'] or '?'} · {e['company_source']}")
        L.append("")
    return "\n".join(L)


NODE = {"interview": "Screen or interview", "assessment": "Assessment", "final": "Final round", "offer": "Offer"}
ENDING = {"rejected": "Rejected", "no_reply": "No reply", "sponsorship": "Ended over sponsorship",
          "withdrew": "You withdrew", "closed": "Role closed", "open": "Still in process"}
TRACKER_STAGE = {"applied": set(), "screen": {"interview"}, "interview": {"interview"},
                 "assessment": {"interview", "assessment"}, "final": {"interview", "final"},
                 "offer": {"interview", "final", "offer"}}


def _key(name):
    """Loose company key: 'Kohl's' == 'kohls', 'getstream' == 'Stream'."""
    k = re.sub(r"[^a-z0-9]", "", norm(name))
    return re.sub(r"^(?:get|try|use|join)(?=[a-z]{4})", "", k)


def read_tracker(path):
    """CSV with columns company, stage, ending (role optional). stage: applied, screen,
    assessment, final, offer. ending: rejected, no_reply, sponsorship, withdrew, closed, open."""
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            stage, ending = r.get("stage", "").lower(), r.get("ending", "").lower().replace(" ", "_")
            if not r.get("company") or stage not in TRACKER_STAGE:
                continue
            rows.append({"company": r["company"], "role": r.get("role", ""), "stage": stage,
                         "ending": ending if ending in ENDING else ""})
    return rows


def funnel(events, apps, tracker=None, stats=None):
    """Aggregate counts for a Sankey: no company names, subjects or text.
    Each status mail (interview, assessment, final, offer, rejection) is credited to one
    application: the latest one at the same company on or before the mail's date (same role
    when both name one). A status mail with no earlier receipt still counts: it becomes an
    application known only from the reply (grouped by company, or by thread when the company
    is unknown). Tracker rows, when given, set the stage and ending for their company and
    win over mail. This is an inferred view of evidence, not proof."""
    receipts = len(apps)
    apps = list(apps)
    t_new = t_hit = 0
    state = {id(a): {"seen": set(), "rejected": False, "ending": "", "account": a["account"]} for a in apps}
    implied = {}
    for s in sorted((e for e in events if e["event"] in RANK or e["event"] in ("rejected", "probable_rejected")),
                    key=lambda e: e["date"]):
        cands = []
        if s["company"]:
            cands = [a for a in apps if a["company"] and _key(a["company"]) == _key(s["company"]) and a["date"] <= s["date"]]
            if s["role"] and any(a["role"] for a in cands):
                cands = [a for a in cands if not a["role"] or role_match(a["role"], s["role"])] or cands
        if cands:
            st = state[id(max(cands, key=lambda a: a["date"]))]
        elif s["event"] in RANK:
            k = (s["account"], _key(s["company"]) if s["company"] else "thread:" + str(s.get("thread_id") or s["id"]))
            if k not in implied:
                a = {"account": s["account"], "company": s["company"], "role": s["role"], "date": s["date"], "implied": True}
                apps.append(a)
                implied[k] = state[id(a)] = {"seen": set(), "rejected": False, "ending": "", "account": s["account"]}
            st = implied[k]
        else:
            continue
        if s["event"] in RANK:
            st["seen"].add(s["event"])
        else:
            st["rejected"] = True
    for t in tracker or []:
        cands = [a for a in apps if a["company"] and _key(a["company"]) == _key(t["company"])]
        if cands:
            hit = [a for a in cands if state[id(a)]["seen"]] or cands
            st = state[id(max(hit, key=lambda a: a["date"]))]
            t_hit += 1
        else:
            t_new += 1
            a = {"account": "tracker", "company": t["company"], "role": t["role"], "date": "", "tracker": True}
            apps.append(a)
            st = state[id(a)] = {"seen": set(), "rejected": False, "ending": "", "account": "tracker"}
        st["seen"] |= TRACKER_STAGE[t["stage"]]
        if t["ending"]:
            st["ending"], st["rejected"] = t["ending"], t["ending"] == "rejected"
    by = defaultdict(lambda: {"counts": Counter(), "links": Counter()})
    for st in state.values():
        seen = st["seen"]
        if "offer" in seen:
            seen |= {"final"}
        if seen:
            seen |= {"interview"}
        path = ["Applied"] + [NODE[k] for k in ("interview", "assessment", "final", "offer") if k in seen]
        last = path[-1]
        end_kind = st["ending"] or ("rejected" if st["rejected"] else "no_reply")
        if last == "Offer" and end_kind not in ("withdrew", "open"):
            end = None
        elif end_kind in ("sponsorship", "withdrew", "closed", "open"):
            end = ENDING[end_kind] if last == "Applied" else f"{ENDING[end_kind]} after {last.lower()}"
        elif last == "Applied":
            end = "Rejected, no screen" if end_kind == "rejected" else "No reply yet"
        else:
            end = f"{ENDING[end_kind]} after {last.lower()}"
        for key in ((st["account"], "combined") if st["account"] != "tracker" else ("combined",)):
            b = by[key]
            b["counts"]["applied"] += 1
            for k in seen:
                b["counts"][{"interview": "screen"}.get(k, k)] += 1
            if last == "Applied":
                b["counts"]["rejected" if end_kind == "rejected" else "no_reply" if end_kind == "no_reply" else end_kind] += 1
            for x, y in zip(path, path[1:] + ([end] if end else [])):
                b["links"][(x, y)] += 1
    if stats is not None:
        stats.update(receipts=receipts, reply_only=len(implied), tracker_matched=t_hit, tracker_only=t_new)
    keys = ("applied", "no_reply", "rejected", "screen", "assessment", "final", "offer")
    return {key: {"counts": {k: b["counts"][k] for k in keys},
                  "links": [{"source": x, "target": y, "value": v} for (x, y), v in b["links"].items()]}
            for key, b in by.items()}

