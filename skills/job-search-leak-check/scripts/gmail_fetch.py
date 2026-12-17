#!/usr/bin/env python3
"""Pull job-mail metadata from one Gmail account, on your own computer.

Read-only by design: it asks Google only for the gmail.readonly scope, so it
cannot send, label, move or delete mail. It saves sender, subject, date and
Gmail's short snippet, never full bodies. The token stays on your machine.

  pip install google-api-python-client google-auth-oauthlib
  python3 gmail_fetch.py --account you@gmail.com --after 2026/01/01 --out you.jsonl
Needs credentials.json (an OAuth "Desktop app" client from your own Google Cloud project).

It first lists the matching message ids, then fetches their headers in small paced
batches, printing "fetched X of Y" as it goes. Rate-limit errors are retried with
back-off, and the batch size shrinks after one. If --out already exists, it resumes:
ids already saved are skipped and new ones are appended (use --fresh to start over).
By default it skips Gmail's Promotions and Social tabs (--all-categories to keep them).
It also records whether a mail came from a mailing list (bulk: true/false), never the
list's links.
"""
import argparse, json, os, re, sys, time
from email.utils import parseaddr, parsedate_to_datetime

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
QUERY = ('("thank you for applying" OR "thanks for applying" OR "received your application" OR '
         '"application received" OR "application was submitted" OR "your application" OR '
         '"moving forward" OR "move forward" OR "other candidates" OR "not to proceed" OR '
         '"pursue other" OR "regret to inform" OR "schedule an interview" OR "phone screen" OR '
         '"interview availability" OR "coding challenge" OR "take-home" OR "HackerRank" OR '
         '"CodeSignal" OR "online assessment" OR "offer letter")')
BATCH = 20
PAUSE = 1.0
RETRY_STATUS = {403, 429, 500, 502, 503, 504}
MAX_TRIES = 8
HEADERS = ["From", "Subject", "Date", "List-Unsubscribe", "List-Id", "Precedence"]
SKIP_TABS = " -category:promotions -category:social"


def service(account):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    tok = f"token-{re.sub(r'[^a-z0-9]', '_', account.lower())}.json"
    creds = Credentials.from_authorized_user_file(tok, SCOPES) if os.path.exists(tok) else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            creds = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES).run_local_server(port=0, login_hint=account)
        open(tok, "w").write(creds.to_json())
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def progress(done, total, stream=sys.stderr, label="fetched"):
    stream.write(f"\r{label} {done} of {total} ")
    stream.flush()


def list_ids(msgs, q, limit, stream=sys.stderr):
    """Page through the search and return up to `limit` message ids."""
    ids, token = [], None
    while len(ids) < limit:
        page = msgs.list(userId="me", q=q, maxResults=500, pageToken=token).execute()
        ids += [m["id"] for m in page.get("messages", [])]
        progress(len(ids), "?", stream, label="listed")
        token = page.get("nextPageToken")
        if not token:
            break
    stream.write("\n")
    return ids[:limit]


def to_record(msg, account):
    h = {x["name"]: x["value"] for x in msg.get("payload", {}).get("headers", [])}
    name, addr = parseaddr(h.get("From", ""))
    try:
        dt = parsedate_to_datetime(h.get("Date", "")).date().isoformat()
    except Exception:
        dt = ""
    bulk = bool(h.get("List-Unsubscribe") or h.get("List-Id")) or \
        h.get("Precedence", "").strip().lower() in ("bulk", "list", "junk")
    cats = [l[9:].lower() for l in msg.get("labelIds", []) if l.startswith("CATEGORY_")]
    return {"id": msg["id"], "thread_id": msg.get("threadId", msg["id"]), "account": account,
            "date": dt, "sender": addr, "sender_name": name,
            "subject": h.get("Subject", ""), "snippet": msg.get("snippet", ""),
            "bulk": bulk, "category": cats[0] if cats else ""}


def _status(exc):
    resp = getattr(exc, "resp", None)
    try:
        return int(getattr(resp, "status", 0) or 0)
    except (TypeError, ValueError):
        return 0


def fetch_all(svc, ids, on_record, batch_size=BATCH, sleep=time.sleep, stream=sys.stderr,
              pause=PAUSE, done=0, total=None):
    """Fetch headers for `ids` in paced batch requests; retry rate-limited ones with
    back-off and a smaller batch. Returns the ids that still failed after MAX_TRIES."""
    msgs = svc.users().messages()
    total = total if total is not None else len(ids) + done
    pending, tries = list(ids), 0
    while pending and tries < MAX_TRIES:
        retry = []
        for i in range(0, len(pending), batch_size):
            chunk = pending[i:i + batch_size]

            def cb(request_id, response, exception):
                nonlocal done
                if exception is not None:
                    if _status(exception) in RETRY_STATUS:
                        retry.append(request_id)
                    else:
                        stream.write(f"\nskipped {request_id}: {exception}\n")
                    return
                on_record(response)
                done += 1

            batch = svc.new_batch_http_request(callback=cb)
            for mid in chunk:
                batch.add(msgs.get(userId="me", id=mid, format="metadata",
                                   metadataHeaders=HEADERS), request_id=mid)
            batch.execute()
            progress(done, total, stream)
            if pause and i + batch_size < len(pending):
                sleep(pause)
        pending = retry
        if pending:
            tries += 1
            batch_size = max(5, batch_size // 2)
            if tries < MAX_TRIES:
                wait = min(2 ** (tries + 1), 120)
                stream.write(f"\nGoogle asked us to slow down on {len(pending)}; waiting {wait}s, batches of {batch_size}\n")
                sleep(wait)
    stream.write("\n")
    return pending


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", required=True)
    ap.add_argument("--after", default="2026/01/01")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max", type=int, default=5000)
    ap.add_argument("--fresh", action="store_true", help="overwrite --out instead of resuming")
    ap.add_argument("--all-categories", action="store_true", help="include Promotions and Social tabs")
    ap.add_argument("--batch", type=int, default=BATCH)
    ap.add_argument("--pause", type=float, default=PAUSE, help="seconds between batches")
    a = ap.parse_args()
    have = set() if a.fresh else saved_ids(a.out)
    if have:
        print(f"resuming: {len(have)} already saved in {a.out}", file=sys.stderr)
    svc = service(a.account)
    q = f"after:{a.after} {QUERY}" + ("" if a.all_categories else SKIP_TABS)
    ids = list_ids(svc.users().messages(), q, a.max)
    todo = [i for i in ids if i not in have]
    n = 0
    with open(a.out, "w" if a.fresh else "a") as f:
        def write(msg):
            nonlocal n
            f.write(json.dumps(to_record(msg, a.account)) + "\n")
            f.flush()
            n += 1
        failed = fetch_all(svc, todo, write, batch_size=a.batch, pause=a.pause,
                           done=len(ids) - len(todo), total=len(ids))
    print(f"saved {n} new ({len(ids) - len(failed)} of {len(ids)} in {a.out})"
          + (f"; {len(failed)} still waiting, run the same command again to resume" if failed else ""))


def saved_ids(path):
    """Ids already in an earlier output file, so a rerun can resume."""
    if not os.path.exists(path):
        return set()
    ids = set()
    for line in open(path):
        try:
            ids.add(json.loads(line)["id"])
        except (ValueError, KeyError):
            pass
    return ids


if __name__ == "__main__":
    main()
