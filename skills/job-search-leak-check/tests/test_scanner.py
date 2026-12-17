import json, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(ROOT))
from inbox_scanner.classify import classify, to_event, extract_company, extract_role, is_ats
from inbox_scanner.audit import audit, report, role_match, funnel, read_tracker


def rec(subject, snippet, sender="no-reply@ashbyhq.com", name="", date="2026-12-01", id_=None, account="a@x.com"):
    return {"id": id_ or f"{subject}{date}", "account": account, "date": date, "sender": sender,
            "sender_name": name, "subject": subject, "snippet": snippet}


class Classify(unittest.TestCase):
    def ev(self, *a, **k):
        return classify(rec(*a, **k))[0]

    def test_receipt(self):
        self.assertEqual(self.ev("Thank you for applying to Acme!", "We have received your application"), "applied")

    def test_rejection_beats_thank_you(self):
        self.assertEqual(self.ev("Acme Application Update", "Thank you for applying. We've decided to move forward with other candidates."), "rejected")

    def test_cut_off_rejection_is_only_probable(self):
        self.assertEqual(self.ev("Update from Acme", "Thank you for your interest. After careful consideration, we"), "probable_rejected")

    def test_reviewing_receipt_not_rejection(self):
        self.assertEqual(self.ev("Acme - Application Update", "Thanks for applying. We will review your application"), "applied")

    def test_interview(self):
        self.assertEqual(self.ev("Next steps", "We'd love to schedule a phone screen with you", sender="jane@acme.com"), "interview")

    def test_assessment(self):
        self.assertEqual(self.ev("Acme assessment", "Please complete the HackerRank challenge"), "assessment")

    def test_human_question_needs_action(self):
        self.assertEqual(self.ev("Thanks for applying", "Can you share your portfolio?", sender="simon@acme.ai"), "action_needed")

    def test_noise(self):
        self.assertEqual(self.ev("Thanks for applying", "x", sender="team@userinterviews.com"), "noise")
        self.assertEqual(self.ev("Thank you for applying to the Fellowship", "x"), "noise")
        self.assertEqual(self.ev("Your card application", "application received", sender="alerts@chase.com"), "noise")


class SenderFixes(unittest.TestCase):
    """Problems seen on a real test run."""
    def co(self, *a, **k):
        return extract_company(rec(*a, **k))[0]

    def test_mail_providers_and_platforms_are_never_the_company(self):
        for s in ("jane.doe@gmail.com", "noreply@github.com", "news@sofi.com", "x@ccsend.com",
                  "a@livemint.com", "hi@aicollective.com", "jobs@jobgether.com"):
            self.assertEqual(self.co("Quick question", "Do you have time?", sender=s, name="Someone"), "", s)

    def test_falls_back_to_subject_for_a_gmail_recruiter(self):
        self.assertEqual(self.co("Thank you for applying to Acme", "x", sender="jane@gmail.com"), "Acme")

    def test_subdomain_and_tld_are_not_the_company(self):
        self.assertEqual(self.co("hello", "x", sender="team@app.acmehq.com"), "acmehq")
        self.assertEqual(self.co("hello", "x", sender="team@blog.acme.life"), "acme")
        self.assertEqual(self.co("hello", "x", sender="careers@google.com"), "google")   # not "ogle"

    def test_role_words_and_junk_are_not_companies(self):
        for subj in ("Thank you for applying to Senior SEO Specialist", "Your application to Job",
                     "Thank you for applying to Workday_HRIS@NoReply.com"):
            self.assertEqual(self.co(subj, "x"), "", subj)
        self.assertEqual(self.co("Thank you for applying to PandaDoc 🐼", "x"), "PandaDoc")
        self.assertEqual(self.co("Thanks for applying to AXS for Sr. SEO Manager", "x"), "AXS")

    def test_more_companies_and_roles_from_text(self):
        r = rec("Thank you for applying to Covista", "Thank you for applying to our Director, Enterprise SEO &amp; AEO position with Covista.",
                sender="notification@careers.covista.com", name="Covista")
        self.assertEqual((extract_company(r)[0], extract_role(r, "Covista")), ("Covista", "Director, Enterprise SEO & AEO"))
        r = rec("Important information about your application to Harness",
                "Thank you for applying to theWeb Strategy, SEO &amp; AI Lead role at Harness. After careful consideration")
        self.assertEqual((extract_company(r)[0], extract_role(r, "Harness")), ("Harness", "Web Strategy, SEO & AI Lead"))
        self.assertEqual(self.co("Re: Thanks for applying to Leland", "x", sender="a@b.io"), "Leland")


class NoiseAndOffers(unittest.TestCase):
    def ev(self, r):
        return to_event(r)["event"]

    def test_newsletter_is_noise(self):
        r = rec("Your weekly picks", "Which role will you land next?", sender="news@somebrand.com", name="Brand")
        r["bulk"] = True
        self.assertEqual(self.ev(r), "noise")

    def test_promotions_tab_is_noise_unless_a_hiring_receipt(self):
        r = rec("Interview tips inside", "phone screen secrets", sender="hello@coach.com")
        r["category"] = "promotions"
        self.assertEqual(self.ev(r), "noise")
        r = rec("Thank you for applying to Acme", "We received your application", sender="no-reply@us.greenhouse-mail.io")
        r["bulk"] = True
        self.assertEqual(self.ev(r), "applied")

    def test_marketing_question_is_not_a_person_asking(self):
        self.assertNotEqual(self.ev(rec("Ready?", "Want a lower rate?", sender="offers@sofi.com")), "action_needed")
        self.assertNotEqual(self.ev(rec("Hi", "Are you free this week?", sender="anna@friendco.com")), "action_needed")
        self.assertEqual(self.ev(rec("Your application", "Could you share your portfolio?", sender="anna@acme.com")), "action_needed")

    def test_take_home_pay_is_not_an_assessment(self):
        self.assertNotEqual(self.ev(rec("Boost your take home pay", "x", sender="a@payco.com")), "assessment")

    def test_offer_only_from_hiring_sender_with_role(self):
        self.assertNotEqual(self.ev(rec("Your offer letter template", "x", sender="team@bulletproofyourcareer.com")), "offer")
        self.assertNotEqual(self.ev(rec("We are pleased to offer you a unit", "x", sender="leasing@liveprairieshores.com")), "offer")
        e = to_event(rec("Offer letter", "We are pleased to offer you the position", sender="no-reply@ashbyhq.com", name="Acme Hiring Team"))
        self.assertEqual((e["event"], e["why"][:13]), ("action_needed", "offer wording"))
        self.assertEqual(self.ev(rec("Offer letter", "We are pleased to offer you the role of SEO Lead at Acme.",
                                     sender="no-reply@ashbyhq.com", name="Acme Hiring Team")), "offer")

    def test_final_round(self):
        self.assertEqual(self.ev(rec("Next steps", "We'd like to invite you to a final round interview", sender="jane@acme.com")), "final")

    def test_own_mail_is_not_job_mail(self):
        from inbox_scanner import classify as c
        c.SELF_DOMAINS.add("mybiz.com")
        try:
            self.assertEqual(self.ev(rec("Interview availability", "x", sender="me@mybiz.com")), "other")
            self.assertEqual(self.ev(rec("Interview availability", "x", sender="a@x.com")), "other")   # sender is the account
        finally:
            c.SELF_DOMAINS.discard("mybiz.com")


class Extract(unittest.TestCase):
    def test_ats_is_not_company(self):
        self.assertTrue(is_ats("no-reply@us.greenhouse-mail.io"))
        c, _ = extract_company(rec("Thank you for applying!", "Thanks for applying", sender="no-reply@us.greenhouse-mail.io"))
        self.assertNotIn("greenhouse", c.lower())

    def test_team_display_name(self):
        self.assertEqual(extract_company(rec("x", "y", name="Distyl AI Hiring Team"))[0], "Distyl AI")

    def test_platform_display_name_is_not_company(self):
        c, _ = extract_company(rec("Thanks for applying to Fooda", "x", sender="noreply@candidates.workablemail.com", name="Workable"))
        self.assertEqual(c, "Fooda")

    def test_role_patterns(self):
        cases = [
            ("x", "Thank you for applying for the SEO Lead position at Monyo!", "SEO Lead"),
            ("x", "received your application for the following role: AI lead (Central). We", "AI lead (Central)"),
            ("Thank you for applying to Entegrata - Content Manager", "Thank you", "Content Manager"),
            ("Boulevard - SEO Manager Application Update", "Thank you for your interest in Boulevard.", "SEO Manager"),
        ]
        for subj, snip, want in cases:
            r = rec(subj, snip)
            self.assertEqual(extract_role(r, extract_company(r)[0]), want, (subj, snip))

    def test_events_hold_no_text(self):
        e = to_event(rec("Thank you for applying to Acme", "secret body words"))
        self.assertNotIn("subject", e)
        self.assertNotIn("snippet", e)
        self.assertNotIn("secret", json.dumps(e))


class Audit(unittest.TestCase):
    def run_audit(self, recs):
        evs = [to_event(r) for r in recs]
        return evs, audit(evs)

    def test_duplicate_within_3_days(self):
        _, res = self.run_audit([
            rec("Thanks for applying to Acme", "applying for the Analyst role at Acme", date="2026-12-01", id_="1"),
            rec("Thanks for applying to Acme", "applying for the Analyst role at Acme", date="2026-12-02", id_="2")])
        self.assertEqual(res["verdicts"]["probable_duplicate"], 1)

    def test_resubmission_goes_to_review(self):
        _, res = self.run_audit([
            rec("Thanks for applying to Acme", "applying for the Analyst role at Acme", date="2026-11-01", id_="1"),
            rec("Thanks for applying to Acme", "applying for the Analyst role at Acme", date="2026-12-02", id_="2")])
        self.assertEqual(res["verdicts"]["review"], 1)

    def test_same_message_id_confirmed_duplicate(self):
        r = rec("Thanks for applying to Acme", "applying for the Analyst role at Acme", id_="1")
        _, res = self.run_audit([r, dict(r)])
        self.assertEqual(res["verdicts"]["confirmed_duplicate"], 1)

    def test_status_attaches_only_to_single_match(self):
        _, res = self.run_audit([
            rec("Thanks for applying to Acme", "applying for the Analyst role at Acme", date="2026-12-01", id_="1"),
            rec("Thanks for applying to Acme", "applying for the Engineer role at Acme", date="2026-12-01", id_="2"),
            rec("Acme Application Update", "Thank you. We will not be moving forward.", name="Acme Hiring Team", date="2026-12-05", id_="3")])
        self.assertEqual(len(res["attached"]), 0)
        self.assertEqual(res["unattached"][0]["candidates"], 2)

    def test_role_match_fuzzy(self):
        self.assertTrue(role_match("Organic Growth Manager (SEO & AEO)Consideration", "Organic Growth Manager (SEO & AEO)"))
        self.assertFalse(role_match("Demo Engineer", "AI Transformation Lead"))

    def test_report_has_no_single_total_and_no_ghosting(self):
        evs, res = self.run_audit([rec("Thanks for applying to Acme", "applying for the Analyst role at Acme")])
        text = report(evs, res).lower()
        self.assertNotIn("ghost", text)
        self.assertNotIn("total applications", text)
        self.assertIn("not a proven number", text)


class Funnel(unittest.TestCase):
    def test_aggregates_only_and_paths(self):
        recs = [
            rec("Thank you for applying to Acme", "applying to our SEO Lead position with Acme.", date="2026-11-01", id_="1"),
            rec("Thank you for applying to Beta", "x", date="2026-11-02", id_="2"),
            rec("Thank you for applying to Gamma", "x", date="2026-11-03", id_="3"),
            rec("Thank you for applying!", "x", sender="no-reply@us.greenhouse-mail.io", date="2026-11-03", id_="4"),
            rec("Acme - next steps", "We'd like to schedule a phone screen", sender="jane@acme.com", date="2026-11-05", id_="5"),
            rec("Acme", "Invite you to a final round interview", sender="jane@acme.com", date="2026-11-09", id_="6"),
            rec("Update from Beta", "Unfortunately we will move forward with other candidates", date="2026-11-06", id_="7"),
        ]
        evs = [to_event(r) for r in recs]
        res = audit(evs)
        f = funnel(evs, res["apps"])["combined"]
        self.assertEqual(f["counts"], {"applied": 4, "no_reply": 2, "rejected": 1, "screen": 1,
                                       "assessment": 0, "final": 1, "offer": 0})
        links = {(l["source"], l["target"]): l["value"] for l in f["links"]}
        self.assertEqual(links[("Screen or interview", "Final round")], 1)
        self.assertEqual(links[("Final round", "No reply after final round")], 1)
        blob = json.dumps(funnel(evs, res["apps"]))
        for word in ("Acme", "Beta", "Gamma", "SEO Lead", "phone screen"):
            self.assertNotIn(word, blob)


class FunnelReplies(unittest.TestCase):
    def test_reply_without_receipt_counts(self):
        recs = [
            rec("Thank you for applying to Acme", "applying to our SEO Lead position with Acme.", date="2026-11-01", id_="1"),
            rec("Interview availability", "Please share your interview availability for the SEO role",
                sender="no-reply@us.greenhouse-mail.io", name="Solar Recruiting", date="2026-11-05", id_="2"),
        ]
        evs = [to_event(r) for r in recs]
        self.assertEqual(evs[1]["event"], "interview")
        stats = {}
        f = funnel(evs, audit(evs)["apps"], stats=stats)["combined"]
        self.assertEqual(f["counts"]["screen"], 1)
        self.assertEqual(f["counts"]["applied"], 2)
        self.assertEqual(stats["reply_only"], 1)

    def test_tracker_sets_stage_and_ending(self):
        import tempfile, os
        recs = [rec("Thank you for applying to Acme", "applying to our SEO Lead position with Acme.", date="2026-11-01", id_="1")]
        evs = [to_event(r) for r in recs]
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as t:
            t.write("company,stage,ending\nACME,final,sponsorship\nZeta Labs,screen,open\nBad,nope,\n")
        try:
            rows = read_tracker(t.name)
        finally:
            os.unlink(t.name)
        self.assertEqual(len(rows), 2)
        stats = {}
        out = funnel(evs, audit(evs)["apps"], rows, stats)
        f = out["combined"]
        links = {(l["source"], l["target"]): l["value"] for l in f["links"]}
        self.assertEqual(links[("Final round", "Ended over sponsorship after final round")], 1)
        self.assertEqual(links[("Screen or interview", "Still in process after screen or interview")], 1)
        self.assertEqual(f["counts"]["applied"], 2)
        self.assertNotIn("tracker", out)
        self.assertEqual((stats["tracker_matched"], stats["tracker_only"]), (1, 1))
        self.assertNotIn("Zeta", json.dumps(out))

    def test_hiring_sender_skips_noise_words(self):
        e = to_event(rec("Interview availability", "Please share your interview availability for the Loan Products SEO role",
                         sender="no-reply@us.greenhouse-mail.io", date="2026-11-05", id_="9"))
        self.assertEqual(e["event"], "interview")
        e = to_event(rec("Your loan", "Thank you for your application for a personal loan", sender="hi@lender.example", id_="10"))
        self.assertEqual(e["event"], "noise")


class ReadOnly(unittest.TestCase):
    def test_fetch_asks_only_for_readonly(self):
        src = (ROOT / "gmail_fetch.py").read_text()
        scopes = re.findall(r"https://www\.googleapis\.com/auth/[\w.]+", src)
        self.assertEqual(set(scopes), {"https://www.googleapis.com/auth/gmail.readonly"})
        for call in (".send(", ".trash(", ".delete(", ".modify(", "batchModify", "batchDelete", ".insert("):
            self.assertNotIn(call, src)


class FakeHttpError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.resp = type("R", (), {"status": status})()


class FakeGmail:
    """Stands in for the Gmail client: list pages, batched gets, rate limits."""
    def __init__(self, n, page=3, limited=()):
        self.ids = [f"m{i}" for i in range(n)]
        self.page, self.limited, self.batches, self.gets = page, set(limited), [], 0

    def users(self):
        return self

    def messages(self):
        return self

    def list(self, userId, q, maxResults, pageToken=None):
        start = int(pageToken or 0)
        chunk = self.ids[start:start + self.page]
        nxt = start + self.page
        res = {"messages": [{"id": i} for i in chunk]}
        if nxt < len(self.ids):
            res["nextPageToken"] = str(nxt)
        return type("Req", (), {"execute": lambda _s: res})()

    def get(self, userId, id, format, metadataHeaders):
        assert format == "metadata"
        return id

    def new_batch_http_request(self, callback):
        fake = self
        class Batch:
            def __init__(self):
                self.reqs = []
            def add(self, req, request_id):
                self.reqs.append(request_id)
            def execute(self):
                fake.batches.append(len(self.reqs))
                for mid in self.reqs:
                    fake.gets += 1
                    if mid in fake.limited:
                        fake.limited.discard(mid)
                        callback(mid, None, FakeHttpError(429))
                    else:
                        callback(mid, {"id": mid, "threadId": mid, "snippet": "",
                                       "payload": {"headers": [{"name": "From", "value": "A <a@b.com>"},
                                                               {"name": "Subject", "value": "Hi"},
                                                               {"name": "Date", "value": "Mon, 1 Dec 2026 10:00:00 +0000"}]}}, None)
        return Batch()


class Fetch(unittest.TestCase):
    def setUp(self):
        import io
        import gmail_fetch
        self.gf, self.err = gmail_fetch, io.StringIO()

    def test_lists_all_pages_and_respects_max(self):
        g = FakeGmail(8, page=3)
        self.assertEqual(len(self.gf.list_ids(g, "q", 100, self.err)), 8)
        self.assertEqual(len(self.gf.list_ids(g, "q", 5, self.err)), 5)

    def test_paced_batches_with_progress(self):
        g = FakeGmail(50)
        got, waits = [], []
        failed = self.gf.fetch_all(g, g.ids, got.append, stream=self.err, sleep=waits.append)
        self.assertEqual((len(got), failed, g.batches), (50, [], [20, 20, 10]))
        self.assertEqual(waits, [1.0, 1.0])          # a pause between batches, none after the last
        self.assertIn("fetched 50 of 50", self.err.getvalue())

    def test_resume_progress_counts_saved_mail(self):
        g = FakeGmail(10)
        self.gf.fetch_all(g, g.ids, lambda m: None, stream=self.err, sleep=lambda s: None, done=30, total=40)
        self.assertIn("fetched 40 of 40", self.err.getvalue())

    def test_saved_ids_for_resume(self):
        import tempfile, os
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write('{"id": "a"}\n{"id": "b"}\nnot json\n')
        self.assertEqual(self.gf.saved_ids(f.name), {"a", "b"})
        os.unlink(f.name)
        self.assertEqual(self.gf.saved_ids("/no/such/file.jsonl"), set())

    def test_rate_limited_retried_with_backoff(self):
        g = FakeGmail(10, limited={"m3", "m7"})
        waits, got = [], []
        failed = self.gf.fetch_all(g, g.ids, got.append, stream=self.err, sleep=waits.append)
        self.assertEqual((len(got), failed), (10, []))
        self.assertEqual(waits[-1], 4)               # back-off after the rate-limited round
        self.assertIn("slow down on 2", self.err.getvalue())

    def test_record_shape_unchanged(self):
        msg = {"id": "x", "threadId": "t", "snippet": "s", "payload": {"headers": [
            {"name": "From", "value": "Acme Hiring Team <no-reply@ashbyhq.com>"},
            {"name": "Subject", "value": "Thanks"}, {"name": "Date", "value": "Mon, 1 Dec 2026 10:00:00 +0000"}]}}
        self.assertEqual(self.gf.to_record(msg, "me@x.com"), {
            "id": "x", "thread_id": "t", "account": "me@x.com", "date": "2026-12-01",
            "sender": "no-reply@ashbyhq.com", "sender_name": "Acme Hiring Team", "subject": "Thanks", "snippet": "s",
            "bulk": False, "category": ""})

    def test_bulk_and_tab_recorded_without_links(self):
        msg = {"id": "x", "labelIds": ["CATEGORY_PROMOTIONS", "INBOX"], "payload": {"headers": [
            {"name": "From", "value": "SoFi <news@sofi.com>"},
            {"name": "List-Unsubscribe", "value": "<https://example.com/u?token=1>"}]}}
        r = self.gf.to_record(msg, "me@x.com")
        self.assertEqual((r["bulk"], r["category"]), (True, "promotions"))
        self.assertNotIn("example.com", json.dumps(r))

    def test_query_skips_promotions_and_social(self):
        self.assertIn("-category:promotions", self.gf.SKIP_TABS)
        self.assertIn("-category:social", self.gf.SKIP_TABS)


if __name__ == "__main__":
    unittest.main()
