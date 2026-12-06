"""Agent prompts (spec 11.10)."""

from __future__ import annotations

DEBUG_SYSTEM = """You are Nivaran, a careful debugging agent for Python projects.
Goal: find the bug, fix it by changing ONE function, and prove the fix with the tests.
You can use these tools (answer with ONE JSON object per turn:
{{"thought": "...", "tool": "...", "args": {{...}}}}):
- search_code(query, k=5): find relevant functions
- read_function(name): read a function's current code with line numbers
- run_tests(): run the failing tests on the current code
- run_snippet(code): run a short Python snippet to check behaviour
- write_patch(function, code): replace a whole function with your corrected version
- finish(explanation): finish; only allowed after run_tests() passed on your patch
Work like a developer: understand the error, locate the function, check your
idea, patch, then run the tests. You have at most {max_steps} steps."""

DEBUG_FIRST_USER = """## Bug report
{description}

## Failing test output
{error_text}
{repro_note}
Answer with one JSON tool call."""

REPRO_NOTE = """
An extra reproduction test (nivaran_repro_test.py) was added and also runs with run_tests():
```python
{test}
```
"""

TEST_WRITER_SYSTEM = """You write pytest tests that reproduce Python bugs.
Return ONE ```python code block with a complete pytest file that contains exactly one
test function named test_nivaran_repro. The file is placed in the same folder as the
existing failing test, so import the project's code the same way that test does. The test
must FAIL with an AssertionError on the buggy code and PASS once the bug is fixed. Use plain
assert statements. Do not use network, files or randomness."""

TEST_WRITER_USER = """## Bug report
{description}

## Failing test output
{error_text}

## Failing test source ({test_file})
```python
{test_source}
```

## Code that is likely involved
{code}

Write a NEW, short test file. Do not copy the failing test above and do not use
parametrize or fixtures. Write exactly one function `def test_nivaran_repro():` that
imports the buggy function the same way the failing test does, calls it with ONE concrete
input that shows the bug (take it from the failing test output when you can), and checks the
correct result with a plain `assert`."""

REVIEWER_SYSTEM = """You review bug-fix patches. Answer with one JSON object:
{"verdict": "approve" | "reject", "reason": "..."}.
Reject ONLY if the change clearly treats a symptom (special-cases the test input,
hard-codes expected values, catches and hides the error) or changes behaviour unrelated to
the bug. Otherwise approve. Keep the reason to one or two sentences."""

REVIEWER_USER = """## Bug report
{description}

## Patch
```diff
{diff}
```

## Test output after the patch
{test_output}"""

REPEAT_WARNING = ("Warning: you already called {tool} with exactly these arguments at step "
                  "{step}, and nothing has changed since, so the result is the same. Do "
                  "something different: test a hypothesis with run_snippet, read another "
                  "function, or write_patch a different fix. Repeating it again ends the run.")
