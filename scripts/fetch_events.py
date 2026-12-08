"""Upcoming earnings dates (Nasdaq earnings calendar) and recent results releases (SEC) for the universe,
plus a small ticker directory for the alert bot.
Writes events.json {"t":epoch,"earn":{T:[date,time,fiscalQuarter,epsForecast]},"res":{T:[date,url]},"hol":[[date,name,earlyClose]]}
and bot.json {T:[name,cik,sector]}."""
import json, subprocess, time, datetime as dt, os
u=json.load(open("universe.json")); tick={x["t"] for x in u}
alias={t.replace("-","."):t for t in tick}  # Nasdaq writes BRK.B
earn={}
today=dt.date.today()
for i in range(0,80):
    d=today+dt.timedelta(days=i)
    if d.weekday()>=5: continue
    r=subprocess.run(["curl","-sS","-m","20","-A","Mozilla/5.0","-H","Accept: application/json",f"https://api.nasdaq.com/api/calendar/earnings?date={d.isoformat()}"],capture_output=True,text=True)
    try: rows=(json.loads(r.stdout).get("data") or {}).get("rows") or []
    except Exception: rows=[]
    for x in rows:
        s=(x.get("symbol") or "").strip(); t=alias.get(s,s)
        if t in tick and t not in earn:
            tm={"time-pre-market":"before the open","time-after-hours":"after the close"}.get(x.get("time"),"time not announced")
            earn[t]=[d.isoformat(),tm,x.get("fiscalQuarterEnding") or "",x.get("epsForecast") or ""]
    time.sleep(0.4)
kf=json.load(open("keyfilings.json")) if os.path.exists("keyfilings.json") else {}
res={t:[v["results"]["d"],v["results"]["x"]] for t,v in kf.items() if v.get("results")}
# estimate the next report for the rest: roughly one quarter after the last results release
for tk,(d,_) in res.items():
    if tk in earn: continue
    nd=dt.date.fromisoformat(d)+dt.timedelta(days=91)
    while nd<today: nd+=dt.timedelta(days=91)
    if (nd-today).days<=120: earn[tk]=[nd.isoformat(),"estimated date (about a quarter after the last report)","","",1]
HOL=[["2026-12-25","Christmas Day",0],["2027-01-01","New Year's Day",0],["2027-01-18","Martin Luther King Jr. Day",0],["2027-02-15","Washington's Birthday",0],["2027-03-26","Good Friday",0],["2027-05-31","Memorial Day",0],["2027-06-18","Juneteenth (observed)",0],["2027-07-05","Independence Day (observed)",0],["2027-09-06","Labor Day",0],["2027-11-25","Thanksgiving Day",0],["2027-11-26","Day after Thanksgiving",1],["2027-12-24","Christmas (observed)",0],["2026-12-24","Christmas Eve",1]]
json.dump({"t":int(time.time()),"earn":earn,"res":res,"hol":HOL},open("events.json","w"),separators=(",",":"))
json.dump({x["t"]:[x["name"],x["cik"],x.get("sector") or ""] for x in u},open("bot.json","w"),separators=(",",":"))
print("earnings dates for",len(earn),"companies; results releases",len(res))
