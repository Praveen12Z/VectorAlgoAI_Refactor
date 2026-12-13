import test from 'node:test'
import assert from 'node:assert/strict'
import {unpack,csv} from '../app/history.ts'
const fill={entry_time:'2025-01-10',exit_time:'2025-01-11',pnl:50,entry_price:10,exit_price:12}
const row={id:'a',user_id:'u',strategy_yaml:'name: test\nrisk:\n  capital: 25000.0\n  risk_per_trade_pct: 0.5',trade_records:[fill,{...fill,pnl:-25}]}
test('realized balance and drawdown use the saved starting capital',()=>{
 const d=unpack(row,'u','a',2)
 assert.equal(d.net,25)
 assert.equal(d.wins,1)
 assert.equal(d.curve.at(-1).balance,25025)
 assert.equal(d.curve.at(-1).drawdown,-25/25050*100)
 assert.equal(unpack({...row,strategy_yaml:''},'u','a',2).curve.at(-1).balance,25)
})
test('reject other accounts, mismatched tests and missing trades',()=>{
 for(const args of [['other','a',2],['u','b',2],['u','a',3]])assert.throws(()=>unpack(row,...args))
})
test('export protects spreadsheet cells and preserves losses',()=>{
 const line=csv([{...fill,pnl:-25,exit_reason:'=1+1'}])
 assert.ok(line.includes(',-25,'))
 assert.ok(line.includes("'=1+1"))
})
