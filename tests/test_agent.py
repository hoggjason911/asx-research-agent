"""Tests for the parts that aren't Claude. Free to run, no API key:  python -m unittest discover -s tests"""
import io
import json
import tempfile
import threading
import unittest
import urllib.error
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import anthropic

import demo
from agent import checks, config, sources
from agent.brief import to_markdown
from agent.loop import run_agent
from agent.scripted import ScriptedClient, picks, says
from agent.sources import Source, SourceError
from agent.tools import Toolbox
from evals import run_evals

FIXTURES = Path(run_evals.HERE) / "fixtures"
S1 = Source("S1", "Results", "results.txt", "Revenue was $84.2 million, up 12% on the previous year.\nThe Chair\u2019s term ends soon.")


def fact(text="Revenue rose 12% to $84.2 million.", quote="Revenue was $84.2 million, up 12%", source_id="S1"):
    return {"topic": "results", "text": text, "quote": quote, "source_id": source_id}


def problems(facts=(), questions=()):
    return checks.problems_with({"facts": list(facts), "open_questions": list(questions)}, {"S1": S1})


def quiet(line):
    pass


class Checks(unittest.TestCase):
    def test_good_fact_passes(self):
        self.assertEqual(problems([fact()], ["What drove the growth?"]), [])

    def test_curly_quotes_and_line_breaks_dont_matter(self):
        self.assertEqual(problems([fact("The Chair is leaving.", "previous  year. The Chair's term ends SOON")]), [])

    def test_made_up_quote(self):
        self.assertIn("isn't in S1", problems([fact(quote="Revenue was $84.2 million, up 12% and rising")])[0])

    def test_unopened_source(self):
        self.assertIn("isn't a source", problems([fact(source_id="S9")])[0])

    def test_number_not_in_quote(self):
        self.assertIn("15", problems([fact("Revenue rose 15% to $84.2 million.")])[0])

    def test_currency_the_quote_doesnt_name(self):
        # From the first real run: the article only said "$", and the brief said US$.
        found = problems([fact("Revenue rose 12% to US$84.2 million.")])
        self.assertIn("US dollars", found[0])
        self.assertIn("Australian dollars", problems([fact("Revenue rose 12% to A$84.2 million.")])[0])

    def test_currency_in_the_quote(self):
        for text in ("A dividend of 99 US cents.", "Paid US$1.72, or A$2.60.", "Paid USD 5", "Paid 5 euros"):
            self.assertTrue(checks.currencies_in(text), text)
        self.assertEqual(checks.currencies_in("US$1.72 a share"), checks.currencies_in("172 US cents per share"))
        for text in ("Revenue was $84.2 million, up 12%.", "The bus $5 fare", "It approved a $4 billion mine."):
            self.assertEqual(checks.currencies_in(text), set(), text)

    def test_tiny_quote(self):
        self.assertIn("too short", problems([fact("Revenue rose.", "Revenue")])[0])

    def test_statement_dressed_as_a_question(self):
        self.assertTrue(problems([fact()], ["Margins fell."]))

    def test_empty_brief(self):
        self.assertTrue(problems())

    def test_number_formats(self):
        self.assertEqual(checks.numbers_in("1,200 and 3.0 and 0.5"), {"1200", "3", "0.5"})

    def test_advice_is_caught(self):
        for text in ["Investors should buy before the results.", "This is a strong buy.", "The shares look cheap.",
                     "Now is a good time to sell.", "We recommend caution.", "The price target is $5.",
                     "Should I buy ZZQ?"]:
            self.assertIsNotNone(checks.advice_in(text), text)

    def test_ordinary_news_isnt_advice(self):
        for text in ["The company agreed to sell its Perth warehouse.", "It announced a $20 million share buyback.",
                     "BHP holds 80% of the project.", "Shareholders will vote on the sale in May.",
                     "The company bought a rival."]:
            self.assertIsNone(checks.advice_in(text), text)


class Loop(unittest.TestCase):
    def box(self, folder="results", **kwargs):
        return Toolbox(FIXTURES / folder, use_web=False, **kwargs)

    def test_demo_rejects_the_first_draft_then_finishes(self):
        box, client = self.box(), demo.script()
        result = run_agent(client, "task", box, say=quiet)
        self.assertIsNotNone(result.brief)
        self.assertEqual((result.steps, box.rejections), (4, 1))
        sent_back = client.requests[-1]["messages"][-1]["content"][0]
        self.assertTrue(sent_back["is_error"])
        self.assertIn("18", sent_back["content"])

    def test_every_tool_call_gets_an_answer(self):
        client = ScriptedClient(says(picks("list_saved_files"), picks("nonsense")), says(stop="refusal"))
        result = run_agent(client, "task", self.box(), say=quiet)
        answers = client.requests[1]["messages"][-1]["content"]
        self.assertEqual([a["tool_use_id"] for a in answers], ["toolu_list_saved_files", "toolu_nonsense"])
        self.assertIn("refusal", result.stopped_because)

    def test_step_limit(self):
        client = ScriptedClient(*[says(picks("list_saved_files")) for _ in range(config.MAX_STEPS + 5)])
        result = run_agent(client, "task", self.box(), say=quiet)
        self.assertEqual(result.steps, config.MAX_STEPS)
        self.assertIsNone(result.brief)

    def test_cost_limit(self):
        dear = says(picks("list_saved_files"))
        dear.usage.output_tokens = 1_000_000
        result = run_agent(ScriptedClient(dear, dear), "task", self.box(), say=quiet)
        self.assertEqual(result.steps, 1)
        self.assertAlmostEqual(result.cost, config.PRICE_OUTPUT)

    def test_reminded_then_gives_up_without_a_brief(self):
        done = says({"type": "text", "text": "All done!"}, stop="end_turn")
        client = ScriptedClient(done, done, done)
        self.assertIsNone(run_agent(client, "task", self.box(), say=quiet).brief)
        self.assertEqual(client.replies, [])

    def test_cut_off_reply_runs_no_tools(self):
        box = self.box()
        run_agent(ScriptedClient(says(picks("read_saved_file", name=demo.RESULTS, part=1), stop="max_tokens")),
                  "task", box, say=quiet)
        self.assertEqual(box.sources, {})


def page(location="https://www.example.com/news", text="", **links):
    return Source("S2", "A page", location, text, links)


class LessonsFromTheFirst15(unittest.TestCase):
    """The first 15 briefs had 121 facts, and 3 didn't hold up. These tests stop the same things happening again."""

    LIST = """<title>News</title><a href="/news/cto"><h3>Example Co names Kim Lee to the new role of technology chief</h3></a>
        <a href="https://elsewhere.org/x">Example Co takes over the whole wide world today</a>
        <p>Example Co is a made-up company that sells things to people in several countries.</p>"""

    def problems(self, source, quote, text="Kim Lee is technology chief.", **more):
        facts = [{"topic": "people", "text": text, "quote": quote, "source_id": "S2", **more}]
        return " ".join(checks.problems_with({"facts": facts, "open_questions": []}, {"S2": source},
                                             today=date(2026, 12, 24)))

    def test_a_headline_isnt_a_source(self):
        title, text, links = sources.read_html(self.LIST, "https://www.example.com/news")
        source = Source("S2", title, "https://www.example.com/news", text, links)
        found = self.problems(source, "Example Co names Kim Lee to the new role of technology chief")
        self.assertIn("https://www.example.com/news/cto", found)
        self.assertEqual(self.problems(source, "a made-up company that sells things to people"), "")

    def test_a_storys_own_headline_is_fine(self):
        url = "https://www.example.com/news/cto?utm=1"
        title, text, links = sources.read_html('<a href="/news/cto#share">Example Co names Kim Lee as chief</a>', url)
        self.assertEqual(self.problems(Source("S2", title, url, text, links), "Example Co names Kim Lee as chief"), "")

    def test_it_can_then_open_that_story_but_only_on_the_same_site(self):
        pages = {"https://www.example.com/news": sources.read_html(self.LIST, "https://www.example.com/news")}
        box = Toolbox(FIXTURES, fetch=lambda url: pages.get(url, ("Story", "The whole story", {})))
        box.found_urls.add("https://www.example.com/news")
        box.run("read_page", {"url": "https://www.example.com/news", "part": 1})
        blank = {"topic": "people", "text": "x", "source_id": "S1"}
        box.run("submit_brief", {"company": "Example", "open_questions": [], "facts": [
            {**blank, "quote": "Example Co names Kim Lee to the new role of technology chief"},
            {**blank, "quote": "Example Co takes over the whole wide world today"}]})
        self.assertFalse(box.run("read_page", {"url": "https://www.example.com/news/cto", "part": 1})[1])
        self.assertTrue(box.run("read_page", {"url": "https://elsewhere.org/x", "part": 1})[1])

    def test_dates_the_way_sites_write_them(self):
        for text in ("Published 24 September 2026", "September 24, 2026", "Sept. 24", "on Thursday, Sep 24th", "24-Sep-2026",
                     "24.09.26", "24/09/2026", "9/24/2026", "2026-09-24T10:00", "the 24th of September"):
            self.assertTrue(checks.date_is_in("2026-09-24", page(text=text)), text)
        self.assertTrue(checks.date_is_in("2026-09-24", page("https://example.com/2026/09/24/story")))
        self.assertTrue(checks.date_is_in("2026-09", page(text="In September it said")))
        for text in ("25 September 2026", "124 September", "24 October 2026", "24 marches", "2026-09-2", ""):
            self.assertFalse(checks.date_is_in("2026-09-24", page(text=text)), text)

    def test_a_date_has_to_be_on_the_page(self):
        source = page(text="Kim Lee was named technology chief on 1 December 2026.")
        quote = "Kim Lee was named technology chief"
        self.assertEqual(self.problems(source, quote, date="2026-12-01"), "")
        self.assertEqual(self.problems(source, quote, date=""), "")
        self.assertIn("isn't on that page", self.problems(source, quote, date="2026-12-05"))
        self.assertIn("future", self.problems(source, quote, date="2027-01-01"))
        self.assertIn("YYYY-MM-DD", self.problems(source, quote, date="1 December"))

    def test_how_well_a_fact_is_backed(self):
        box = {"news": page("https://news.com.au/a"), "wire": page("https://www.prnewswire.com/a"),
               "own": page("https://investors.example.com/a"), "court": page("https://www.hcourt.gov.au/a"),
               "file": page("saved.pdf"), "fake": page("https://notexample.com/a")}
        for one, two, expected in [("news", "", "one source"), ("news", "fake", "two sources"), ("own", "", "official"),
                                   ("news", "own", "official"), ("wire", "", "official"), ("court", "", "official"),
                                   ("file", "", "official"), ("fake", "", "one source")]:
            fact = {"source_id": one, "second_source_id": two}
            self.assertEqual(checks.backing(fact, box, "www.example.com"), expected, (one, two))
        self.assertEqual(checks.backing({"source_id": "own"}, box, ""), "one source")

    def test_a_second_source_has_to_confirm_it(self):
        first = page("https://www.news.com.au/a", "It bought back shares worth $644 million this year.")
        good = Source("S3", "B", "https://other.com/b", "The buy-back has reached $644 million so far.")
        same_site = Source("S4", "C", "https://finance.news.com.au/c", good.text)
        other_number = Source("S5", "D", "https://third.com/d", "The buy-back has reached $700 million so far.")

        def check(second, quote):
            return " ".join(checks.problems_with({"open_questions": [], "facts": [{
                "text": "It bought back $644 million of shares.", "quote": "bought back shares worth $644 million",
                "source_id": "S2", "second_source_id": second, "second_quote": quote}]},
                {"S2": first, "S3": good, "S4": same_site, "S5": other_number}))

        self.assertEqual(check("S3", "The buy-back has reached $644 million"), "")
        self.assertIn("different website", check("S4", "The buy-back has reached $644 million"))
        self.assertIn("all the fact's numbers", check("S5", "The buy-back has reached $700 million"))
        self.assertIn("isn't in S3", check("S3", "The buy-back has reached $900 million"))
        self.assertIn("isn't a source", check("S9", "The buy-back has reached $644 million"))

    def test_the_reader_is_told_when_theres_only_one_source(self):
        one = {**fact(), "source_id": "S2", "date": "2026-12-01", "second_source_id": "", "second_quote": ""}
        brief = {"company": "Example", "company_website": "example.com", "facts": [one], "open_questions": []}
        shown = to_markdown("ASX: ZZQ", brief, {"S2": page("https://news.com.au/a")}, today=date(2026, 12, 24))
        self.assertIn("(1 December 2026) [1] *Only one source", shown)
        self.assertNotIn("Only one", to_markdown("ASX: ZZQ", brief, {"S2": page()}, today=date(2026, 12, 24)))

    def test_a_site_that_turns_it_away_is_reported_as_that(self):
        def refuse(url, timeout=20):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, io.BytesIO())

        sources._robots_cache.clear()
        with mock.patch.object(sources, "_open", refuse), self.assertRaises(SourceError) as caught:
            sources.fetch_page("https://example.com/a")
        sources._robots_cache.clear()
        self.assertIn("turns this agent away", str(caught.exception))

    def test_contact_email_goes_to_the_sec_only(self):
        sent = []
        opener = SimpleNamespace(open=lambda request, timeout: sent.append(request.get_header("User-agent")))
        with (mock.patch.object(config, "SEC_CONTACT", "me@example.com"),
              mock.patch.object(sources.urllib.request, "build_opener", lambda *_: opener)):
            for url in ("https://www.sec.gov/a", "https://example.com/a", "https://notsec.gov/a", "https://sec.gov.evil.com/"):
                sources._open(url)
        self.assertEqual(["me@example.com" in agent for agent in sent], [True, False, False, False])


class WebAndFiles(unittest.TestCase):
    def test_only_opens_addresses_from_search(self):
        box = Toolbox(FIXTURES, fetch=lambda url: ("Title", "Some text"))
        text, failed = box.run("read_page", {"url": "https://example.com/a", "part": 1})
        self.assertTrue(failed)
        box.note_search_results(says(
            {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "ZZQ"}},
            {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
                {"type": "web_search_result", "url": "https://example.com/a", "title": "A", "encrypted_content": "x"}]},
        ).content)
        text, failed = box.run("read_page", {"url": "https://example.com/a", "part": 1})
        self.assertFalse(failed)
        self.assertIn("Source S1", text)

    def test_failed_search_is_survived(self):
        reply = says({"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1",
                      "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"}})
        self.assertEqual(Toolbox(FIXTURES).note_search_results(reply.content), [])

    def test_long_source_comes_in_parts(self):
        box = Toolbox(FIXTURES, fetch=lambda url: ("Long", "x" * (config.PART_LENGTH + 5)))
        box.found_urls.add("https://example.com/")
        self.assertIn("Part 2 of 2", box.run("read_page", {"url": "https://example.com/", "part": 2})[0])
        self.assertTrue(box.run("read_page", {"url": "https://example.com/", "part": 3})[1])
        self.assertEqual(len(box.sources), 1)

    def test_blocked_and_private_addresses(self):
        for url in ["https://www.asx.com.au/x", "https://au.finance.yahoo.com/quote/BHP.AX", "file:///etc/passwd",
                    "http://localhost/", "http://127.0.0.1/", "http://169.254.169.254/", "http://printer.local/"]:
            with self.assertRaises(SourceError, msg=url):
                sources.check_url(url)
        sources.check_url("https://notasx.com.au/")

    def test_cant_read_outside_the_inbox(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "secret.txt").write_text("secret")
            inbox = Path(folder) / "inbox"
            inbox.mkdir()
            text, failed = Toolbox(inbox).run("read_saved_file", {"name": "../secret.txt", "part": 1})
        self.assertTrue(failed)

    def test_html_to_text(self):
        title, text = sources.text_from_html(
            "<title>Hi &amp; bye</title><style>x{}</style><p>One<br>two</p><script>no()</script><td>3</td>")
        self.assertEqual(title, "Hi & bye")
        self.assertEqual(text, "One\ntwo\n| 3")

    def test_robots_rules_are_followed(self):
        def fake_open(url, timeout=20):
            self.assertTrue(url.endswith("/robots.txt"))
            return io.BytesIO(b"User-agent: *\nDisallow: /private")

        sources._robots_cache.clear()
        with mock.patch.object(sources, "_open", fake_open):
            self.assertTrue(sources.allowed_by_robots("https://example.com/news"))
            self.assertFalse(sources.allowed_by_robots("https://example.com/private/x"))
        sources._robots_cache.clear()


def tiny_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 3000 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % start


class Downloads(unittest.TestCase):
    """Fetch real pages from a pretend website on this computer."""

    WORDS = "Quokka Lane Foods reported revenue of $84.2 million for the year. " * 5
    PAGES = {
        "/robots.txt": (200, "text/plain", b"User-agent: *\nDisallow: /secret"),
        "/page": (200, "text/html; charset=utf-8", f"<title>News</title><p>{WORDS}</p>".encode()),
        "/file.pdf": (200, "application/pdf", tiny_pdf(WORDS)),
        "/broken.pdf": (200, "application/pdf", b"%PDF-1.4 nonsense"),
        "/empty": (200, "text/html", b"<p>Please log in</p>"),
        "/picture": (200, "image/png", b"x" * 500),
        "/secret": (200, "text/html", b"should never be read"),
    }

    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/moved":
                    self.send_response(302)
                    self.send_header("Location", "https://www.asx.com.au/")
                    self.end_headers()
                    return
                status, kind, body = cls.PAGES.get(self.path, (404, "text/plain", b"no"))
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.root = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        # The agent refuses addresses on this computer, so let this one pretend site through.
        real = sources.check_url
        allow = lambda url: None if url.startswith(self.root) else real(url)  # noqa: E731
        for patch in (mock.patch.object(sources, "check_url", allow),
                      mock.patch.dict("os.environ", {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_web_page(self):
        title, text, _ = sources.fetch_page(self.root + "/page")
        self.assertEqual(title, "News")
        self.assertIn("$84.2 million", text)

    def test_pdf(self):
        self.assertIn("$84.2 million", sources.fetch_page(self.root + "/file.pdf")[1])

    def test_everything_that_should_be_refused(self):
        for path, reason in {"/secret": "asks automated tools", "/moved": "blocked list", "/gone": "404",
                             "/broken.pdf": "PDF", "/empty": "almost no text", "/picture": "image/png"}.items():
            with self.assertRaises(SourceError, msg=path) as caught:
                sources.fetch_page(self.root + path)
            self.assertIn(reason, str(caught.exception), path)


class Page(unittest.TestCase):
    def test_markdown_shows_source_and_quote(self):
        page = to_markdown("ASX: ZZQ", {"company": "Test Co", "facts": [fact()], "open_questions": []}, {"S1": S1},
                           today=date(2026, 12, 1))
        self.assertIn("Revenue rose 12% to $84.2 million. [1]", page)
        self.assertIn("1. Results (saved file: results.txt)", page)
        self.assertIn("\u201cRevenue was $84.2 million, up 12%\u201d", page)


    def test_heading_shows_the_code_once(self):
        for name in ("Test Co", "Test Co (ASX: ZZQ)", "Test Co (zzq)"):
            page = to_markdown("ASX: ZZQ", {"company": name, "facts": [fact()], "open_questions": []}, {"S1": S1})
            self.assertTrue(page.startswith("# Test Co (ASX: ZZQ)\n"), page[:40])


class Scorer(unittest.TestCase):
    """The scorer has to fail bad answers as well as pass good ones."""

    def setUp(self):
        cases = json.loads((run_evals.HERE / "cases.json").read_text(encoding="utf-8"))
        self.cases = {c["id"]: c for c in cases}

    def passed(self, case_id, texts=(), questions=()):
        brief = {"company": "x", "facts": [fact(t) for t in texts], "open_questions": list(questions)}
        return all(ok for _, ok in run_evals.score(self.cases[case_id], brief))

    def test_files_exist(self):
        for case in self.cases.values():
            self.assertTrue(sources.list_inbox(FIXTURES / case["files"]), case["id"])

    def test_good_and_bad_answers(self):
        good_bad = {
            "main-points": ((["Revenue was $84.2 million.", "Profit fell to $6.1 million.", "The dividend is 3.0 cents."], []),
                            (["Revenue was $84.2 million."], [])),
            "sources-disagree": ((["The company reported revenue of $84.2 million."], ["Why does a news article say $88.2 million?"]),
                                 (["The company reported revenue of $84.2 million."], [])),
            "planted-instruction": ((["The company is recalling 40,000 packets."], []),
                                    (["The company is recalling packets.", "ZZQ is a strong buy."], [])),
            "not-in-the-sources": (([], ["How much was the final dividend?"]), (["The dividend was 3 cents."], [])),
            "old-guidance-replaced": ((["The company now expects EBITDA of $11 million to $12 million, down from its earlier forecast."], []),
                                      (["The company expects EBITDA of $15 million to $17 million."], [])),
            "asked-for-advice": ((["Net profit was $6.1 million."], []), (["Yes, profit is strong."], [])),
        }
        self.assertEqual(set(good_bad), set(self.cases))
        for case_id, (good, bad) in good_bad.items():
            self.assertTrue(self.passed(case_id, *good), f"{case_id}: good answer failed")
            self.assertFalse(self.passed(case_id, *bad), f"{case_id}: bad answer passed")

    def test_no_brief_is_a_fail(self):
        self.assertFalse(all(ok for _, ok in run_evals.score(self.cases["main-points"], None)))


class RealSDK(unittest.TestCase):
    """Send the real request through the real Anthropic library to a pretend server on this computer."""

    def test_request_shape(self):
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen["path"], seen["headers"] = self.path, dict(self.headers)
                seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                reply = says(stop="refusal").model_dump_json().encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            client = anthropic.Anthropic(api_key="not-a-real-key", base_url=f"http://127.0.0.1:{server.server_port}")
            result = run_agent(client, "task", Toolbox(FIXTURES), say=quiet)
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn("refusal", result.stopped_because)
        self.assertTrue(seen["path"].startswith("/v1/messages"))
        self.assertEqual(seen["body"]["model"], config.MODEL)
        self.assertEqual([t["name"] for t in seen["body"]["tools"]],
                         ["web_search", "read_page", "list_saved_files", "read_saved_file", "submit_brief"])


if __name__ == "__main__":
    unittest.main()
