"""Regression tests for agent.py CLI.

These tests verify that agent.py produces valid JSON output
with the required fields: answer and tool_calls.

Run with: uv run pytest backend/tests/unit/test_agent.py -v
"""

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
AGENT_PATH = PROJECT_ROOT / "agent.py"


class TestAgentOutput:
    """Tests for agent.py output format."""

    def test_agent_returns_valid_json_with_required_fields(self):
        """Test that agent.py outputs valid JSON with answer and tool_calls fields."""
        question = "What is 2 + 2?"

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
            data = json.loads(result.stdout.strip())
        except json.JSONDecodeError as e:
            raise AssertionError(f"Agent output is not valid JSON: {result.stdout[:200]}") from e

        # Check required fields
        assert "answer" in data, "Missing 'answer' field in output"
        assert isinstance(data["answer"], str), "'answer' should be a string"
        assert len(data["answer"]) > 0, "'answer' should not be empty"

        assert "tool_calls" in data, "Missing 'tool_calls' field in output"
        assert isinstance(data["tool_calls"], list), "'tool_calls' should be an array"
