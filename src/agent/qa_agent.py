from __future__ import annotations

import asyncio
import time
from datetime import datetime

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.agent.agent_loop import run_agent_loop, convert_mcp_tool
from src.config.settings import Settings
from src.tests.base_test import TestCase, TestResult
from src.utils.logger import get_logger

logger = get_logger("browser-use-qa.agent")

COMPLETE_TEST_TOOL = {
    "name": "complete_test",
    "description": "Call this when the test is complete with your verdict.",
    "input_schema": {
        "type": "object",
        "required": ["status", "details"],
        "properties": {
            "status": {
                "type": "string",
                "enum": ["passed", "failed", "error"],
                "description": "Test outcome",
            },
            "details": {
                "type": "string",
                "description": "What you found, what worked, what failed, and why",
            },
            "final_url": {
                "type": "string",
                "description": "The URL the browser was on when the test ended",
            },
        },
    },
}

EXECUTION_SYSTEM = """You are a QA engineer executing a specific test case on a website.

Instructions:
- Start by navigating to the target URL and use browser_snapshot to read the page structure. Do NOT call browser_take_screenshot.
- Use browser_snapshot to read the page's accessibility tree and understand its structure.
- Navigate directly by URL whenever possible — never rely on element indices.
- Execute the test steps described in the task.
- When the test is done (pass or fail), call complete_test with:
  - status: "passed" if the test criteria were met, "failed" if not
  - details: what you observed, what worked, what failed, specific errors found
  - final_url: the URL when the test ended"""


class QAAgent:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run_test(self, test_case: TestCase) -> TestResult:
        logger.info(f"Running test: [{test_case.category.upper()}] {test_case.name}")
        start_time = time.time()
        timestamp = datetime.now()

        args = ["@playwright/mcp@latest"]
        if self.settings.HEADLESS:
            args.append("--headless")
        server_params = StdioServerParameters(command="npx", args=args)

        try:
            async with asyncio.timeout(300):  # 5-minute hard cap per test
                async with stdio_client(server_params) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        tools_result = await session.list_tools()
                        mcp_tools = [convert_mcp_tool(t) for t in tools_result.tools]

                        result = await run_agent_loop(
                            model=self.settings.LLM_MODEL,
                            system_prompt=EXECUTION_SYSTEM,
                            initial_user_message=test_case.task_prompt,
                            mcp_session=session,
                            mcp_tools=mcp_tools,
                            custom_tools=[COMPLETE_TEST_TOOL],
                            custom_tool_names={"complete_test"},
                            max_steps=self.settings.MAX_STEPS_PER_TEST,
                        )

            args_out = result.terminal_tool_args
            status = args_out.get("status", "failed")
            duration = time.time() - start_time
            logger.info(f"  → {status.upper()} ({duration:.1f}s): {test_case.name}")

            return TestResult(
                test_case=test_case,
                status=status,
                steps_taken=result.steps_taken,
                final_url=args_out.get("final_url", ""),
                details=args_out.get("details", ""),
                duration_seconds=duration,
                timestamp=timestamp,
            )

        except Exception as exc:
            duration = time.time() - start_time
            error_msg = str(exc)
            logger.error(f"  → ERROR ({duration:.1f}s): {test_case.name} — {error_msg}")
            return TestResult(
                test_case=test_case,
                status="error",
                steps_taken=0,
                final_url="",
                details=f"Agent error: {error_msg}",
                duration_seconds=duration,
                timestamp=timestamp,
                error=error_msg,
            )

    async def run_all(self, test_cases: list[TestCase]) -> list[TestResult]:
        results: list[TestResult] = []
        total = len(test_cases)
        logger.info(f"Starting QA run: {total} tests on {self.settings.TARGET_URL}")

        for index, test_case in enumerate(test_cases, start=1):
            logger.info(f"[{index}/{total}] {test_case.name}")
            result = await self.run_test(test_case)
            results.append(result)

        passed = sum(1 for r in results if r.status == "passed")
        failed = sum(1 for r in results if r.status == "failed")
        errors = sum(1 for r in results if r.status == "error")
        logger.info(f"Done: {passed} passed, {failed} failed, {errors} errors out of {total}")

        return results
