#!/usr/bin/env python3
"""Turn any job tracker export (CSV) into the scanner's stages file.

Usage: python3 tracker_to_stages.py TRACKER.csv --out stages.csv
         [--company-col NAME] [--status-col NAME[,NAME2]] [--map "Phone call=screen" ...]

Reads only. Prints how each status was read (status text, stage, ending, row count) so the
person can check it before anything is drawn. Company names are written to the stages file,
which stays on this computer, and are never printed.

Output columns: company,stage,ending (role when the tracker has one).
  stage:  applied | screen | assessment | final | offer
  ending: rejected | no_reply | sponsorship | withdrew | closed | open | (blank)
A row with no company gets a placeholder name, so it counts as its own application.
"""
import argparse, csv, re, sys
from collections import Counter

COMPANY_COLS = ("company", "company name", "employer", "organization", "organisation", "org")
STATUS_COLS = ("status", "stage", "current status", "application status", "outcome", "result",
               "progress", "furthest stage", "last stage")
ROLE_COLS = ("role", "title", "job title", "position", "job")

STAGE_RULES = [  # furthest stage wins, so check from the end of the funnel
    ("offer", r"\boffer|accepted\b"),
    ("final", r"final|on-?site|last round|panel"),
    ("assessment", r"assessment|take-?home|coding (challenge|test)|hackerrank|codesignal|\boa\b|case study|work sample|technical test"),
    ("screen", r"interview|screen|phone|recruiter|call|hiring manager|\bhm\b|technical|conversation|spoke"),
]
ENDING_RULES = [
    ("sponsorship", r"sponsor|visa|h-?1b|work authori[sz]ation"),
    ("withdrew", r"withdr[ae]w|i declined|pulled out|not interested"),
    ("closed", r"closed|filled|cancel+ed|on hold|freeze|no longer (available|open)"),
    ("rejected", r"reject|declin|not (moving|selected|proceed|a fit)|no longer|unsuccessful|turned down|other candidates|\bno\b$"),
    ("no_reply", r"no (reply|response|answer)|ghost|silent|never heard"),
    ("open", r"in progress|pending|waiting|active|scheduled|next round|open"),
]


def pick(header, names, override=""):
    low = [h.strip().lower() for h in header]
    if override:
        out = []
        for want in override.split(","):
            want = want.strip().lower()
            if want not in low:
                sys.exit(f"No column named '{want}'. Columns: {', '.join(header)}")
            out.append(low.index(want))
        return out
    for n in names:
        if n in low:
            return [low.index(n)]
    return []


def read_status(text, overrides=None):
    """Returns (stage, ending) or (None, None) when the text says nothing we can use."""
    s = (text or "").strip().lower()
    if not s:
        return (overrides or {}).get("(blank)", (None, None))
    for k, v in (overrides or {}).items():
        if k == s:
            return v
    stage = next((st for st, rx in STAGE_RULES if re.search(rx, s)), None)
    if stage == "offer" and re.search(r"no offer|offer (declined|rescinded)", s):
        stage = "final" if re.search(r"final|on-?site", s) else "screen"
    ending = next((e for e, rx in ENDING_RULES if re.search(rx, s)), "")
    if stage is None:
        if re.search(r"appl|submit|sent|saved|wishlist|bookmark", s) or ending:
            stage = "applied"
        else:
            return None, None
    if stage == "offer" and ending == "open":
        ending = ""
    return stage, ending


def parse_map(items):
    out = {}
    for it in items or []:
        if "=" not in it:
            sys.exit(f"--map needs 'status text=stage[/ending]', got '{it}'")
        k, v = it.split("=", 1)
        st, _, en = v.strip().lower().partition("/")
        if st not in ("applied", "screen", "assessment", "final", "offer"):
            sys.exit(f"Unknown stage '{st}' in --map")
        out[k.strip().lower()] = (st, en.strip())
    return out


def convert(rows, header, company_cols, status_cols, role_cols, overrides=None):
    out, seen, skipped = [], Counter(), Counter()
    for i, r in enumerate(rows, 1):
        text = " / ".join(r[c].strip() for c in status_cols if c < len(r) and r[c].strip())
        stage, ending = read_status(text, overrides)
        if stage is None:
            skipped[text or "(blank)"] += 1
            continue
        seen[(text, stage, ending)] += 1
        company = next((r[c].strip() for c in company_cols if c < len(r) and r[c].strip()), "") or f"tracker-row-{i}"
        role = next((r[c].strip() for c in role_cols if c < len(r) and r[c].strip()), "")
        out.append({"company": company, "role": role, "stage": stage, "ending": ending})
    return out, seen, skipped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("tracker")
    ap.add_argument("--out", required=True)
    ap.add_argument("--company-col", default="")
    ap.add_argument("--status-col", default="", help="one column, or two joined by a comma (stage,status)")
    ap.add_argument("--map", action="append", help='override one status: "Phone call=screen" or "Ghosted=applied/no_reply"')
    a = ap.parse_args(argv)
    with open(a.tracker, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.reader(f) if any(c.strip() for c in r)]
    if len(rows) < 2:
        sys.exit("That file has no rows under the header.")
    header, body = rows[0], rows[1:]
    sc = pick(header, STATUS_COLS, a.status_col)
    if not sc:
        sys.exit("No status or stage column found. Name it with --status-col. Columns: " + ", ".join(header))
    cc = pick(header, COMPANY_COLS, a.company_col)
    rc = pick(header, ROLE_COLS)
    out, seen, skipped = convert(body, header, cc, sc, rc, parse_map(a.map))
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["company", "role", "stage", "ending"])
        w.writeheader()
        w.writerows(out)
    print(f"Read {len(body)} rows. Status from: {', '.join(header[c] for c in sc)}. "
          f"Company from: {header[cc[0]] if cc else '(none, each row counts on its own)'}.")
    print("How each status was read (status -> stage, ending: rows):")
    for (text, st, en), n in sorted(seen.items(), key=lambda x: -x[1]):
        print(f"  {text or '(blank)'!s:40.40} -> {st}{', ' + en if en else ''}: {n}")
    if skipped:
        print("Not counted, status not understood (fix with --map):")
        for text, n in skipped.most_common():
            print(f"  {text!s:40.40}: {n}")
    print(f"Wrote {len(out)} rows to {a.out}. Keep this file private; it has company names.")


if __name__ == "__main__":
    main()
