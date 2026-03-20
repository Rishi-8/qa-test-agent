from __future__ import annotations

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.agent.agent_loop import run_agent_loop, convert_mcp_tool
from src.config.settings import Settings
from src.tests.base_test import TestCase
import logging

logger = logging.getLogger("browser-use-qa.discovery")

COMPLETE_DISCOVERY_TOOL = {
    "name": "complete_discovery",
    "description": "Call this when you have fully crawled the site and generated all test cases.",
    "input_schema": {
        "type": "object",
        "required": ["summary", "pages_found", "test_cases"],
        "properties": {
            "summary": {
                "type": "string",
                "description": "Brief summary of the website and what was found",
            },
            "pages_found": {
                "type": "array",
                "items": {"type": "string"},
                "description": "All page URLs discovered",
            },
            "test_cases": {
                "type": "array",
                "description": "Comprehensive list of test cases to execute",
                "items": {
                    "type": "object",
                    "required": ["name", "description", "task_prompt", "category", "priority"],
                    "properties": {
                        "name": {"type": "string"},
                        "description": {"type": "string"},
                        "task_prompt": {
                            "type": "string",
                            "description": "Detailed instructions given verbatim to the QA agent. Must include the target URL and exact steps to perform.",
                        },
                        "category": {
                            "type": "string",
                            "enum": ["navigation", "functional", "visual", "accessibility", "performance"],
                        },
                        "priority": {
                            "type": "string",
                            "enum": ["critical", "high", "medium", "low"],
                        },
                    },
                },
            },
        },
    },
}

DISCOVERY_SYSTEM = """You are a senior QA engineer. Your job is to crawl a website and generate a comprehensive test plan.

Steps:
1. Navigate to the target URL.
2. Use browser_snapshot to read the accessibility tree and extract ALL navigation links and their URLs.
3. For each page you find, navigate to it and use browser_snapshot to inspect it (do NOT use browser_evaluate — it returns too much data).
4. Identify all user flows: sign up, login, search, checkout, contact forms, filters, etc.
5. When you have visited all pages (or at least 5-10 key pages), call complete_discovery immediately.

IMPORTANT RULES:
- NEVER use browser_evaluate — use browser_snapshot instead.
- Do NOT take screenshots unless you truly need visual info (they consume context).
- Call complete_discovery as soon as you have enough information (after visiting 5-10 pages max).
- Do NOT explore indefinitely — be efficient.

Test case requirements:
- Generate 10–20 test cases covering navigation, functional flows, visual checks, and accessibility.
- task_prompt must be self-contained: include the target URL and exact steps.
- Be specific — the QA agent only sees the task_prompt, nothing else.
- Cover: page loading, broken links, form validation, error states, key user journeys."""


async def run_discovery(settings: Settings) -> list[TestCase]:
    args = ["@playwright/mcp@latest"]
    if settings.HEADLESS:
        args.append("--headless")
    server_params = StdioServerParameters(command="npx", args=args)

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            mcp_tools = [convert_mcp_tool(t) for t in tools_result.tools]

            result = await run_agent_loop(
                model=settings.DISCOVERY_MODEL,
                system_prompt=DISCOVERY_SYSTEM,
                initial_user_message=f"Crawl this website and generate a full QA test plan: {settings.TARGET_URL}",
                mcp_session=session,
                mcp_tools=mcp_tools,
                custom_tools=[COMPLETE_DISCOVERY_TOOL],
                custom_tool_names={"complete_discovery"},
                max_steps=settings.MAX_DISCOVERY_STEPS,
            )

    raw_cases = result.terminal_tool_args.get("test_cases", [])
    logger.debug("raw test_cases from model: %s", raw_cases)
    cases = []
    for i, tc in enumerate(raw_cases):
        if isinstance(tc, str):
            # Model returned a plain string — use it as both name and task_prompt
            cases.append(TestCase(
                name=tc[:80],
                description=tc,
                task_prompt=tc,
                category="functional",
                priority="medium",
            ))
        elif isinstance(tc, dict):
            cases.append(TestCase(
                name=tc.get("name", f"Test {i+1}"),
                description=tc.get("description", ""),
                task_prompt=tc.get("task_prompt", tc.get("description", "")),
                category=tc.get("category", "functional"),
                priority=tc.get("priority", "medium"),
            ))
    return cases
