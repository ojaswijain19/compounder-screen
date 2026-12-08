# Pull SEC companyfacts and keep only the concepts the screener needs.
import json, os, sys, time, subprocess, concurrent.futures as cf
import os
UA=os.environ.get("SEC_UA","").strip()
if "@" not in UA or "github" in UA.lower():
    sys.exit("Set the SEC_UA repository secret to 'CompounderScreen your@email' (SEC requires a contact email and rejects user agents that mention GitHub).")
KEEP={"us-gaap":["RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet","RevenueFromContractWithCustomerIncludingAssessedTax","RevenuesNetOfInterestExpense","InterestAndDividendIncomeOperating",
 "OperatingIncomeLoss","NetIncomeLoss","GrossProfit","NetCashProvidedByUsedInOperatingActivities","NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
 "PaymentsToAcquirePropertyPlantAndEquipment","PaymentsToAcquireProductiveAssets","PaymentsForCapitalImprovements","DepreciationDepletionAndAmortization","DepreciationAndAmortization","DepreciationAmortizationAndAccretionNet",
 "StockholdersEquity","StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest","LongTermDebt","LongTermDebtNoncurrent","LongTermDebtCurrent","DebtCurrent","ShortTermBorrowings","LongTermDebtAndCapitalLeaseObligations","OperatingLeaseLiabilityNoncurrent",
 "CashAndCashEquivalentsAtCarryingValue","CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents","ShortTermInvestments","MarketableSecuritiesCurrent","AvailableForSaleSecuritiesDebtSecuritiesCurrent",
 "WeightedAverageNumberOfDilutedSharesOutstanding","ProfitLoss","NetIncomeLossAvailableToCommonStockholdersBasic","NetIncomeLossAvailableToCommonStockholdersDiluted","Depreciation","AmortizationOfIntangibleAssets","OtherDepreciationAndAmortization","CostOfRevenue","CostOfGoodsAndServicesSold","EarningsPerShareDiluted","EarningsPerShareBasic","PaymentsForRepurchaseOfCommonStock","PaymentsOfDividends","PaymentsOfDividendsCommonStock","PaymentsToAcquireBusinessesNetOfCashAcquired","RepaymentsOfLongTermDebt","ProceedsFromIssuanceOfLongTermDebt","Liabilities","AssetsCurrent","LiabilitiesCurrent","InventoryNet","AccountsReceivableNetCurrent","Goodwill","CommercialPaper","LongTermDebtFairValue","ResearchAndDevelopmentExpense","ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost","SellingGeneralAndAdministrativeExpense","SellingAndMarketingExpense","GeneralAndAdministrativeExpense","OperatingExpenses","CostsAndExpenses","NonoperatingIncomeExpense","InterestExpense","InterestExpenseNonoperating","CostOfGoodsAndServicesSoldExcludingDepreciationDepletionAndAmortization","IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments","ShareBasedCompensation","IncomeTaxExpenseBenefit","IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest","Assets","ContractWithCustomerLiabilityCurrent","ContractWithCustomerLiabilityNoncurrent","DeferredRevenueCurrent","DeferredRevenueNoncurrent","AccountsPayableCurrent","AccruedLiabilitiesCurrent","EmployeeRelatedLiabilitiesCurrent","AccruedIncomeTaxesCurrent","TaxesPayableCurrent","AccruedIncomeTaxesNoncurrent","OperatingLeaseLiabilityCurrent","OperatingLeaseRightOfUseAsset","DeferredIncomeTaxLiabilitiesNet","DeferredTaxLiabilitiesNoncurrent","DeferredIncomeTaxAssetsNet","DeferredTaxAssetsNetNoncurrent","OtherLiabilitiesNoncurrent","OtherLiabilitiesCurrent","OtherAssetsNoncurrent","OtherAssetsCurrent","PrepaidExpenseAndOtherAssetsCurrent","PrepaidExpenseCurrent","PropertyPlantAndEquipmentNet","PropertyPlantAndEquipmentGross","AccumulatedDepreciationDepletionAndAmortizationPropertyPlantAndEquipment","IntangibleAssetsNetExcludingGoodwill","FiniteLivedIntangibleAssetsNet","LongTermInvestments","MarketableSecuritiesNoncurrent","AvailableForSaleSecuritiesDebtSecuritiesNoncurrent","AvailableForSaleSecuritiesDebtSecurities","HeldToMaturitySecurities","EquityMethodInvestments","EquitySecuritiesFvNi","InventoryRawMaterials","InventoryWorkInProcess","InventoryFinishedGoods","LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths","LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo","LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree","LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour","LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive","LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive","CommonStocksIncludingAdditionalPaidInCapital","AdditionalPaidInCapital","AdditionalPaidInCapitalCommonStock","CommonStockValue","RetainedEarningsAccumulatedDeficit","AccumulatedOtherComprehensiveIncomeLossNetOfTax","TreasuryStockValue","TreasuryStockCommonValue","MinorityInterest","LiabilitiesAndStockholdersEquity","CashAndCashEquivalentsPeriodIncreaseDecrease","LoansAndLeasesReceivableNetReportedAmount","Deposits","NoncurrentAssets","RegulatedAndUnregulatedOperatingRevenue","RegulatedOperatingRevenue","InterestIncomeExpenseNet","NoninterestIncome","PaymentsToAcquireOilAndGasPropertyAndEquipment","PaymentsToAcquireOilAndGasProperty","DebtSecuritiesCurrent","OtherShortTermInvestments","EquitySecuritiesFVNINoncurrent","EquitySecuritiesWithoutReadilyDeterminableFairValueAmount","PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization","PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetBeforeAccumulatedDepreciationAndAmortization","PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAccumulatedDepreciationAndAmortization","LongTermDebtAndCapitalLeaseObligationsCurrent","OtherLongTermDebtNoncurrent","AccountsReceivableNet","ReceivablesNetCurrent","CashAndDueFromBanks","InterestBearingDepositsInBanks","FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss","LoansAndLeasesReceivableNetOfDeferredIncome","DebtSecuritiesAvailableForSaleExcludingAccruedInterest","DebtSecuritiesHeldToMaturityExcludingAccruedInterestAfterAllowanceForCreditLoss","FederalFundsSoldAndSecuritiesPurchasedUnderAgreementsToResell","TradingSecurities"],
 "ifrs-full":["Revenue","RevenueFromContractsWithCustomers","ProfitLossFromOperatingActivities","ProfitLoss","ProfitLossAttributableToOwnersOfParent","GrossProfit","CashFlowsFromUsedInOperatingActivities","PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities","PurchaseOfPropertyPlantAndEquipment","DepreciationAndAmortisationExpense","DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",
 "Equity","EquityAttributableToOwnersOfParent","DilutedEarningsLossPerShare","Liabilities","CurrentAssets","CurrentLiabilities","DividendsPaidClassifiedAsFinancingActivities","PaymentsToAcquireOrRedeemEntitysShares","CostOfSales","ResearchAndDevelopmentExpense","SellingGeneralAndAdministrativeExpense","DistributionCosts","AdministrativeExpense","ProfitLossBeforeTax","IncomeTaxExpenseContinuingOperations","FinanceCosts","NoncurrentBorrowings","CurrentBorrowings","Borrowings","CashAndCashEquivalents","CurrentInvestments","ShorttermDeposits","Assets","TradeAndOtherCurrentReceivables","Inventories","PropertyPlantAndEquipment","Goodwill","IntangibleAssetsOtherThanGoodwill","RightofuseAssets","TradeAndOtherCurrentPayables","LeaseLiabilities","RetainedEarnings","IssuedCapital","SharePremium","NoncontrollingInterests","OtherReserves"],
 "dei":["EntityCommonStockSharesOutstanding"]}
import datetime as _dt
os.makedirs("facts",exist_ok=True)
WEEK=_dt.date.today().isoformat()  # refresh daily
MARK="facts/.day-v6"
fresh_week=os.path.exists(MARK) and open(MARK).read().strip()==WEEK
CUTOFF=str(_dt.date.today().year-6)
fails=[0]
def get(x):
    f=f"facts/{x['t']}.json"
    if os.path.exists(f) and fresh_week: return x['t'],'cached'
    if fails[0]>=25 and not os.path.exists(f): return x['t'],'fail:skipped after repeated blocks'
    if fails[0]>=25: return x['t'],'kept-old'
    url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(x['cik']):010d}.json"
    for att in range(4):
        r=subprocess.run(["curl","-sS","-m","60","-A",UA,"--compressed",url],capture_output=True,text=True)
        if r.stdout.startswith("{"): break
        time.sleep(2+att*3)
    else:
        fails[0]+=1
        return (x['t'],'kept-old') if os.path.exists(f) else (x['t'],'fail:'+r.stdout[:60]+r.stderr[:60])
    fails[0]=0
    d=json.loads(r.stdout); out={}
    if x.get('cikp'):  # predecessor registrant (e.g. a new holding company): fill older history
        rp=subprocess.run(["curl","-sS","-m","60","-A",UA,"--compressed",f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(x['cikp']):010d}.json"],capture_output=True,text=True)
        if rp.stdout.startswith("{"):
            dp=json.loads(rp.stdout)
            for tax,cs in dp.get("facts",{}).items():
                for c,node in cs.items():
                    cur=d.setdefault("facts",{}).setdefault(tax,{}).setdefault(c,{"units":{}})
                    for u_,arr in node["units"].items():
                        have={(e.get("start"),e["end"]) for e in cur["units"].get(u_,[])}
                        cur["units"].setdefault(u_,[]).extend(e for e in arr if (e.get("start"),e["end"]) not in have)
    for tax,cs in KEEP.items():
        for c in cs:
            node=d.get("facts",{}).get(tax,{}).get(c)
            if not node: continue
            out[f"{tax}:{c}"]={u:[{k:v for k,v in e.items() if k in("start","end","val","form","filed")} for e in arr if e.get("end","")>=CUTOFF] for u,arr in node["units"].items()}
    json.dump(out,open(f,"w"))
    return x['t'],'ok'
u=json.load(open("universe.json"))
res={}
with cf.ThreadPoolExecutor(4) as ex:
    for i,(t,s) in enumerate(ex.map(get,u)):
        res[t]=s
        if i%100==0: print(i,t,s,flush=True)
bad={k:v for k,v in res.items() if v.startswith('fail')}
kept=sum(v=='kept-old' for v in res.values())
print("done",len(res),"fail",len(bad),"kept-old",kept,list(bad.items())[:5])
if len(bad)+kept<0.2*len(res): open(MARK,"w").write(WEEK)
if len(bad)>0.2*len(res): sys.exit("SEC fetch mostly failed and no cached data to fall back on")
