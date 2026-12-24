"""Run the plan route through the real Claude Code, with a pretend Claude on this computer.

Free, and nothing leaves the computer. Skipped until requirements-plan.txt is installed.
"""
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import demo
from agent import config, ways_to_run
from agent.tools import Toolbox

try:
    from agent import plan_loop
except ImportError:
    plan_loop = None

FIXTURES = Path(__file__).parent.parent / "evals" / "fixtures"
RESETS = int(time.time()) + 3600
PAGE = "https://example.com/results"
COMPANY = "Quokka Lane Foods Limited (made up)"
GOOD_BRIEF = {"company": COMPANY, "company_website": "", "facts": [demo.REVENUE], "open_questions": demo.QUESTIONS}
BAD_BRIEF = {"company": COMPANY, "company_website": "", "facts": [demo.REVENUE, demo.PROFIT_DRAFT], "open_questions": demo.QUESTIONS}


def ours(name, /, **args):
    return "mcp__research__" + name, args


class PretendClaude(ThreadingHTTPServer):
    """Answers each request with the next line of a script, the way Claude's API streams it."""

    def __init__(self, *script):
        super().__init__(("127.0.0.1", 0), Handler)
        self.script, self.requests, self.searches = list(script), [], []
        self.limit_after = None     # set to a number to make the plan run out after that many replies
        self.credits = False        # True means paid usage credits take over when it does

    def reply_to(self, body):
        if any(t.get("type", "").startswith("web_search") for t in body.get("tools", [])):
            self.searches.append(body)
            return [
                {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "ZZQ"}},
                {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": [
                    {"type": "web_search_result", "url": PAGE, "title": "Results", "encrypted_content": "x"}]},
                {"type": "text", "text": "Found one page."},
            ], "end_turn"
        self.requests.append(body)
        line = self.script.pop(0) if self.script else "Nothing more to say."
        if isinstance(line, str):
            return [{"type": "text", "text": line}], "end_turn"
        name, args = line
        return [{"type": "tool_use", "id": f"toolu_{len(self.requests)}", "name": name, "input": args}], "tool_use"

    def last_result(self, number):
        """The newest thing Claude was shown in request `number`, leaving out Claude Code's own notes."""
        return json.dumps([m for m in self.requests[number]["messages"] if m["role"] == "user"][-1])


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.path.startswith("/v1/messages") or "count_tokens" in self.path:
            self.send_error(404)
            return
        self.server.sign_in = {k.lower(): v for k, v in self.headers.items()}
        used_up = self.server.limit_after is not None and len(self.server.requests) >= self.server.limit_after
        self.limits = {"status": "rejected" if used_up else "allowed", "reset": str(RESETS),
                       "representative-claim": "five_hour"}
        if used_up and self.server.credits:
            self.limits |= {"overage-status": "allowed", "overage-in-use": "true"}
        elif used_up:
            self.answer("application/json", '{"type": "error", "error": {"type": "rate_limit_error", "message": "x"}}', 429)
            return
        blocks, stop = self.server.reply_to(body)
        usage = {"input_tokens": 100, "output_tokens": 10}
        message = {"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"], "content": blocks,
                   "stop_reason": stop, "stop_sequence": None, "usage": usage}
        if not body.get("stream"):
            self.answer("application/json", json.dumps(message))
            return
        events = [{"type": "message_start", "message": {**message, "content": [], "stop_reason": None}}]
        for index, block in enumerate(blocks):
            empty = {"text": {"text": ""}, "tool_use": {"input": {}}, "server_tool_use": {"input": {}}}
            events.append({"type": "content_block_start", "index": index,
                           "content_block": {**block, **empty.get(block["type"], {})}})
            if block["type"] == "text":
                delta = {"type": "text_delta", "text": block["text"]}
            else:
                delta = {"type": "input_json_delta", "partial_json": json.dumps(block.get("input"))}
            if block["type"] in empty:
                events.append({"type": "content_block_delta", "index": index, "delta": delta})
            events.append({"type": "content_block_stop", "index": index})
        events.append({"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None}, "usage": usage})
        events.append({"type": "message_stop"})
        self.answer("text/event-stream", "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events))

    def answer(self, kind, text, code=200):
        data = text.encode()
        self.send_response(code)
        for name, value in self.limits.items():
            self.send_header("anthropic-ratelimit-unified-" + name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@unittest.skipIf(plan_loop is None, "needs requirements-plan.txt")
class PlanRoute(unittest.TestCase):
    def run_with(self, *script, toolbox=None, limit_after=None, credits=False):
        toolbox = toolbox or Toolbox(FIXTURES / "results", use_web=False)
        claude = PretendClaude(*script)
        claude.limit_after, claude.credits = limit_after, credits
        self.addCleanup(claude.server_close)
        self.addCleanup(claude.shutdown)
        threading.Thread(target=claude.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            env = {
                "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{claude.server_port}", "NO_PROXY": "127.0.0.1",
                "CLAUDE_CODE_OAUTH_TOKEN": "not-a-real-token", "CLAUDE_CONFIG_DIR": folder,
            }
            # A key left lying around must not be used, because it would be billed.
            with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "not-a-real-key"}):
                result = plan_loop.run_on_plan("Company: ASX code ZZQ", toolbox, lambda line: None, env)
        return result, claude

    def test_same_checks_as_the_other_route(self):
        read = ours("read_saved_file", name=demo.RESULTS, part=1)
        result, claude = self.run_with(ours("list_saved_files"), read, ours("submit_brief", **BAD_BRIEF),
                                       ours("submit_brief", **GOOD_BRIEF))
        self.assertEqual(result.stopped_because, "the brief passed every check")
        self.assertEqual(result.brief, GOOD_BRIEF)
        self.assertEqual(result.toolbox.rejections, 1)
        self.assertIn("18 isn't in the quote", claude.last_result(3))
        self.assertEqual(len(claude.requests), 4)       # it stops as soon as a brief is accepted

    def test_uses_the_plan_and_only_our_tools(self):
        _, claude = self.run_with()
        self.assertNotIn("x-api-key", claude.sign_in)
        self.assertEqual(claude.sign_in["authorization"], "Bearer not-a-real-token")
        body = claude.requests[0]
        self.assertEqual({t["name"] for t in body["tools"]},
                         {ours(n)[0] for n in ("list_saved_files", "read_saved_file", "submit_brief")})
        self.assertEqual(body["model"], config.MODEL)
        self.assertIn("Never say or hint that anyone should buy", json.dumps(body["system"]))

    def test_cannot_run_commands_or_touch_files(self):
        _, claude = self.run_with(("Bash", {"command": "echo hello"}), ("Read", {"file_path": "/etc/hostname"}))
        for number in (1, 2):
            self.assertIn('"is_error": true', claude.last_result(number))

    def test_opens_only_pages_its_search_found(self):
        fetched = []
        toolbox = Toolbox(FIXTURES / "results", fetch=lambda url: fetched.append(url) or ("Results", "x" * 45_000))
        _, claude = self.run_with(
            ours("read_page", url=PAGE, part=1), ("WebSearch", {"query": "ZZQ results"}),
            ours("read_page", url=PAGE, part=1), ours("read_page", url="https://example.com/other", part=1),
            toolbox=toolbox)
        self.assertIn("only open addresses", claude.last_result(1))
        self.assertIn("x" * config.PART_LENGTH, claude.last_result(3))
        self.assertIn("only open addresses", claude.last_result(4))
        self.assertEqual(fetched, [PAGE])
        search = next(t for t in claude.searches[0]["tools"] if t.get("type", "").startswith("web_search"))
        self.assertEqual(search["blocked_domains"], config.BLOCKED_DOMAINS)

    def test_search_limit(self):
        script = [("WebSearch", {"query": f"ZZQ {n}"}) for n in range(config.MAX_SEARCHES + 1)]
        _, claude = self.run_with(*script, toolbox=Toolbox(FIXTURES / "results"))
        self.assertEqual(len(claude.searches), config.MAX_SEARCHES)
        self.assertIn("No searches left", claude.last_result(config.MAX_SEARCHES + 1))

    def test_reminds_it_to_hand_in_a_brief_then_gives_up(self):
        result, claude = self.run_with("Done.", "Done.", "Done.")
        self.assertIsNone(result.brief)
        self.assertEqual(result.stopped_because, "Claude finished without handing in a brief")
        self.assertIn("calling submit_brief", claude.last_result(1))
        self.assertEqual(len(claude.requests), 3)

    def test_step_limit(self):
        with mock.patch.object(config, "MAX_STEPS", 3):
            result, claude = self.run_with(*[ours("list_saved_files")] * 6)
        self.assertEqual(result.stopped_because, "it used all 3 steps")
        self.assertEqual(len(claude.requests), 3)

    def test_stops_when_the_plan_runs_out(self):
        result, _ = self.run_with(*[ours("list_saved_files")] * 5, limit_after=2)
        self.assertTrue(result.hit_limit)
        self.assertEqual(result.limit_resets_at, RESETS)
        self.assertIsNone(result.brief)

    def test_stops_before_running_on_paid_credits(self):
        result, claude = self.run_with(*[ours("list_saved_files")] * 5, limit_after=2, credits=True)
        self.assertTrue(result.hit_limit)
        self.assertIn("usage limit", result.stopped_because)
        self.assertLessEqual(len(claude.requests), 4)       # not all the way to the end

    def test_signed_out_says_what_to_do(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            clean = {"CLAUDE_CONFIG_DIR": folder, "HOME": folder, "CLAUDE_CODE_OAUTH_TOKEN": "",
                     "ANTHROPIC_API_KEY": "not-a-real-key"}
            with mock.patch.dict("os.environ", clean), self.assertRaises(ways_to_run.CantRun) as caught:
                ways_to_run.with_plan("task", Toolbox(FIXTURES))
        self.assertIn("auth login", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
