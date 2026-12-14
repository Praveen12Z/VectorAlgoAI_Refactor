import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnose} from '../app/diagnosis.ts';
const row={month:'2026-01',bars:20,entries:2,closed_trades:2,net_realized_pnl:-3};
test("use reconciled closed P&L and detect cost drag",()=>{
 const d=diagnose({num_trades:2,total_trading_cost:5,monthly_activity:[row]});
 assert.equal(d.net,-3);assert.equal(d.average,-1.5);assert.match(d.findings.join(' '),/erased a gross gain of 2.00/);
});
test("missing and partial ledgers stay unknown",()=>{
 for(const monthly_activity of [undefined,[],[row],[row,row],[null]])assert.equal(diagnose({num_trades:4,monthly_activity}).net,null);
});
test("zero signal bars and missing diagnostics are distinct",()=>{
 assert.match(diagnose({num_trades:0,signal_diagnostics:{qualifying_signal_bars:0}}).findings[0],/No completed bar/);
 assert.match(diagnose({num_trades:0}).findings[0],/No trades closed/);
});
test("largest blocker first with zero counts omitted",()=>{
 const d=diagnose({num_trades:31,signal_diagnostics:{blocked_session:3,blocked_size:4,blocked_cooldown:0}});
 assert.deepEqual(d.blocked.map(x=>x.count),[4,3]);
});
