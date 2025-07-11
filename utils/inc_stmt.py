import pandas as pd
from edgar import set_identity, Company
import os
from dotenv import load_dotenv

load_dotenv()

def fetch_and_build_income_statement(ticker: str, years_back: int, sec_identity: str) -> pd.DataFrame:
    """
    Fetches the last `years_back` XBRL-enabled 10-Ks for `ticker`,
    builds a structured income statement using our template,
    and returns a DataFrame with line items as rows and filing dates as columns.
    """
    # 1) Identify to SEC
    set_identity(sec_identity)

    # 2) Load company and filings
    comp = Company(ticker)
    filings = list(comp.get_filings(form="10-K", is_xbrl=True))[:years_back]

    # 3) Define line-item mapping & order
    line_items = [
        ("Revenue", ["us-gaap_RevenueFromContractWithCustomerExcludingAssessedTax", "us-gaap_Revenues"]),
        ("COGS", ["us-gaap_CostOfGoodsAndServicesSold", "us-gaap_CostOfRevenue"]),
        ("Gross Profit", ["us-gaap_GrossProfit"]),
        ("R&D Expense", ["us-gaap_ResearchAndDevelopmentExpense"]),
        ("SG&A Expense", ["us-gaap_SellingGeneralAndAdministrativeExpense", "us-gaap_GeneralAndAdministrativeExpense"]),
        ("S&M Expense", ["us-gaap_SellingAndMarketingExpense", "us-gaap_MarketingAndAdvertisingExpense"]),
        ("Other Operating Expenses", []),
        ("Operating Income", ["us-gaap_OperatingIncomeLoss"]),
        ("Interest Income", ["us-gaap_InvestmentIncomeInterest", "us-gaap_InterestAndDividendIncomeOperating"]),
        ("Interest Expense", ["us-gaap_InterestExpenseNonoperating", "us-gaap_InterestExpense"]),
        ("Other Income/Expense", []),
        ("Pretax Income", ["us-gaap_IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"]),
        ("Income Tax Expense", ["us-gaap_IncomeTaxExpenseBenefit"]),
        ("Net Income", ["us-gaap_NetIncomeLoss", "us-gaap_ProfitLoss"]),
        ("EPS Basic", ["us-gaap_EarningsPerShareBasic"]),
        ("EPS Diluted", ["us-gaap_EarningsPerShareDiluted"]),
        ("Shares Outstanding (Basic)", ["us-gaap_WeightedAverageNumberOfSharesOutstandingBasic"]),
        ("Shares Outstanding (Diluted)", ["us-gaap_WeightedAverageNumberOfDilutedSharesOutstanding"])
    ]

    # 4) Helper to extract the most recent period series
    def get_values_for_filing(filing):
        xbrl = filing.xbrl().statements.income_statement()
        df = xbrl.to_dataframe()
        period_cols = [c for c in df.columns if isinstance(c, str) and c.startswith("20")]
        period = sorted(period_cols)[-1]
        series = df.set_index("concept")[period]
        return series, filing.filing_date

    # 5) Build per-filing rows
    statements = {}
    for f in filings:
        vals, date = get_values_for_filing(f)
        row = {}
        # core P&L
        rev     = vals.get(line_items[0][1][0]) or vals.get(line_items[0][1][1]) or 0
        cogs_raw = vals.get(line_items[1][1][0]) or vals.get(line_items[1][1][1]) or 0
        cogs    = -cogs_raw  # Make negative for display
        gp_tag  = vals.get("us-gaap_GrossProfit")
        gp      = gp_tag if pd.notna(gp_tag) else rev + cogs  # Use negative cogs for calculation
        rnd_raw = vals.get("us-gaap_ResearchAndDevelopmentExpense", 0)
        rnd     = -rnd_raw  # Make negative for display
        sg_raw  = vals.get("us-gaap_SellingGeneralAndAdministrativeExpense") or vals.get("us-gaap_GeneralAndAdministrativeExpense") or 0
        sg      = -sg_raw  # Make negative for display
        sm_raw  = vals.get("us-gaap_SellingAndMarketingExpense") or vals.get("us-gaap_MarketingAndAdvertisingExpense") or 0
        sm      = -sm_raw  # Make negative for display
        op_tag  = vals.get("us-gaap_OperatingIncomeLoss")
        other_opex = gp - (rnd_raw + sg_raw + sm_raw) - (op_tag if pd.notna(op_tag) else 0)
        op_inc  = op_tag if pd.notna(op_tag) else gp - (rnd_raw + sg_raw + sm_raw + other_opex)
        int_inc = vals.get("us-gaap_InvestmentIncomeInterest") or vals.get("us-gaap_InterestAndDividendIncomeOperating") or 0
        int_exp_raw = vals.get("us-gaap_InterestExpenseNonoperating") or vals.get("us-gaap_InterestExpense") or 0
        int_exp = -int_exp_raw  # Make negative for display
        pret_tag= vals.get("us-gaap_IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest")
        other_incexp = (pret_tag if pd.notna(pret_tag) else 0) - (op_inc + int_inc + int_exp_raw)
        pret    = pret_tag if pd.notna(pret_tag) else op_inc + int_inc + int_exp_raw + other_incexp
        tax_raw = vals.get("us-gaap_IncomeTaxExpenseBenefit", 0)
        tax     = -tax_raw  # Make negative for display
        net_tag = vals.get("us-gaap_NetIncomeLoss") or vals.get("us-gaap_ProfitLoss")
        net     = net_tag if pd.notna(net_tag) else pret + tax_raw

        # EPS
        eps_b   = vals.get("us-gaap_EarningsPerShareBasic") or 0
        eps_d   = vals.get("us-gaap_EarningsPerShareDiluted") or 0

        # assemble all
        row["Revenue"]                      = rev
        row["COGS"]                         = cogs
        row["Gross Profit"]                 = gp
        row["R&D Expense"]                  = rnd
        row["SG&A Expense"]                 = sg
        row["S&M Expense"]                  = sm
        row["Other Operating Expenses"]     = other_opex
        row["Operating Income"]             = op_inc
        row["Interest Income"]              = int_inc
        row["Interest Expense"]             = int_exp
        row["Other Income/Expense"]         = other_incexp
        row["Pretax Income"]                = pret
        row["Income Tax Expense"]           = tax
        row["Net Income"]                   = net
        row["EPS Basic"]                    = eps_b
        row["EPS Diluted"]                  = eps_d

        statements[date] = row

    # 6) Combine & return
    raw_df = pd.DataFrame.from_dict(statements, orient='columns')
    raw_df = raw_df.loc[[li[0] for li in line_items]]

    # 7) Format

    #Reorder columns ascending by date
    df_ord = raw_df.reindex(sorted(raw_df.columns), axis=1)

    #Convert all financials and share counts to millions
    to_millions = [
        "Revenue","COGS","Gross Profit","R&D Expense","SG&A Expense","S&M Expense",
        "Other Operating Expenses","Operating Income","Interest Income","Interest Expense",
        "Other Income/Expense","Pretax Income","Income Tax Expense","Net Income",
        "Shares Outstanding (Basic)","Shares Outstanding (Diluted)"
    ]
    df_mil = df_ord.copy()
    for item in to_millions:
        df_mil.loc[item] = df_mil.loc[item] / 1e6

    #Formatters
    def fmt_fin(val):
        if pd.isna(val) or val == 0:
            return "--"
        v = float(val)
        text = f"{abs(v):,.0f}"
        return f"({text})" if v < 0 else text

    def fmt_eps(val):
        return f"{val:.2f}"

    # Apply formatting
    df_fmt = df_mil.copy()
    for idx in df_fmt.index:
        if idx in to_millions:
            df_fmt.loc[idx] = df_mil.loc[idx].map(fmt_fin)
        elif "EPS" in idx:
            df_fmt.loc[idx] = df_ord.loc[idx].map(fmt_eps)  # EPS use original scale
        else:
            # Shouldn't happen, but fallback
            df_fmt.loc[idx] = df_ord.loc[idx].map(str)

    return df_fmt

# ------------------
# Example + Formatting
if __name__ == "__main__":
    sec_id = os.getenv("EDGAR_ID")
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")
    ticker = "GOOGL"
    years  = 3

    df_fmt = fetch_and_build_income_statement(ticker, years, sec_id)
    # Display
    print("\n=== Standardized Income Statement ===\n")
    print(df_fmt)