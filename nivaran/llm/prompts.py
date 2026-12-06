"""Pipeline prompt templates (spec 11.7), used exactly as written."""

from __future__ import annotations

from .. import config
from ..datasets.base import Bug
from ..runner import TestResult
from ..types import RetrievalResult

SYSTEM = """You are an expert Python developer who fixes bugs.
You will get a bug report, the output of a failing test, and code from the project.
Find the function that contains the bug and return the COMPLETE corrected version of
that one function, in a single ```python code block.
Rules:
- Return exactly one function (or one method, written with its normal indentation removed).
- Keep the same name and parameters unless the bug is in the signature itself.
- Change as little as possible. Do not add prints, comments about the fix, or new imports
  unless they are required by the fix.
- After the code block, write one line starting with "Explanation:"."""

FIRST_USER = """## Bug report
{description}

## Failing test output
{error_text}

## Code from the project
{code}

## Task
Return the complete corrected function."""

CHUNK_BLOCK = """### {file} lines {start}-{end} ({qualname})
```python
{source}
```"""

NO_CODE = "No code is provided."

FEEDBACK = """Your fix was applied, but the tests still do not pass.

## Your change
```diff
{diff}
```

## Test output after your change
{new_error_text}

Return a new complete corrected function. Do not repeat the same change."""

PARSE_FEEDBACK = ("Your reply could not be used: {parse_error}. Return the complete corrected "
                  "function in one ```python block.")


def error_text(result: TestResult | None) -> str:
    """Failure text for a prompt, keeping the last ERROR_CHAR_BUDGET characters."""
    if result is None:
        return ""
    text = (result.first_failure or result.output_tail or f"status: {result.status}").strip()
    return text[-config.ERROR_CHAR_BUDGET:]


def code_section(ret: RetrievalResult | None) -> str:
    """Retrieved chunks in rank order until CONTEXT_CHAR_BUDGET is reached."""
    if ret is None or not ret.chunks:
        return NO_CODE
    blocks: list[str] = []
    used = 0
    for sc in ret.chunks:
        c = sc.chunk
        block = CHUNK_BLOCK.format(file=c.file, start=c.start_line, end=c.end_line,
                                   qualname=c.qualname, source=c.source)
        if blocks and used + len(c.source) > config.CONTEXT_CHAR_BUDGET:
            break
        blocks.append(block)
        used += len(c.source)
    return "\n\n".join(blocks)


def first_user_msg(bug: Bug, failure: TestResult, ret: RetrievalResult | None) -> str:
    """The first user message of a pipeline repair."""
    return FIRST_USER.format(description=bug.description, error_text=error_text(failure),
                             code=code_section(ret))


def feedback_msg(diff: str | None, result: TestResult | None,
                 parse_error: str | None = None) -> str:
    """Feedback-round message: either the parse error, or the diff and new test output."""
    if parse_error is not None:
        return PARSE_FEEDBACK.format(parse_error=parse_error)
    return FEEDBACK.format(diff=(diff or "").rstrip("\n"), new_error_text=error_text(result))
