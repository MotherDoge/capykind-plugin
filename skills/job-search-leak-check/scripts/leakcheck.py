#!/usr/bin/env python3
"""One command to set up and refresh a job search leak check. Reads only.

  python3 leakcheck.py setup --account you@gmail.com [--account other@gmail.com]
                             [--tracker ~/Downloads/tracker.csv] [--after 2026/01/01] [--self mybiz.com]
  python3 leakcheck.py refresh [--no-fetch] [--mail records.jsonl] [--tracker new-export.csv]
  python3 leakcheck.py status

Everything lives in one private folder on this computer (default ~/.capykind-leak-check,
or $CAPYKIND_LEAK_DIR). refresh fetches only mail it has not seen, re-reads the tracker,
rescans, and redraws leak-check.html with what changed since the last check.
Nothing is sent anywhere, and mail and trackers are never changed.
"""
import argparse, json, os, pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import leak_summary, render_page, tracker_to_stages  # noqa: E402
from inbox_scanner import classify  # noqa: E402
from inbox_scanner.classify import to_event  # noqa: E402
from inbox_scanner.audit import audit, report, funnel, read_tracker  # noqa: E402


def home():
    d = pathlib.Path(os.environ.get("CAPYKIND_LEAK_DIR", "~/.capykind-leak-check")).expanduser()
    (d / "mail").mkdir(parents=True, exist_ok=True)
    (d / "history").mkdir(exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def load_cfg(d):
    p = d / "config.json"
    return json.loads(p.read_text()) if p.exists() else {"accounts": [], "after": "2026/01/01"}


def save_cfg(d, cfg):
    (d / "config.json").write_text(json.dumps(cfg, indent=1))


def merge_records(src, dest):
    """Add records from src to dest, skipping ids dest already has. Returns how many were new."""
    seen = set()
    if dest.exists():
        for line in dest.read_text().splitlines():
            if line.strip():
                seen.add(json.loads(line)["id"])
    new = 0
    with open(dest, "a") as out:
        for line in open(src):
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("id") and r["id"] not in seen:
                seen.add(r["id"])
                out.write(json.dumps(r) + "\n")
                new += 1
    return new


def fetch(d, cfg):
    for acct in cfg.get("accounts", []):
        out = d / "mail" / f"{acct}.jsonl"
        cmd = [sys.executable, str(HERE / "gmail_fetch.py"), "--account", acct, "--after", cfg.get("after", "2026/01/01"), "--out", str(out)]
        print(f"Checking new mail for {acct}...", flush=True)
        r = subprocess.run(cmd, cwd=str(d))
        if r.returncode:
            sys.exit(f"Mail fetch for {acct} stopped. Run refresh again to pick up where it left off, or use --no-fetch.")


def scan(d, cfg):
    classify.SELF_DOMAINS.update(x.strip().lower() for x in cfg.get("self", "").split(",") if x.strip())
    events = []
    for p in sorted((d / "mail").glob("*.jsonl")):
        for line in open(p):
            if line.strip():
                events.append(to_event(json.loads(line)))
    stages = d / "stages.csv"
    tracker = read_tracker(str(stages)) if stages.exists() else None
    if not events and not tracker:
        sys.exit("Nothing to check yet. Add a Gmail account with setup, pass --mail, or give a tracker.")
    res = audit(events)
    stats = {}
    inboxes = funnel(events, res["apps"], tracker, stats)
    out = d / "out"
    out.mkdir(exist_ok=True)
    (out / "events.json").write_text(json.dumps(events, indent=1))
    (out / "report.md").write_text(report(events, res, "", stats))
    note = "Aggregate counts only." + (" Your tracker's stages win over mail for the companies it lists." if tracker else "")
    (out / "sankey.json").write_text(json.dumps({"note": note, "sources": stats, "inboxes": inboxes}, indent=1))
    kind = "mail and tracker" if events and tracker else "tracker" if tracker else "mail"
    return out / "sankey.json", kind, stats


def cmd_setup(a, d):
    cfg = load_cfg(d)
    for acct in a.account or []:
        if acct not in cfg["accounts"]:
            cfg["accounts"].append(acct)
    for k in ("after", "self", "status_col", "company_col"):
        if getattr(a, k):
            cfg[k] = getattr(a, k)
    if a.tracker:
        cfg["tracker"] = str(pathlib.Path(a.tracker).expanduser().resolve())
    if a.map:
        cfg["maps"] = a.map
    save_cfg(d, cfg)
    print(f"Saved settings in {d / 'config.json'}")
    print(f"  Gmail accounts: {', '.join(cfg['accounts']) or 'none (use --mail with refresh)'}")
    print(f"  Tracker: {cfg.get('tracker') or 'none'}")
    print(f"  Mail from: {cfg['after']}")


def cmd_refresh(a, d):
    cfg = load_cfg(d)
    if a.tracker:
        cfg["tracker"] = str(pathlib.Path(a.tracker).expanduser().resolve())
        save_cfg(d, cfg)
    if a.mail:
        for m in a.mail:
            n = merge_records(pathlib.Path(m), d / "mail" / "connector.jsonl")
            print(f"Added {n} new mails from {pathlib.Path(m).name}.")
    if not a.no_fetch and cfg.get("accounts"):
        fetch(d, cfg)
    if cfg.get("tracker"):
        args = [cfg["tracker"], "--out", str(d / "stages.csv")]
        if cfg.get("status_col"):
            args += ["--status-col", cfg["status_col"]]
        if cfg.get("company_col"):
            args += ["--company-col", cfg["company_col"]]
        for m in cfg.get("maps", []):
            args += ["--map", m]
        tracker_to_stages.main(args)
    sankey, kind, stats = scan(d, cfg)
    prev = d / "summary.json"
    previous = json.loads(prev.read_text()) if prev.exists() else None
    if previous:
        shutil.copy(prev, d / "history" / f"summary-{previous.get('checked_on', 'old')}.json")
    args = ["--sankey", str(sankey), "--out", str(prev), "--source", kind]
    if previous:
        args += ["--previous", str(d / "history" / f"summary-{previous.get('checked_on', 'old')}.json")]
    leak_summary.main(args)
    render_page.main([str(prev), "--out", str(d / "leak-check.html")])
    print(f"Sources: {stats}")


def cmd_status(a, d):
    cfg = load_cfg(d)
    p = d / "summary.json"
    print(f"Folder: {d}")
    print(f"Gmail accounts: {', '.join(cfg.get('accounts', [])) or 'none'}; tracker: {cfg.get('tracker') or 'none'}")
    if not p.exists():
        print("No check yet. Run: python3 leakcheck.py refresh")
        return
    s = json.loads(p.read_text())
    print(f"Last check {s['checked_on']} ({s['source']}): {s['headline']['title']}")
    print(f"Check again on {s['check_again']}. Page: {d / 'leak-check.html'}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--account", action="append")
    s.add_argument("--tracker", default="")
    s.add_argument("--after", default="")
    s.add_argument("--self", default="")
    s.add_argument("--status-col", dest="status_col", default="")
    s.add_argument("--company-col", dest="company_col", default="")
    s.add_argument("--map", action="append")
    r = sub.add_parser("refresh")
    r.add_argument("--no-fetch", action="store_true")
    r.add_argument("--mail", action="append", help="records .jsonl, e.g. built from the Gmail connector")
    r.add_argument("--tracker", default="")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    d = home()
    {"setup": cmd_setup, "refresh": cmd_refresh, "status": cmd_status}[a.cmd](a, d)


if __name__ == "__main__":
    main()
