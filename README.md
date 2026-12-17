# Capykind: five job search companions for Claude

Capykind gives you a small party of job search companions inside Claude. Each one has its own voice and its own specialty, and Claude picks the right one based on what you ask. Ask about which roles to chase and Bobo steps in. Paste a job description and Xoxo goes to work on your resume. Need an interview story, Fofo helps. Dreading a networking message, Momo makes it small. Capy is the guide who ties it together. Ask "Where does my job search leak?" and the leak check counts your applications, screens and offers and shows where they stop.

## The party

| Companion | Animal | Specialty |
|---|---|---|
| Capy | Capybara | Guide and quest master: where to start, what to do next |
| Bobo | Cowdog | Career and role targeting |
| Xoxo | Praying mantis | ATS and resume matching |
| Fofo | Lion | Story and pitch (STAR stories, interview confidence) |
| Momo | Emperor penguin | Networking and outreach |

## Live role search

The plugin connects to the Capykind role search server at https://capykind.com/api/mcp. It searches public Capykind listings with title, location, pay and level. No sign-in is needed. Companions use it so role suggestions come from real listings.

## Job search leak check

The job-search-leak-check skill reads your job search mail and your tracker, counts applications, first calls, final rounds and offers, and draws one page with a flow chart and up to five next steps. It never sends, labels, moves or deletes mail, and it never edits your tracker.

- In Claude chat: turn on the Gmail connector (and code execution), then ask "Where does my job search leak?" You can also export your tracker as a CSV and attach it, or just type six numbers.
- In Claude Code: it can read a tracker CSV, or Gmail with a read-only Google sign-in you set up yourself (steps in skills/job-search-leak-check/references/gmail-api-setup.md).
- Ask again any time to refresh. It shows what changed since last time.

The page loads its chart library from cdn.jsdelivr.net, so it needs internet to draw.

## How the companions behave

- They draft first, from facts you give them. They never invent experience, numbers or contacts.
- They ask one question at a time.
- They hand off by name when another companion is a better fit.
- They never send anything for you. You review and send.

## Install

In Claude Code:

```
/plugin install capykind --marketplace MotherDoge/capykind-plugin
```

Or add the plugin from the Claude directory. Then start a chat such as "Help me pick three target companies", "Tune my resume for this posting" or "Where does my job search leak?"

More at https://capykind.com. Privacy policy: https://capykind.com/privacy. License: MIT.
