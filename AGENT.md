# Lab Assistant Agent

A CLI agent with tools and an agentic loop for answering questions about project documentation.

## Architecture

```
User question → agent.py → LLM (with tools) → Agentic Loop → JSON answer
```

## LLM Provider

**Provider:** Qwen Code API (self-hosted on VM)
**Model:** `qwen3-coder-plus`

**Why Qwen Code:**
- 1000 free requests per day
- Works from Russia without VPN
- No credit card required
- OpenAI-compatible API with tool calling support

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
uv run agent.py "How do you resolve a merge conflict?"
```

**Output:**
```json
{
  "answer": "To resolve a merge conflict, choose which version to keep, remove conflict markers, and commit.",
  "source": "wiki/git.md#merge-conflict",
  "tool_calls": [
    {"tool": "list_files", "args": {"path": "wiki"}, "result": "..."},
    {"tool": "read_file", "args": {"path": "wiki/git.md"}, "result": "..."}
  ]
}
```

## Output Format

The agent outputs a single JSON line to stdout:

```json
{
  "answer": "The LLM's response text",
  "source": "wiki/file.md#section-anchor",
  "tool_calls": [
    {
      "tool": "tool_name",
      "args": {"arg_name": "value"},
      "result": "tool output"
    }
  ]
}
```

- `answer` (string): The LLM's answer to the question
- `source` (string): Reference to the wiki file and section used
- `tool_calls` (array): All tool calls made during execution

## Tools

The agent has two tools for navigating and reading the project repository:

### `read_file`

Read the contents of a file from the project repository.

**Parameters:**
- `path` (string): Relative path from project root (e.g., `wiki/git-workflow.md`)

**Returns:** File contents as a string, or an error message.

**Security:** Rejects paths containing `..` to prevent directory traversal.

### `list_files`

List files and directories in a directory.

**Parameters:**
- `path` (string): Relative directory path from project root (e.g., `wiki`)

**Returns:** Newline-separated listing of entries, or an error message.

**Security:** Rejects paths containing `..` to prevent directory traversal.

## Agentic Loop

The agent uses an iterative loop to answer questions:

```
1. Send user question + tool definitions to LLM
2. Parse LLM response
3. If tool_calls present:
   a. Execute each tool
   b. Append tool results as "tool" role messages
   c. Send back to LLM (go to step 2)
4. If no tool_calls (final answer):
   a. Extract answer and source
   b. Output JSON and exit
5. If 10 tool calls reached → stop and get final answer
```

### Message Format

Messages follow OpenAI chat format:

```python
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": user_question},
    # After tool calls:
    {"role": "assistant", "content": None, "tool_calls": [...]},
    {"role": "tool", "tool_call_id": "...", "content": tool_result},
]
```

### System Prompt

The system prompt instructs the LLM to:

1. Use `list_files` to discover relevant wiki files
2. Use `read_file` to read specific files for details
3. Always cite sources as `filepath#section-anchor`
4. Make one tool call at a time and wait for results
5. Provide a final answer after gathering enough information

## Error Handling

- All debug/progress output goes to stderr
- Exit code 0 on success
- Non-zero exit code on errors (timeout, network issues, API errors)
- 60 second timeout for LLM responses
- Maximum 10 tool calls per question

## Implementation Details

### Components

1. **Environment Loading** (`AgentSettings`)
   - Uses `pydantic-settings` to load `.env.agent.secret`
   - Validates required fields: `llm_api_key`, `llm_api_base`

2. **Tools** (`tool_read_file`, `tool_list_files`)
   - Path security validation (no `..` traversal)
   - Error handling for missing files/directories

3. **LLM Client** (`call_llm`)
   - Uses `httpx` for HTTP requests
   - Sends tool definitions with each request
   - Handles timeouts and API errors

4. **Agentic Loop** (`run_agentic_loop`)
   - Maintains message history
   - Executes tool calls and appends results
   - Extracts source from final answer

5. **Source Extraction** (`extract_source_from_content`)
   - Regex-based extraction of `wiki/file.md#section` patterns

### Data Flow

```
1. Parse command-line argument (question)
2. Load environment variables from .env.agent.secret
3. Initialize messages with system prompt + user question
4. Loop (max 10 iterations):
   a. Call LLM with messages + tool definitions
   b. If no tool_calls: extract answer/source, return
   c. Execute each tool call
   d. Append tool results to messages
5. Build output JSON
6. Print to stdout
7. Exit with code 0
```

## Testing

Run the regression tests:

```bash
uv run pytest backend/tests/unit/test_agent.py -v
```

Tests verify:
- Valid JSON output with required fields
- Tool calls are made for documentation questions
- Source references are included

## Example Session

```
$ uv run agent.py "What files are in the wiki?"

[Iteration 1/10]
Calling LLM at http://10.93.25.59:42005/v1/chat/completions...
LLM requested 1 tool call(s)
  Executing tool: list_files({'path': 'wiki'})
  Result: api.md
architectural-views.md
...

{"answer": "The wiki contains 72 files including: api.md, git.md, git-workflow.md, docker.md, ...", "source": "", "tool_calls": [{"tool": "list_files", "args": {"path": "wiki"}, "result": "..."}]}
```

## Future Work (Task 3)

- Add tools for querying the backend API (`query_api`)
- Add tools for running commands (`run_command`)
- Enhance system prompt with domain knowledge
- Improve source extraction with better heuristics
