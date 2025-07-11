import pandas as pd
import numpy as np
from edgar import set_identity, Company
import os
from dotenv import load_dotenv
from datetime import datetime
import yfinance as yf
import asyncio
from concurrent.futures import ThreadPoolExecutor

load_dotenv()

def get_latest_edgar_facts(ticker: str, filing_type: str, sec_identity: str, formatted: bool = True) -> pd.DataFrame:
    """
    Fetches the latest financial facts from EDGAR for a given ticker and filing type.
    """
    # 1) Identify to SEC
    set_identity(sec_identity)

    # 2) Load company and filings
    comp = Company(ticker)

    # Get latest filing
    filings = list(comp.get_filings(form=filing_type, is_xbrl=True))
    if not filings:
        raise ValueError(f"No {filing_type} filings found for {ticker}")
    
    latest_filing = filings[0]  # Most recent filing is first

    # 3) Define line-item mapping & order
    line_items = [
        ("Net Income", ["us-gaap_NetIncomeLoss"]),
        ("Diluted EPS", ["us-gaap_EarningsPerShareDiluted"]),
    ]

    # 4) Get values for latest filing
    xbrl = latest_filing.xbrl()
    if xbrl is None:
        raise ValueError("Could not retrieve XBRL data from filing")
    
    # Get income statement data
    income_stmts = xbrl.statements.income_statement()
    income_df = income_stmts.to_dataframe()
    
    # Get balance sheet data
    balance_stmts = xbrl.statements.balance_sheet()
    balance_df = balance_stmts.to_dataframe()
    
    # Get the most recent period
    period_cols = [c for c in income_df.columns if isinstance(c, str) and (c.startswith("20") or "202" in c)]
    if not period_cols:
        raise ValueError("No date columns found in XBRL data")
    
    # Filter out non-date columns and get the latest
    valid_dates = []
    for col in period_cols:
        try:
            date_part = col.split()[0] if ' ' in col else col
            if len(date_part) >= 10:
                valid_dates.append(col)
        except:
            continue
    if not valid_dates:
        raise ValueError("No valid date columns found in XBRL data")
    latest_period = sorted(valid_dates)[-1]
    date_part = latest_period.split()[0]
    # Use the date part to select the column robustly
    income_vals = income_df.set_index("concept").filter(like=date_part, axis=1).iloc[:, 0]
    balance_vals = balance_df.set_index("concept").filter(like=date_part, axis=1).iloc[:, 0]

    # 5) Extract values and calculate DSO (Diluted Shares Outstanding)
    net_income = income_vals.get("us-gaap_NetIncomeLoss", 0)
    diluted_eps = income_vals.get("us-gaap_EarningsPerShareDiluted", 0)
    
    # Calculate DSO = Diluted Shares Outstanding = Net Income / Diluted EPS
    dso = (net_income / diluted_eps) if diluted_eps != 0 else 0

    # 6) Build DataFrame with DSO in millions
    dso_millions = dso / 1e6 if dso != 0 else 0
    if not formatted:
        data = {"latest": [dso_millions]}
        df_result = pd.DataFrame(data)
        df_result.index = ["Diluted Shares Outstanding (in M)"]
        return df_result
    # Format DSO value
    if dso_millions == 0:
        dso_formatted = "--"
    else:
        dso_formatted = f"{dso_millions:,.0f}"
    data = {"latest": [dso_formatted]}
    df_result = pd.DataFrame(data)
    df_result.index = ["Diluted Shares Outstanding (in M)"]
    return df_result

def get_latest_yfinance_facts(ticker: str) -> pd.DataFrame:
    """
    Fetches the latest financial facts from YFinance for a given ticker.
    """
    # Get latest facts from yfinance
    ticker_obj = yf.Ticker(ticker)
    latest_facts = ticker_obj.info

    # Selected facts
    fields = [
        "currentPrice",
        "beta"
    ]

    market_data_filtered = {}
    for field in fields:
        value = latest_facts.get(field, np.nan)
        if field == "currentPrice" and not pd.isna(value):
            market_data_filtered[field] = f"{value:.2f}"
        elif field == "beta" and not pd.isna(value):
            market_data_filtered[field] = f"{value:.3f}"
        else:
            market_data_filtered[field] = "--"
    
    market_data_df = pd.DataFrame.from_dict(market_data_filtered, orient='index')
    market_data_df.columns = ['latest']
    market_data_df = market_data_df.dropna(axis=0, how='all')
    return market_data_df

async def get_combined_facts(ticker: str, filing_type: str, sec_identity: str, formatted: bool = True) -> pd.DataFrame:
    loop = asyncio.get_event_loop()
    with ThreadPoolExecutor() as executor:
        edgar_future = loop.run_in_executor(executor, get_latest_edgar_facts, ticker, filing_type, sec_identity, formatted)
        yfinance_future = loop.run_in_executor(executor, get_latest_yfinance_facts, ticker)
        edgar_data, yfinance_data = await asyncio.gather(edgar_future, yfinance_future)
    # Concatenate and reindex to ensure order and fill missing with '--'
    combined = pd.concat([edgar_data, yfinance_data])
    combined = combined.reindex([
        "Diluted Shares Outstanding (in M)",
        "currentPrice",
        "beta"
    ])
    combined = combined.fillna("--")
    return combined

if __name__ == "__main__":
    sec_id = os.getenv("EDGAR_ID")
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")
    
    ticker = "GOOGL"
    filing_type = "10-Q"
    
    try:
        combined_facts = asyncio.run(get_combined_facts(ticker, filing_type, sec_id))
        print(f"\n=== Latest Financial Facts for {ticker} ===\n")
        print(combined_facts)
    except Exception as e:
        print(f"Error fetching data: {e}")
    