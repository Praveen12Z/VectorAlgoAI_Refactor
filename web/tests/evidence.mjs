import test from "node:test";
import assert from "node:assert/strict";
import {ruleBars,exampleData,pct} from "../app/evidence.ts";
test("separate cumulative filters by direction",()=>{
 const r=ruleBars({signal_diagnostics:{signal_bars_with_next_open:100,rules:[{side:"long",rule_number:1,passed_cumulatively:90},{side:"long",rule_number:2,passed_cumulatively:20},{side:"short",rule_number:1,passed_cumulatively:50}]}});
 assert.deepEqual(r.map(x=>x.removed),[10,70,50]);
 assert.equal(pct(0,0),0);assert.equal(pct(41,30),100);
});
test("use exit month and distinguish negative contributions from net",()=>{
 const t=(date,pnl)=>["","",date,0,0,0,0,pnl,0,"indicator_exit"];
 const r=exampleData([t("2024-05-01",25),t("2024-05-23",-10),t("2024-06-03",2)]);
 assert.equal(r.outcomes[0].loss_sum,-10);assert.equal(r.outcomes[0].net,17);
 assert.equal(r.months[0].net_realized_pnl,15);assert.equal(r.months.length,2);
});
