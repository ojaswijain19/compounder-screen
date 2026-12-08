# Turn SEC facts + Yahoo closes into screener rows.
import json, os, datetime as dt, math
D=lambda s: dt.date.fromisoformat(s)
TODAY=dt.date.today()
OKFORM=('10-K','10-Q','20-F','40-F','10-KT','10-QT')
def dedupe(arr):
    m={}
    for e in arr:
        if not str(e.get('form','')).startswith(OKFORM): continue
        k=(e.get('start'),e['end'])
        if k not in m or e.get('filed','')>m[k].get('filed',''): m[k]=e
    return list(m.values())
def series(F,keys,unit_pref=('USD',)):
    """Return (entries, unit, concept) for the first concept available, preferring most recent end."""
    best=None
    for k in keys:
        if k not in F: continue
        units=F[k]
        u=next((x for x in unit_pref if x in units),None) or next(iter(units))
        arr=dedupe(units[u])
        if not arr: continue
        le=max(e['end'] for e in arr)
        if best is None or le>best[3]: best=(arr,u,k,le)
    return best
def ttm_at(arr,E):
    dur=[e for e in arr if e.get('start')]
    def dd(e): return (D(e['end'])-D(e['start'])).days
    for e in dur:
        if e['end']==E and 350<=dd(e)<=380: return e['val']
    # four quarters
    qs=sorted([e for e in dur if 80<=dd(e)<=100],key=lambda e:e['end'])
    qm={e['end']:e for e in qs}
    if E in qm:
        chain=[qm[E]]; cur=D(E)
        for _ in range(3):
            cand=[e for e in qs if abs((cur-D(e['end'])).days-91)<=12 and D(e['end'])<cur]
            if not cand: break
            c=max(cand,key=lambda e:e['end']); chain.append(c); cur=D(c['end'])
        if len(chain)==4: return sum(e['val'] for e in chain)
    for y in [e for e in dur if e['end']==E and 80<=dd(e)<=290]:
        S=D(y['start']); L=dd(y)
        A=[e for e in dur if 350<=dd(e)<=380 and abs((D(e['end'])-S).days)<=6]
        P=[e for e in dur if abs((D(e['end'])-(D(E)-dt.timedelta(days=364))).days)<=12 and abs(dd(e)-L)<=12]
        if A and P: return A[0]['val']+y['val']-P[0]['val']
    return None
def ttm(arr):
    if not arr: return None,None,None
    ends=sorted({e['end'] for e in arr if e.get('start')},reverse=True)
    for E in ends[:6]:
        v=ttm_at(arr,E)
        if v is not None:
            prev=None
            for E2 in ends:
                if abs((D(E)-D(E2)).days-364)<=15:
                    prev=ttm_at(arr,E2)
                    if prev is not None: break
            return v,prev,E
    return None,None,None
def ttm_on(arr,E):
    """TTM for a concept at a given period end (so all flows share one period)."""
    if not arr: return None
    v=ttm_at(arr,E)
    if v is None:  # allow a few days mismatch
        for e in {x['end'] for x in arr}:
            if abs((D(e)-D(E)).days)<=6:
                v=ttm_at(arr,e)
                if v is not None: break
    return v
def annual_cagr(arr,yrs=3):
    an=[e for e in arr if e.get('start') and 350<=(D(e['end'])-D(e['start'])).days<=380]
    if not an: return None
    a0=max(an,key=lambda e:e['end'])
    old=[e for e in an if abs((D(a0['end'])-D(e['end'])).days-365*yrs)<=25]
    if not old or old[0]['val']<=0 or a0['val']<=0: return None
    return (a0['val']/old[0]['val'])**(1/yrs)-1
def inst(F,keys,date=None,unit='USD'):
    for k in keys:
        if k not in F: continue
        arr=dedupe(F[k].get(unit) or next(iter(F[k].values())))
        arr=[e for e in arr if not e.get('start')] or arr
        if date: 
            m=[e for e in arr if abs((D(e['end'])-D(date)).days)<=6]
            if m: return max(m,key=lambda e:e.get('filed',''))['val']
            continue
        if arr: e=max(arr,key=lambda e:(e['end'],e.get('filed',''))); return e['val']
    return None
def latest_inst_date(F,keys,unit):
    best=None
    for k in keys:
        if k in F:
            arr=F[k].get(unit) or next(iter(F[k].values()))
            for e in arr:
                if not e.get('start') and (best is None or e['end']>best): best=e['end']
    return best
G='us-gaap:'; I='ifrs-full:'
REV=[G+x for x in ["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet","RevenueFromContractWithCustomerIncludingAssessedTax","RevenuesNetOfInterestExpense","RegulatedAndUnregulatedOperatingRevenue","RegulatedOperatingRevenue"]]+[I+"Revenue",I+"RevenueFromContractsWithCustomers"]
OPI=[G+"OperatingIncomeLoss",I+"ProfitLossFromOperatingActivities"]
NI=[G+"NetIncomeLoss",G+"NetIncomeLossAvailableToCommonStockholdersBasic",G+"ProfitLoss",I+"ProfitLossAttributableToOwnersOfParent",I+"ProfitLoss"]
GP=[G+"GrossProfit",I+"GrossProfit"]
OCF=[G+"NetCashProvidedByUsedInOperatingActivities",G+"NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",I+"CashFlowsFromUsedInOperatingActivities"]
CPX=[G+"PaymentsToAcquirePropertyPlantAndEquipment",G+"PaymentsToAcquireOilAndGasPropertyAndEquipment",G+"PaymentsToAcquireOilAndGasProperty",G+"PaymentsToAcquireProductiveAssets",G+"PaymentsForCapitalImprovements",I+"PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",I+"PurchaseOfPropertyPlantAndEquipment"]
DA=[G+"DepreciationDepletionAndAmortization",G+"DepreciationAndAmortization",G+"DepreciationAmortizationAndAccretionNet",G+"OtherDepreciationAndAmortization",I+"DepreciationAndAmortisationExpense",I+"DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss"]
SBC=[G+"ShareBasedCompensation"]
EQ=[G+"StockholdersEquity",G+"StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",I+"EquityAttributableToOwnersOfParent",I+"Equity"]
CASH=[G+"CashAndCashEquivalentsAtCarryingValue",G+"CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",I+"CashAndCashEquivalents"]
STI=[G+"ShortTermInvestments",G+"MarketableSecuritiesCurrent",G+"AvailableForSaleSecuritiesDebtSecuritiesCurrent",G+"DebtSecuritiesCurrent",G+"OtherShortTermInvestments",I+"CurrentInvestments",I+"ShorttermDeposits"]
def merged(F,keys,unit,order_by_latest=False):
    parts=[]
    for k in keys:
        if k in F and unit in F[k]:
            arr=dedupe(F[k][unit])
            if arr:
                le=max(e['end'] for e in arr)
                parts.append(((le,max(e['val'] for e in arr if e['end']==le)),arr))
    if order_by_latest: parts.sort(key=lambda p:p[0],reverse=True)
    m={}
    for _,arr in parts:
        for e in arr:
            key=(e.get('start'),e['end'])
            if key not in m: m[key]=e
    return list(m.values())
def pick_rev_merged(F):
    units=set()
    for k in REV:
        if k in F: units|=set(F[k])
    unit='USD' if 'USD' in units else (sorted(units)[0] if units else None)
    if not unit: return None
    arr=merged(F,REV,unit,order_by_latest=True)
    v,p,E=ttm(arr)
    if not v: return None
    return (E,v,p,arr,unit,'merged')
def pick_rev(F):
    """Revenue concept with the latest TTM; if several share that end, the largest value."""
    cands=[]
    for k in REV:
        if k not in F: continue
        units=F[k]; u='USD' if 'USD' in units else next(iter(units))
        arr=dedupe(units[u]); v,p,E=ttm(arr)
        if v: cands.append((E,v,p,arr,u,k))
    if not cands: return None
    E=max(c[0] for c in cands)
    c=max([c for c in cands if c[0]==E],key=lambda c:c[1])
    # prefer a prior-year value from any concept on the same basis if missing
    return c
def flow(F,keys,E,unit):
    arr=merged(F,keys,unit)
    return ttm_on(arr,E) if arr else None
def shares(F):
    k='dei:EntityCommonStockSharesOutstanding'
    if k not in F: return None,None
    arr=next(iter(F[k].values()))
    if not arr: return None,None
    lf=max(e.get('filed','') for e in arr)
    grp=[e for e in arr if e.get('filed','')==lf]
    le=max(e['end'] for e in grp)
    vals={}
    for e in grp:
        if e['end']==le: vals[(e['val'])]=1
    return sum(vals.keys()),le
def closes_stats(w,p):
    c=[x[1] for x in (w or [])]
    if len(c)<30: return {}
    c[-1]=p; r={}
    if len(c)>27: r['r6']=p/c[-27]-1
    if len(c)>53: r['r12']=p/c[-53]-1
    if len(c)>=40: r['ma200']=p/(sum(c[-40:])/40)-1
    if len(c)>157: r['r36']=cagr(c[-157],p,3)
    r['spark']=[round(x,2) for x in c[-53:]]
    return r
# ---------- history & durability ----------
def dur(e): return (D(e['end'])-D(e['start'])).days
def annual_map(arr):
    """fiscal-year end -> value from ~1-year duration entries."""
    m={}
    for e in arr:
        if e.get('start') and 350<=dur(e)<=380:
            m[e['end']]=e['val']
    return m
def quarter_map(arr):
    """quarter end -> 3-month value; derives missing quarters from YTD differences."""
    q={}
    for e in arr:
        if e.get('start') and 80<=dur(e)<=100: q[e['end']]=e['val']
    groups={}
    for e in arr:
        if e.get('start') and 80<=dur(e)<=380: groups.setdefault(e['start'],[]).append(e)
    for s,es in groups.items():
        es=sorted(es,key=lambda e:e['end'])
        prev=None
        for e in es:
            if prev is not None:
                gap=(D(e['end'])-D(prev['end'])).days
                if 80<=gap<=100 and e['end'] not in q: q[e['end']]=e['val']-prev['val']
            prev=e
    return q
def share_map(arr):
    """period end -> weighted diluted shares (3-month preferred, else annual). Never differenced."""
    m={}
    for e in arr:
        if e.get('start') and 350<=dur(e)<=380: m[e['end']]=e['val']
    for e in arr:
        if e.get('start') and 80<=dur(e)<=100: m[e['end']]=e['val']
    return m
def ttm_series(q):
    """quarter end -> trailing-4-quarter sum when the 4 quarters are consecutive."""
    ends=sorted(q); out={}
    for i in range(3,len(ends)):
        w=ends[i-3:i+1]
        if all(80<=(D(w[j+1])-D(w[j])).days<=100 for j in range(3)):
            out[ends[i]]=sum(q[x] for x in w)
    return out
def nearest(m,date,tol=10):
    best=None
    for k in m:
        d=abs((D(k)-D(date)).days)
        if d<=tol and (best is None or d<best[0]): best=(d,k)
    return m[best[1]] if best else None
def inst_map(F,keys,unit):
    m={}
    for k in keys:
        if k in F and unit in F[k]:
            for e in dedupe(F[k][unit]):
                if not e.get('start') and e['end'] not in m: m[e['end']]=e['val']
    return m
def debt_at(F,date,unit):
    ltd=inst(F,[G+"LongTermDebt"],date,unit)
    if ltd is None:
        nc=inst(F,[G+"LongTermDebtNoncurrent",G+"LongTermDebtAndCapitalLeaseObligations"],date,unit)
        cu=inst(F,[G+"LongTermDebtCurrent",G+"DebtCurrent"],date,unit)
        ltd=(nc or 0)+(cu or 0) if (nc is not None or cu is not None) else None
    if ltd is None:
        b1=inst(F,[I+"NoncurrentBorrowings"],date,unit); b2=inst(F,[I+"CurrentBorrowings"],date,unit)
        ltd=(b1 or 0)+(b2 or 0) if (b1 is not None or b2 is not None) else inst(F,[I+"Borrowings"],date,unit)
    stb=inst(F,[G+"ShortTermBorrowings"],date,unit)
    return (ltd or 0)+(stb or 0)
def cash_at(F,date,unit):
    c=inst(F,CASH,date,unit) or 0
    sti=[inst(F,[k],date,unit) for k in STI]
    return c+max([v for v in sti if v] or [0])
def cagr(a,b,yrs):
    if a and b and a>0 and b>0: return (b/a)**(1/yrs)-1
    return None
def std(v):
    if len(v)<3: return None
    m=sum(v)/len(v); return (sum((x-m)**2 for x in v)/(len(v)-1))**.5
SHR=[G+'WeightedAverageNumberOfDilutedSharesOutstanding']
def extras(F,x,row,unit,E,P,fin):
    det={}
    rev_arr=merged(F,REV,unit,order_by_latest=True)
    ra=annual_map(rev_arr)
    if row.get('revbad'): return det
    ends=sorted(ra)[-7:]
    if not ends: return det
    def amap(keys):
        a=merged(F,keys,unit); return annual_map(a) if a else {}
    oa=amap(OPI) or amap([G+'IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest',G+'IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments']); na=amap(NI); ca=amap(OCF); xa=amap(CPX); sa=amap(SBC); ga=amap(GP)
    sh_arr=merged(F,SHR,'shares') if any(k in F for k in SHR) else []
    if not sh_arr:
        for k in SHR:
            if k in F: sh_arr=dedupe(next(iter(F[k].values())))
    sha=annual_map(sh_arr) if sh_arr else {}
    shq=share_map(sh_arr) if sh_arr else {}
    eqm=inst_map(F,EQ,unit)
    yrs=[]
    for e in ends:
        r=ra[e]; y={'e':e,'rev':r}
        o=oa.get(e); n=na.get(e); c=ca.get(e); cx=xa.get(e); s=sa.get(e); g=ga.get(e)
        if o is not None: y['opi']=o; y['opm']=o/r if r else None
        if n is not None: y['ni']=n
        if c is not None and (cx is not None or not xa): y['fcf']=c-(cx or 0); y['fcfm']=y['fcf']/r if r else None
        if s is not None: y['sbc']=s
        if g is not None and r: y['gm']=g/r
        shv=nearest(sha,e,15)
        if shv: y['sh']=shv
        eq=nearest(eqm,e,10)
        if o is not None and eq is not None and not fin:
            ic=eq+debt_at(F,e,unit)-cash_at(F,e,unit)
            if ic>0.05*r: y['roic']=o*0.79/ic
        if fin and n is not None and eq and eq>0: y['roe']=n/eq
        yrs.append(y)
    det['y']=yrs
    revs=[y['rev'] for y in yrs]
    if len(revs)>=6: row['cagr5']=cagr(revs[-6],revs[-1],5)
    gr=[revs[i]/revs[i-1]-1 for i in range(1,len(revs)) if revs[i-1]>0]
    if len(gr)>=3:
        last=gr[-5:]; row['gcons']=sum(1 for g in last if g>0)/len(last)
        row['worstg']=min(gr)
    om=[y['opm'] for y in yrs[-5:] if y.get('opm') is not None]
    if len(om)>=3 and not fin:
        row['opm5']=sum(om)/len(om); row['opmsd']=std(om)
        if row.get('opm') is not None and len(yrs)>=4 and yrs[-4].get('opm') is not None:
            row['dopm3']=row['opm']-yrs[-4]['opm']
    rk='roe' if fin else 'roic'
    rv=[y[rk] for y in yrs[-5:] if y.get(rk) is not None]
    if rv: row['ret5']=sum(rv)/len(rv)
    if row.get('rg') is not None and row.get('cagr3') is not None: row['accel']=row['rg']-row['cagr3']
    # share count change, 3y annualised (quarterly if available)
    qe=sorted(shq)
    if qe:
        last=qe[-1]; old=nearest(shq,(D(last)-dt.timedelta(days=1095)).isoformat(),25)
        if old: row['shch3']=cagr(old,shq[last],3)
    if 'shch3' not in row and len(yrs)>=4 and yrs[-1].get('sh') and yrs[-4].get('sh'):
        row['shch3']=cagr(yrs[-4]['sh'],yrs[-1]['sh'],3)
    # SBC-adjusted FCF
    if row.get('fcf') is not None and not fin:
        s=row.get('sbc',0) or 0
        fa=row['fcf']-s*row['rev']; row['fcfa']=fa; row['fcfam']=fa/row['rev']
        if row.get('mc'): row['fya']=fa/row['mc']
    # quarterly revenue + yoy, op margin
    qr=quarter_map(rev_arr); qo=quarter_map(merged(F,OPI,unit)) if any(k in F for k in OPI) else {}
    qends=sorted(qr)[-13:]
    qs=[]
    for e in qends[-12:]:
        d={'e':e,'rev':qr[e]}
        py=nearest(qr,(D(e)-dt.timedelta(days=364)).isoformat(),12)
        if py and py>0: d['yoy']=qr[e]/py-1
        o=qo.get(e)
        if o is not None and qr[e]: d['opm']=o/qr[e]
        qs.append(d)
    det['q']=qs
    # valuation history: P/S at each quarter end from weekly prices x diluted shares / TTM revenue
    w=P.get('w') or []
    if w and unit=='USD' and P.get('cur')=='USD' and not fin:
        ttmr=ttm_series(qr)
        pts=[]
        wd=[(dt.datetime.utcfromtimestamp(a).date(),c) for a,c in w]
        for e,tr in sorted(ttmr.items()):
            de=D(e)
            if de<wd[0][0]: continue
            pr=min(wd,key=lambda z:abs((z[0]-de).days))
            if abs((pr[0]-de).days)>10: continue
            shv=nearest(shq,e,15)
            if shv and shv>0 and tr>0: pts.append([e,round(pr[1]*shv/tr,3)])
        if pts:
            med=sorted(p[1] for p in pts)[len(pts)//2]
            pts=[p for p in pts if p[1]>0.05 and med/5<p[1]<med*5]
        if len(pts)>=8 and row.get('ps'):
            hist=[p[1] for p in pts]
            row['psh']=sum(1 for v in hist if v<row['ps'])/len(hist)
            srt=sorted(hist); row['psmed']=srt[len(srt)//2]
        det['ps']=pts
    # cyclical-peak flag
    cyc=(row.get('worstg') is not None and row['worstg']<=-0.10)
    if cyc and not fin and x.get('sector')!='Real Estate' and (row.get('opm5') or 0)>0.02:
        reasons=[]
        opm,opm5,sd=row.get('opm'),row.get('opm5'),row.get('opmsd') or 0
        hot=opm is not None and opm>opm5+max(0.08,1.5*sd) and opm>1.5*opm5
        if hot: reasons.append(f'operating margin {opm*100:.0f}% vs a 5-year average of {opm5*100:.0f}%')
        if (row.get('rg') or 0)>0.5 and opm is not None and opm>opm5+0.04: reasons.append(f'revenue up {row["rg"]*100:.0f}% in a year')
        if reasons: row['peak']=1; row['peakwhy']=' and '.join(reasons)
        row['cyc']=1
    # price history (every 2nd week) for charts
    if w: det['px']=[[dt.datetime.utcfromtimestamp(a).strftime('%Y-%m-%d'),c] for a,c in w[::2]]+([[dt.datetime.utcfromtimestamp(w[-1][0]).strftime('%Y-%m-%d'),w[-1][1]]] if len(w)%2==0 else [])
    return det
# ---------- end history ----------


# ---------- income-statement flow (revenue -> net income) ----------
COR=[G+'CostOfRevenue',G+'CostOfGoodsAndServicesSold',G+'CostOfGoodsAndServicesSoldExcludingDepreciationDepletionAndAmortization',I+'CostOfSales']
RD=[G+'ResearchAndDevelopmentExpense',G+'ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost',I+'ResearchAndDevelopmentExpense']
SGA=[G+'SellingGeneralAndAdministrativeExpense',I+'SellingGeneralAndAdministrativeExpense']
SM=[G+'SellingAndMarketingExpense',I+'DistributionCosts']; GA=[G+'GeneralAndAdministrativeExpense',I+'AdministrativeExpense']
PRETAX=[G+'IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest',G+'IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments',I+'ProfitLossBeforeTax']
TAX=[G+'IncomeTaxExpenseBenefit',I+'IncomeTaxExpenseContinuingOperations']
def pl_period(F,unit,E,mode,qmaps):
    """mode 'ttm' uses trailing twelve months at E; 'q' uses the 3-month quarter ending E."""
    def v(keys):
        if mode=='ttm':
            a=merged(F,keys,unit); return ttm_on(a,E) if a else None
        m=qmaps.get(tuple(keys))
        if m is None:
            a=merged(F,keys,unit); m=quarter_map(a) if a else {}; qmaps[tuple(keys)]=m
        return nearest(m,E,6)
    rev=v(REV)
    if not rev or rev<=0: return None
    cor=v(COR); gp=v(GP)
    if gp is None and cor is not None: gp=rev-cor
    if cor is None and gp is not None: cor=rev-gp
    opi=v(OPI); pre=v(PRETAX); tax=v(TAX); ni=v(NI)
    rd=v(RD); sga=v(SGA)
    if sga is None:
        sm=v(SM); ga=v(GA)
        if sm is not None or ga is not None: sga=(sm or 0)+(ga or 0)
    if opi is None or ni is None: return None
    d=dict(rev=rev,opi=opi,ni=ni)
    if gp is not None and 0<gp<=rev*1.0001 and cor is not None and cor>=0: d['gp']=gp; d['cor']=cor
    base=d.get('gp',rev)
    opex=base-opi
    if opex>=0: d['opex']=opex
    if rd is not None and rd>0: d['rd']=rd
    if sga is not None and sga>0: d['sga']=sga
    if pre is not None: d['pre']=pre
    if tax is not None: d['tax']=tax
    return d
def build_pl(F,unit,E):
    out={}
    qmaps={}
    cur=pl_period(F,unit,E,'ttm',qmaps)
    if cur:
        prevE=(D(E)-dt.timedelta(days=364)).isoformat()
        prev=None
        for e in sorted({x['end'] for x in merged(F,REV,unit)}):
            if abs((D(e)-D(prevE)).days)<=12: prev=pl_period(F,unit,e,'ttm',qmaps); break
        out['ttm']={'e':E,'c':cur,'p':prev}
    qr=quarter_map(merged(F,REV,unit))
    if qr:
        qe=max(qr)
        cq=pl_period(F,unit,qe,'q',qmaps)
        if cq:
            pq=None
            pe=[e for e in qr if abs((D(e)-(D(qe)-dt.timedelta(days=364))).days)<=12]
            if pe: pq=pl_period(F,unit,pe[0],'q',qmaps)
            out['q']={'e':qe,'c':cq,'p':pq}
    return out


# ---------- 5-year statements ----------
EPS=[G+'EarningsPerShareDiluted',I+'DilutedEarningsLossPerShare',G+'EarningsPerShareBasic']
BUY=[G+'PaymentsForRepurchaseOfCommonStock',I+'PaymentsToAcquireOrRedeemEntitysShares']
DIV=[G+'PaymentsOfDividends',G+'PaymentsOfDividendsCommonStock',I+'DividendsPaidClassifiedAsFinancingActivities']
ACQ=[G+'PaymentsToAcquireBusinessesNetOfCashAcquired']
DISS=[G+'ProceedsFromIssuanceOfLongTermDebt']; DREP=[G+'RepaymentsOfLongTermDebt']
INTX=[G+'InterestExpense',G+'InterestExpenseNonoperating',I+'FinanceCosts']
def has_capex(F):
    return any(k in F and any(F[k].values()) for k in CPX)
def statements(F,unit,fin):
    capx=has_capex(F)
    rev=annual_map(merged(F,REV,unit,order_by_latest=True))
    ends=sorted(rev)[-5:]
    if not ends: return None
    def A(keys,u=unit):
        a=merged(F,keys,u); return annual_map(a) if a else {}
    M={k:A(v) for k,v in dict(cor=COR,gp=GP,rd=RD,sga=SGA,opi=OPI,intx=INTX,pre=PRETAX,tax=TAX,ni=NI,ocf=OCF,cpx=CPX,sbc=SBC,da=DA,buy=BUY,div=DIV,acq=ACQ,diss=DISS,drep=DREP).items()}
    epsm={}
    for k in EPS:
        if k in F:
            for u,arr in F[k].items():
                if '/shares' in u or u.endswith('shares'):
                    for e,v in annual_map(dedupe(arr)).items(): epsm.setdefault(e,v)
    shm={}
    for k in SHR:
        if k in F:
            for e,v in annual_map(dedupe(next(iter(F[k].values())))).items(): shm.setdefault(e,v)
    out=[]
    for e in ends:
        y={'e':e,'rev':rev[e]}
        for k,m in M.items():
            v=nearest(m,e,8)
            if v is not None: y[k]=v
        if 'gp' not in y and 'cor' in y and 0<y['cor']<y['rev']: y['gp']=y['rev']-y['cor']
        if 'cor' not in y and 'gp' in y: y['cor']=y['rev']-y['gp']
        if fin: y.pop('gp',None); y.pop('cor',None)
        if 'opi' in y: y['opex']=(y.get('gp',y['rev']))-y['opi']
        v=nearest(epsm,e,8); 
        if v is not None: y['eps']=v
        v=nearest(shm,e,15)
        if v: y['sh']=v
        if 'ocf' in y and ('cpx' in y or not capx): y['fcf']=y['ocf']-(y.get('cpx') or 0)
        out.append(y)
    # split adjustment: rescale per-share history to the latest share count basis
    last=next((y['sh'] for y in reversed(out) if y.get('sh')),None)
    if last:
        for y in out:
            if not y.get('sh'): continue
            r=last/y['sh']
            if r>1.6 or r<0.6:
                f=min([2,3,4,5,8,10,15,20,25,40,50,100,0.5,1/3,0.25,0.2,0.1],key=lambda k:abs(r/k-1))
                if abs(r/f-1)<0.25:
                    y['sh']*=f
                    if 'eps' in y: y['eps']/=f
                    y['adj']=1
    return out
BSI=[ # id, group, label keys (first found wins)
 ('cash','ca',[G+'CashAndCashEquivalentsAtCarryingValue',I+'CashAndCashEquivalents',G+'CashAndDueFromBanks']),
 ('sti','ca',[G+'ShortTermInvestments',G+'MarketableSecuritiesCurrent',G+'AvailableForSaleSecuritiesDebtSecuritiesCurrent',G+'DebtSecuritiesCurrent',G+'OtherShortTermInvestments',I+'CurrentInvestments']),
 ('ar','ca',[G+'AccountsReceivableNetCurrent',G+'ReceivablesNetCurrent',G+'AccountsReceivableNet',I+'TradeAndOtherCurrentReceivables']),
 ('inv','ca',[G+'InventoryNet',I+'Inventories']),
 ('prep','ca',[G+'PrepaidExpenseAndOtherAssetsCurrent',G+'OtherAssetsCurrent',G+'PrepaidExpenseCurrent']),
 ('ppe','nca',[G+'PropertyPlantAndEquipmentNet',G+'PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization',I+'PropertyPlantAndEquipment']),
 ('rou','nca',[G+'OperatingLeaseRightOfUseAsset',I+'RightofuseAssets']),
 ('gw','nca',[G+'Goodwill',I+'Goodwill']),
 ('intg','nca',[G+'IntangibleAssetsNetExcludingGoodwill',G+'FiniteLivedIntangibleAssetsNet',I+'IntangibleAssetsOtherThanGoodwill']),
 ('lti','nca',[G+'LongTermInvestments',G+'MarketableSecuritiesNoncurrent',G+'AvailableForSaleSecuritiesDebtSecuritiesNoncurrent']),
 ('eqm','nca',[G+'EquityMethodInvestments']),
 ('eqp','nca',[G+'EquitySecuritiesFVNINoncurrent']),
 ('eqn','nca',[G+'EquitySecuritiesWithoutReadilyDeterminableFairValueAmount']),
 ('dta','nca',[G+'DeferredIncomeTaxAssetsNet',G+'DeferredTaxAssetsNetNoncurrent']),
 ('onca','nca',[G+'OtherAssetsNoncurrent']),
 ('ap','cl',[G+'AccountsPayableCurrent',I+'TradeAndOtherCurrentPayables']),
 ('accr','cl',[G+'AccruedLiabilitiesCurrent',G+'EmployeeRelatedLiabilitiesCurrent']),
 ('defr','cl',[G+'ContractWithCustomerLiabilityCurrent',G+'DeferredRevenueCurrent']),
 ('std','cl',None),
 ('lcur','cl',[G+'OperatingLeaseLiabilityCurrent']),
 ('taxc','cl',[G+'AccruedIncomeTaxesCurrent',G+'TaxesPayableCurrent']),
 ('ocl','cl',[G+'OtherLiabilitiesCurrent']),
 ('ltd','ncl',None),
 ('lnc','ncl',[G+'OperatingLeaseLiabilityNoncurrent']),
 ('defrn','ncl',[G+'ContractWithCustomerLiabilityNoncurrent',G+'DeferredRevenueNoncurrent']),
 ('dtl','ncl',[G+'DeferredIncomeTaxLiabilitiesNet',G+'DeferredTaxLiabilitiesNoncurrent']),
 ('taxn','ncl',[G+'AccruedIncomeTaxesNoncurrent']),
 ('oncl','ncl',[G+'OtherLiabilitiesNoncurrent']),
 ('paid','eq',None),
 ('re','eq',[G+'RetainedEarningsAccumulatedDeficit',I+'RetainedEarnings']),
 ('aoci','eq',[G+'AccumulatedOtherComprehensiveIncomeLossNetOfTax',I+'OtherReserves']),
 ('tsy','eq',None),
 ('nci','eq',[G+'MinorityInterest',I+'NoncontrollingInterests']),
]
BANKI=[('loans','nca',[G+'LoansAndLeasesReceivableNetReportedAmount',G+'FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss',G+'LoansAndLeasesReceivableNetOfDeferredIncome']),('afs','nca',[G+'AvailableForSaleSecuritiesDebtSecurities',G+'DebtSecuritiesAvailableForSaleExcludingAccruedInterest']),('htm','nca',[G+'HeldToMaturitySecurities',G+'DebtSecuritiesHeldToMaturityExcludingAccruedInterestAfterAllowanceForCreditLoss']),('trd','nca',[G+'TradingSecurities']),('resale','nca',[G+'FederalFundsSoldAndSecuritiesPurchasedUnderAgreementsToResell']),('dep','cl',[G+'Deposits'])]
def bs_at(F,d,unit,fin):
    g=lambda keys: inst(F,keys,d,unit)
    v={}
    for i,grp,keys in BSI+(BANKI if fin else []):
        if keys: v[i]=g(keys)
    dc=g([G+'DebtCurrent'])
    if dc is None:
        a=g([G+'LongTermDebtCurrent',G+'LongTermDebtAndCapitalLeaseObligationsCurrent']); b=g([G+'ShortTermBorrowings']) or g([G+'CommercialPaper'])
        dc=(a or 0)+(b or 0) if (a is not None or b is not None) else g([I+'CurrentBorrowings'])
    v['std']=dc
    lt=g([G+'LongTermDebtNoncurrent',G+'LongTermDebtAndCapitalLeaseObligations',I+'NoncurrentBorrowings'])
    if lt is None:
        L=g([G+'LongTermDebt']); c=g([G+'LongTermDebtCurrent'])
        if L is not None: lt=L-(c or 0)
    v['ltd']=lt
    pd=g([G+'CommonStocksIncludingAdditionalPaidInCapital'])
    if pd is None:
        a=g([G+'AdditionalPaidInCapital',G+'AdditionalPaidInCapitalCommonStock']); c=g([G+'CommonStockValue'])
        if a is not None or c is not None: pd=(a or 0)+(c or 0)
        else:
            a=g([I+'IssuedCapital']); b=g([I+'SharePremium'])
            if a is not None or b is not None: pd=(a or 0)+(b or 0)
    v['paid']=pd
    ts=g([G+'TreasuryStockValue',G+'TreasuryStockCommonValue'])
    v['tsy']=-abs(ts) if ts else None
    T={}
    T['assets']=g([G+'Assets',I+'Assets']); T['ca']=g([G+'AssetsCurrent',I+'CurrentAssets']); T['cl']=g([G+'LiabilitiesCurrent',I+'CurrentLiabilities'])
    se=g(EQ[:1]+EQ[2:3]); sei=g([G+'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest',I+'Equity'])
    T['eq']=sei if sei is not None else ((se or 0)+(v.get('nci') or 0) if se is not None else None)
    li=g([G+'Liabilities',I+'Liabilities'])
    if li is None:
        le=g([G+'LiabilitiesAndStockholdersEquity'])
        if le is not None and T['eq'] is not None: li=le-T['eq']
    T['liab']=li
    if T['assets'] is not None and T['ca'] is not None: T['nca']=T['assets']-T['ca']
    if T['liab'] is not None and T['cl'] is not None: T['ncl']=T['liab']-T['cl']
    return v,T
def balance(F,unit,fin):
    bd=latest_inst_date(F,EQ,unit)
    if not bd: return None
    g=lambda keys: inst(F,keys,bd,unit)
    b={'e':bd,'cash':cash_at(F,bd,unit),'debt':debt_at(F,bd,unit),'eq':g(EQ),'assets':g([G+'Assets',I+'Assets']),'liab':g([G+'Liabilities',I+'Liabilities']),
       'ca':g([G+'AssetsCurrent',I+'CurrentAssets']),'cl':g([G+'LiabilitiesCurrent',I+'CurrentLiabilities']),'inv':g([G+'InventoryNet',I+'Inventories']),'ar':g([G+'AccountsReceivableNetCurrent']),'gw':g([G+'Goodwill',I+'Goodwill'])}
    b={k:v for k,v in b.items() if v is not None}
    try:
        v,T=bs_at(F,bd,unit,fin)
        dates=sorted({e['end'] for k in EQ if k in F and unit in F[k] for e in F[k][unit] if not e.get('start')})
        pdts=[d for d in dates if 340<=(D(bd)-D(d)).days<=390]
        pv,pT=bs_at(F,pdts[-1],unit,fin) if pdts else ({},{})
        if pdts: b['pe']=pdts[-1]
        A=T.get('assets') or 0
        items=[]
        groups=['ca','nca','cl','ncl','eq']
        for i,grp,_ in BSI+(BANKI if fin else []):
            if v.get(i) is not None and abs(v[i])>0: items.append([i,grp,v[i],pv.get(i)])
        # remainder lines so each group adds to its total
        for grp,tot in (('ca','ca'),('nca','nca'),('cl','cl'),('ncl','ncl'),('eq','eq')):
            if T.get(tot) is None: continue
            s=sum(x[2] for x in items if x[1]==grp); r=T[tot]-s
            ps=sum((x[3] or 0) for x in items if x[1]==grp); pr=(pT.get(tot)-ps) if pT.get(tot) is not None else None
            if A and r>0.005*A: items.append(['o_'+grp,grp,r,pr])
        b['items']=items
        b['tot']={k:[T.get(k),pT.get(k)] for k in ('assets','ca','nca','liab','cl','ncl','eq') if T.get(k) is not None}
    except Exception as ex:
        b['bserr']=str(ex)[:80]
    # debt maturity ladder (latest annual disclosure)
    L=[('Next 12 months','InNextTwelveMonths'),('Year 2','InYearTwo'),('Year 3','InYearThree'),('Year 4','InYearFour'),('Year 5','InYearFive'),('After year 5','AfterYearFive')]
    ks=[G+'LongTermDebtMaturitiesRepaymentsOfPrincipal'+s for _,s in L]
    ld=latest_inst_date(F,ks,unit)
    if ld and (D(bd)-D(ld)).days<500:
        lad=[[n,inst(F,[k],ld,unit)] for (n,_),k in zip(L,ks)]
        if sum(1 for x in lad if x[1])>=3: b['lad']={'e':ld,'v':[[n,x or 0] for n,x in lad]}
    ik=[G+'InventoryRawMaterials',G+'InventoryWorkInProcess',G+'InventoryFinishedGoods']
    idt=latest_inst_date(F,ik,unit)
    if idt and (D(bd)-D(idt)).days<400:
        im=[[n,inst(F,[k],idt,unit)] for n,k in zip(['Raw materials','Work in process','Finished goods'],ik)]
        if sum(1 for x in im if x[1])>=2: b['invmix']={'e':idt,'v':[[n,x or 0] for n,x in im]}
    GK=[G+'PropertyPlantAndEquipmentGross',G+'PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetBeforeAccumulatedDepreciationAndAmortization']
    pg=latest_inst_date(F,GK,unit)
    if pg and (D(bd)-D(pg)).days<400:
        gr=inst(F,GK,pg,unit); ac=inst(F,[G+'AccumulatedDepreciationDepletionAndAmortizationPropertyPlantAndEquipment',G+'PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAccumulatedDepreciationAndAmortization'],pg,unit)
        if gr and ac: b['ppe']={'e':pg,'g':gr,'a':ac}
    return b

BANKISH={'Regional Banks','Diversified Banks','Property & Casualty Insurance','Life & Health Insurance','Multi-line Insurance','Reinsurance','Consumer Finance','Mortgage REITs','Commercial & Residential Mortgage Finance','Investment Banking & Brokerage','Multi-Sector Holdings','Diversified Financial Services','Asset Management & Custody Banks'}
def bank_like(x):
    if x.get('sub'): return x['sub'] in BANKISH
    return x['t'] in {'SOFI','NU'} or (x['sector']=='Financials')
u=json.load(open('universe.json')); px=json.load(open('prices.json'))
held=set() if os.environ.get("PUBLIC")=="1" else {"MSFT","UNH","NVDA","ASML","META","NBIS","CRWD","OSCR","AMZN","ANET","PLTR","ZETA","NOW","KRYS","MELI","BABA","ISRG","SOFI","VST","TEM","CRWV","HIMS","NU","CRSP","LI","XPEV","MSTR","FLNC"}
watch=set() if os.environ.get("PUBLIC")=="1" else {"AVGO","ETN","GEV","MA"}
rows=[]; issues={}; details={}
PROF=json.load(open('profiles.json')) if os.path.exists('profiles.json') else {}
FIL=json.load(open('filings.json')) if os.path.exists('filings.json') else {}
SEG=json.load(open('segments.json')) if os.path.exists('segments.json') else {}
KF=json.load(open('keyfilings.json')) if os.path.exists('keyfilings.json') else {}
WEB=json.load(open('websites.json')) if os.path.exists('websites.json') else {}
for x in u:
    t=x['t']; row=dict(t=t,n=x['name'],s=x['sector'] or '',sub=x.get('sub',''),ix=x['idx'],cik=x['cik'])
    if t in held: row['own']='held'
    elif t in watch: row['own']='watch'
    P=px.get(t,{})
    if 'p' in P:
        row['p']=P['p']; row['hi']=P.get('hi'); row['off']=(P['p']/P['hi']-1) if P.get('hi') else None
        dc=P.get('d') or []
        if len(dc)>=2 and dc[-2][1]:
            row['pp']=dc[-2][1]; row['d1']=P['p']/dc[-2][1]-1
            row['pd']=dt.datetime.utcfromtimestamp(dc[-1][0]).strftime('%Y-%m-%d')
        row.update(closes_stats(P.get('w'),P['p']))
    f=f'facts/{t}.json'
    if not os.path.exists(f): issues[t]='no facts'; rows.append(row); continue
    F=json.load(open(f))
    if not any(k in F for k in REV) and G+'InterestIncomeExpenseNet' in F and G+'NoninterestIncome' in F:
        A={(e.get('start'),e['end']):e for e in dedupe(F[G+'InterestIncomeExpenseNet'].get('USD',[]))}
        B={(e.get('start'),e['end']):e for e in dedupe(F[G+'NoninterestIncome'].get('USD',[]))}
        F[G+'Revenues']={'USD':[dict(A[k],val=A[k]['val']+B[k]['val']) for k in A if k in B]}
    pr=pick_rev_merged(F) or pick_rev(F)
    if not pr: issues[t]='no revenue'; rows.append(row); continue
    E,rev,revp,arr,unit,rk=pr
    row.update(rev=rev,cur=unit,pe_end=E)
    if revp and revp>0: row['rg']=rev/revp-1
    allan=merged(F,REV,unit,order_by_latest=True)
    byend={}
    for e in allan:
        if e.get('start') and 350<=(D(e['end'])-D(e['start'])).days<=380:
            if e['end'] not in byend or e['val']>byend[e['end']]['val']: byend[e['end']]=e
    row['cagr3']=annual_cagr(list(byend.values()))
    opi=flow(F,OPI,E,unit)
    if opi is None:
        opi=flow(F,[G+'IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest'],E,unit)
        if opi is not None: row['opx']=1
    ni=flow(F,NI,E,unit); gp=flow(F,GP,E,unit)
    ocf=flow(F,OCF,E,unit); cpx=flow(F,CPX,E,unit); da=flow(F,DA,E,unit); sbc=flow(F,SBC,E,unit)
    if opi is not None: row['opm']=opi/rev
    if gp is None:
        cor=flow(F,[G+'CostOfRevenue',G+'CostOfGoodsAndServicesSold'],E,unit)
        if cor is not None and 0<cor<rev: gp=rev-cor
    if gp is not None: row['gm']=gp/rev
    if ni is not None: row['nm']=ni/rev
    ppe_=inst(F,[G+'PropertyPlantAndEquipmentNet'],None,unit); as_=inst(F,[G+'Assets'],None,unit)
    if ocf is not None and cpx is None and (has_capex(F) or (ppe_ and as_ and ppe_>0.2*as_)): row['fcfx']=1
    elif ocf is not None:
        fcf=ocf-(cpx or 0); row['fcf']=fcf; row['fcfm']=fcf/rev
    if sbc is not None: row['sbc']=sbc/rev
    bd=latest_inst_date(F,EQ,unit)
    eq=inst(F,EQ,bd,unit) if bd else None
    # debt at the balance-sheet date
    debt=None
    if bd:
        ltd=inst(F,[G+"LongTermDebt"],bd,unit)
        if ltd is None:
            nc=inst(F,[G+"LongTermDebtNoncurrent",G+"LongTermDebtAndCapitalLeaseObligations"],bd,unit)
            cu=inst(F,[G+"LongTermDebtCurrent",G+"DebtCurrent"],bd,unit)
            ltd=(nc or 0)+(cu or 0) if (nc is not None or cu is not None) else None
        if ltd is None:
            b1=inst(F,[I+"NoncurrentBorrowings"],bd,unit); b2=inst(F,[I+"CurrentBorrowings"],bd,unit)
            ltd=(b1 or 0)+(b2 or 0) if (b1 is not None or b2 is not None) else inst(F,[I+"Borrowings"],bd,unit)
        stb=inst(F,[G+"ShortTermBorrowings"],bd,unit)
        debt_found=(ltd is not None or stb is not None)
        debt=(ltd or 0)+(stb or 0) if debt_found else 0.0
        cash=(inst(F,CASH,bd,unit) or 0)
        sti=[inst(F,[k],bd,unit) for k in STI]; cash+=max([v for v in sti if v] or [0])
        row['bs_end']=bd
        if debt_found: row['netdebt']=debt-cash
        fin=bank_like(x)
        if opi is not None and not fin:
            ic=(eq or 0)+debt-cash
            if eq is not None and ic>0.05*rev: row['roic']=opi*0.79/ic
        if ni is not None and eq and eq>0: row['roe']=ni/eq
        if da is None:
            dep=flow(F,[G+'Depreciation'],E,unit); am=flow(F,[G+'AmortizationOfIntangibleAssets'],E,unit)
            if dep is not None: da=dep+(am or 0)
        if opi is not None and da is not None:
            ebitda=opi+da; row['ebitda']=ebitda
            if ebitda>0 and debt_found: row['nde']=(debt-cash)/ebitda
        if 'nde' not in row and debt_found and opi is not None and opi>0:
            row['nde']=(debt-cash)/opi; row['ndx']=1
    # valuation (USD reporters only)
    sh,sd=shares(F)
    if sh and sd and (D(E)-D(sd)).days>400: sh=None
    if not sh:
        w=F.get(G+'WeightedAverageNumberOfDilutedSharesOutstanding')
        if w:
            arr=[e for e in dedupe(next(iter(w.values()))) if e.get('start') and 80<=(D(e['end'])-D(e['start'])).days<=100]
            if arr: sh=max(arr,key=lambda e:e['end'])['val']; row['shx']=1
    if not sh:
        ea=merged(F,EPS,'USD/shares'); na_=annual_map(merged(F,NI,unit)) if any(k in F for k in NI) else {}
        em=annual_map(ea) if ea else {}
        cand=[e for e in em if e in na_ and em[e] and em[e]>0 and na_[e]>0]
        if cand:
            le=max(cand)
            if (D(E)-D(le)).days<500: sh=na_[le]/em[le]; row['shx']=1
    if t=='BRK-B':
        sh=None
        w=F.get(G+'WeightedAverageNumberOfDilutedSharesOutstanding')
        if w: sh=max(dedupe(next(iter(w.values()))),key=lambda e:e['end'])['val']*1500
    if sh and 'p' in row and unit=='USD' and P.get('cur')=='USD':
        mc=sh*row['p']; row['mc']=mc
        if 'fcf' in row: row['fy']=row['fcf']/mc
        if ni is not None: row['ey']=ni/mc
        row['ps']=mc/rev
    assets=inst(F,[G+'Assets',I+'Assets'],None,unit)
    if (assets and rev<0.03*assets and not bank_like(x)) or (row.get('ps') or 0)>60:
        row['revbad']=1
        for k in ('rg','cagr3','opm','gm','nm','fcfm','sbc','ps'): row.pop(k,None)
    fin=bank_like(x)
    if x.get('sub') in ('Managed Health Care',) and not fin:
        row['float']=1
        for k in ('fcf','fcfm','fy'): row.pop(k,None)
    if not fin and ((row.get('fy') or 0)>0.4 or (row.get('ey') or 0)>0.5):
        row['vbad']=1
    row['bank']=1 if fin else None
    if fin:
        for k in ('fcf','fcfm','fy','nde','opm'): row.pop(k,None)
    row['ret']=row.get('roe') if fin else row.get('roic')
    try:
        det=extras(F,x,row,unit,E,P,fin)
    except Exception as ex:
        det={}; issues[t]='history: '+str(ex)[:60]
    if fin or row.get('float'):
        for k in ('fya','fcfa','fcfam'): row.pop(k,None)
    if row.get('vbad'):
        for k in ('fy','fya','ey','ps','psh','psmed'): row.pop(k,None)
    if not row.get('revbad'):
        try:
            st=statements(F,unit,fin)
            if st: det['is']=st
            bs=balance(F,unit,fin)
            if bs: det['bs']=bs
        except Exception as ex: issues[t]='st: '+str(ex)[:60]
    if not fin and not row.get('revbad'):
        try:
            pl=build_pl(F,unit,E)
            if pl and x.get('sub') in ('Managed Health Care','Health Care Facilities','Health Care Services'):
                for per in pl.values():
                    for side in ('c','p'):
                        if per.get(side): per[side].pop('gp',None); per[side].pop('cor',None); per[side]['opex']=per[side]['rev']-per[side]['opi']
            if pl: det['pl']=pl
        except Exception as ex: issues[t]='pl: '+str(ex)[:60]
    if det: details[t]=det
    rows.append(row)
def clean(v):
    if isinstance(v,float):
        if math.isnan(v) or math.isinf(v): return None
        return float(f"{v:.4g}")
    return v
wk=(dt.date.today()-dt.timedelta(days=7)).isoformat()
for r in rows:
    fl=FIL.get(r['t'])
    if fl:
        details.setdefault(r['t'],{})['fl']=fl
        n=sum(1 for f in fl if f['d']>=wk and f['f'] in ('8-K','8-K/A','10-Q','10-K','6-K','20-F'))
        if n: r['f7']=n
        k8=[f for f in fl if f['f'].startswith('8-K')]
        if k8: r['l8']=[k8[0]['d'],k8[0]['t'][:80]]
rows=[{k:clean(v) for k,v in r.items() if v is not None} for r in rows]
meta=dict(filings_to=max(r['pe_end'] for r in rows if 'pe_end' in r),built=dt.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC'),px_date=max(dt.datetime.utcfromtimestamp(v['ts']).strftime('%Y-%m-%d') for v in px.values() if 'ts' in v),n=len(rows))
json.dump(dict(meta=meta,rows=rows),open('data.json','w'),separators=(',',':'))
def cl(o):
    if isinstance(o,dict): return {k:cl(v) for k,v in o.items() if v is not None}
    if isinstance(o,list): return [cl(v) for v in o]
    return clean(o)
have={r['t'] for r in rows}
for t,p in PROF.items():
    if t in have: details.setdefault(t,{})['pf']=p
for t in have:
    if KF.get(t): details.setdefault(t,{})['kf']=KF[t]
    if WEB.get(t): details.setdefault(t,{})['web']=WEB[t]
for t,s in SEG.items():
    if t in have: details.setdefault(t,{})['sg']=s

json.dump(cl(details),open('detail.json','w'),separators=(',',':'))
print(meta, 'issues',len(issues),list(issues.items())[:15])
print('with mc',sum('mc' in r for r in rows),'with rg',sum('rg' in r for r in rows),'with roic',sum('roic' in r for r in rows),'with fy',sum('fy' in r for r in rows))
