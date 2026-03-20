from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass

import httpx

logger = logging.getLogger("browser-use-qa.loop")


@dataclass
class LoopResult:
    terminal_tool_name: str
    terminal_tool_args: dict
    steps_taken: int

tokenUsage = 0

def _build_tool_prompt(tools: list[dict]) -> str:
    """Describe all tools and the required call format in plain text."""
    lines = [
        "## Tool Use Instructions",
        "To call a tool, output ONLY a JSON block wrapped in <tool_call> tags:",
        '<tool_call>{"name": "TOOL_NAME", "input": {INPUT_OBJECT}}</tool_call>',
        "",
        "Rules:",
        "- Output ONLY the <tool_call> block — no other text — when calling a tool.",
        "- After receiving a tool result, call the next tool or finish with a terminal tool.",
        "- Always end by calling a terminal tool (complete_discovery or complete_test).",
        "",
        "## Available Tools",
    ]
    for t in tools:
        lines.append(f"\n### {t['name']}")
        lines.append(t.get("description", ""))
        schema = t["input_schema"]
        props = schema.get("properties", {})
        required = schema.get("required", [])
        for prop, info in props.items():
            req_tag = "required" if prop in required else "optional"
            desc = info.get("description", info.get("type", ""))
            lines.append(f"  - {prop} ({req_tag}): {desc}")
    return "\n".join(lines)


def _extract_all_tool_calls(text: str) -> list[dict]:
    """Extract all <tool_call>...</tool_call> JSON blocks from model output."""
    calls = []
    for match in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.DOTALL):
        try:
            calls.append(json.loads(match.group(1)))
        except json.JSONDecodeError:
            pass
    if calls:
        return calls

    # Fallback: single bare {"name": ..., "input": ...} object
    match = re.search(r'(\{\s*"name"\s*:\s*"[^"]+"\s*,\s*"input"\s*:\s*\{)', text, re.DOTALL)
    if match:
        try:
            start = text.index(match.group(1))
            depth = 0
            for i in range(start, len(text)):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        return [json.loads(text[start : i + 1])]
        except (ValueError, json.JSONDecodeError):
            pass

    return []


async def _call_boto3(
    model: str,
    full_system: str,
    messages: list[dict],
) -> str:
    """Call AWS Bedrock using boto3 and return the assistant's text response."""
    import boto3

    # Strip old images to keep payload small; keep images only in the most recent user message
    trimmed = _strip_old_images(messages, keep_last=1)

    # Embed system instructions as a priming exchange at the start of the conversation
    all_messages = [
        {
            "role": "user",
            "content": [{"text": "Acknowledge these system instructions briefly."}],
        },
        {
            "role": "assistant",
            "content": [{"text": "Understood. I will output <tool_call> blocks only — no prose, no fake results. I wait for real tool results before proceeding, and call the terminal tool only when the task is truly complete."}],
        },
    ] + trimmed

    def sync_call():
        global tokenUsage
        import os
        region = os.environ.get("AWS_REGION", "us-east-1")
        client = boto3.client("bedrock-runtime", region_name=region)
        response = client.converse(
            modelId=model,
            system=[{"text": full_system}],
            messages=all_messages,
            inferenceConfig={"maxTokens": 16384, "temperature": 0.1, "topP": 0.9}
        )
        tokenUsage += response["usage"]["totalTokens"]
        print(f"Total Token Usage: {tokenUsage}")
        print(f"token usage: {response['usage']}")
        return response["output"]["message"]["content"][0]["text"]

    return await asyncio.wait_for(asyncio.to_thread(sync_call), timeout=120)


async def run_agent_loop(
    *,
    model: str,
    system_prompt: str,
    initial_user_message: str,
    mcp_session,
    mcp_tools: list[dict],
    custom_tools: list[dict],
    custom_tool_names: set[str],
    max_steps: int,
) -> LoopResult:
    all_tools = mcp_tools + custom_tools
    tool_names = {t["name"] for t in all_tools}
    full_system = system_prompt + "\n\n" + _build_tool_prompt(all_tools)

    messages: list[dict] = [{"role": "user", "content": [{"text": initial_user_message}]}]

    terminal_tool_example = next(iter(custom_tool_names))  # e.g. "complete_discovery" or "complete_test"

    for step in range(1, max_steps + 1):
        response_text = await _call_boto3(model, full_system, messages)
        logger.debug("Step %d LLM response:\n%s", step, response_text[:1000])
        messages.append({"role": "assistant", "content": [{"text": response_text}]})

        tool_calls = _extract_all_tool_calls(response_text)

        # Filter to known tools and deduplicate (model sometimes repeats the same call many times)
        seen: set[str] = set()
        valid_calls: list[dict] = []
        for tc in tool_calls:
            if tc.get("name") not in tool_names:
                continue
            key = f"{tc['name']}:{json.dumps(tc.get('input', {}), sort_keys=True)}"
            if key not in seen:
                seen.add(key)
                valid_calls.append(tc)
        valid_calls = valid_calls[:8]  # cap per step

        logger.debug("Step %d: %d unique valid call(s): %s", step, len(valid_calls), [tc["name"] for tc in valid_calls])

        if not valid_calls:
            # Recovery: explicitly demand the terminal tool call
            logger.warning("Step %d: no tool call found, attempting recovery...", step)
            messages.append({
                "role": "user",
                "content": [{"text": (
                    "STOP. You output prose instead of a tool call.\n"
                    f"You MUST output a <tool_call> block RIGHT NOW calling `{terminal_tool_example}`.\n"
                    "No prose. No analysis. Just the JSON tool call.\n"
                    f'<tool_call>{{"name": "{terminal_tool_example}", "input": {{...your data...}}}}</tool_call>'
                )}],
            })
            recovery_text = await _call_boto3(model, full_system, messages)
            logger.debug("Recovery response:\n%s", recovery_text[:1000])
            messages.append({"role": "assistant", "content": [{"text": recovery_text}]})
            recovery_calls = [
                tc for tc in _extract_all_tool_calls(recovery_text)
                if tc.get("name") in tool_names
            ]
            if not recovery_calls:
                logger.warning("Step %d: recovery also failed. Giving up.", step)
                return LoopResult(
                    terminal_tool_name="complete_test",
                    terminal_tool_args={
                        "status": "failed",
                        "details": f"Agent failed to produce a tool call. Last response: {response_text[:300]}",
                    },
                    steps_taken=step,
                )
            valid_calls = recovery_calls[:8]

        # Execute all valid tool calls in this response
        combined_results: list[dict] = []
        terminal_result: LoopResult | None = None

        for tc in valid_calls:
            tool_name = tc["name"]
            tool_input = tc.get("input", {})

            if tool_name in custom_tool_names:
                terminal_result = LoopResult(tool_name, dict(tool_input), step)
                break

            try:
                mcp_result = await asyncio.wait_for(
                    mcp_session.call_tool(tool_name, dict(tool_input)),
                    timeout=60,
                )
                content = _mcp_result_to_content(mcp_result)
            except Exception as exc:
                content = [{"text": f"Tool error: {exc}"}]

            label = f"[Tool result: {tool_name}]"
            if content and "text" in content[0]:
                content[0]["text"] = label + "\n" + content[0]["text"]
            else:
                content.insert(0, {"text": label})

            combined_results.extend(content)

        if terminal_result:
            return terminal_result

        combined_results.append({
            "text": (
                f"\nNow call your next tool OR call `{terminal_tool_example}` if you have enough information. "
                "Output a <tool_call> block — no prose."
            )
        })
        messages.append({"role": "user", "content": combined_results})

    return LoopResult(
        "complete_test",
        {"status": "failed", "details": f"Max steps ({max_steps}) reached without verdict"},
        max_steps,
    )


_MAX_TEXT_CHARS = 8000


def _mcp_result_to_content(result) -> list[dict]:
    """Convert MCP tool result to gateway message content blocks."""
    content = []
    for item in result.content:
        if item.type == "text":
            text = item.text
            if len(text) > _MAX_TEXT_CHARS:
                text = text[:_MAX_TEXT_CHARS] + f"\n...[truncated, {len(item.text)} chars total]"
            content.append({"text": text})
        elif item.type == "image":
            content.append({
                "image": {
                    "format": item.mimeType.split("/")[-1],
                    "source": {"bytes": item.data},
                }
            })
    return content or [{"text": "OK"}]


def _strip_old_images(messages: list[dict], keep_last: int = 1) -> list[dict]:
    """Remove image blocks from all but the last `keep_last` user messages to reduce payload size."""
    user_indices = [i for i, m in enumerate(messages) if m["role"] == "user"]
    cutoff = set(user_indices[:-keep_last]) if len(user_indices) > keep_last else set()
    result = []
    for i, msg in enumerate(messages):
        if i in cutoff:
            clean_content = [block for block in msg["content"] if "image" not in block]
            result.append({**msg, "content": clean_content or [{"text": "[image omitted]"}]})
        else:
            result.append(msg)
    return result


def convert_mcp_tool(tool) -> dict:
    return {"name": tool.name, "description": tool.description or "", "input_schema": tool.inputSchema}
