// Display mappings only. Research symbols, prices and costs remain unchanged.
const venues: Record<string,string> = {
  NAS100:"OANDA:NAS100USD", US30:"OANDA:US30USD", SPX500:"OANDA:SPX500USD",
  RUS2000:"OANDA:US2000USD", DAX40:"OANDA:DE30EUR", UK100:"OANDA:UK100GBP",
  FRA40:"OANDA:FR40EUR", EURO50:"OANDA:EU50EUR", JP225:"OANDA:JP225USD",
  HK50:"OANDA:HK33HKD", AUS200:"OANDA:AU200AUD", XAUUSD:"OANDA:XAUUSD",
  XAGUSD:"OANDA:XAGUSD", WTI:"OANDA:WTICOUSD", BRENT:"OANDA:BCOUSD",
  VIX:"CBOE:VIX", NASDAQ:"NASDAQ:IXIC", NIFTY50:"NSE:NIFTY", SENSEX:"BSE:SENSEX",
  BTCUSD:"COINBASE:BTCUSD", ETHUSD:"COINBASE:ETHUSD", SOLUSD:"COINBASE:SOLUSD",
  "BRK-B":"NYSE:BRK.B", "0700.HK":"HKEX:700"
};
for(const [exchange,list] of Object.entries({
  CME_MINI:"NQ MNQ ES MES RTY M2K",CBOT_MINI:"YM MYM",
  COMEX:"GC MGC SI HG", NYMEX:"CL MCL NG RB HO PL PA",
  CME:"6E 6B 6A 6J 6C 6S LE HE NKD", CBOT:"ZT ZF ZN ZB UB ZC ZW ZS ZL ZM",
  ICEUS:"KC CC SB CT"
})) for(const ticker of list.split(" ")) venues[ticker]=exchange+":"+ticker+"1!";
const exchanges:Record<string,string>={DE:"XETR",PA:"EURONEXT",MI:"MIL",NS:"NSE",T:"TSE"};
export function chartSymbol(ticker:string,group:string){
  if(venues[ticker]) return venues[ticker];
  if(group==="Forex")return "FX_IDC:"+ticker;
  const [name,suffix]=ticker.split(".");
  if(exchanges[suffix])return exchanges[suffix]+":"+name;
  if(group==="Stocks"||group==="ETFs"||group==="Crypto")return ticker;
  return "";
}
export const intervals:Record<string,string>={"1m":"1","5m":"5","15m":"15","30m":"30","1h":"60","4h":"240","1d":"D"};
