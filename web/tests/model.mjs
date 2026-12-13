import test from "node:test";
import assert from "node:assert/strict";
import { summarize } from "../app/model.ts";
import ledger from "../app/ledger.json" with { type: "json" };
test("VA-003 full published run", () => {
  const s = summarize(ledger.pull);
  assert.equal(s.curve.length, 145);
  assert.equal(s.pnl.toFixed(2), "3134.08");
  assert.equal(s.wins, 91);
  assert.equal(s.factor, "1.61");
});
test("unbroken account across sample boundary", () => {
  const d = summarize(ledger.pull.slice(0, 100));
  const h = summarize(ledger.pull.slice(100), d.curve.at(-1).balance);
  assert.equal(h.curve.length, 45);
  assert.equal(h.percent.toFixed(2), "3.04");
  assert.equal(h.dd.toFixed(2), "-1.09");
  assert.equal(h.curve.at(-1).balance.toFixed(2), "28134.08");
});
test("EMA recorded scenarios", () => {
  for (const t of ["45", "50"]) {
    const b = summarize(ledger.base_cost[t]),
      d = summarize(ledger.double_cost[t]);
    assert.equal(b.curve.length, t === "45" ? 14 : 11);
    assert.equal(d.curve.length, b.curve.length);
    assert.ok(d.pnl < b.pnl);
  }
});
