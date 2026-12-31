// Display only. Calculations and exports keep the original numbers.
export function priceDigits(market = "", value = 0) {
  const symbol = market.toUpperCase().replace(/[/=-]/g,"").replace(/X$/,s=>market.endsWith("=X")?"":s);
  if (/^(EUR|USD|GBP|CAD|JPY|NZD|CHF|AUD)(EUR|USD|GBP|CAD|JPY|NZD|CHF|AUD)$/.test(symbol))
    return symbol.endsWith("JPY") ? 3 : 5;
  if (/^(XAG|CLFUT|NGF|SIF|SI$)/.test(symbol)) return 3;
  const n=Math.abs(value);
  return n>0 && n<10 ? Math.min(12,Math.max(4,4-Math.floor(Math.log10(n)))) : 2;
}
export function displayPrice(market:string|undefined, value?:number|null) {
  if(typeof value!=="number"||!Number.isFinite(value)) return "—";
  const digits=priceDigits(market,value);
  return value.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:digits});
}
