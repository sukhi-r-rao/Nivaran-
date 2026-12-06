// All landing-page copy. Facts here match the code in nivaran/ and experiments/.

export const links = {
  repo: "https://github.com/sukhi-r-rao/Nivaran-",
  app: "/app",
};

export const nav = [
  { label: "How it works", href: "#how" },
  { label: "Modes", href: "#modes" },
  { label: "Results", href: "#results" },
  { label: "Safety", href: "#safety" },
  { label: "Get started", href: "#start" },
];

export const hero = {
  kicker: "Test-verified bug repair for Python",
  title: ["Bugs found.", "Fixes proven."],
  text: "Nivaran finds the faulty function in a Python project, rewrites it with a language model, and keeps the fix only when the project's own tests pass.",
  primary: "Open the app",
  secondary: "See how it works",
  terminal: [
    { t: "$ nivaran repair quixbugs/gcd", c: "cmd" },
    { t: "FAILED test_gcd.py::test_gcd  assert 1 == 3", c: "err" },
    { t: "retrieved 5 suspects · gcd() ranked #1", c: "dim" },
    { t: "attempt 1 · 5 passed, 1 failed  → retry", c: "retry" },
    { t: "attempt 2 · 6 passed in 0.42s  ✓ verified", c: "ok" },
  ],
  facts: [
    { k: "Local model", v: "Qwen2.5-Coder 7B" },
    { k: "Retrieval", v: "Stack trace + BM25 + embeddings" },
    { k: "Verification", v: "Your tests, in a sandbox" },
  ],
  sceneLabel:
    "A 3D constellation of a Python project: every glowing node is a function, lines are calls. One node turns red when a test fails, a scan finds it, and it turns gold when the fix passes the tests.",
};

export const benchmarks = ["QuixBugs · 40 Python bugs", "BugsInPy · real projects", "32 planted bugs", "Your own project (.zip)"];

export const problem = {
  kicker: "The problem",
  title: "A fix you can't verify isn't a fix.",
  text: "Language models write convincing patches. Convincing is not the same as correct. Nivaran is built around one rule: a patch counts only after the tests have run.",
  items: [
    {
      title: "It edits the wrong place",
      text: "The patch lands in a function that was never broken.",
      answer: "Hybrid retrieval ranks every function by three signals before anything is rewritten.",
      icon: "target",
    },
    {
      title: "It never runs the tests",
      text: "The fix reads well, and nobody knows if it holds.",
      answer: "Every attempt is applied to a temporary copy and the project's tests run on it.",
      icon: "flask",
    },
    {
      title: "It hides the symptom",
      text: "Tests go green because the failure is masked, not fixed.",
      answer: "In agent mode a reviewer reads the patch and rejects symptom-hiding fixes.",
      icon: "eye",
    },
  ],
};

export const story = {
  kicker: "How it works",
  title: "From a failing test to a proven patch.",
  stages: [
    {
      n: "01",
      title: "Reproduce",
      text: "The tests run on the buggy code first. The failure and its stack trace become the starting clue.",
      code: "FAILED tests/test_pages.py::test_last_page\nAssertionError: expected 10 items, got 9",
      tone: "err",
    },
    {
      n: "02",
      title: "Index",
      text: "tree-sitter splits every file into functions. Each one becomes a node; calls become the lines between them.",
      code: "indexed 94 functions in 7 files  (0.31s)",
      tone: "dim",
    },
    {
      n: "03",
      title: "Retrieve",
      text: "The stack trace, keyword search (BM25) and meaning search (code embeddings) each rank the functions. Reciprocal rank fusion merges them into five suspects.",
      code: "#1 pages.paginate()   0.93\n#2 pages.page_count() 0.71\n#3 views.list_items() 0.58",
      tone: "dim",
    },
    {
      n: "04",
      title: "Generate",
      text: "A local model rewrites only the top suspect. Nothing else in the project changes.",
      code: "-    if page < total:\n+    if page <= total:",
      tone: "diff",
    },
    {
      n: "05",
      title: "Validate & retry",
      text: "The patch is applied to a temporary copy and the tests run with timeouts. A failure goes back to the model, up to three rounds.",
      code: "attempt 1 · 5 passed, 1 failed  → retry\nattempt 2 · 6 passed",
      tone: "retry",
    },
    {
      n: "06",
      title: "Proof",
      text: "You get the diff with its evidence: what was searched, every attempt, and the passing test run.",
      code: "6 passed in 0.42s  ✓ verified",
      tone: "ok",
    },
  ],
};

export const modes = {
  kicker: "Two ways to repair",
  title: "A fixed pipeline, or an agent that investigates.",
  pipeline: {
    name: "Pipeline",
    text: "Reproduce, retrieve, generate, validate, retry. The same steps for every bug, which makes it fast, cheap and easy to measure.",
    points: ["Hybrid, plain RAG, whole-file or no retrieval", "0, 1 or 3 feedback rounds", "One function rewritten per attempt"],
  },
  agent: {
    name: "Agent",
    text: "Three roles, each with one job. If the agent gets stuck, the pipeline takes over.",
    roles: [
      { name: "Test-writer", text: "Writes one extra test that reproduces the bug. It is kept only if it fails on the buggy code." },
      { name: "Debug agent", text: "Searches, reads, runs and patches by itself, up to 10 steps." },
      { name: "Reviewer", text: "Reads the patch and the test output, and rejects fixes that only hide the symptom." },
    ],
    tools: [
      { name: "search_code", call: 'search_code("last page returns one item fewer")', result: "3 matches: pages.paginate, pages.page_count, views.list_items" },
      { name: "read_function", call: 'read_function("paginate")', result: "src/app/pages.py:41-47" },
      { name: "run_tests", call: "run_tests()", result: "1 failed: test_last_page" },
      { name: "run_snippet", call: 'run_snippet("print(len(paginate(list(range(30)), 3)))")', result: "9  (in the Docker sandbox, no network)" },
      { name: "write_patch", call: 'write_patch("paginate", new_source)', result: "1 line changed" },
      { name: "finish", call: 'finish("off-by-one in the page bound check")', result: "passed on to the reviewer" },
    ],
  },
};

export const appPreview = {
  kicker: "The app",
  title: "Run a repair and watch every step.",
  text: "Pick a benchmark bug or upload your own project. Nivaran streams each step live: the failing test, the ranked suspects, every attempt and its test run, and the final patch to download.",
  cta: "Open the app",
};

export const results = {
  kicker: "What we measure",
  title: "Each part is switched off to see what it adds.",
  text: "Every configuration runs on the same bugs. A fix counts as plausible when the tests pass, and as correct only after a person has reviewed it.",
  configs: [
    { id: "B0", name: "No code context", text: "The bug report only" },
    { id: "B1", name: "Whole file", text: "The buggy file in the prompt" },
    { id: "B2", name: "Plain RAG", text: "Embedding search over chunks" },
    { id: "B3", name: "Code-aware RAG", text: "Stack trace + BM25 + embeddings" },
    { id: "B4", name: "+ Test feedback", text: "Errors go back to the model, 1 or 3 rounds" },
    { id: "B5", name: "Agent", text: "Debug agent with six tools" },
    { id: "B5+", name: "Agent + reviewer", text: "Test-writer, agent and reviewer" },
  ],
  metrics: ["Plausible rate", "Correct rate", "Overfitting rate", "Recall@1 and @5", "McNemar's test"],
  pending: "The full experiment run is in progress. Numbers appear here, read from results/metrics/, as soon as it finishes. None are invented.",
};

export const safety = {
  kicker: "Safety",
  title: "Untrusted code stays in a box.",
  items: [
    { title: "Docker sandbox", text: "Uploaded projects run only in Docker: no network, limited CPU, memory and processes." },
    { title: "Local first", text: "The default model runs on your machine through Ollama. Code never leaves it." },
    { title: "Secrets stay put", text: "An API key is read only from NIVARAN_API_KEY. It is never logged, stored or sent to the browser." },
    { title: "Locked by default", text: "Without NIVARAN_APP_PASSWORD the server only listens on localhost." },
  ],
};

export const start = {
  kicker: "Get started",
  title: "Three commands.",
  steps: [
    { title: "Install", code: "pip install -e .[app]\nollama pull qwen2.5-coder:7b-instruct" },
    { title: "Start the server", code: "python -m nivaran.server" },
    { title: "Open the app", code: "http://127.0.0.1:8765/app" },
  ],
};

export const footer = {
  line: "Every bug has a remedy.",
  credit: "Built by Nikilesh, CSE (AI & ML), Maharaja Institute of Technology Mysore.",
};
