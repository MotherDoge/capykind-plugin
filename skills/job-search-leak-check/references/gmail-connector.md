# Reading job mail with the Gmail connector (Claude, no code on the person's computer)

Use this when the person chats with Claude and has the Gmail connector on. The connector can only
see the account it is signed in to. For a second account, they either switch the connector or run
the Claude Code route on their computer.

## 1. Search

Use the connector's thread search with this query, adding the start date (`after:YYYY/MM/DD`) and
leaving out the Promotions and Social tabs:

```
after:2026/01/01 ("thank you for applying" OR "thanks for applying" OR "received your application" OR "application received" OR "application was submitted" OR "your application" OR "moving forward" OR "move forward" OR "other candidates" OR "not to proceed" OR "pursue other" OR "regret to inform" OR "schedule an interview" OR "phone screen" OR "interview availability" OR "coding challenge" OR "take-home" OR "HackerRank" OR "CodeSignal" OR "online assessment" OR "offer letter") -category:promotions -category:social
```

Page through every result page. On a refresh, set `after:` to the day before the last check's
`checked_on` date, so only new mail is read; the scripts skip any message id they already have.

## 2. Turn each message into one record

Write one JSON object per line to `records.jsonl` in your own working folder (the code sandbox),
never into the chat:

```
{"id": "<message id>", "thread_id": "<thread id>", "account": "<connected address>",
 "date": "YYYY-MM-DD", "sender": "<from address>", "sender_name": "<from display name>",
 "subject": "<subject>", "snippet": "<the short snippet the connector returns>"}
```

- One line per message, not per thread: a thread can hold a receipt and a later rejection.
- Use the snippet the connector gives. Do not open full bodies to fill it in.
- `date` is the message date in the person's time zone, as `YYYY-MM-DD`.
- If the connector says whether a mail came from a mailing list, add `"bulk": true` or `false`.

## 3. Run

```
python3 scripts/leakcheck.py refresh --no-fetch --mail records.jsonl [--tracker tracker.csv]
```

The records file holds subjects and snippets: delete it when the run ends, and never show its
lines to the person or save them anywhere else.
