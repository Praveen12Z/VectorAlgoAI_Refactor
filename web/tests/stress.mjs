import {test} from 'node:test';
import assert from 'node:assert/strict';
import {stress,challenge} from '../app/stress.ts';
const fills=Array.from({length:20},(_,i)=>({exit_time:new Date(Date.UTC(2025,0,i+1)).toISOString(),pnl:1}));
test('drawdown shuffles are deterministic and preserve losses',()=>{
 const mixed=fills.map((t,i)=>({...t,pnl:i%2?1:-2}));
 assert.deepEqual(stress(mixed,100),stress(mixed,100));
 assert.equal(stress(fills,100).p95,0);
 assert.equal(stress([{pnl:-10}],100).breach,100);
});
test('challenge stops at first outcome, rejecting partial windows',()=>{
 assert.equal(challenge(fills,100,8,5,10).reached,1);
 assert.equal(challenge([{...fills[0],pnl:-5},...fills.slice(1)],100,8,5,10).stopped,1);
 assert.equal(challenge(fills.slice(1),100,8,5,10).total,0);
});
