import re
import pandas as pd
from edgar import set_identity, Company
import os
from dotenv import load_dotenv

load_dotenv()

def fetch_and_build_balance_sheet(ticker: str, years_back: int, sec_identity: str, formatted: bool = True) -> pd.DataFrame:
    # 1) Identify to SEC
    set_identity(sec_identity)

    # 2) Grab the filings
    comp    = Company(ticker)
    filings = list(comp.get_filings(form="10-K", is_xbrl=True))[:years_back]

    # 3) Define your rows (label, [tags...])
    rows = [
        ("Cash & Equivalents",   [
            "us-gaap_CashAndCashEquivalentsAtCarryingValue",
            "us-gaap_CashAndCashEquivalentsAndShortTermInvestments",
            "us-gaap_CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
            "us-gaap_MarketableSecuritiesCurrent"
        ]),
        ("Accounts Receivable",   [
            "us-gaap_AccountsReceivableNetCurrent",
            "us-gaap_ReceivablesNetCurrent"
        ]),
        ("Inventory",             ["us-gaap_InventoryNet"]),
        ("Prepaid Expenses",      [
            "us-gaap_PrepaidExpenseCurrent",
            "us-gaap_PrepaidExpenseAndOtherAssetsCurrent"
        ]),
        ("Other Current Assets",  []),
        ("Total Current Assets",  ["us-gaap_AssetsCurrent"]),

        ("PP&E, Net",             ["us-gaap_PropertyPlantAndEquipmentNet"]),
        ("Intangible Assets",     [
            "us-gaap_IntangibleAssetsNetExcludingGoodwill",
            "us-gaap_FiniteLivedIntangibleAssetsNet"
        ]),
        ("Goodwill",              ["us-gaap_Goodwill"]),
        ("Long Term Investments", [
            # core tag
            "us-gaap_LongTermInvestments",
            # non-marketable securities (Google’s primary tag)
            "us-gaap_OtherLongTermInvestments",
            # non-current marketable securities
            "us-gaap_MarketableSecuritiesNoncurrent",
            "us-gaap_DebtSecuritiesAvailableForSaleNoncurrent",
            "us-gaap_EquitySecuritiesFvNiNoncurrent",
            "us-gaap_DebtSecuritiesHeldToMaturityNoncurrent",
            "us-gaap_EquityAndOtherInvestmentsNoncurrent"
        ]),
        ("Other Non-Current Assets", []),
        ("Total Non-Current Assets", ["us-gaap_AssetsNoncurrent"]),

        ("Total Assets",          ["us-gaap_Assets"]),

        ("Current Debt",          [
            "us-gaap_ShortTermBorrowings",
            "us-gaap_DebtCurrent",
            "us-gaap_DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent"
        ]),
        ("Accounts Payable",      [
            "us-gaap_AccountsPayableCurrent",
            "us-gaap_AccountsPayableTradeCurrent"
        ]),
        ("Accrued Expenses",      [
            "us-gaap_AccruedLiabilitiesCurrent",
            "us-gaap_AccruedLiabilitiesAndOtherLiabilitiesCurrent"
        ]),
        ("Deferred Revenues",     [
            "us-gaap_DeferredRevenueCurrent",
            "us-gaap_ContractWithCustomerLiabilityCurrent"
        ]),
        ("Other Current Liabilities", []),
        ("Total Current Liabilities", ["us-gaap_LiabilitiesCurrent"]),

        ("Long Term Debt",        [
            "us-gaap_LongTermDebtNoncurrent",
            "us-gaap_LongTermDebt",
            "us-gaap_LongTermDebtAndCapitalLeaseObligations"
        ]),
        ("Other Non-Current Liabilities", []),
        ("Total Non-Current Liabilities", ["us-gaap_LiabilitiesNoncurrent"]),

        ("Total Liabilities",     ["us-gaap_Liabilities"]),

        ("Shareholder Capital, Adj.", []),
        ("Retained Earnings",      [
            "us-gaap_RetainedEarningsAccumulatedDeficit",
            "us-gaap_RetainedEarningsAccumulatedDeficitAbstract"
        ]),
        ("Treasury Stock",         [
            "us-gaap_TreasuryStockValue",
            "us-gaap_TreasuryStockCommonValue"
        ]),
        ("Stockholders’ Equity",   [
            "us-gaap_StockholdersEquity",
            "us-gaap_StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
        ]),
        ("Total Liab. & Equity",   ["us-gaap_LiabilitiesAndStockholdersEquity"])
    ]

    # 4) Helper: get latest-period series
    def values_for(filing, _re=re):
        bs = filing.xbrl().statements.balance_sheet()
        df = bs.to_dataframe()
        dates = [c for c in df.columns if _re.match(r"20\d\d-\d\d-\d\d", c)]
        period = sorted(dates)[-1]
        return df.set_index("concept")[period], filing.filing_date

    # 5) Build each filing’s row-dict
    data = {}
    for f in filings:
        vals, date = values_for(f)

        # Current assets
        cash     = ((vals.get(rows[0][1][0], 0)  # Cash and cash equivalents
                    or vals.get(rows[0][1][1], 0)  # Cash and cash equivalents and short-term investments
                    or vals.get(rows[0][1][2], 0))  # Cash, cash equivalents, restricted cash and restricted cash equivalents
                    + vals.get(rows[0][1][3], 0)) # Marketable securities current
        ar       = vals.get(rows[1][1][0], 0) or vals.get(rows[1][1][1], 0)
        inv      = vals.get(rows[2][1][0], 0)
        pre      = vals.get(rows[3][1][0], 0) or vals.get(rows[3][1][1], 0)
        tca      = vals.get(rows[5][1][0], 0)
        total_assets = vals.get(rows[12][1][0], None)
        if not total_assets:
            total_assets = tca + vals.get(rows[11][1][0], 0)
        other_ca = tca - (cash + ar + inv + pre)

        # Non-current explicit items
        ppe   = vals.get(rows[6][1][0], 0)
        intang= vals.get(rows[7][1][0], 0) or vals.get(rows[7][1][1], 0)
        gw    = vals.get(rows[8][1][0], 0)
        # sum all unique LTI tags
        lti   = sum(vals.get(tag, 0) for tag in dict.fromkeys(rows[9][1]))
        tnca  = vals.get(rows[11][1][0], None)
        if not tnca:
            tnca = total_assets - tca
        other_nca = tnca - (ppe + intang + gw + lti)

        # Current liabilities
        cur_debt = (vals.get(rows[13][1][0], 0)
                    or vals.get(rows[13][1][1], 0)
                    or vals.get(rows[13][1][2], 0))
        ap       = vals.get(rows[14][1][0], 0) or vals.get(rows[14][1][1], 0)
        acc_e    = vals.get(rows[15][1][0], 0) or vals.get(rows[15][1][1], 0)
        def_r    = vals.get(rows[16][1][0], 0) or vals.get(rows[16][1][1], 0)
        tcl      = vals.get(rows[18][1][0], 0)
        total_liab = vals.get(rows[22][1][0], None)
        if not total_liab:
            total_liab = tcl + (vals.get(rows[21][1][0], 0))
        other_cl = tcl - (cur_debt + ap + acc_e + def_r)

        # Non-current liabilities
        ltd   = (vals.get(rows[19][1][0], 0)
                 or vals.get(rows[19][1][1], 0)
                 or vals.get(rows[19][1][2], 0))
        tncl  = vals.get(rows[21][1][0], None)
        if not tncl:
            tncl = total_liab - tcl
        other_ncl = tncl - ltd

        # Equity & plugs
        equity_tag = vals.get(rows[26][1][0], 0)
        re_        = vals.get(rows[24][1][0], 0) or vals.get(rows[24][1][1], 0)
        ts         = vals.get(rows[25][1][0], 0) or vals.get(rows[25][1][1], 0)
        share_cap  = equity_tag - (re_ + ts)
        tle        = vals.get(rows[27][1][0], None)
        if not tle:
            tle = total_liab + equity_tag

        data[date] = {
            "Cash & Equivalents":            cash,
            "Accounts Receivable":           ar,
            "Inventory":                     inv,
            "Prepaid Expenses":              pre,
            "Other Current Assets":          other_ca,
            "Total Current Assets":          tca,
            "PP&E, Net":                     ppe,
            "Intangible Assets":             intang,
            "Goodwill":                      gw,
            "Long Term Investments":         lti,
            "Other Non-Current Assets":      other_nca,
            "Total Non-Current Assets":      tnca,
            "Total Assets":                  total_assets,
            "Current Debt":                  cur_debt,
            "Accounts Payable":              ap,
            "Accrued Expenses":              acc_e,
            "Deferred Revenues":             def_r,
            "Other Current Liabilities":     other_cl,
            "Total Current Liabilities":     tcl,
            "Long Term Debt":                ltd,
            "Other Non-Current Liabilities": other_ncl,
            "Total Non-Current Liabilities": tncl,
            "Total Liabilities":             total_liab,
            "Shareholder Capital, Adj.":     share_cap,
            "Retained Earnings":             re_,
            "Treasury Stock":                ts,
            "Stockholders’ Equity":          equity_tag,
            "Total Liab. & Equity":          tle
        }

    bs_df = pd.DataFrame.from_dict(data, orient='columns')

    bs_df.loc["Check"] = (
        bs_df.loc["Total Assets"] 
      - bs_df.loc["Total Liab. & Equity"]
    )

    all_labels = [label for label,_ in rows] + ["Check"]

    raw_df = bs_df.loc[all_labels]

    # 6) Reorder columns ascending
    bs_ord = raw_df.reindex(sorted(raw_df.columns), axis=1)

    # 7) Convert to millions
    bs_mil = bs_ord / 1e6

    # 8) Format
    def fmt(val):
        if pd.isna(val) or val == 0:
            return "--"
        v = float(val)
        text = f"{abs(v):,.0f}"
        return f"({text})" if v < 0 else text
    bs_fmt = bs_mil.apply(lambda col: col.map(fmt))
    if not formatted:
        return bs_mil
    return bs_fmt

# ------------------
# Formatting & display (as per your income-statement script)
if __name__ == "__main__":
    sec_id = os.getenv("EDGAR_ID")
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")
    ticker = "GOOGL"
    years  = 3

    bs_fmt = fetch_and_build_balance_sheet(ticker, years, sec_id)
            
    print("\n=== Standardized Balance Sheet (in millions) ===\n")
    print(bs_fmt)