import test from 'node:test';
import assert from 'node:assert/strict';
import {displayPrice} from '../app/price-format.ts';
test('prices round for display without obscuring currency ticks',()=>{
 for (const [market,value,want] of [['NQ',20123.249999,'20,123.25'],['MNQ',19001,'19,001.00'],['EUR/USD',1.123457,'1.12346'],['USDJPY',150.1234,'150.123'],['DOGE',0.000012345,'0.000012345'],['ES',null,'—']]) assert.equal(displayPrice(market,value),want);
});
