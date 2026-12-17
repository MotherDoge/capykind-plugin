"""Keyword and sender rules. Order matters: rejections reuse "thank you for applying"."""
import re

ATS_DOMAINS = (
    "greenhouse-mail.io", "greenhouse.io", "lever.co", "ashbyhq.com", "myworkday.com",
    "smartrecruiters.com", "icims.com", "workable.com", "workablemail.com", "rippling.com",
    "teamtailor-mail.com", "breezy-mail.com", "gem.com", "jobvite.com", "bamboohr.com",
    "successfactors.com", "taleo.net", "getclera.com", "gomry.com", "dover.com",
    "applytojob.com", "jazz.co", "jazzhr.com", "paylocity.com", "adp.com", "ultipro.com",
    "ukg.com", "oraclecloud.com", "recruitee.com", "pinpointhq.com", "applicant-tracking.com",
    "hrmdirect.com", "applicantstack.com", "trinethire.com", "workday.com", "phenompeople.com",
    "avature.net", "eightfold.ai", "modernloop.io", "goodtime.io", "talentpluto.com",
)
GENERIC_LOCALPARTS = ("no-reply", "noreply", "do-not-reply", "donotreply", "notification",
                      "notifications", "jobs", "careers", "talent", "recruiting", "hr", "info",
                      "hello", "news", "team", "support", "marketing", "updates", "alerts")
HIRING_LOCAL = re.compile(r"^(?:careers?|jobs?|talent|recruit\w*|hiring|hr|people|ta|candidates?|"
                          r"applicants?|applications?|workday\w*|staffing)\b", re.I)
HIRING_SUBDOMAIN = re.compile(r"(?:^|\.)(?:careers?|jobs|talent|recruiting|hire|hiring)\.", re.I)
HIRING_NAME = re.compile(r"recruit|talent|hiring|careers|people team|people ops", re.I)

# Organisation names (from the sender's domain) that are never the employer:
# personal mail providers, newsletters, banks, platforms and job boards.
NOT_EMPLOYER = {
    "gmail", "googlemail", "yahoo", "ymail", "outlook", "hotmail", "live", "msn", "icloud", "me",
    "mac", "aol", "proton", "protonmail", "pm", "zoho", "gmx", "yandex", "fastmail", "hey", "mail",
    "github", "gitlab", "sofi", "ccsend", "constantcontact", "mailchimp", "mcsv", "list-manage",
    "sendgrid", "mailgun", "hubspot", "hubspotemail", "hs-email", "klaviyo", "substack", "beehiiv",
    "convertkit", "mailerlite", "livemint", "hindustantimes", "wsj", "nytimes", "aicollective",
    "jobgether", "linkedin", "indeed", "ziprecruiter", "glassdoor", "wellfound", "builtin", "dice",
    "monster", "otta", "welcometothejungle", "calendly", "zoom", "eventbrite", "meetup",
    "skilluponline", "mygreatlearning", "coursera", "udemy", "shrm", "medium", "quora", "reddit",
    "bulletproofyourcareer", "thefwgengage", "searchengineland", "thirddoormedia", "seafoodexpo",
    "seafoodsource", "manhattanprep", "letsremotivate", "founderinstitute", "execthread",
    "fortefoundation", "liveprairieshores", "onefireflycareers", "ana-email", "talentpluto",
}
NOISE_DOMAINS = ("userinterviews.com", "ahrefs.com", "glassdoor.com", "substack.com",
                 "beehiiv.com", "chase.com", "cursor.com", "linkedin.com", "indeed.com",
                 "ziprecruiter.com", "medium.com", "sofi.com", "ccsend.com", "livemint.com",
                 "hindustantimes.com", "wsj.com", "shrm.org", "amex.com", "americanexpress.com",
                 "capitalone.com", "discover.com", "wellsfargo.com", "bankofamerica.com",
                 "citi.com", "affirm.com", "klarna.com", "robinhood.com", "coinbase.com",
                 "bulletproofyourcareer.com", "liveprairieshores.com", "manhattanprep.com",
                 "skilluponline.com", "mygreatlearning.com", "jobgether.com", "aicollective.com")
NOISE_WORDS = re.compile(
    r"\b(fellowship|accelerator|techstars|z fellows|hf0|cohort|batch|conference|summit|"
    r"ticket|credit card|card application|trial|newsletter|digest|webinar|scholarship|"
    r"speaker|grant|loan|mortgage|refinanc\w*|apartment|lease|leasing|tenant|rent(?:al)?|"
    r"admissions?|enroll(?:ment)?|bootcamp|masterclass|unsubscribe|% off|"
    r"subscription|membership|podcast|episode|gmat|gre)\b", re.I)
PROGRAM_WORDS = re.compile(
    r"\b(fellowship|accelerator|techstars|z fellows|hf0|cohort|batch|scholarship|admissions?|"
    r"enroll(?:ment)?|bootcamp|masterclass|gmat|gre)\b", re.I)
JOB_CONTEXT = re.compile(r"\b(role|position|application|applied|apply|interview|resume|cv|"
                         r"candidate|opportunity|hiring|recruit\w*|job|offer|portfolio)\b", re.I)

REJECT_STRONG = re.compile(
    r"not (?:be )?(?:moving|move) forward|move forward with other|other candidates|"
    r"not to proceed|not be further consider|pursue other|regret to inform|"
    r"not (?:been )?selected|not an ideal fit|isn.t an ideal fit|no longer under consideration|"
    r"decided not to|will not be (?:moving|proceeding|advancing)|unable to offer|"
    r"not able to offer|qualifications were|position has been filled|role has been filled|"
    r"we have decided to (?:go|move) (?:in )?(?:a different|another)|unfortunately", re.I)
REJECT_WEAK = re.compile(
    r"after careful(?:ly)? (?:consideration|review(?:ing)?)|decided not\b|many qualified applicants|overwhelming response|"
    r"highly competitive|application update|update on your application|update from", re.I)
INTERVIEW = re.compile(
    r"schedule (?:an |a )?(?:interview|call|chat|time)|phone screen|interview availability|"
    r"next round|book a time|calendly|invite you to (?:interview|chat|speak)|"
    r"move you forward|moving you forward|recruiter call|hiring manager (?:call|chat)", re.I)
FINAL = re.compile(r"final (?:round|interview|stage)|onsite|on-site interview|panel interview|"
                   r"meet the team|superday", re.I)
ASSESSMENT = re.compile(
    r"coding challenge|take[- ]home (?:assignment|exercise|project|challenge|test|task|assessment)|"
    r"hackerrank|codesignal|online assessment|complete (?:the|an|this) assessment|"
    r"skills assessment|codility|testgorilla|case study (?:assignment|exercise)", re.I)
APPLIED = re.compile(
    r"thank(?:s| you) (?:so much )?for (?:applying|your application|submitting your application)|"
    r"received your application|application (?:has been |was )?(?:received|submitted)|"
    r"application confirmation|we have received your application|"
    r"thank you for (?:taking the time to apply|your interest in)", re.I)
VERIFY = re.compile(r"verify (?:my|your) application|complete your application|one more step", re.I)
OFFER = re.compile(r"\boffer letter\b|pleased to offer|extend (?:you )?an offer", re.I)
