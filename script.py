import pandas as pd
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
from utils.inc_stmt import fetch_and_build_income_statement
from utils.bal_sheet import fetch_and_build_balance_sheet
from utils.cf_stmt import fetch_and_build_cash_flow
from utils.debt_sched import fetch_and_build_debt_schedule
from utils.comp_facts import get_combined_facts
from utils.xlsx_control import sheet_organizer, formatting

load_dotenv()

def main():
    # Configuration
    ticker = "ADBE"  # Change this to your desired ticker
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
                is_future = loop.run_in_executor(executor, fetch_and_build_income_statement, ticker, years_back, sec_id, False)
                bs_future = loop.run_in_executor(executor, fetch_and_build_balance_sheet, ticker, years_back, sec_id, False)
                cf_future = loop.run_in_executor(executor, fetch_and_build_cash_flow, ticker, years_back, sec_id, False)
                ds_future = loop.run_in_executor(executor, fetch_and_build_debt_schedule, ticker, sec_id, False)
                comp_future = get_combined_facts(ticker, "10-Q", sec_id, False)  # Already async
                
                # Wait for all to complete
                is_data, bs_data, cf_data, ds_data, comp_facts = await asyncio.gather(
                    is_future, bs_future, cf_future, ds_future, comp_future
                )
                return is_data, bs_data, cf_data, ds_data, comp_facts
        
        # Execute all fetches
        is_data, bs_data, cf_data, ds_data, comp_facts = asyncio.run(fetch_all_data())
        
        # Excel file path
        excel_file_input = os.getenv("INPUT_PATH")
        excel_file_output = f"{ticker}_Financial_Data.xlsx"
        
        # Write to Excel in current directory
        print(f"Writing data to {excel_file_input} in current directory...")

        sheet_organizer(excel_file_input, is_data, 'IS Data')
        sheet_organizer(excel_file_input, bs_data, 'BS Data')
        sheet_organizer(excel_file_input, cf_data, 'CFS Data')
        sheet_organizer(excel_file_input, ds_data, 'DS Data')
        sheet_organizer(excel_file_input, comp_facts, 'Comp Facts')
        formatting(excel_file_input, 'IS Data')
        formatting(excel_file_input, 'BS Data')
        formatting(excel_file_input, 'CFS Data')
        formatting(excel_file_input, 'DS Data')
        formatting(excel_file_input, 'Comp Facts')

        # Save only to Downloads as the company-specific output file
        import shutil
        from pathlib import Path
        downloads_path = str(Path.home() / "Downloads" / excel_file_output)
        shutil.copy2(excel_file_input, downloads_path)

        print(f"Successfully wrote all data to {downloads_path}")
        print(f"Sheets created: IS Data, BS Data, CFS Data, DS Data, Comp Facts")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
