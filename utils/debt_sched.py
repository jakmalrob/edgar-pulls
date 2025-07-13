import re
import pandas as pd
from edgar import set_identity, Company
import os
from dotenv import load_dotenv

load_dotenv()

def values_for(filing):
    """Extract values and date from a filing"""
    xbrl = filing.xbrl()
    if xbrl is None:
        raise ValueError("Could not retrieve XBRL data from filing")
    
    # Remove all previous debug print blocks related to xbrl.facts, balance_df, and their attributes/indexes.
    # Only keep the new debug block that uses Company.get_facts().to_pandas() to search for tags and print their values.
    comp = Company(ticker)
    facts = comp.get_facts()
    df = facts.to_pandas()
    tags_of_interest = [
        "LongTermDebtMaturitiesRepaymentsOfPrincipalRemainderOfFiscalYear",
        "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths",
        "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo",
        "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree",
        "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour",
        "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive",
        "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive",
        "InterestExpenseDebt"
    ]
    print("\n--- DEBUG: Checking for tags of interest in Company.get_facts().to_pandas() ---")
    for tag in tags_of_interest:
        tag_df = df[df['fact'] == tag]
        if not tag_df.empty:
            print(f"Tag: {tag}")
            print("Available columns:", tag_df.columns.tolist())
            # Only print columns that exist
            cols_to_print = [col for col in ['fact', 'value', 'period', 'unit', 'context', 'label'] if col in tag_df.columns]
            print(tag_df[cols_to_print])
        else:
            print(f"Tag: {tag} NOT FOUND in get_facts().to_pandas()")
    print("--- END DEBUG ---\n")
    
    # Get balance sheet data
    balance_stmts = xbrl.statements.balance_sheet()
    balance_df = balance_stmts.to_dataframe()
    print('balance_df columns:', balance_df.columns)
    print('balance_df head:')
    print(balance_df.head())
    print('balance_df index:', balance_df.index)
    print('xbrl attributes:', dir(xbrl))
    if hasattr(xbrl, 'facts'):
        print('xbrl.facts type:', type(xbrl.facts))
        if isinstance(xbrl.facts, dict):
            print('xbrl.facts keys:', list(xbrl.facts.keys())[:20])
        else:
            print('xbrl.facts:', str(xbrl.facts)[:500])
    
    # Get the most recent period
    period_cols = [c for c in balance_df.columns if isinstance(c, str) and (c.startswith("20") or "202" in c)]
    if not period_cols:
        raise ValueError("No date columns found in XBRL data")
    
    latest_period = sorted(period_cols)[-1]
    date_part = latest_period.split()[0]
    
    # Get values for the latest period
    vals = balance_df.set_index("concept").filter(like=date_part, axis=1).iloc[:, 0]
    return vals, latest_period

def fetch_and_build_debt_schedule(ticker: str, sec_identity: str, formatted: bool = True) -> pd.DataFrame:
    """
    Fetches the most recent 10-K debt schedule for `ticker`
    from the SEC EDGAR API (using the `edgar` library), and returns a standardized
    DataFrame with key line items, including future payments for various maturities and the effective interest rate on debt.
    """

    def as_num(x):
        try:
            return float(x)
        except:
            return 0.0

    # 1) Identify to the SEC
    set_identity(sec_identity)

    # 2) Grab the most recent 10-K filing
    comp = Company(ticker)
    filings = list(comp.get_filings(form="10-K", is_xbrl=True))
    latest_filing = filings[0]  # Most recent filing is first

    # 3) Get all facts as DataFrame
    facts = comp.get_facts()
    df = facts.to_pandas()

    # 4) Define the debt schedule rows and corresponding tags
    debt_schedule_rows = [
        ("Repayments of Current Portion of Long-Term Debt", "LongTermDebtMaturitiesRepaymentsOfPrincipalRemainderOfFiscalYear"),
        ("Repayments of Long-Term Debt Due in Next 12 Months", "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"),
        ("Repayments of Long-Term Debt Due in Next 24 Months", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"),
        ("Repayments of Long-Term Debt Due in Next 36 Months", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree"),
        ("Repayments of Long-Term Debt Due in Next 48 Months", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour"),
        ("Repayments of Long-Term Debt Due in Next 60 Months", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"),
        ("Repayments of Long-Term Debt Due Beyond 60 Months", "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"),
        ("Unamortized Debt Discount", "DebtInstrumentUnamortizedDiscountPremiumAndDebtIssuanceCostsNet"),
        ("Current Portion of Long-Term Debt", "LongTermDebtCurrent"),
        ("Interest Expense", "InterestExpense"),
        ("Credit Facility Borrowing Capacity", "LineOfCreditFacilityMaximumBorrowingCapacity")
    ]

    # 5) Assemble Data from facts DataFrame
    data = {}

    for label, tags in debt_schedule_rows:
        # Support both single tag (str) and list of tags
        if isinstance(tags, list):
            tag_df = df[df['fact'].isin(tags)]
            if not tag_df.empty and 'val' in tag_df.columns:
                # Sum all values for all matching tags (most recent period for each tag)
                total = 0.0
                for tag in tags:
                    tag_rows = tag_df[tag_df['fact'] == tag]
                    if not tag_rows.empty:
                        tag_rows = tag_rows.sort_values(by='end', ascending=False)
                        value = as_num(tag_rows.iloc[0]['val'])
                        total += value
                value_millions = total / 1e6 if total != 0 else 0.0
                data[label] = value_millions
            else:
                data[label] = 0.0
        else:
            tag_df = df[df['fact'] == tags]
            if not tag_df.empty and 'val' in tag_df.columns:
                tag_df = tag_df.sort_values(by='end', ascending=False)
                value = as_num(tag_df.iloc[0]['val'])
                value_millions = value / 1e6 if value != 0 else 0.0
                data[label] = value_millions
            else:
                data[label] = 0.0

    # 6) Assemble into DataFrame
    ds_df = pd.DataFrame.from_dict(data, orient='index', columns=["latest"])
    ds_df = ds_df.loc[[label for label, _ in debt_schedule_rows]]

    # 7) Format the DataFrame
    if formatted:
        ds_df = ds_df.applymap(lambda x: f"{x:,.0f}" if x != 0 else "--")

    return ds_df

if __name__ == "__main__":
    # Replace with your SEC CIK or EDGAR-ID
    sec_id = os.getenv("EDGAR_ID")
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")
    ticker = "GOOGL"

    ds_fmt = fetch_and_build_debt_schedule(ticker, sec_id)

    print("\n=== Standardized Debt Schedule ===\n")
    print(ds_fmt)
