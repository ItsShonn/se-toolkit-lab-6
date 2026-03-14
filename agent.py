#!/usr/bin/env python3
"""CLI agent with tools and agentic loop for answering questions.

Usage:
    uv run agent.py "Your question here"

Output:
    A single JSON line to stdout with fields:
    - answer: the LLM's response
    - source: wiki file reference (e.g., wiki/git-workflow.md#section)
    - tool_calls: array of tool calls made during execution

All debug/progress output goes to stderr.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

MAX_TOOL_CALLS = 10
TIMEOUT_SECONDS = 60.0


class AgentSettings(BaseSettings):
    """LLM configuration loaded from .env.agent.secret."""

    model_config = SettingsConfigDict(
        env_file=".env.agent.secret",
        env_file_encoding="utf-8",
    )

    llm_api_key: str
    llm_api_base: str
    llm_model: str = "qwen3-coder-plus"


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).parent.resolve()


def is_safe_path(requested_path: str) -> bool:
    """Check if path is within project root (no directory traversal)."""
    if ".." in requested_path:
        return False
    try:
        full_path = (PROJECT_ROOT / requested_path).resolve()
        return str(full_path).startswith(str(PROJECT_ROOT))
    except (ValueError, OSError):
        return False


def tool_read_file(path: str) -> str:
    """Read a file from the project repository.

    Args:
        path: Relative path from project root.

    Returns:
        File contents as string, or error message.
    """
    if not is_safe_path(path):
        return f"Error: Invalid path '{path}' - directory traversal not allowed"

    full_path = PROJECT_ROOT / path

    if not full_path.exists():
        return f"Error: File not found: {path}"

    if not full_path.is_file():
        return f"Error: Not a file: {path}"

    try:
        return full_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return f"Error: Cannot read file: {e}"


def tool_list_files(path: str) -> str:
    """List files and directories at a given path.

    Args:
        path: Relative directory path from project root.

    Returns:
        Newline-separated listing of entries, or error message.
    """
    if not is_safe_path(path):
        return f"Error: Invalid path '{path}' - directory traversal not allowed"

    full_path = PROJECT_ROOT / path

    if not full_path.exists():
        return f"Error: Directory not found: {path}"

    if not full_path.is_dir():
        return f"Error: Not a directory: {path}"

    try:
        entries = sorted(os.listdir(full_path))
        return "\n".join(entries)
    except OSError as e:
        return f"Error: Cannot list directory: {e}"


# ---------------------------------------------------------------------------
# Tool Definitions for LLM
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a file from the project repository. Use this to find specific information in documentation files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative path from project root (e.g., 'wiki/git-workflow.md')",
                    }
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and directories in a directory. Use this to discover what files are available.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Relative directory path from project root (e.g., 'wiki')",
                    }
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        },
    },
]

TOOLS_MAP = {
    "read_file": tool_read_file,
    "list_files": tool_list_files,
}


# ---------------------------------------------------------------------------
# System Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a documentation assistant for a software engineering lab. You have access to tools to read files and list directories in a project repository.

When answering questions:
1. First use list_files to discover relevant wiki files if you don't know the exact file
2. Then use read_file to read specific files for detailed information
3. Always cite your source as: filepath#section-anchor (e.g., wiki/git-workflow.md#merge-the-pr)
4. Make one tool call at a time and wait for results before making the next call
5. After gathering enough information, provide a final answer with the source

Available tools:
- list_files(path: str): List files and directories in a directory
- read_file(path: str): Read contents of a file

Your response must include:
- A clear, concise answer to the question
- A source reference in the format: filepath#section-anchor"""


# ---------------------------------------------------------------------------
# LLM Client
# ---------------------------------------------------------------------------

def call_llm(
    messages: list[dict[str, Any]],
    settings: AgentSettings,
    timeout: float = TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Call the LLM API and return the parsed response.

    Args:
        messages: List of message dicts for the chat.
        settings: LLM configuration.
        timeout: Request timeout in seconds.

    Returns:
        Parsed response data from LLM.

    Raises:
        SystemExit: On API errors or timeouts.
    """
    url = f"{settings.llm_api_base}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "messages": messages,
        "tools": TOOL_DEFINITIONS,
        "tool_choice": "auto",
    }

    print(f"Calling LLM at {url}...", file=sys.stderr)

    try:
        response = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        response.raise_for_status()
    except httpx.TimeoutException:
        print(f"Error: LLM request timed out after {timeout}s", file=sys.stderr)
        sys.exit(1)
    except httpx.RequestError as e:
        print(f"Error: Failed to connect to LLM: {e}", file=sys.stderr)
        sys.exit(1)
    except httpx.HTTPStatusError as e:
        print(f"Error: LLM API returned {e.response.status_code}: {e.response.text[:200]}", file=sys.stderr)
        sys.exit(1)

    try:
        data = response.json()
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON response from LLM", file=sys.stderr)
        sys.exit(1)

    return data


# ---------------------------------------------------------------------------
# Agentic Loop
# ---------------------------------------------------------------------------

def execute_tool_call(tool_call: dict[str, Any]) -> dict[str, Any]:
    """Execute a single tool call and return the result.

    Args:
        tool_call: Tool call dict from LLM response.

    Returns:
        Tool call record with result added.
    """
    func = tool_call["function"]
    tool_name = func["name"]

    try:
        args = json.loads(func["arguments"])
    except json.JSONDecodeError:
        return {
            "tool": tool_name,
            "args": {},
            "result": f"Error: Invalid arguments JSON: {func['arguments']}",
        }

    print(f"  Executing tool: {tool_name}({args})", file=sys.stderr)

    if tool_name not in TOOLS_MAP:
        return {
            "tool": tool_name,
            "args": args,
            "result": f"Error: Unknown tool: {tool_name}",
        }

    tool_func = TOOLS_MAP[tool_name]
    result = tool_func(**args)

    return {
        "tool": tool_name,
        "args": args,
        "result": result,
    }


def run_agentic_loop(
    question: str,
    settings: AgentSettings,
) -> tuple[str, str, list[dict[str, Any]]]:
    """Run the agentic loop to answer a question.

    Args:
        question: The user's question.
        settings: LLM configuration.

    Returns:
        Tuple of (answer, source, tool_calls_list).
    """
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]

    all_tool_calls: list[dict[str, Any]] = []

    for iteration in range(MAX_TOOL_CALLS):
        print(f"\n[Iteration {iteration + 1}/{MAX_TOOL_CALLS}]", file=sys.stderr)

        # Call LLM
        response_data = call_llm(messages, settings)

        try:
            choice = response_data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as e:
            print(f"Error: Unexpected LLM response format: {e}", file=sys.stderr)
            print(f"Response: {response_data}", file=sys.stderr)
            sys.exit(1)

        # Check for tool calls
        tool_calls = choice.get("tool_calls")

        if not tool_calls:
            # No tool calls - this is the final answer
            content = choice.get("content", "")
            print(f"Final answer received", file=sys.stderr)

            # Extract source from content (look for patterns like wiki/file.md#section)
            source = extract_source_from_content(content)

            return content, source, all_tool_calls

        # Process tool calls
        print(f"LLM requested {len(tool_calls)} tool call(s)", file=sys.stderr)

        # Add assistant message with tool calls to history
        messages.append({
            "role": "assistant",
            "content": None,
            "tool_calls": tool_calls,
        })

        # Execute each tool call
        for tool_call in tool_calls:
            tool_call_record = execute_tool_call(tool_call)
            all_tool_calls.append(tool_call_record)

            # Add tool result to messages
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call["id"],
                "content": tool_call_record["result"],
            })

            print(f"  Result: {tool_call_record['result'][:100]}...", file=sys.stderr)

    # Max iterations reached
    print(f"Max tool calls ({MAX_TOOL_CALLS}) reached", file=sys.stderr)

    # Make one final call to get the answer
    messages.append({
        "role": "user",
        "content": "Please provide your final answer based on the information gathered so far. Include a source reference.",
    })

    response_data = call_llm(messages, settings)

    try:
        choice = response_data["choices"][0]["message"]
        content = choice.get("content", "")
    except (KeyError, IndexError, TypeError):
        content = "Error: Could not get final answer after max iterations"

    source = extract_source_from_content(content)
    return content, source, all_tool_calls


def extract_source_from_content(content: str) -> str:
    """Extract source reference from LLM content.

    Looks for patterns like: wiki/file.md#section or wiki/file.md
    """
    import re

    # Look for markdown-style references: wiki/file.md#section or wiki/file.md
    pattern = r"(\bwiki/[\w-]+\.md(?:#[\w-]+)?\b)"
    match = re.search(pattern, content, re.IGNORECASE)

    if match:
        return match.group(1)

    # Default: no source found
    return ""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: uv run agent.py <question>", file=sys.stderr)
        sys.exit(1)

    question = sys.argv[1]

    # Load settings
    try:
        settings = AgentSettings()
    except Exception as e:
        print(f"Error: Failed to load .env.agent.secret: {e}", file=sys.stderr)
        sys.exit(1)

    # Run agentic loop
    answer, source, tool_calls = run_agentic_loop(question, settings)

    # Build output
    output = {
        "answer": answer,
        "source": source,
        "tool_calls": tool_calls,
    }

    # Output JSON to stdout
    print(json.dumps(output))


if __name__ == "__main__":
    main()
