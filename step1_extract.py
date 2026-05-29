"""
STEP 1: Extract & Clean Data from Screener.in Excel Files
- Place all 15 company Excel files in a folder called 'company_files/'
- Run: python step1_extract.py
- Output: master_financials.csv
"""

import pandas as pd
import numpy as np
import os
import warnings
warnings.filterwarnings('ignore')

COMPANY_FILES_DIR = "company_files"  # Put all your Excel files here

def extract_row(df, label):
    """Find a row by its label in column 0 and return values from cols 1-10."""
    match = df[df[0].astype(str).str.strip() == label]
    if match.empty:
        return [np.nan] * 10
    return match.iloc[0, 1:11].values.tolist()

def parse_annual(df, company_name):
    """Extract annual P&L, Balance Sheet, Cash Flow data."""
    # Get years from row 15 (Report Date)
    dates_row = df[df[0].astype(str).str.strip() == 'Report Date']
    if dates_row.empty:
        return pd.DataFrame()
    
    # First Report Date block = Annual (row ~15)
    annual_date_idx = dates_row.index[0]
    dates = df.iloc[annual_date_idx, 1:11].values.tolist()
    
    # P&L rows
    sales        = extract_row(df, 'Sales')
    interest     = extract_row(df, 'Interest')
    net_profit   = extract_row(df, 'Net profit')
    pbt          = extract_row(df, 'Profit before tax')
    employee_cost= extract_row(df, 'Employee Cost')
    depreciation = extract_row(df, 'Depreciation')

    # Balance Sheet rows
    borrowings   = extract_row(df, 'Borrowings')
    reserves     = extract_row(df, 'Reserves')
    equity_cap   = extract_row(df, 'Equity Share Capital')
    total_assets = extract_row(df, 'Total')
    receivables  = extract_row(df, 'Receivables')
    cash         = extract_row(df, 'Cash & Bank')

    # Cash Flow rows
    cfo          = extract_row(df, 'Cash from Operating Activity')

    rows = []
    for i, date in enumerate(dates):
        if pd.isna(date):
            continue
        try:
            year = pd.to_datetime(date).year
        except:
            year = str(date)[:4]

        def safe(lst, idx):
            try:
                val = lst[idx]
                return float(val) if not pd.isna(val) else np.nan
            except:
                return np.nan

        rows.append({
            'company': company_name,
            'year': year,
            'revenue': safe(sales, i),
            'interest_exp': safe(interest, i),
            'pat': safe(net_profit, i),
            'pbt': safe(pbt, i),
            'depreciation': safe(depreciation, i),
            'borrowings': safe(borrowings, i),
            'reserves': safe(reserves, i),
            'equity_capital': safe(equity_cap, i),
            'total_assets': safe(total_assets, i),
            'receivables': safe(receivables, i),
            'cash_bank': safe(cash, i),
            'cfo': safe(cfo, i),
        })

    return pd.DataFrame(rows)


def parse_quarterly(df, company_name):
    """Extract quarterly data (8 most recent quarters)."""
    dates_rows = df[df[0].astype(str).str.strip() == 'Report Date']
    if len(dates_rows) < 2:
        return pd.DataFrame()
    
    # Second Report Date block = Quarterly (row ~40)
    q_date_idx = dates_rows.index[1]
    dates = df.iloc[q_date_idx, 1:11].values.tolist()

    def get_q_row(label):
        matches = df[df[0].astype(str).str.strip() == label]
        for idx in matches.index:
            if idx > q_date_idx:
                return df.iloc[idx, 1:11].values.tolist()
        return [np.nan] * 10

    sales    = get_q_row('Sales')
    expenses = get_q_row('Expenses')
    interest = get_q_row('Interest')
    pat      = get_q_row('Net profit')
    op_profit= get_q_row('Operating Profit')

    rows = []
    for i, date in enumerate(dates):
        if pd.isna(date):
            continue
        try:
            quarter = pd.to_datetime(date).strftime('%b-%Y')
        except:
            quarter = str(date)[:10]

        def safe(lst, idx):
            try:
                val = lst[idx]
                return float(val) if not pd.isna(val) else np.nan
            except:
                return np.nan

        rows.append({
            'company': company_name,
            'quarter': quarter,
            'q_revenue': safe(sales, i),
            'q_expenses': safe(expenses, i),
            'q_interest': safe(interest, i),
            'q_pat': safe(pat, i),
            'q_op_profit': safe(op_profit, i),
        })

    return pd.DataFrame(rows)


def get_company_name(df):
    match = df[df[0].astype(str).str.strip() == 'COMPANY NAME']
    if not match.empty:
        return str(match.iloc[0, 1]).strip()
    return "Unknown"


def process_all_files():
    all_annual = []
    all_quarterly = []

    files = [f for f in os.listdir(COMPANY_FILES_DIR) if f.endswith('.xlsx')]
    
    if not files:
        print(f"❌ No Excel files found in '{COMPANY_FILES_DIR}/' folder")
        return

    print(f"Found {len(files)} files. Processing...\n")

    for filename in files:
        path = os.path.join(COMPANY_FILES_DIR, filename)
        try:
            df = pd.read_excel(path, sheet_name='Data Sheet', header=None)
            company_name = get_company_name(df)
            print(f"✅ {company_name}")

            annual_df = parse_annual(df, company_name)
            quarterly_df = parse_quarterly(df, company_name)

            if not annual_df.empty:
                all_annual.append(annual_df)
            if not quarterly_df.empty:
                all_quarterly.append(quarterly_df)

        except Exception as e:
            print(f"❌ Error in {filename}: {e}")

    if all_annual:
        master = pd.concat(all_annual, ignore_index=True)
        master.to_csv('master_financials.csv', index=False)
        print(f"\n✅ master_financials.csv saved — {len(master)} rows, {master['company'].nunique()} companies")

    if all_quarterly:
        q_master = pd.concat(all_quarterly, ignore_index=True)
        q_master.to_csv('master_quarterly.csv', index=False)
        print(f"✅ master_quarterly.csv saved — {len(q_master)} rows")


if __name__ == "__main__":
    process_all_files()
