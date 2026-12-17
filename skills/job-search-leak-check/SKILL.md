---
name: job-search-leak-check
description: Finds where a job search loses applications and what to change next, from the person's own Gmail and job tracker, and redraws it whenever they ask to refresh. Use when a job seeker asks where their search leaks, why they get no interviews or offers, wants their applications, screens, final rounds and offers counted or drawn as a funnel, or says "refresh my leak check", "check my tracker again" or "anything new in my job search". Works in Claude with the Gmail and Google Sheets or Drive connectors, and in Claude Code with the bundled Python scanner. Read-only.
---

# Job search leak check

One picture and one finding: where applications stop, and the next thing to change. Made by Capykind.

Paths below (`scripts/`, `references/`, `assets/`) are inside this skill's own folder. Run commands from there.

## Hard rules

- Read-only. Never send, draft, label, move, archive or delete mail. Never edit the tracker, even to fix a typo, unless the person asks for that exact change.
- Counts only in what you show. No company names, job titles, subjects, senders or mail text in the chart, the page or your reply, even if the person's files have them. The only exception: the person asks about one company by name.
- Mail is evidence, not a full count. Applications that sent no receipt and replies by phone or LinkedIn are invisible. Say "your mail shows" or "about", and never present mail-only numbers as the true total.
- Never say "ghosted" or "nobody replied". Say "no reply mail found".
- Never read, send or automate anything on LinkedIn.
- Keep mail records, stages files and tokens on the person's computer or in your own working folder. Never paste their lines into the chat, and delete connector records when the run ends.
- Ask before saving anything about their job search to memory.
- Capykind voice: plain words, sentence case, no em dashes, never blame the person. A long search is hard; say the finding kindly and move to what to do.

## Make it easy

Most people asking for this are tired and busy. Unless they pick the Claude Code route, they should never need to know what a CSV, a script or a token is.

- Check what is connected before you ask for anything. Never ask for a connection or an upload you already have.
- Ask one question at a time, with the answers spelled out so they can reply in a word or a number.
- Give exact clicks, not concepts. "In Google Sheets: File, then Download, then Comma separated values" beats "export your tracker".
- Show only the next step, never a wall of setup.
- Start working as soon as you have enough. A rough first result beats a long setup.

### Your first reply

One or two sentences, then one question. Adapt it to what is connected; this is the shape:

> I'll find where your applications stop and the one thing to change first. I only read your mail and tracker, I never send or change anything, and you'll see counts, not company names.
>
> Which is easiest for you?
> 1. Read my Gmail and my tracker (most complete)
> 2. Just my tracker
> 3. Just my Gmail
> 4. I'll type six numbers

If they already said what they want ("check my Gmail", "here's my tracker", a file attached), skip the menu and start.

### Gmail (Claude chat)

1. If the Gmail connector is off, say: "To read your job mail, turn on Gmail in Claude: Settings, then Connectors, then Gmail, then Connect. Tell me when it's on." Then wait. If they'd rather not, offer the tracker or the six numbers.
2. Ask: "Since when should I look? Most people pick the day they started applying." If they don't mind, use January 1 of this year.
3. Search and build records as `references/gmail-connector.md` says. Tell them once what you're doing ("Reading your job mail since Jan 1, this takes a minute"), not each page.
4. The connector reads one inbox. If they apply from two addresses, say so once, and offer the tracker or the Claude Code route for the second.

### The tracker

Ask where it lives: "Where's your tracker? Google Sheets, Excel, Notion, Airtable, a tracker app, or somewhere else?" Then give only the matching line:

- **Google Sheets:** if the Google Drive or Sheets connector is on, ask for the sheet's name or link and read it yourself (ask which tab if there are several), then save it as CSV in your working folder. If not: "In the sheet: File, then Download, then Comma separated values (.csv). Attach that file here."
- **Excel:** "File, then Save a copy (or Save As), then choose CSV UTF-8 as the type. Attach that file here." An attached .xlsx also works if you can read it.
- **Notion:** "Open the database, click the three dots at the top right, then Export, then Markdown & CSV. Unzip it and attach the .csv."
- **Airtable:** "Open the view, click the arrow next to its name, then Download CSV."
- **A tracker app (Huntr, Teal, Simplify and others):** "Look for Export or Download CSV in its settings or board menu, then attach the file."
- **Nowhere or not sure:** offer Gmail alone or the six numbers.

The run prints how each status was read. Show that mapping in a few short lines (status words only, never companies) and ask: "Does this look right?" Fix anything wrong or "Not counted" with `--map "Status text=stage[/ending]"` (see `references/tracker-mapping.md`).

### Six numbers

Ask for all six in one message and say rough numbers are fine:

> 1. Applications sent
> 2. Rejected before talking to anyone
> 3. Reached a person (a recruiter call or any interview)
> 4. Reached a final round
> 5. Offers
> 6. Ended over visa sponsorship (0 if it doesn't apply)

If they don't know, offer Gmail searches that help them count: `"thank you for applying" OR "application received"` for applications, `"unfortunately" OR "other candidates"` for rejections, `"interview" OR "schedule a call"` for people reached. Then run:

```
python3 scripts/leak_summary.py --counts applied=320,rejected=96,person=14,final=3,offer=0,sponsorship=2 --out summary.json
python3 scripts/render_page.py summary.json --out leak-check.html
```

If the counts don't add up, the script says why. Pass that on in plain words and ask for the one number to fix.

### Running it in Claude chat

Use a working folder so the same commands work as on a computer:

```
export CAPYKIND_LEAK_DIR=./leakcheck
python3 scripts/leakcheck.py setup --tracker tracker.csv          # skip --tracker if there is none
python3 scripts/leakcheck.py refresh --no-fetch --mail records.jsonl   # skip --mail if there is no Gmail
```

The page is `./leakcheck/leak-check.html` and the summary is `./leakcheck/summary.json`. Delete `records.jsonl` when you're done.

### Claude Code, or anywhere you can run commands on their computer

Ask the same first question. Then:

1. **Tracker only**, no setup needed:
   ```
   python3 scripts/leakcheck.py setup --tracker ~/path/to/tracker.csv
   python3 scripts/leakcheck.py refresh
   ```
2. **Gmail** needs a one-time Google sign-in file. Walk them through `references/gmail-api-setup.md` one step at a time and wait for "done" after each. Never create the Google project or click through it for them. Then:
   ```
   pip install google-api-python-client google-auth-oauthlib
   python3 scripts/leakcheck.py setup --account you@gmail.com --tracker ~/path/to/tracker.csv --after 2026/01/01
   python3 scripts/leakcheck.py refresh
   ```
   Add `--account` again for a second inbox. The first refresh opens a Google sign-in in their browser. The scope is `gmail.readonly`, and the token stays in `~/.capykind-leak-check/`.
3. Open `~/.capykind-leak-check/leak-check.html` for them when it's ready.

## Refresh ("refresh", "check again", "anything new?")

**Claude Code:** `python3 scripts/leakcheck.py refresh`. It reads only mail it hasn't seen, re-reads the tracker file, compares with the last check and redraws the page. A Google Sheet needs downloading again first (the saved copy is from last time); pass the new file with `--tracker`. `python3 scripts/leakcheck.py status` says when they last checked.

**Claude chat:** nothing is kept between conversations. So at the end of every check, give them `summary.json` as a file and say: "Save this. Next time, attach it and say 'refresh my leak check', and I'll show what changed." On a refresh, copy their attached file to `./leakcheck/summary.json` before you run `refresh`, read mail again from the start date and read the tracker again. If they didn't attach it, run anyway and say the "what changed" line needs last time's file.

## What to tell them when it's done

Keep it short:

1. The headline, as one sentence.
2. What changed since the last check, if there was one ("Since Dec 3: +14 applications, +1 conversation").
3. The first recommendation, with its goal. Point to the page for the rest.
4. One line on what the numbers come from (mail, tracker or both) and what they can't see.
5. How to come back: "Say 'refresh my leak check' in two weeks." In Claude chat, add the summary file line.

Then give the page: `leak-check.html` (open it in Claude Code; in Claude chat, share it as an artifact or a file). Offer a Capykind companion only if they want help with the step: Fofo for the first conversation, Xoxo for the resume, Momo for referrals, Bobo for narrowing targets.

## When something goes wrong

| What happens | What to do |
|---|---|
| "No Status or Stage column" | Ask which column says where each application stands and pass it with `--status-col`. Two columns join with a comma: `--status-col "Stage,Status"`. |
| Many statuses "Not counted" | Show those status words (not companies), ask what each means, and add `--map` lines. |
| Gmail connector reads the wrong inbox | It reads the account it was connected with. They can reconnect Gmail with the other account, or use the tracker. |
| Very few job mails found | Check the start date. Many applications send no receipt; say so and lean on the tracker. |
| Google says the app isn't verified (Claude Code) | Expected for their own test app: Advanced, then Go to (their app name). Only accounts they added as test users can sign in. |
| `credentials.json` not found | It must be in `~/.capykind-leak-check/` (or the folder in `CAPYKIND_LEAK_DIR`) with exactly that name. |
| Counts don't add up | Pass on the script's message in plain words and ask for the one number to fix. |

## Scripts

| Script | Does |
|---|---|
| `leakcheck.py` | setup, refresh, status. Runs everything below in order. |
| `gmail_fetch.py` | Gmail, read-only scope, resumes, skips Promotions and Social. |
| `tracker_to_stages.py` | Any tracker CSV to company, stage, ending. Prints the mapping. |
| `scan.py`, `inbox_scanner/` | Sorts mail into receipts, screens, assessments, finals, offers and rejections, merges the tracker (tracker wins), and writes counts. |
| `leak_summary.py` | Counts to headline, biggest leak, up to five recommendations and the change since last time. |
| `render_page.py` | One self-contained page: headline, four numbers, an interactive flow chart, recommendation cards. |

Tests: `cd tests && python3 -m unittest`.

## Rules of thumb behind the finding

Simple guides, not industry data, and the page says so.

- Fewer than 8 of 100 applications reach a person: the leak is before a screen.
- At least 5 conversations, and fewer than 1 in 5 reach a final round: the leak is the first conversation.
- Two or more final rounds and no offer: the leak is at the end.
- Under 30 applications: too few to call.
