import pandas as pd
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
from utils.inc_stmt import fetch_and_build_income_statement
from utils.bal_sheet import fetch_and_build_balance_sheet
from utils.cf_stmt import fetch_and_build_cash_flow
from utils.comp_facts import get_combined_facts

load_dotenv()

def main():
    # Configuration
    ticker = "GOOGL"  # Change this to your desired ticker
    years_back = 3     # Change this to your desired number of years
    
    # Get SEC identity
    sec_id = os.getenv("EDGAR_ID")
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")
    
    print(f"Fetching financial data for {ticker} for the last {years_back} years...")
    
    try:
        # Fetch all data in parallel
        print("Fetching all financial data in parallel...")
        
        async def fetch_all_data():
            loop = asyncio.get_event_loop()
            with ThreadPoolExecutor(max_workers=4) as executor:
                # Run all fetches concurrently
                is_future = loop.run_in_executor(executor, fetch_and_build_income_statement, ticker, years_back, sec_id)
                bs_future = loop.run_in_executor(executor, fetch_and_build_balance_sheet, ticker, years_back, sec_id)
                cf_future = loop.run_in_executor(executor, fetch_and_build_cash_flow, ticker, years_back, sec_id)
                comp_future = get_combined_facts(ticker, "10-Q", sec_id)  # Already async
                
                # Wait for all to complete
                is_data, bs_data, cf_data, comp_facts = await asyncio.gather(
                    is_future, bs_future, cf_future, comp_future
                )
                return is_data, bs_data, cf_data, comp_facts
        
        # Execute all fetches
        is_data, bs_data, cf_data, comp_facts = asyncio.run(fetch_all_data())
        
        # Excel file path
        excel_file = f"{ticker}_Financial_Data.xlsx"
        
        # Write to Excel
        print(f"Writing data to {excel_file}...")
        
        with pd.ExcelWriter(excel_file, engine='openpyxl', mode='w') as writer:
            is_data.to_excel(writer, sheet_name='IS Data', index=True)
            bs_data.to_excel(writer, sheet_name='BS Data', index=True)
            cf_data.to_excel(writer, sheet_name='CFS Data', index=True)
            comp_facts.to_excel(writer, sheet_name='Comp Facts', index=True)
        
        print(f"Successfully wrote all data to {excel_file}")
        print(f"Sheets created: IS Data, BS Data, CFS Data, Comp Facts")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
