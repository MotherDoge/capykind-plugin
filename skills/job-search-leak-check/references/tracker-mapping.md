# How tracker statuses are read

`tracker_to_stages.py` looks for a status column (status, stage, current status, application
status, outcome, result, progress, furthest stage, last stage) and a company column (company,
company name, employer, organization, org). Name others with `--status-col` and `--company-col`.
Two columns can be joined: `--status-col "Stage,Outcome"`.

The furthest stage in the text wins, then an ending is read from the same text:

| Status says | Stage | Ending |
|---|---|---|
| Applied, Submitted, Sent | applied | (none, counts as no reply yet) |
| Phone screen, Recruiter call, Interview, Hiring manager | screen | |
| Take-home, Coding challenge, Assessment, OA, Case study | assessment | |
| Final round, Onsite, Panel | final | |
| Offer, Accepted | offer | |
| Rejected, Declined, Not selected, Unsuccessful | (stage in the text, else applied) | rejected |
| Sponsorship, Visa, H-1B | (stage in the text, else applied) | sponsorship |
| Withdrew, Pulled out | | withdrew |
| Closed, Filled, On hold | | closed |
| No reply, No response | | no_reply |
| In progress, Pending, Scheduled | | open |

"Rejected after phone screen" becomes screen + rejected. "No offer" never counts as an offer.

Anything else is listed as "Not counted" with its row count. Fix it with `--map`, for example
`--map "Spoke with Sam=screen"`, `--map "Ghosted=applied/no_reply"` or `--map "(blank)=applied"`.
Save maps with `leakcheck.py setup --map ...` so every refresh uses them.

Show the person the printed mapping in one short list and let them correct it before drawing.
Never print company names; the stages file keeps them on the person's computer only.
