import test from 'node:test'
import assert from 'node:assert/strict'
import {matchesReplay} from '../app/replay-time.ts'
const bars=['09:30','09:45','15:45','16:00'].map(t=>['2026-03-09T'+t+':00-04:00'])
const fill={signal_time:bars[0][0],entry_time:bars[1][0],exit_time:'2026-03-09T20:00:00Z',exit_reason:'session_close'}
const check=(x={},t={},tf='15m')=>matchesReplay(bars,{entry:1,exit:2,...x},{...fill,...t},tf)
test('New York close belongs to the final regular candle',()=>{
 assert.ok(check())
 assert.ok(!check({exit:3}))
 assert.ok(!check({}, {},'1h'))
})
test('protective fills retain their exact bar-open timestamps',()=>{
 for(const exit_reason of ['SL','TP','time_exit','indicator_exit']){
  assert.ok(!check({}, {exit_reason}))
  assert.ok(check({}, {exit_reason,exit_time:bars[2][0]}))
 }
})
test('invalid replay links fail without indexing missing bars',()=>{
 for(const exit of [-1,0,1.5,4,NaN])assert.ok(!check({exit}))
 assert.ok(!check({}, {signal_time:bars[1][0]}))
})
