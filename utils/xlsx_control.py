import os
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import NamedStyle, numbers
from dotenv import load_dotenv
from inc_stmt import fetch_and_build_income_statement

# Load environment
load_dotenv()

# Constants
LABEL_COL = 'B'
HEADER_ROW = 5      # Row for the date headers
START_ROW = 6       # Row where labels and data begin
DATA_SLOTS = ['C', 'D', 'E', 'F', 'G']

# Ensure a consistent number format style
def _ensure_number_style(wb):
    style_name = "financial_number"
    if style_name not in wb.named_styles:
        num_style = NamedStyle(
            name=style_name,
            number_format=numbers.FORMAT_NUMBER_COMMA_SEPARATED1
        )
        wb.add_named_style(num_style)
    return style_name


def sheet_organizer(workbook_path: str, df: pd.DataFrame, sheet_name: str) -> None:
    """
    Treat target sheet as empty and populate with DataFrame data:
      - Labels in column B starting at row 6
      - Date headers in row 5 using rightmost columns based on number of periods
      - Values in corresponding columns starting at row 6
    """
    wb = load_workbook(workbook_path)
    ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.create_sheet(sheet_name)
    num_style = _ensure_number_style(wb)

    # Build list of (period, period_str) for mapping
    periods = list(df.columns)
    periods.sort()  # oldest → newest
    num_periods = len(periods)
    target_cols = DATA_SLOTS[-num_periods:]
    period_map = list(zip(periods, target_cols))

    # Write date headers in row 5 (as string)
    for (period, col) in period_map:
        ws[f"{col}{HEADER_ROW}"].value = str(period)

    # Write labels and values starting at row 6
    for idx, label in enumerate(df.index):
        row = START_ROW + idx
        ws[f"{LABEL_COL}{row}"].value = label
        for (period, col) in period_map:
            val = df.at[label, period]
            cell = ws[f"{col}{row}"]
            cell.value = val
            cell.style = num_style

    wb.save(workbook_path)


def formatting(workbook_path: str, sheet_name: str) -> None:
    """
    Apply visual formatting:
      - Column widths: B=34, C-G=10
      - Apply number format to all non-empty cells in C6:G<last row>
    """
    wb = load_workbook(workbook_path)
    ws = wb[sheet_name]

    # Column widths
    ws.column_dimensions[LABEL_COL].width = 35
    for col in DATA_SLOTS:
        ws.column_dimensions[col].width = 12

    # Ensure the named style exists
    num_style = _ensure_number_style(wb)

    # Apply number style to data cells
    max_row = ws.max_row
    for row in range(START_ROW, max_row + 1):
        for col in DATA_SLOTS:
            cell = ws[f"{col}{row}"]
            if cell.value is not None:
                cell.style = num_style

    wb.save(workbook_path)


if __name__ == "__main__":
    sec_id = os.getenv('EDGAR_ID')
    if not sec_id:
        raise ValueError("EDGAR_ID environment variable not set")

    df = fetch_and_build_income_statement('GOOGL', 3, sec_id, formatted=False)
    template_path = './GOOGL_Financial_Data.xlsx'
    sheet = 'IS Data'

    sheet_organizer(template_path, df, sheet)
    formatting(template_path, sheet)
    print(f"Data and formatting written to {template_path} in sheet '{sheet}'")