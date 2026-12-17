#!/usr/bin/env python3
"""Usage: python3 scan.py records.jsonl [more.jsonl ...] --out DIR [--tracker stages.csv]
   or: python3 scan.py --events out/events.json --out DIR [--tracker stages.csv]
--events reuses an earlier run's events (no refetch, no mail text needed).
--tracker adds your own stages (company,stage,ending), which win over mail.
Each line: {"id","thread_id","account","date","sender","sender_name","subject","snippet"}.
Writes DIR/events.json (no subjects or snippets), DIR/report.md and DIR/sankey.json
(aggregate counts only). Reads only."""
import argparse, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from inbox_scanner import classify
from inbox_scanner.classify import to_event
from inbox_scanner.audit import audit, report, funnel, read_tracker

ap = argparse.ArgumentParser()
ap.add_argument("inputs", nargs="*")
ap.add_argument("--events", default="", help="reuse an earlier events.json instead of raw mail")
ap.add_argument("--tracker", default="", help="CSV: company,stage,ending (role optional)")
ap.add_argument("--out", default="out")
ap.add_argument("--scope", default="")
ap.add_argument("--self", default="", help="your own domains, comma-separated, e.g. mybiz.com")
a = ap.parse_args()
classify.SELF_DOMAINS.update(d.strip().lower() for d in a.self.split(",") if d.strip())
events = []
if a.events:
    for e in json.load(open(a.events)):
        for k in ("verdict", "statuses", "match", "candidates"):
            e.pop(k, None)
        events.append(e)
for p in a.inputs:
    for line in open(p):
        if line.strip():
            events.append(to_event(json.loads(line)))
if not events:
    ap.error("give raw .jsonl files or --events")
tracker = read_tracker(a.tracker) if a.tracker else None
res = audit(events)
out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
stats = {}
inboxes = funnel(events, res["apps"], tracker, stats)
(out / "events.json").write_text(json.dumps(events, indent=1))
(out / "report.md").write_text(report(events, res, a.scope, stats))
note = ("Aggregate counts only, inferred from mail. Each reply is credited to the latest application at that "
        "company; a reply with no receipt counts as its own application. Applications whose company is unknown count as no reply.")
if tracker:
    note += " Your tracker's stages and endings win over mail for the companies it lists."
(out / "sankey.json").write_text(json.dumps({"note": note, "sources": stats, "inboxes": inboxes}, indent=1))
print((out / "report.md").read_text())
