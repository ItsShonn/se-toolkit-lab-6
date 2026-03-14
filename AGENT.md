# Lab Assistant Agent

A CLI agent that answers questions using an LLM.

## Architecture

```
User question → agent.py → LLM API → JSON answer
```

## LLM Provider

**Provider:** Qwen Code API (self-hosted on VM)
**Model:** `qwen3-coder-plus`

**Why Qwen Code:**
- 1000 free requests per day
- Works from Russia without VPN
- No credit card required
- OpenAI-compatible API

## Configuration

The agent reads configuration from `.env.agent.secret`:

```text
LLM_API_KEY=your-api-key
LLM_API_BASE=http://<vm-ip>:<port>/v1
LLM_MODEL=qwen3-coder-plus
```

> **Note:** This is different from `.env.docker.secret` which contains the backend LMS API key.

## Usage

```bash
uv run agent.py "Your question here"
```

### Example

```bash
uv run agent.py "What does REST stand for?"
```

**Output:**
```json
{"answer": "Representational State Transfer.", "tool_calls": []}
```

## Output Format

The agent outputs a single JSON line to stdout:

```json
{
  "answer": "The LLM's response text",
  "tool_calls": []
}
```

- `answer` (string): The LLM's answer to the question
- `tool_calls` (array): Empty for Task 1, populated in Task 2 when tools are added

## Error Handling

- All debug/progress output goes to stderr
- Exit code 0 on success
- Non-zero exit code on errors (timeout, network issues, API errors)
- 60 second timeout for LLM responses

## Implementation Details

### Components

1. **Environment Loading** (`AgentSettings`)
   - Uses `pydantic-settings` to load `.env.agent.secret`
   - Validates required fields: `llm_api_key`, `llm_api_base`

2. **LLM Client** (`call_llm`)
   - Uses `httpx` for HTTP requests
   - Calls OpenAI-compatible `/v1/chat/completions` endpoint
   - Handles timeouts and API errors

3. **Output Formatting** (`main`)
   - Parses command-line argument
   - Builds JSON output with required fields
   - Outputs to stdout

### Data Flow

```
1. Parse command-line argument (question)
2. Load environment variables from .env.agent.secret
3. Build HTTP POST request to LLM API
4. Send request with 60s timeout
5. Parse response JSON
6. Extract answer from response.choices[0].message.content
7. Build output: {"answer": "...", "tool_calls": []}
8. Print to stdout
9. Exit with code 0
```

## Testing

Run the regression test:

```bash
uv run pytest backend/tests/unit/test_agent.py -v
```

The test verifies:
- Agent exits with code 0
- Output is valid JSON
- `answer` field exists and is non-empty string
- `tool_calls` field exists and is an array

## Future Work (Tasks 2-3)

- Add tools for querying the backend API
- Implement agentic loop for multi-step reasoning
- Populate `tool_calls` array with tool usage information
