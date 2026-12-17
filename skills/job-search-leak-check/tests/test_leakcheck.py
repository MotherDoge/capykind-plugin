"""Tests for the leak check skill. Made-up data only."""
import contextlib, csv, datetime as dt, io, json, os, pathlib, re, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import leak_summary as ls  # noqa: E402
import render_page, tracker_to_stages as tts, leakcheck  # noqa: E402

EXAMPLE = {"applied": 320, "rejected": 96, "person": 14, "final": 3, "offer": 0, "sponsorship": 2}


def rec(i, subject, snippet, sender, date, account="pat@example.com"):
    return {"id": f"m{i}", "thread_id": f"t{i}", "account": account, "date": date, "sender": sender,
            "sender_name": "", "subject": subject, "snippet": snippet}


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        fn(*a)
    return out.getvalue()


class Rules(unittest.TestCase):
    def test_example_matches_public_page(self):
        s = ls.summarize(dict(EXAMPLE), today=dt.date(2026, 1, 5))
        self.assertEqual(s["headline"]["title"], "96% of your applications stop before anyone talks to you")
        self.assertEqual([r["id"] for r in s["recommendations"]], ["reach", "follow", "visa", "final", "track"])
        self.assertEqual(s["check_again"], "2026-01-19")

    def test_leaks(self):
        self.assertEqual(ls.biggest_leak({**EXAMPLE, "person": 40, "final": 3, "sponsorship": 0}), "interview")
        self.assertEqual(ls.biggest_leak({**EXAMPLE, "person": 40, "final": 10, "sponsorship": 0}), "final")
        self.assertEqual(ls.headline({**EXAMPLE, "applied": 20, "rejected": 5, "person": 4, "final": 1, "sponsorship": 0})["title"],
                         "Too few applications to see a leak yet")

    def test_validate(self):
        self.assertIn("Offers", ls.validate({**EXAMPLE, "offer": 4}))
        with self.assertRaises(ValueError):
            ls.summarize({**EXAMPLE, "final": 20})

    def test_counts_from_scanner_links(self):
        links = [{"source": "Applied", "target": "No reply yet", "value": 50},
                 {"source": "Applied", "target": "Rejected, no screen", "value": 20},
                 {"source": "Applied", "target": "Screen or interview", "value": 6},
                 {"source": "Screen or interview", "target": "Ended over sponsorship after screen or interview", "value": 2},
                 {"source": "Screen or interview", "target": "Final round", "value": 1},
                 {"source": "Final round", "target": "Rejected after final round", "value": 1}]
        c = ls.counts_from_links(links)
        self.assertEqual({k: c[k] for k in ls.KEYS},
                         {"applied": 76, "rejected": 20, "person": 6, "final": 1, "offer": 0, "sponsorship": 2})
        self.assertEqual(ls.validate({k: c[k] for k in ls.KEYS}), "")

    def test_typed_counts_make_a_flow(self):
        links = ls.links_from_counts(EXAMPLE)
        c = ls.counts_from_links(links)
        self.assertEqual({k: c[k] for k in ls.KEYS}, EXAMPLE)

    def test_change_line(self):
        prev = ls.summarize(dict(EXAMPLE), today=dt.date(2026, 1, 5))
        now = ls.summarize({**EXAMPLE, "applied": 340, "person": 16}, previous=prev, today=dt.date(2026, 1, 12))
        self.assertEqual(ls.change_line(now["changes"]), "Since Jan 5: +20 applications, +2 conversations.")
        one = ls.summarize({**EXAMPLE, "applied": 321, "offer": 1, "sponsorship": 2}, previous=prev, today=dt.date(2026, 1, 12))
        self.assertEqual(ls.change_line(one["changes"]), "Since Jan 5: +1 application, +1 offer.")


class Tracker(unittest.TestCase):
    def test_statuses(self):
        r = tts.read_status
        self.assertEqual(r("Applied"), ("applied", ""))
        self.assertEqual(r("Rejected after phone screen"), ("screen", "rejected"))
        self.assertEqual(r("Rejected (sponsorship)"), ("applied", "sponsorship"))
        self.assertEqual(r("Final round - no offer"), ("final", ""))
        self.assertEqual(r("Take-home sent"), ("assessment", ""))
        self.assertEqual(r("Offer accepted"), ("offer", ""))
        self.assertEqual(r("Withdrew"), ("applied", "withdrew"))
        self.assertEqual(r("Ghosted"), ("applied", "no_reply"))
        self.assertEqual(r("Maybe later?"), (None, None))
        self.assertEqual(r("Maybe later?", {"maybe later?": ("applied", "open")}), ("applied", "open"))
        self.assertEqual(r("", {"(blank)": ("applied", "")}), ("applied", ""))

    def test_convert_prints_no_company_names(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = pathlib.Path(d, "t.csv"), pathlib.Path(d, "s.csv")
            src.write_text("Company,Role,Status\nZebracorp,Analyst,Phone screen\nQuokkaware,PM,Rejected\n,Dev,Applied\nYakbiz,Eng,???\n")
            printed = quiet(tts.main, [str(src), "--out", str(out)])
            for name in ("Zebracorp", "Quokkaware", "Yakbiz"):
                self.assertNotIn(name, printed)
            self.assertIn("Not counted", printed)
            rows = list(csv.DictReader(open(out)))
            self.assertEqual([(x["stage"], x["ending"]) for x in rows], [("screen", ""), ("applied", "rejected"), ("applied", "")])
            self.assertEqual(rows[2]["company"], "tracker-row-3")


MAIL_1 = [
    rec(1, "Thank you for applying to Zebracorp", "We have received your application for Analyst", "no-reply@zebracorp.com", "2026-01-02"),
    rec(2, "Thank you for applying to Quokkaware", "We received your application", "no-reply@quokkaware.com", "2026-01-03"),
    rec(3, "Your application to Quokkaware", "After careful consideration we have decided to move forward with other candidates", "no-reply@quokkaware.com", "2026-01-06"),
    rec(4, "Thank you for applying to Lemurly", "We received your application", "no-reply@lemurly.com", "2026-01-04"),
]
MAIL_2 = MAIL_1[:2] + [
    rec(5, "Phone screen with Lemurly", "We would like to schedule an interview with you. Please share your interview availability", "recruiting@lemurly.com", "2026-01-09"),
    rec(6, "Thank you for applying to Narwhalio", "We received your application", "no-reply@narwhalio.com", "2026-01-10"),
]


class EndToEnd(unittest.TestCase):
    def test_setup_refresh_and_refresh_again(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["CAPYKIND_LEAK_DIR"] = str(pathlib.Path(d, "state"))
            try:
                tracker = pathlib.Path(d, "tracker.csv")
                tracker.write_text("Company,Status\nZebracorp,Final round\nOtterly,Applied\n")
                m1, m2 = pathlib.Path(d, "m1.jsonl"), pathlib.Path(d, "m2.jsonl")
                m1.write_text("".join(json.dumps(r) + "\n" for r in MAIL_1))
                m2.write_text("".join(json.dumps(r) + "\n" for r in MAIL_2))
                quiet(leakcheck.main, ["setup", "--tracker", str(tracker)])
                out1 = quiet(leakcheck.main, ["refresh", "--no-fetch", "--mail", str(m1)])
                state = pathlib.Path(d, "state")
                s1 = json.loads((state / "summary.json").read_text())
                self.assertEqual(s1["source"], "mail and tracker")
                self.assertEqual(s1["counts"]["applied"], 4)  # 3 mail apps + 1 tracker-only
                self.assertEqual(s1["counts"]["final"], 1)
                self.assertIsNone(s1["changes"])
                out2 = quiet(leakcheck.main, ["refresh", "--no-fetch", "--mail", str(m2)])
                self.assertIn("Added 2 new mails", out2)
                s2 = json.loads((state / "summary.json").read_text())
                self.assertEqual(s2["counts"]["applied"], 5)
                self.assertEqual(s2["counts"]["person"], 2)
                self.assertEqual(s2["changes"]["delta"]["applied"], 1)
                self.assertEqual(len(list((state / "history").glob("summary-*.json"))), 1)
                page = (state / "leak-check.html").read_text()
                for name in ("Zebracorp", "Quokkaware", "Lemurly", "Narwhalio", "Otterly", "pat@example.com"):
                    self.assertNotIn(name, page)
                    self.assertNotIn(name, out1 + out2)
                self.assertIn('"since": "Since ', page)  # the change line made it in
                status = quiet(leakcheck.main, ["status"])
                self.assertIn("Last check", status)
            finally:
                os.environ.pop("CAPYKIND_LEAK_DIR", None)


class Page(unittest.TestCase):
    def test_page_is_filled_and_safe(self):
        s = ls.summarize(dict(EXAMPLE), source="typed counts", today=dt.date(2026, 1, 5))
        s["links"] = ls.links_from_counts(s["counts"])
        s["recommendations"][0]["text"] += " </script><b>"
        page = render_page.render(s)
        self.assertNotIn("__DATA__", page)
        self.assertNotIn("__LOGO__", page)
        self.assertIn("data:image/png;base64,", page)
        self.assertNotIn("</script><b>", page)
        self.assertIn("Your typed counts, checked Jan 5, 2026", page)
        self.assertIn('content="noindex"', page)

    def test_skill_holds_no_personal_numbers_or_names(self):
        text = "".join(p.read_text(errors="ignore") for p in ROOT.rglob("*")
                       if p.is_file() and p.suffix in (".md", ".py", ".html") and p.name != "test_leakcheck.py")
        for bad in ("1041", "1,041", "SEO and AI search"):
            self.assertNotIn(bad, text)
        made_up = {"you", "other", "jane", "jane.doe"}
        for user in re.findall(r"([\w.+-]+)@(?:gmail|yahoo|outlook|hotmail)\.com", text, re.I):
            self.assertIn(user.lower(), made_up)
        self.assertFalse(re.search(r"\bDec 1[78]\b", text))


if __name__ == "__main__":
    unittest.main()
