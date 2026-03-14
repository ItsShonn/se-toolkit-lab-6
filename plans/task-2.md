# Task 2: The Documentation Agent - Implementation Plan

## Overview

Extend the agent from Task 1 with an **agentic loop** and two tools (`read_file`, `list_files`) to navigate and read the project wiki.

## LLM Provider and Model

**Provider:** Qwen Code API (self-hosted on VM)
**Model:** `qwen3-coder-plus`

Same as Task 1 - provides strong tool calling capabilities.

## Tool Definitions

### 1. `read_file`

**Purpose:** Read contents of a file from the project repository.

**Schema:**
```json
{
  "name": "read_file",
  "description": "Read a file from the project repository",
  "parameters": {
    "type": "object",
    "properties": {
      "path": {
        "type": "string",
        "description": "Relative path from project root (e.g., 'wiki/git-workflow.md')"
      }
    },
    "required": ["path"]
  }
}
```

**Implementation:**
- Accept `path` parameter
- Validate path doesn't contain `../` (path traversal protection)
- Resolve path relative to project root
- Return file contents as string, or error message if file doesn't exist

### 2. `list_files`

**Purpose:** List files and directories at a given path.

**Schema:**
```json
{
  "name": "list_files",
  "description": "List files and directories in a directory",
  "parameters": {
    "type": "object",
    "properties": {
      "path": {
        "type": "string",
        "description": "Relative directory path from project root (e.g., 'wiki')"
      }
    },
    "required": ["path"]
  }
}
```

**Implementation:**
- Accept `path` parameter
- Validate path doesn't contain `../` (path traversal protection)
- Resolve path relative to project root
- Return newline-separated listing of entries

## Path Security

Both tools must prevent directory traversal attacks:

1. Reject any path containing `../` or `..\\`
2. Resolve the full path and verify it's within project root
3. Use `os.path.realpath()` to resolve symlinks and verify containment

```python
def is_safe_path(project_root: Path, requested_path: str) -> bool:
    """Check if path is within project root (no directory traversal)."""
    if ".." in requested_path:
        return False
    full_path = (project_root / requested_path).resolve()
    return str(full_path).startswith(str(project_root.resolve()))
```

## Agentic Loop

The agentic loop enables multi-step reasoning:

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
5. If 10 tool calls reached → stop and use current answer
```

### Message Format

Messages sent to LLM follow OpenAI chat format:

```python
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": user_question},
    # After tool calls:
    {"role": "assistant", "content": None, "tool_calls": [...]},
    {"role": "tool", "tool_call_id": "...", "content": tool_result},
]
```

### System Prompt Strategy

The system prompt instructs the LLM to:

1. Use `list_files` to discover wiki files
2. Use `read_file` to find specific information
3. Always include a source reference (file path + section anchor)
4. Call tools step-by-step, not all at once
5. Stop when enough information is gathered

Example system prompt:
```
You are a documentation assistant. You have access to tools to read files 
and list directories in a project wiki.

When answering questions:
1. First use list_files to discover relevant wiki files
2. Then use read_file to read specific files for details
3. Always cite your source as: filepath#section-anchor
4. Make one tool call at a time and wait for results

Available tools:
- list_files(path: str): List files in a directory
- read_file(path: str): Read contents of a file
```

## Output Format

```json
{
  "answer": "The final answer text",
  "source": "wiki/git-workflow.md#resolving-merge-conflicts",
  "tool_calls": [
    {
      "tool": "list_files",
      "args": {"path": "wiki"},
      "result": "git-workflow.md\n..."
    },
    {
      "tool": "read_file",
      "args": {"path": "wiki/git-workflow.md"},
      "result": "..."
    }
  ]
}
```

## Implementation Steps

1. Create `plans/task-2.md` (this file)
2. Update `agent.py`:
   - Add tool definitions (schemas for function calling)
   - Implement `read_file` and `list_files` functions
   - Add path security validation
   - Implement agentic loop with message history
   - Extract source from LLM response or infer from tool usage
3. Update `AGENT.md` with tools and loop documentation
4. Add 2 regression tests:
   - Test with merge conflict question (expects `read_file`)
   - Test with wiki files question (expects `list_files`)

## Testing Strategy

**Test 1: Merge Conflict Question**
```python
question = "How do you resolve a merge conflict?"
# Expected: read_file tool called, source contains wiki/git-workflow.md
```

**Test 2: Wiki Files Question**
```python
question = "What files are in the wiki?"
# Expected: list_files tool called
```

## File Structure Changes

```
se-toolkit-lab-6/
├── agent.py              # Updated with tools + agentic loop
├── AGENT.md              # Updated documentation
└── plans/
    ├── task-1.md         # Task 1 plan
    └── task-2.md         # This plan
```
