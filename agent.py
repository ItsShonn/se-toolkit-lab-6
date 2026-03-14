#!/usr/bin/env python3
"""CLI agent that answers questions using an LLM.

Usage:
    uv run agent.py "Your question here"

Output:
    A single JSON line to stdout with fields:
    - answer: the LLM's response
    - tool_calls: empty array (populated in Task 2)

All debug/progress output goes to stderr.
"""

import json
import sys
from pathlib import Path

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    """LLM configuration loaded from .env.agent.secret."""

    model_config = SettingsConfigDict(
        env_file=".env.agent.secret",
        env_file_encoding="utf-8",
    )

    llm_api_key: str
    llm_api_base: str
    llm_model: str = "qwen3-coder-plus"


def call_lllm(question: str, settings: AgentSettings, timeout: float = 60.0) -> str:
    """Call the LLM API and return the answer.

    Args:
        question: The user's question.
        settings: LLM configuration.
        timeout: Request timeout in seconds.

    Returns:
        The LLM's text response.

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
        "messages": [{"role": "user", "content": question}],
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

    try:
        answer = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        print(f"Error: Unexpected LLM response format: {e}", file=sys.stderr)
        print(f"Response: {data}", file=sys.stderr)
        sys.exit(1)

    print(f"LLM responded successfully", file=sys.stderr)
    return answer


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

    # Call LLM
    answer = call_lllm(question, settings)

    # Build output
    output = {
        "answer": answer,
        "tool_calls": [],
    }

    # Output JSON to stdout
    print(json.dumps(output))


if __name__ == "__main__":
    main()
