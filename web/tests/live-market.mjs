import test from 'node:test'
import assert from 'node:assert/strict'
import { chartSymbol, intervals } from '../app/live-market.ts'
test('live chart uses explicit venue and contract mappings',()=>{
 assert.equal(chartSymbol('MNQ','Index futures'),'CME_MINI:MNQ1!')
 assert.equal(chartSymbol('NAS100','Indices'),'OANDA:NAS100USD')
 assert.equal(chartSymbol('EURUSD','Forex'),'FX_IDC:EURUSD')
 assert.equal(chartSymbol('EURUSD','Indices'),'')
 assert.equal(chartSymbol('BTCUSD','Crypto'),'COINBASE:BTCUSD')
 assert.equal(chartSymbol('7203.T','Stocks'),'TSE:7203')
 assert.equal(intervals['5m'],'5')
 assert.equal(intervals['4h'],'240')
})
