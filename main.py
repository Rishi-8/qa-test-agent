"""
browser-use-qa — QA Testing AI Agent

Usage:
    python main.py
    python main.py --url https://example.com
    python main.py --no-headless
    python main.py --report-name my_report
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from src.agent.discovery import run_discovery
from src.agent.qa_agent import QAAgent
from src.config.settings import get_settings
from src.reporter.report_generator import ReportGenerator
from src.utils.logger import setup_logger


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="QA Testing AI Agent using Claude + Playwright MCP")
    parser.add_argument("--url", type=str, default=None, help="Override TARGET_URL from .env")
    parser.add_argument("--report-name", type=str, default=None, help="Custom report filename (without .md)")
    parser.add_argument("--no-headless", action="store_true", help="Run browser in visible mode for debugging")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> None:
    setup_logger("browser-use-qa", level=10)  # DEBUG
    settings = get_settings()

    if args.url:
        settings.TARGET_URL = args.url
    if args.no_headless:
        settings.HEADLESS = False

    print("\n" + "=" * 60)
    print("  Claude + Playwright MCP QA Agent")
    print(f"  Target:     {settings.TARGET_URL}")
    print(f"  Discovery:  {settings.DISCOVERY_MODEL}")
    print(f"  Execution:  {settings.LLM_MODEL}")
    print(f"  Browser:    {'headless' if settings.HEADLESS else 'visible'}")
    print("=" * 60 + "\n")

    # Phase 1: Discovery
    print("Phase 1: Discovering tests ...")
    test_cases = await run_discovery(settings)
    print(f"  → {len(test_cases)} test cases generated\n")

    if not test_cases:
        print("No test cases generated. Exiting.")
        sys.exit(1)

    # Phase 2: Execution
    print("Phase 2: Executing tests ...")
    agent = QAAgent(settings=settings)
    results = await agent.run_all(test_cases)

    # Report
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    report_name = args.report_name or f"qa_report_{timestamp}"
    report_path = str(Path(settings.REPORTS_DIR) / f"{report_name}.md")

    reporter = ReportGenerator()
    reporter.generate(
        results=results,
        target_url=settings.TARGET_URL,
        discovery_model=settings.DISCOVERY_MODEL,
        execution_model=settings.LLM_MODEL,
        output_path=report_path,
    )

    passed = sum(1 for r in results if r.status == "passed")
    failed = sum(1 for r in results if r.status == "failed")
    errors = sum(1 for r in results if r.status == "error")
    total = len(results)

    print("\n" + "=" * 60)
    print("  QA Run Complete")
    print(f"  Passed: {passed}/{total}")
    if failed:
        print(f"  Failed: {failed}/{total}")
    if errors:
        print(f"  Errors: {errors}/{total}")
    print(f"\n  Report: {report_path}")
    print("=" * 60 + "\n")

    if failed > 0 or errors > 0:
        sys.exit(1)


def cli_main() -> None:
    args = parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    cli_main()
