"""Near-live US quotes for the whole universe, including pre-market and after-hours trades.
Yahoo spark endpoint, 20 symbols per request. Writes quotes.json:
{"t": fetched_epoch, "s": {TICKER: [last, prev_close, regular_price, last_trade_epoch, [intraday closes...], day_high, day_low]}, "p0": first_ts, "p1": last_ts, "reg": [open_epoch, close_epoch]}
Usage: python fetch_quotes.py universe.json quotes.json [--force]"""
import json, sys, time, subprocess, datetime as dt
from zoneinfo import ZoneInfo
ET=ZoneInfo("America/New_York")
HOL={"2026-01-01","2026-01-19","2026-02-16","2026-04-03","2026-05-25","2026-06-19","2026-07-03","2026-09-07","2026-11-26","2026-12-25",
     "2027-01-01","2027-01-18","2027-02-15","2027-03-26","2027-05-31","2027-06-18","2027-07-05","2027-09-06","2027-11-25","2027-12-24"}
uni, out = sys.argv[1], sys.argv[2]
now=dt.datetime.now(ET)
if "--force" not in sys.argv:
    mins=now.hour*60+now.minute
    if now.weekday()>=5 or now.date().isoformat() in HOL or not (3*60+50 <= mins <= 20*60+15):
        print("outside US trading sessions (ET %s), skipping" % now.strftime("%a %H:%M")); sys.exit(0)
tick=[x["t"] for x in json.load(open(uni))]+["INR=X"]
S={}; p0=p1=None; reg=None
def r4(v): return None if v is None else float(f"{v:.5g}")
for i in range(0,len(tick),20):
    chunk=tick[i:i+20]
    for att in range(4):
        r=subprocess.run(["curl","-sS","-m","30","-A","Mozilla/5.0",
            "https://query1.finance.yahoo.com/v7/finance/spark?symbols="+",".join(chunk)+"&range=1d&interval=5m&includePrePost=true"],capture_output=True,text=True)
        try: res=json.loads(r.stdout)["spark"]["result"]; break
        except Exception: time.sleep(3+att*4); res=None
    for it in res or []:
        try:
            resp=it["response"][0]; m=resp["meta"]; ts=resp.get("timestamp") or []
            cl=(resp.get("indicators",{}).get("quote") or [{}])[0].get("close") or []
            pts=[(a,c) for a,c in zip(ts,cl) if c is not None]
            last=pts[-1][1] if pts else m.get("regularMarketPrice"); lts=pts[-1][0] if pts else m.get("regularMarketTime")
            step=max(1,-(-len(pts)//40)); spark=[r4(c) for _,c in pts[::step]]
            if pts and spark and spark[-1]!=r4(pts[-1][1]): spark.append(r4(pts[-1][1]))
            S[it["symbol"]]=[r4(last),r4(m.get("previousClose") or m.get("chartPreviousClose")),r4(m.get("regularMarketPrice")),lts,spark,r4(m.get("regularMarketDayHigh")),r4(m.get("regularMarketDayLow")),pts[0][0] if pts else None]
            if pts:
                p0=min(p0 or pts[0][0],pts[0][0]); p1=max(p1 or pts[-1][0],pts[-1][0])
            ctp=m.get("currentTradingPeriod",{}).get("regular")
            if ctp and not reg: reg=[ctp["start"],ctp["end"]]
        except Exception as e:
            pass
    time.sleep(0.4)
json.dump({"t":int(time.time()),"s":S,"p0":p0,"p1":p1,"reg":reg},open(out,"w"),separators=(",",":"))
print("quotes for",len(S),"of",len(tick),"at",now.strftime("%H:%M ET"))
if len(S)<0.7*len(tick): sys.exit("too few quotes")
