import re
import pandas as pd
from edgar import set_identity, Company
import os
from dotenv import load_dotenv

load_dotenv()

def fetch_and_build_cash_flow(ticker: str, years_back: int, sec_identity: str, formatted: bool = True) -> pd.DataFrame:
    """
    Fetches the last `years_back` years of 10-K cash flow statements for `ticker`
    from the SEC EDGAR API (using the `edgar` library), and returns a standardized
    DataFrame with key line items, including a plug for Other Investment Activities.
    """
    def as_num(x):
        try:
            return float(x)
        except:
            return 0.0

    # derive company-specific prefix (for dynamic D&A tags)
    ext = ticker[:4].lower()
    dyn_dep_tags = [
        f"{ext}_DepreciationAndImpairmentOnDispositionOfPropertyAndEquipment",
        f"{ext}_AmortizationAndImpairmentOfIntangibleAssets"
    ]

    # 1) Identify to the SEC
    set_identity(sec_identity)

    # 2) Grab the most recent XBRL 10-K filings
    comp = Company(ticker)
    filings = list(comp.get_filings(form="10-K", is_xbrl=True))[:years_back]

    # 3) Define the cash-flow rows we want (label, list of XBRL tags)
    cf_rows = [
        ("Net Income", ["us-gaap_NetIncomeLoss", "us-gaap_ProfitLoss"]),
        ("(+) Depreciation and Amortization", [
            *dyn_dep_tags,
            "us-gaap_DepreciationDepletionAndAmortization",
            "us-gaap_DepreciationAndAmortization",
            "us-gaap_OtherDepreciationAndAmortization",
            "us-gaap_Depreciation"
        ]),
        ("(+) Stock Based Compensation", [
            "us-gaap_ShareBasedCompensation",
            "us-gaap_AllocatedShareBasedCompensationExpense",
            "us-gaap_PaymentsRelatedToTaxWithholdingForShareBasedCompensation"
        ]),
        ("(+) Other Non Cash Items", [
            "us-gaap_AdjustmentsToReconcileNetIncomeLossToCashProvidedByUsedInOperatingActivities",
            "us-gaap_GainLossOnDispositionOfAssets1",
            "us-gaap_ImpairmentOfLongLivedAssetsHeldForUse",
            "us-gaap_OtherNoncashIncomeExpense"
        ]),
        ("(+)/– Change in Accounts Receivables", [
            "us-gaap_IncreaseDecreaseInAccountsReceivable",
            "us-gaap_IncreaseDecreaseInReceivables"
        ]),
        ("(+)/– Change in Inventory", ["us-gaap_IncreaseDecreaseInInventories"]),
        ("(+)/– Change in Other Current Assets", [
            "us-gaap_IncreaseDecreaseInOtherOperatingAssets",
            "us-gaap_IncreaseDecreaseInOtherCurrentAssets"
        ]),
        ("(+)/– Change in Accounts Payable", [
            "us-gaap_IncreaseDecreaseInAccountsPayable",
            "us-gaap_IncreaseDecreaseInAccountsPayableAndAccruedLiabilities"
        ]),
        ("(+)/– Change in Accrued Expenses", [
            "us-gaap_IncreaseDecreaseInAccruedLiabilities",
            "us-gaap_IncreaseDecreaseInAccruedExpenses"
        ]),
        ("(+)/– Change in Deferred Revenue", [
            "us-gaap_IncreaseDecreaseInContractWithCustomerLiability",
            "us-gaap_ContractWithCustomerLiabilityCurrent"
        ]),
        ("(+)/– Change in Other Current Liabilities", [
            "us-gaap_IncreaseDecreaseInOtherOperatingLiabilities",
            "us-gaap_IncreaseDecreaseInOtherCurrentLiabilities"
        ]),
        ("(+)/– Other Adjustments to Net Income", [
            "us-gaap_IncreaseDecreaseInOperatingCapitalAbstract"
        ]),
        ("Cash Flow from Operations", ["us-gaap_NetCashProvidedByUsedInOperatingActivities"]),
        ("(–) Capital Expenditure", [
            "us-gaap_PaymentsToAcquirePropertyPlantAndEquipment",
            "us-gaap_PaymentsToAcquireProductiveAssets"
        ]),
        ("(+)/– Purchase / Sale of Business, Net", [
            "us-gaap_PaymentsToAcquireBusinessesNetOfCashAcquired",
            "us-gaap_ProceedsFromDivestitureOfBusinessesNetOfCashDivested",
            f"{ext}_AcquisitionsNetOfCashAcquiredAndPurchasesOfIntangibleAndOtherAssets"
        ]),
        ("(+)/– Purchase / Sale of Investments, Net", [
            "us-gaap_PaymentsToAcquireMarketableSecurities",
            "us-gaap_ProceedsFromSaleAndMaturityOfMarketableSecurities",
            "us-gaap_PaymentsToAcquireOtherInvestments",
            "us-gaap_ProceedsFromSaleAndMaturityOfOtherInvestments",
            "us-gaap_ProceedsFromSaleAndMaturityOfAvailableForSaleSecurities",
            "us-gaap_PaymentsToAcquireInvestments",
            "us-gaap_ProceedsFromSaleOfOtherInvestments"
        ]),
        ("(+)/– Other Investment Activities, Net", ["us-gaap_PaymentsForProceedsFromInvestmentsAbstract"]),
        ("Cash Flow from Investing", ["us-gaap_NetCashProvidedByUsedInInvestingActivities"]),
        ("(-) Dividend Payments", ["us-gaap_PaymentsOfDividends"]),
        ("(+)/– Repayment / Issuance of Debt, Net", [
            "us-gaap_ProceedsFromDebtNetOfIssuanceCosts",
            "us-gaap_RepaymentsOfDebtAndCapitalLeaseObligations"
        ]),
        ("(+)/– Repurchase / Issuance of Stock, Net", [
            "us-gaap_ProceedsFromIssuanceOfCommonStock",
            "us-gaap_PaymentsForRepurchaseOfCommonStock",
            "us-gaap_ProceedsFromSaleOfTreasuryStock"
        ]),
        ("(+)/– Other Financing Activities, Net", ["us-gaap_ProceedsFromPaymentsForOtherFinancingActivities"]),
        ("Cash Flow from Financing", ["us-gaap_NetCashProvidedByUsedInFinancingActivities"]),
        ("(+)/- Exchange Rate Impacts", ["us-gaap_EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"]),
        ("Net Change in Cash", [
            "us-gaap_CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect"
        ])
        #("Beginning Cash Position", ["us-gaap_CashAndCashEquivalentsAtCarryingValue"]),
        #("Ending Cash Position", ["us-gaap_CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"])
    ]

    def values_for(filing):
        """
        Extracts the latest-period cash flow series and filing date.
        Falls back to reading the .INS/XML instance doc if filing.xbrl() raises ValueError.
        """
        try:
            xbrl = filing.xbrl()
        except ValueError:
            docs = getattr(filing, "documents", None) or getattr(filing, "get_all_documents", lambda: [])()
            if not docs:
                raise RuntimeError("Cannot locate filing documents for fallback XBRL parsing.")
            xdoc = next(
                d for d in docs
                if getattr(d, "type", "").upper().endswith(".INS")
                   or getattr(d, "filename", "").lower().endswith(".xml")
            )
            xbrl = xdoc.xbrl()

        stmts = xbrl.statements
        cf    = stmts.cashflow_statement()
        df    = cf.to_dataframe()

        dates = [c for c in df.columns if re.match(r"20\d\d-\d\d-\d\d", c)]
        latest = sorted(dates)[-1]
        return df.set_index("concept")[latest], filing.filing_date

    # 5) Build each filing’s line-item totals
    data = {}
    for f in filings:
        series, date = values_for(f)
        data[date] = {
            label: sum(as_num(series.get(tag, 0)) for tag in tags)
            for label, tags in cf_rows
        }

    # 6) Assemble into DataFrame
    cf_df = pd.DataFrame.from_dict(data, orient='columns')
    cf_df = cf_df.loc[[label for label, _ in cf_rows]]

    # 7) Recalculate the plug line for Operations
    op_labels = [
        "Net Income",
        "(+) Depreciation and Amortization",
        "(+) Stock Based Compensation",
        "(+) Other Non Cash Items",
        "(+)/– Change in Accounts Receivables",
        "(+)/– Change in Inventory",
        "(+)/– Change in Other Current Assets",
        "(+)/– Change in Accounts Payable",
        "(+)/– Change in Accrued Expenses",
        "(+)/– Change in Deferred Revenue",
        "(+)/– Change in Other Current Liabilities"
    ]
    cf_df.loc["(+)/– Other Adjustments to Net Income"] = (
        cf_df.loc["Cash Flow from Operations"] - cf_df.loc[op_labels].sum()
    )

    # 8) Recalculate the plug for Other Investment Activities
    inv_expense_labels = [
        "(–) Capital Expenditure",
        "(+)/– Purchase / Sale of Business, Net",
        "(+)/– Purchase / Sale of Investments, Net"
    ]
    cf_df.loc["(+)/– Other Investment Activities, Net"] = (
        cf_df.loc["Cash Flow from Investing"] - cf_df.loc[inv_expense_labels].sum()
    )

    #9) Recalculate the plug for Other Financing Activities
    fin_expense_labels = [
        "(-) Dividend Payments",
        "(+)/– Repayment / Issuance of Debt, Net",
        "(+)/– Repurchase / Issuance of Stock, Net"
    ]
    cf_df.loc["(+)/– Other Financing Activities, Net"] = (
        cf_df.loc["Cash Flow from Financing"] - cf_df.loc[fin_expense_labels].sum()
    )

    # 10) Reorder columns ascending
    cf_ord = cf_df.reindex(sorted(cf_df.columns), axis=1)
    # 11) Convert values to millions
    cf_mil = cf_ord / 1e6

    # 12) Format
    def fmt(val):
        if pd.isna(val) or val == 0:
            return "--"
        v = float(val)
        s = f"{abs(v):,.0f}"
        return f"({s})" if v < 0 else s

    cf_fmt = cf_mil.applymap(fmt)

    if not formatted:
        return cf_mil
    return cf_fmt

if __name__ == "__main__":
    # Replace with your SEC CIK or EDGAR-ID
    sec_id = os.getenv("EDGAR_ID")
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")
    ticker = "GOOGL"
    years  = 3

    cf_fmt = fetch_and_build_cash_flow(ticker, years, sec_id)

    print("\n=== Standardized Cash Flow Statement (in millions) ===\n")
    print(cf_fmt)