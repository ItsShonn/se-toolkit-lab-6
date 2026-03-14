# Task 1: Call an LLM from Code - Implementation Plan

## LLM Provider and Model

**Provider:** Qwen Code API (self-hosted on VM)
**Model:** `qwen3-coder-plus`

**Reasoning:**
- 1000 free requests per day
- Works from Russia without VPN
- No credit card required
- OpenAI-compatible API (easy integration)
- Strong tool calling capabilities (needed for Tasks 2-3)

**Configuration:**
- API Base: `http://10.93.25.59:42005/v1`
- Model: `qwen3-coder-plus`
- API Key: stored in `.env.agent.secret`

## Agent Architecture

### Input/Output Flow

```
Command line argument → agent.py → LLM API call → JSON response → stdout
```

### Components

1. **Environment Loading**
   - Read `.env.agent.secret` for `LLM_API_KEY`, `LLM_API_BASE`, `LLM_MODEL`
   - Use `pydantic-settings` (already in project dependencies)

2. **LLM Client**
   - Use `httpx` (already in project dependencies) for HTTP requests
   - Call OpenAI-compatible `/v1/chat/completions` endpoint
   - Send user question as a single message
   - Parse the response to extract the answer

3. **Output Formatting**
   - Build JSON object with required fields:
     - `answer`: the LLM's response text
     - `tool_calls`: empty array `[]` (populated in Task 2)
   - Output single JSON line to stdout
   - All debug/logging output to stderr

4. **Error Handling**
   - Timeout: 60 seconds max for LLM response
   - Network errors: report to stderr, exit non-zero
   - API errors: report to stderr, exit non-zero
   - Invalid responses: report to stderr, exit non-zero

### Data Flow

```
1. Parse command-line argument (question)
2. Load environment variables from .env.agent.secret
3. Build HTTP request to LLM API:
   - POST {LLM_API_BASE}/chat/completions
   - Headers: Authorization: Bearer {LLM_API_KEY}, Content-Type: application/json
   - Body: {"model": "{LLM_MODEL}", "messages": [{"role": "user", "content": "{question}"}]}
4. Send request with timeout
5. Parse response JSON
6. Extract answer from response.choices[0].message.content
7. Build output: {"answer": "...", "tool_calls": []}
8. Print to stdout
9. Exit with code 0
```

## Testing Strategy

**Regression Test:** `backend/tests/unit/test_agent.py`

Test will:
1. Run `agent.py` as subprocess with a simple question
2. Capture stdout
3. Parse JSON output
4. Assert `answer` field exists and is non-empty string
5. Assert `tool_calls` field exists and is an array

## File Structure

```
se-toolkit-lab-6/
├── agent.py              # Main CLI entry point
├── .env.agent.secret     # LLM credentials (gitignored)
├── AGENT.md              # Documentation
└── plans/
    └── task-1.md         # This plan
```

## Implementation Steps

1. Create `plans/task-1.md` (this file)
2. Create `agent.py` with:
   - Argument parsing
   - Environment loading
   - HTTP client for LLM calls
   - JSON output formatting
3. Update `AGENT.md` with architecture documentation
4. Create unit test in `backend/tests/unit/test_agent.py`
5. Test manually with sample questions
6. Run regression test
