"""Revenue by product line, business segment and region, from SEC Financial Statement Data Sets.
Uses each company's latest annual report (10-K/20-F/40-F) and latest 10-Q. Output: segments.json.
Reads the SEC contact from SEC_UA. Set FSDS_DIR to use already-downloaded quarterly zips."""
import csv, io, json, os, re, sys, zipfile, subprocess, datetime as dt, itertools
csv.field_size_limit(10**9)
UA=os.environ.get("SEC_UA","").strip()
DIR=os.environ.get("FSDS_DIR","fsds"); os.makedirs(DIR,exist_ok=True)
def quarters(n=7):
    d=dt.date.today(); y,q=d.year,(d.month-1)//3+1
    out=[]
    for _ in range(n):
        q-=1
        if q==0: y,q=y-1,4
        out.append(f"{y}q{q}")
    return out
zips=[]
for qn in quarters():
    p=f"{DIR}/{qn}.zip"
    if not os.path.exists(p):
        if "@" not in UA: continue
        r=subprocess.run(["curl","-sS","-f","-m","600","-A",UA,"-o",p,f"https://www.sec.gov/files/dera/data/financial-statement-data-sets/{qn}.zip"],capture_output=True,text=True)
        if r.returncode!=0:
            if os.path.exists(p): os.remove(p)
            continue
    zips.append(p)
    if len(zips)==4: break
if not zips: sys.exit("No financial statement data sets available")
print("using",zips)
u=json.load(open("universe.json")); bycik={str(int(x['cik'])):x['t'] for x in u}
ANN=("10-K","20-F","40-F"); 
best={}
for p in zips:
    with zipfile.ZipFile(p) as z, z.open("sub.txt") as f:
        for r in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8",errors="replace"),delimiter="\t"):
            t=bycik.get(r["cik"])
            if not t: continue
            kind="a" if r["form"] in ANN else ("q" if r["form"]=="10-Q" else None)
            if not kind: continue
            k=(t,kind)
            if k not in best or (r["period"],r["filed"])>(best[k]["period"],best[k]["filed"]): best[k]={"adsh":r["adsh"],"period":r["period"],"filed":r["filed"],"form":r["form"],"zip":p}
need={v["adsh"]:k for k,v in best.items()}
REV=["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","RevenueFromContractWithCustomerIncludingAssessedTax","SalesRevenueNet","RevenuesNetOfInterestExpense","Revenue","RevenueFromContractsWithCustomers"]
rows={}
for p in zips:
    want={a for a,k in need.items() if best[k]["zip"]==p}
    if not want: continue
    with zipfile.ZipFile(p) as z, z.open("num.txt") as f:
        rd=csv.reader(io.TextIOWrapper(f,encoding="utf-8",errors="replace"),delimiter="\t"); next(rd)
        for r in rd:
            if r[0] in want and r[1] in REV and r[7]=="" and r[8]:
                rows.setdefault(r[0],[]).append((r[1],r[3],int(r[4] or 0),r[5],r[6],float(r[8])))
CC={"US":"United States","CN":"China","TW":"Taiwan","JP":"Japan","DE":"Germany","GB":"United Kingdom","FR":"France","CA":"Canada","KR":"South Korea","IN":"India","IE":"Ireland","NL":"Netherlands","SG":"Singapore","MX":"Mexico","BR":"Brazil","AU":"Australia","CH":"Switzerland","IT":"Italy","ES":"Spain","HK":"Hong Kong","IL":"Israel","SE":"Sweden","BE":"Belgium","MY":"Malaysia","PH":"Philippines","TH":"Thailand","VN":"Vietnam","AR":"Argentina","CL":"Chile","CO":"Colombia","PL":"Poland","DK":"Denmark","NO":"Norway","AT":"Austria","PR":"Puerto Rico","ZA":"South Africa","AE":"UAE","SA":"Saudi Arabia","TR":"Turkey","NZ":"New Zealand","FI":"Finland","LU":"Luxembourg"}
def pretty(m):
    m=re.sub(r"(Member|Segments?|SegmentMember)$","",m)
    if m in CC: return CC[m]
    if m in ("NonUs","NonUS","ForeignCountries","OtherCountries","AllOtherCountries","RestOfWorld"): return "Rest of world"
    m=m.replace("ThreeSixFive","365")
    m=re.sub(r"(?<=[a-z])(and|of|for)(?=[A-Z])",lambda x:x.group(1).capitalize(),m)
    s=re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[0-9])(?=[A-Z])"," ",m).strip()
    s=re.sub(r"\bUs\b","US",s)
    s=s.replace("Linked In","LinkedIn").replace("You Tube","YouTube").replace("Pay Pal","PayPal").replace("I Phone","iPhone")
    s=re.sub(r"\bI (Phone|Pad|Mac|Cloud|Pod)\b",lambda x:"i"+x.group(1),s)
    s=s.replace(" And "," and ").replace(" Of "," of ").replace(" The "," the ").replace(" For "," for ")
    if s in ("Service","Services","Service Other"): s="Services"
    if s in ("Product","Products"): s="Products"
    return s or m
GENERIC={"Product","Products","Service","Services","ServiceOther","ProductAndService","ProductsAndServices","ProductMember","ServiceMember"}
def pick(members,total):
    if not members or not total or total<=0: return None,None
    items=sorted(members.items(),key=lambda kv:-kv[1][0])[:16]
    items=[kv for kv in items if kv[1][0]>0]
    bestset=None
    n=len(items)
    for size in range(n,0,-1):
        for combo in itertools.combinations(range(n),size):
            s=sum(items[i][1][0] for i in combo)
            if abs(s/total-1)<=0.02:
                gen=sum(1 for i in combo if items[i][0] in GENERIC)
                cand=(size-gen*0.5,[items[i] for i in combo])
                if bestset is None or cand[0]>bestset[0]: bestset=cand
        if bestset and size<=bestset[0]: break
        if n>12 and size<n-4: break
    if bestset and len(bestset[1])>=2: return bestset[1],1.0
    # partial: biggest non-generic members that stay under total
    fine=[kv for kv in items if kv[0] not in GENERIC]
    s=sum(v[0] for _,v in fine)
    if len(fine)>=2 and 0.6<=s/total<0.98: return fine,s/total
    return None,None
def build(adsh,period):
    R=rows.get(adsh,[]); 
    if not R: return None
    P=dt.date(int(period[:4]),int(period[4:6]),int(period[6:]))
    def near(d,target,tol=12):
        dd=dt.date(int(d[:4]),int(d[4:6]),int(d[6:])); return abs((dd-target).days)<=tol
    qtrs=4 if any(r[2]==4 for r in R) else 1
    out={}
    for which,target in (("c",P),("p",P-dt.timedelta(days=364))):
        tot=None; ax={"prod":{}, "seg":{}, "geo":{}}
        for pri,tag in enumerate(REV):
            for (tg,d,q,uom,seg,val) in R:
                if tg!=tag or q!=qtrs or not near(d,target): continue
                if not seg:
                    if tot is None or val>tot[0]: tot=(val,uom)
                    continue
                parts=dict(x.split("=",1) for x in seg.strip(";").split(";") if "=" in x)
                extra={k:v for k,v in parts.items() if k!="ConsolidationItems" or v!="OperatingSegments"}
                if len(extra)!=1: continue
                k,v=next(iter(extra.items()))
                a={"ProductOrService":"prod","BusinessSegments":"seg","Geographical":"geo"}.get(k)
                if a and v not in ax[a] and not re.match(r"(?i)total|consolidated|allsegments|segmenttotal",v): ax[a][v]=(val,uom)
        out[which]=(tot,ax)
    tot,ax=out["c"]
    if not tot: return None
    ptot,pax=out["p"]
    res={"e":f"{period[:4]}-{period[4:6]}-{period[6:]}","rev":tot[0],"cur":tot[1]}
    for a in ("prod","seg","geo"):
        if a=="seg" and len(ax[a])>=2:
            allm=[kv for kv in ax[a].items() if kv[1][0]>0]
            ssum=sum(v[0] for _,v in allm)
            if ssum>=tot[0]*0.98:
                lst=[[pretty(m),v]+([pax[a][m][0]] if pax and m in pax[a] else []) for m,(v,_) in sorted(allm,key=lambda kv:-kv[1][0])]
                if ssum>tot[0]*1.02: res["seg_elim"]=tot[0]-ssum
                res[a]=lst; continue
        sel,cov=pick(ax[a],tot[0])
        if not sel: continue
        lst=[]
        for m,(v,_) in sorted(sel,key=lambda kv:-kv[1][0]):
            pv=pax[a].get(m,(None,))[0] if pax else None
            lst.append([pretty(m),v]+([pv] if pv else []))
        res[a]=lst
        if cov<1: res[a+"_cov"]=round(cov,3)
    return res if any(k in res for k in ("prod","seg","geo")) else None
seg={}
for (t,kind),b in best.items():
    r=build(b["adsh"],b["period"])
    if r: r["form"]=b["form"]; seg.setdefault(t,{})[kind]=r
json.dump(seg,open("segments.json","w"),separators=(",",":"))
print("segments for",sum(1 for v in seg.values() if "a" in v),"companies (annual),",sum(1 for v in seg.values() if "q" in v),"(quarterly)")
