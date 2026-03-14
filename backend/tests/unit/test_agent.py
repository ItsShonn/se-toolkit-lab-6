"""Regression tests for agent.py CLI.

These tests verify that agent.py produces valid JSON output
with the required fields: answer, source, and tool_calls.

Run with: uv run pytest backend/tests/unit/test_agent.py -v
"""

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
AGENT_PATH = PROJECT_ROOT / "agent.py"


def run_agent(question: str) -> dict:
    """Run agent.py with a question and return parsed JSON output."""
    result = subprocess.run(
        [sys.executable, str(AGENT_PATH), question],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=PROJECT_ROOT,
    )

    # Check exit code
    assert result.returncode == 0, f"Agent exited with code {result.returncode}: {result.stderr}"

    # Check stdout is not empty
    assert result.stdout.strip(), "Agent produced no output"

    # Parse JSON
    try:
        return json.loads(result.stdout.strip())
    except json.JSONDecodeError as e:
        raise AssertionError(f"Agent output is not valid JSON: {result.stdout[:200]}") from e


class TestAgentOutput:
    """Tests for agent.py output format."""

    def test_agent_returns_valid_json_with_required_fields(self):
        """Test that agent.py outputs valid JSON with answer, source, and tool_calls fields."""
        question = "What is 2 + 2?"
        data = run_agent(question)

        # Check required fields
        assert "answer" in data, "Missing 'answer' field in output"
        assert isinstance(data["answer"], str), "'answer' should be a string"
        assert len(data["answer"]) > 0, "'answer' should not be empty"

        assert "source" in data, "Missing 'source' field in output"
        assert isinstance(data["source"], str), "'source' should be a string"

        assert "tool_calls" in data, "Missing 'tool_calls' field in output"
        assert isinstance(data["tool_calls"], list), "'tool_calls' should be an array"

    def test_merge_conflict_question_uses_read_file_tool(self):
        """Test that merge conflict question triggers read_file tool and wiki source."""
        question = "How do you resolve a merge conflict?"
        data = run_agent(question)

        # Check tool calls contain read_file
        tools_used = [tc["tool"] for tc in data["tool_calls"]]
        assert "read_file" in tools_used, f"Expected read_file tool, got: {tools_used}"

        # Check source contains wiki reference
        assert "wiki/" in data["source"].lower() or any(
            "wiki/" in str(tc.get("args", {}).get("path", "")).lower()
            for tc in data["tool_calls"]
        ), f"Expected wiki source reference, got: {data['source']}"

    def test_wiki_files_question_uses_list_files_tool(self):
        """Test that wiki files question triggers list_files tool."""
        question = "What files are in the wiki?"
        data = run_agent(question)

        # Check tool calls contain list_files
        tools_used = [tc["tool"] for tc in data["tool_calls"]]
        assert "list_files" in tools_used, f"Expected list_files tool, got: {tools_used}"

        # Check that list_files was called with wiki path
        list_files_calls = [
            tc for tc in data["tool_calls"]
            if tc["tool"] == "list_files"
        ]
        assert len(list_files_calls) > 0, "Expected at least one list_files call"
        assert any(
            "wiki" in str(tc.get("args", {}).get("path", "")).lower()
            for tc in list_files_calls
        ), "Expected list_files to be called with wiki path"
