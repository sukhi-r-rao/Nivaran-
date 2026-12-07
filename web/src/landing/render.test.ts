import { describe, expect, it } from "vitest";
import site from "../data/site.json";
import type { SiteData } from "../data/types";
import { changedSpan, diffLines, fill, highlight, parseDiff, PENDING, renderPage, testFiles } from "./render";

const data = site as unknown as SiteData;

describe("fill", () => {
  it("writes values and filters", () => {
    expect(fill("{{datasets.quixbugs.count}} bugs", data)).toBe(`${data.datasets.quixbugs.count} bugs`);
    expect(fill("{{setups.length|Words}}", data)).toBe("Seven");
    expect(fill("{{x|pct}}", { x: 0.125 } as unknown as SiteData)).toBe("13%");
  });
  it("marks missing values as pending, never 0", () => {
    expect(fill("{{nope.nothing}}", data)).toBe(PENDING);
    expect(fill("{{v}}", { v: null } as unknown as SiteData)).toBe(PENDING);
    expect(fill("{{v|stars}}", { v: null } as unknown as SiteData)).toBe("");
  });
  it("escapes text", () => {
    expect(fill("{{v}}", { v: "<b>" } as unknown as SiteData)).toBe("&lt;b&gt;");
  });
  it("rejects unknown filters and blocks", () => {
    expect(() => fill("{{v|zzz}}", { v: 1 } as unknown as SiteData)).toThrow();
    expect(() => renderPage("<!--@nope-->", data)).toThrow();
  });
});

describe("diffs", () => {
  const diff = "--- a/p/gcd.py\n+++ b/p/gcd.py\n@@ -2,3 +2,3 @@\n     if b:\n-        return gcd(a % b, b)\n+        return gcd(b, a % b)\n \n";
  it("parses line numbers", () => {
    const { file, hunks } = parseDiff(diff);
    expect(file).toBe("p/gcd.py");
    expect(hunks[0].lines.map((l) => [l.type, l.old, l.new])).toEqual([
      ["ctx", 2, 2],
      ["del", 3, null],
      ["add", null, 3],
    ]);
  });
  it("marks the changed words", () => {
    expect(changedSpan("gcd(a % b, b)", "gcd(b, a % b)")).toEqual(["gcd(", "a % b,", "b, a %", " b)"]);
  });
  it("uses the target/suggestion pair for a one-line change", () => {
    const html = diffLines(parseDiff(diff).hunks[0]);
    expect(html).toContain("data-diff-target");
    expect(html).toContain("data-diff-sug");
  });
  it("highlights without losing text", () => {
    const html = highlight('def f(x): return "a" + 1');
    expect(html.replace(/<[^>]+>/g, "").replace(/&quot;/g, '"')).toBe('def f(x): return "a" + 1');
    expect(html).toContain('<span class="k">def</span>');
  });
});

describe("page", () => {
  it("renders every block from the real data with no token left", () => {
    const html = renderPage(
      "<!--@hero-rows--><!--@hero-card--><!--@history-rows--><!--@gcd-diff--><!--@terminal--><!--@feedback-card--><!--@review-card-->{{gcd.fastest_s}}",
      data,
    );
    expect(html).not.toMatch(/\{\{|<!--@/);
  });
  it("never lists a test file as patched", () => {
    for (const r of data.runs) for (const f of testFiles(r)) expect(r.files).not.toContain(f);
  });
});
