"""Running the same agent on your own Claude subscription, through Claude Code.

loop.py calls Claude's API itself, and API use is billed separately. This file hands the looping to
Claude Code instead, which can sign in with a Claude plan. Only the engine changes: the tools, the
instructions and the checks on every fact are the same ones.
"""
import asyncio
import json
import os
import shutil
import subprocess
from pathlib import Path

import claude_agent_sdk as sdk

from . import config
from .loop import INSTRUCTIONS, Result
from .tools import Toolbox

# Claude Code uses these ahead of your plan, and bills them, so they're blanked out for this run.
BILLED_KEYS = ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"]


def claude_code() -> str:
    """The copy of Claude Code that came with claude-agent-sdk, or else the one on this computer."""
    name = "claude.exe" if os.name == "nt" else "claude"
    bundled = Path(sdk.__file__).parent / "_bundled" / name
    return str(bundled) if bundled.exists() else shutil.which("claude") or "claude"


def on_a_plan(env: dict | None = None) -> bool:
    """Is Claude Code signed in with a Claude plan? This never sees your password or token."""
    blank = {key: "" for key in BILLED_KEYS}
    try:
        answer = subprocess.run([claude_code(), "auth", "status"], capture_output=True, text=True,
                                timeout=60, env={**os.environ, **blank, **(env or {})})
        status = json.loads(answer.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False
    return status.get("apiProvider") == "firstParty" and status.get("authMethod") in ("claude.ai", "oauth_token")


def _addresses(value) -> list[str]:
    """Find every web address in a search result, however it's nested."""
    if isinstance(value, dict):
        own = [value["url"]] if isinstance(value.get("url"), str) else []
        return own + [url for item in value.values() for url in _addresses(item)]
    if isinstance(value, list):
        return [url for item in value for url in _addresses(item)]
    return []


async def _run(task: str, toolbox: Toolbox, say, env: dict) -> Result:
    result = Result(None, toolbox, "")
    calls = searches = 0
    second_chances = 2

    def log(line: str):
        nonlocal calls
        calls += 1
        result.trace.append(line)
        say(f"[{calls}] {line}")

    # 1. Offer Claude Code the same tools loop.py uses.
    def wrap(definition: dict):
        # Web search goes by a different name in Claude Code.
        definition = json.loads(json.dumps(definition).replace("web_search", "WebSearch"))
        name = definition["name"]

        async def run_it(args: dict) -> dict:
            text, failed = toolbox.run(name, args)
            detail = args.get("url") or args.get("name") or ""
            log(f"{name} {detail}".rstrip() + (f"\n      sent back: {text}" if failed else ""))
            return {"content": [{"type": "text", "text": text}], "is_error": failed}

        # Without this, Claude Code can swap a long page for a note about where it saved it.
        whole = sdk.ToolAnnotations(maxResultSizeChars=config.PART_LENGTH * 2)
        return sdk.tool(name, definition["description"], definition["input_schema"], whole)(run_it)

    ours = [wrap(d) for d in toolbox.definitions() if d["name"] != "web_search"]
    names = [f"mcp__research__{tool.name}" for tool in ours]

    # 2. Hooks run our code at set moments. These keep the web search limits.
    async def before_search(event, tool_use_id, context):
        nonlocal searches
        searches += 1
        decision = {"hookEventName": "PreToolUse", "permissionDecision": "allow"}
        if searches > config.MAX_SEARCHES:
            decision.update(permissionDecision="deny",
                            permissionDecisionReason="No searches left. Use what you have.")
        else:
            log(f"WebSearch: {event['tool_input'].get('query', '')}")
            decision["updatedInput"] = {"query": event["tool_input"].get("query", ""),
                                        "blocked_domains": config.BLOCKED_DOMAINS}
        return {"hookSpecificOutput": decision}

    async def after_search(event, tool_use_id, context):
        toolbox.found_urls.update(_addresses(event.get("tool_response")))
        return {}

    # 3. An accepted brief is the finish line, and so is running out of plan. Stopping early gets a reminder.
    async def after_any_tool(event, tool_use_id, context):
        return {"continue_": False, "stopReason": "Finished"} if toolbox.brief or result.hit_limit else {}

    async def before_stopping(event, tool_use_id, context):
        nonlocal second_chances
        if toolbox.brief or result.hit_limit or not second_chances:
            return {}
        second_chances -= 1
        return {"decision": "block", "reason": "Please finish by calling submit_brief."}

    options = sdk.ClaudeAgentOptions(
        model=config.MODEL,
        effort=config.EFFORT,
        system_prompt=INSTRUCTIONS,
        # Claude Code can also edit files and run commands. This agent gets none of that.
        tools=["WebSearch"] if toolbox.use_web else [],
        allowed_tools=names + (["WebSearch"] if toolbox.use_web else []),
        permission_mode="dontAsk",
        mcp_servers={"research": sdk.create_sdk_mcp_server("research", tools=ours)},
        strict_mcp_config=True,
        setting_sources=[],
        skills=[],
        verbatim_prompts=True,
        max_turns=config.MAX_STEPS,
        max_budget_usd=config.MAX_COST_USD,
        hooks={
            "PreToolUse": [sdk.HookMatcher("WebSearch", [before_search], on_failure="block")],
            "PostToolUse": [sdk.HookMatcher("WebSearch", [after_search]),
                            sdk.HookMatcher(hooks=[after_any_tool])],
            "Stop": [sdk.HookMatcher(hooks=[before_stopping])],
        },
        env={**{key: "" for key in BILLED_KEYS}, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
             "ENABLE_TOOL_SEARCH": "false", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", **env},
    )

    # 4. Start, and let Claude Code go round the loop until something ends it.
    try:
        async for message in sdk.query(prompt=task, options=options):
            if isinstance(message, sdk.RateLimitEvent):
                # Once a plan runs out, usage credits can take over. Those cost money, so stop for either.
                info = message.rate_limit_info
                if info.status == "rejected" or info.raw.get("isUsingOverage"):
                    result.hit_limit = True
                    result.limit_resets_at = info.resets_at
            if isinstance(message, sdk.ResultMessage):
                result.steps = message.num_turns
                result.cost = message.total_cost_usd or 0.0
                result.stopped_because = {
                    "error_max_turns": f"it used all {config.MAX_STEPS} steps",
                    "error_max_budget_usd": f"it reached the ${config.MAX_COST_USD:.2f} limit",
                }.get(message.subtype) or (
                    f"Claude Code said: {message.result}" if message.is_error
                    else "Claude finished without handing in a brief")
    except sdk.ClaudeSDKError as error:
        result.stopped_because = result.stopped_because or f"Claude Code had a problem: {error}"

    result.brief = toolbox.brief
    if result.brief:
        result.stopped_because = "the brief passed every check"
    elif result.hit_limit:
        result.stopped_because = "your Claude plan's usage limit is reached"
    return result


def run_on_plan(task: str, toolbox: Toolbox, say=print, env: dict | None = None) -> Result:
    return asyncio.run(_run(task, toolbox, say, env or {}))
