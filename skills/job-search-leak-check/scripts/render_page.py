#!/usr/bin/env python3
"""Draw the leak check as one self-contained HTML page in the Capykind style.

Usage: python3 render_page.py summary.json --out leak-check.html

summary.json comes from leak_summary.py. The page holds counts and stage names only.
It loads d3 and fonts from public CDNs; the numbers never leave the page.
"""
import argparse, base64, datetime as dt, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"


def nice_date(iso):
    try:
        d = dt.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    return f"{d:%b} {d.day}, {d.year}"


def render(summary, template=None, logo=None):
    sys.path.insert(0, str(HERE))
    from leak_summary import change_line
    template = template if template is not None else (ASSETS / "page-template.html").read_text()
    logo = logo if logo is not None else (ASSETS / "capykind-logo.png").read_bytes()
    links = summary.get("links") or []
    if not links:
        raise ValueError("summary.json has no links; run leak_summary.py first.")
    for l in links:
        if not isinstance(l.get("value"), int) or l["value"] < 0:
            raise ValueError("Every link needs a whole-number value.")
    source = summary.get("source") or "numbers"
    data = {
        "links": [{"source": str(l["source"]), "target": str(l["target"]), "value": l["value"]} for l in links],
        "summary": {k: summary[k] for k in ("counts", "headline", "recommendations", "leak")},
        "source": source,
        "label": f"Your {source}, checked {nice_date(summary.get('checked_on'))}",
        "since": change_line(summary.get("changes")),
        "checkAgain": nice_date(summary.get("check_again")),
    }
    blob = json.dumps(data).replace("</", "<\\/")
    page = template.replace("__DATA__", blob, 1)
    page = page.replace("__LOGO__", "data:image/png;base64," + base64.b64encode(logo).decode(), 1)
    return page


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("summary")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        page = render(json.load(open(a.summary)))
    except ValueError as e:
        sys.exit(str(e))
    pathlib.Path(a.out).write_text(page)
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
