#!/usr/bin/env python3
"""Find where a job search leaks, and what to change next.

Usage: python3 leak_summary.py --sankey out/sankey.json [--inbox combined] --out summary.json
                 [--previous old-summary.json] [--source "mail and tracker"]
   or: python3 leak_summary.py --counts applied=320,rejected=96,person=14,final=3,offer=0,sponsorship=2 --out summary.json

Counts only: no company names, titles, subjects or mail text go in or come out.
The rules are rules of thumb, not industry data.
"""
import argparse, datetime as dt, json, sys

STAGES = ["Applied", "Screen or interview", "Assessment", "Final round", "Offer"]
KEYS = ["applied", "rejected", "person", "final", "offer", "sponsorship"]
LABEL = {"applied": "Applications sent", "rejected": "Rejected before talking to anyone",
         "person": "Reached a person", "final": "Reached a final round", "offer": "Offers",
         "sponsorship": "Ended over visa sponsorship"}


def pct(n, d):
    return int((100 * n / d) + 0.5) if d > 0 else 0


def fmt(n):
    return f"{n:,}"


def counts_from_links(links):
    c = dict.fromkeys(KEYS, 0)
    c["assessment"] = c["no_reply"] = 0
    for l in links:
        s, t, v = str(l["source"]), str(l["target"]), int(l.get("value") or 0)
        if s == "Applied":
            c["applied"] += v
            if t in STAGES:
                c["person"] += v
            elif t.lower().startswith("rejected"):
                c["rejected"] += v
            elif t.lower().startswith("no reply"):
                c["no_reply"] += v
        if t == "Final round":
            c["final"] += v
        if t == "Offer":
            c["offer"] += v
        if t == "Assessment":
            c["assessment"] += v
        if "sponsorship" in t.lower() and s in ("Screen or interview", "Assessment"):
            c["sponsorship"] += v
    return c


def links_from_counts(c):
    """Counts typed by hand become a simple flow for the chart."""
    links = []
    add = lambda s, t, v: v > 0 and links.append({"source": s, "target": t, "value": v})
    add("Applied", "Rejected, no screen", c["rejected"])
    add("Applied", "No reply yet", c["applied"] - c["rejected"] - c["person"])
    add("Applied", "Screen or interview", c["person"])
    add("Screen or interview", "Ended over sponsorship after screen or interview", c["sponsorship"])
    add("Screen or interview", "Stopped after screen or interview", c["person"] - c["final"] - c["sponsorship"])
    add("Screen or interview", "Final round", c["final"])
    add("Final round", "Stopped after final round", c["final"] - c["offer"])
    add("Final round", "Offer", c["offer"])
    return links


def validate(c):
    for k in KEYS:
        v = c.get(k)
        if not isinstance(v, int) or v < 0:
            return f"{LABEL[k]} needs a whole number, 0 or more."
    if c["applied"] < 1:
        return "Add how many applications were sent."
    if c["rejected"] + c["person"] > c["applied"]:
        return "Rejections and people reached add up to more than the applications sent."
    if c["final"] > c["person"]:
        return "Final rounds can be at most the number of times a person was reached."
    if c["offer"] > c["final"]:
        return "Offers can be at most the number of final rounds."
    if c["sponsorship"] > c["person"] - c["final"]:
        return "Sponsorship endings can be at most the people reached who did not get to a final round."
    return ""


def biggest_leak(c):
    if pct(c["person"], c["applied"]) < 8:
        return "reach"
    if c["person"] >= 5 and pct(c["final"], c["person"]) < 20:
        return "interview"
    if c["final"] >= 2 and c["offer"] == 0:
        return "final"
    return "none"


def headline(c):
    leak = biggest_leak(c)
    stopped = c["applied"] - c["person"]
    if leak == "reach":
        return {"title": f"{pct(stopped, c['applied'])}% of your applications stop before anyone talks to you",
                "lede": f"{fmt(stopped)} of {fmt(c['applied'])} got a rejection or no reply before a screen. That first step is where a change moves the most."}
    if leak == "interview":
        return {"title": "Most of your conversations stop before a final round",
                "lede": f"You reached a person {fmt(c['person'])} times and got to {fmt(c['final'])} final {'round' if c['final'] == 1 else 'rounds'}. The first conversation is the step to work on."}
    if leak == "final":
        return {"title": "You reach final rounds. Offers are the gap",
                "lede": f"{fmt(c['final'])} final rounds and no offer yet. Small changes at the end of the process count most now."}
    if c["applied"] < 30:
        return {"title": "Too few applications to see a leak yet",
                "lede": "With fewer than 30 applications, one reply changes every percentage. Keep going and check again."}
    if c["offer"] == 0:
        return {"title": "No single step stands out yet",
                "lede": "Each step is close to the rules of thumb below. Keep your volume steady and check again in two weeks."}
    return {"title": "Your search is moving at every step",
            "lede": "No single step stands out. Keep your volume steady and check again in two weeks."}


def recommendations(c):
    leak = biggest_leak(c)
    no_reply = c["applied"] - c["rejected"] - c["person"]
    out = []
    def add(r):
        if not any(x["id"] == r["id"] for x in out):
            out.append(r)
    reach = {"id": "reach", "title": "Get more applications in front of a person",
             "text": "Send fewer, tailored applications, and ask someone at each company to pass yours along.",
             "goal": "More than 5 conversations per 100 applications."}
    interview = {"id": "interview", "title": "Practice the first conversation",
                 "text": "Write three short stories with a number in each, and say them out loud before every screen.",
                 "goal": "1 in 5 conversations leads to a final round."}
    final = {"id": "final", "title": "Close out your final rounds",
             "text": "Ask for feedback where it ended, and ask for a clear yes or no where it is still open.",
             "goal": "One written reason you can act on."}
    if leak == "reach": add(reach)
    if leak == "interview": add(interview)
    if leak == "final": add(final)
    if no_reply > c["applied"] / 2:
        add({"id": "follow", "title": "Follow up once",
             "text": "A week after you apply, send one short note to the recruiter or hiring manager.",
             "goal": "A reply to 1 in 10 follow-ups."})
    if c["sponsorship"] > 0:
        add({"id": "visa", "title": "Ask about sponsorship before you apply",
             "text": f"{fmt(c['sponsorship'])} of your conversations ended over sponsorship. Check the posting or ask the recruiter first.",
             "goal": "No more conversations end over sponsorship."})
    if c["person"] >= 5 and pct(c["final"], c["person"]) < 20: add(interview)
    if c["final"] >= 1 and c["offer"] < c["final"]: add(final)
    add({"id": "track", "title": "Check again in two weeks",
         "text": "Refresh on the same day each week, so you can see whether a change worked.",
         "goal": "Compare each step in two weeks."})
    return out[:5]


def changes(c, prev):
    if not prev:
        return None
    p = prev.get("counts", {})
    d = {k: c[k] - int(p.get(k, 0)) for k in ("applied", "person", "final", "offer")}
    return {"since": prev.get("checked_on", ""), "delta": d,
            "leak_before": prev.get("leak", ""), "leak_now": biggest_leak(c)}


def summarize(c, source="", previous=None, today=None, extra=None):
    err = validate(c)
    if err:
        raise ValueError(err)
    today = today or dt.date.today()
    return {"checked_on": today.isoformat(), "check_again": (today + dt.timedelta(days=14)).isoformat(),
            "source": source, "counts": {k: c[k] for k in KEYS}, "extra": extra or {},
            "leak": biggest_leak(c), "headline": headline(c), "recommendations": recommendations(c),
            "changes": changes(c, previous)}


def change_line(ch):
    if not ch:
        return ""
    words = {"applied": ("application", "applications"), "person": ("conversation", "conversations"),
             "final": ("final round", "final rounds"), "offer": ("offer", "offers")}
    parts = [f"{'+' if v > 0 else ''}{v} {words[k][abs(v) != 1]}" for k, v in ch["delta"].items() if v]
    try:
        d = dt.date.fromisoformat(ch["since"])
        when = f"Since {d:%b} {d.day}"
    except (TypeError, ValueError):
        when = "Since your last check"
    return f"{when}: " + (", ".join(parts) if parts else "no change in any step") + "."


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sankey")
    g.add_argument("--counts", help="applied=N,rejected=N,person=N,final=N,offer=N,sponsorship=N")
    ap.add_argument("--inbox", default="combined")
    ap.add_argument("--previous", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.sankey:
        data = json.load(open(a.sankey))
        box = (data.get("inboxes") or {}).get(a.inbox)
        if not box or not box.get("links"):
            sys.exit(f"No '{a.inbox}' funnel with links in {a.sankey}.")
        c = counts_from_links(box["links"])
        source = a.source or ("mail and tracker" if "tracker" in str(data.get("note", "")).lower() else "mail only")
        links = box["links"]
    else:
        try:
            c = {k: 0 for k in KEYS}
            for part in a.counts.split(","):
                k, v = part.split("=")
                if k.strip() not in KEYS:
                    sys.exit(f"Unknown count '{k}'. Use: {', '.join(KEYS)}")
                c[k.strip()] = int(v)
        except ValueError:
            sys.exit("Counts look like applied=320,rejected=96,person=14,final=3,offer=0,sponsorship=2")
        source, links = a.source or "typed counts", None
    prev = json.load(open(a.previous)) if a.previous else None
    extra = {k: c[k] for k in ("assessment", "no_reply") if k in c}
    try:
        s = summarize({k: c[k] for k in KEYS}, source, prev, extra=extra)
    except ValueError as e:
        sys.exit(str(e))
    s["links"] = links or links_from_counts(s["counts"])
    json.dump(s, open(a.out, "w"), indent=1)
    print(s["headline"]["title"])
    print(s["headline"]["lede"])
    if s["changes"]:
        print(change_line(s["changes"]))
    for i, r in enumerate(s["recommendations"], 1):
        print(f"{i}. {r['title']}: {r['text']} Goal: {r['goal']}")


if __name__ == "__main__":
    main()
