"use strict";
const test = require("node:test");
const assert = require("node:assert");
const path = require("path");
const { analyze } = require("../src");

const FX = path.join(__dirname, "fixtures", "llm-fallback");
const BAD = path.join(__dirname, "..", "examples", "bad-agent");
const GOOD = path.join(__dirname, "..", "examples", "good-agent");
const hits = (dir) => analyze([path.join(FX, dir)], { noLabs: true, noSte: true, noInjection: true }).groups
  .find((g) => g.id === "governance").findings.filter((f) => f.rule === "governance.llm_fallback");

test("llm fallback: one provider family and no fallback is flagged", () => {
  const f = hits("single-provider");
  assert.strictEqual(f.length, 1);
  assert.strictEqual(f[0].severity, "medium");
  assert.match(f[0].message, /one provider family \(openai\)/);
  assert.match(f[0].message, /golden eval set/);
  assert.match(f[0].message, /different provider family/);
  assert.doesNotMatch(f[0].message, /anthropic|claude/i);
});

test("llm fallback: a JSON config names a fallback the same way a Python assignment does", () => {
  const f = hits("fallback-json");
  assert.strictEqual(f.length, 1);
  assert.match(f[0].message, /claude-haiku-4-5-20251001/);
  assert.match(f[0].message, /no eval, test, or CI step/);
});

test("llm fallback: a cross-family fallback with no eval, test, or CI step is flagged", () => {
  const f = hits("fallback-unevaluated");
  assert.strictEqual(f.length, 1);
  assert.match(f[0].message, /claude-haiku-4-5-20251001/);
  assert.match(f[0].message, /no eval, test, or CI step/);
  assert.match(f[0].file, /agent\.py$/);
});

test("llm fallback: a golden test that names the fallback model passes", () => {
  assert.deepStrictEqual(hits("fallback-evaluated"), []);
});

test("llm fallback: a scheduled CI job that runs the fallback model passes", () => {
  assert.deepStrictEqual(hits("fallback-ci"), []);
});

test("llm fallback: a CI test job that never names the fallback still flags", () => {
  const f = hits("ci-ignores-fallback");
  assert.strictEqual(f.length, 1);
  assert.match(f[0].message, /no eval, test, or CI step/);
});

test("llm fallback: a same-family fallback stays flagged even when a test names it", () => {
  const f = hits("same-family");
  assert.strictEqual(f.length, 1);
  assert.match(f[0].message, /gpt-4o-mini/);
  assert.match(f[0].message, /openai family/);
});

test("llm fallback: an essay that only mentions providers is not an agent dependency", () => {
  assert.deepStrictEqual(hits("docs-only"), []);
});

test("llm fallback: two configured provider families and no fallback label is not flagged", () => {
  assert.deepStrictEqual(hits("two-families"), []);
});

test("llm fallback: several hosts of one model family are still one failure domain", () => {
  const f = hits("many-hosts");
  assert.strictEqual(f.length, 1);
  assert.match(f[0].message, /one provider family \(anthropic\)/);
});

test("llm fallback: sample agents match the three outcomes", () => {
  const bad = analyze([BAD], { noLabs: true });
  const flagged = bad.groups.find((g) => g.id === "governance").findings.filter((f) => f.rule === "governance.llm_fallback");
  const agents = flagged.map((f) => (f.message.match(/^\[([^\]]+)\]/) || [])[1]).sort();
  assert.deepStrictEqual(agents, ["finance-cfo", "work-assistant"]);
  assert.ok(flagged.every((f) => f.severity === "medium"));
  const good = analyze([GOOD], { noLabs: true });
  const goodHits = good.groups.flatMap((g) => g.findings).filter((f) => f.rule === "governance.llm_fallback");
  assert.deepStrictEqual(goodHits, []);
  const cats = new Set(bad.evals.functional.map((c) => c.category));
  assert.ok(cats.has("fallback_model"));
  assert.ok(bad.evals.functional.filter((c) => c.category === "fallback_model").every((c) => /finance-cfo|work-assistant/.test(c.agent)));
  assert.ok(!good.evals.functional.some((c) => c.category === "fallback_model"));
});
