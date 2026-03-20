from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


@dataclass
class TestCase:
    name: str
    description: str
    task_prompt: str
    category: Literal["navigation", "functional", "visual", "accessibility", "performance"]
    priority: Literal["critical", "high", "medium", "low"] = "medium"


@dataclass
class TestResult:
    test_case: TestCase
    status: Literal["passed", "failed", "error"]
    steps_taken: int
    final_url: str
    details: str
    duration_seconds: float
    timestamp: datetime = field(default_factory=datetime.now)
    error: str | None = None
    screenshot_path: str | None = None

    @property
    def status_emoji(self) -> str:
        return {"passed": "✅", "failed": "❌", "error": "⚠️"}.get(self.status, "❓")
