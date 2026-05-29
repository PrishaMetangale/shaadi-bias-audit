"""
STEP 2: Build SQL Database + Run Risk Queries
- Requires master_financials.csv (from step1_extract.py)
- Run: python step2_sql_analysis.py
- Output: audit_risk.db (SQLite) + prints risk query results
"""

import pandas as pd
import sqlite3
import numpy as np

def build_database():
    df = pd.read_csv('master_financials.csv')
    
    conn = sqlite3.connect('audit_risk.db')
    cursor = conn.cursor()

    # Table 1: company_master
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS company_master (
            company_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            company_name TEXT UNIQUE
        )
    ''')

    # Table 2: quarterly_financials
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS annual_financials (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            company         TEXT,
            year            INTEGER,
            revenue         REAL,
            interest_exp    REAL,
            pat             REAL,
            pbt             REAL,
            depreciation    REAL,
            borrowings      REAL,
            reserves        REAL,
            equity_capital  REAL,
            total_assets    REAL,
            receivables     REAL,
            cash_bank       REAL,
            cfo             REAL
        )
    ''')

    # Table 3: derived_ratios (computed by SQL)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS derived_ratios (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            company               TEXT,
            year                  INTEGER,
            interest_coverage     REAL,
            debt_to_equity        REAL,
            pat_margin_pct        REAL,
            cfo_to_pat_ratio      REAL,
            receivables_days      REAL
        )
    ''')

    # Table 4: risk_flags
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS risk_flags (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            company        TEXT,
            year           INTEGER,
            flag_name      TEXT,
            flag_value     INTEGER,
            description    TEXT
        )
    ''')

    # Insert company master
    for company in df['company'].unique():
        cursor.execute('INSERT OR IGNORE INTO company_master (company_name) VALUES (?)', (company,))

    # Insert financials
    df.to_sql('annual_financials', conn, if_exists='replace', index=False)

    conn.commit()
    print("✅ Database built: audit_risk.db")
    print(f"   Companies: {df['company'].nunique()}")
    print(f"   Total rows: {len(df)}\n")
    return conn, df


def run_risk_queries(conn):
    print("=" * 60)
    print("RISK QUERY 1: Interest Coverage Ratio (Last 3 Years)")
    print("Flag: ICR < 1.5 = Danger Zone")
    print("=" * 60)

    q1 = """
    SELECT 
        company,
        year,
        pbt,
        interest_exp,
        ROUND(CASE WHEN interest_exp > 0 
              THEN (pbt + interest_exp) / interest_exp 
              ELSE NULL END, 2) AS interest_coverage_ratio,
        CASE WHEN interest_exp > 0 AND (pbt + interest_exp) / interest_exp < 1.5 
             THEN '🔴 DANGER' 
             WHEN interest_exp > 0 AND (pbt + interest_exp) / interest_exp < 2.5 
             THEN '🟡 WATCH' 
             ELSE '🟢 OK' END AS icr_flag
    FROM annual_financials
    WHERE year >= 2022
    ORDER BY interest_coverage_ratio ASC
    """
    df_q1 = pd.read_sql(q1, conn)
    print(df_q1.to_string(index=False))

    print("\n" + "=" * 60)
    print("RISK QUERY 2: Debt-to-Equity Trend (Rising = Red Flag)")
    print("=" * 60)

    q2 = """
    SELECT 
        company,
        year,
        borrowings,
        ROUND(reserves + equity_capital, 2) AS total_equity,
        ROUND(CASE WHEN (reserves + equity_capital) > 0 
              THEN borrowings / (reserves + equity_capital) 
              ELSE NULL END, 2) AS debt_to_equity
    FROM annual_financials
    WHERE year >= 2021
    ORDER BY company, year
    """
    df_q2 = pd.read_sql(q2, conn)
    print(df_q2.to_string(index=False))

    print("\n" + "=" * 60)
    print("RISK QUERY 3: CFO vs PAT Divergence")
    print("Flag: CFO consistently < PAT = Earnings Quality Risk")
    print("=" * 60)

    q3 = """
    SELECT 
        company,
        year,
        ROUND(pat, 2) AS pat,
        ROUND(cfo, 2) AS cfo,
        ROUND(cfo - pat, 2) AS cfo_minus_pat,
        CASE WHEN cfo < pat * 0.5 
             THEN '🔴 LOW QUALITY EARNINGS'
             WHEN cfo < 0 AND pat > 0 
             THEN '🔴 NEGATIVE CFO + POSITIVE PROFIT'
             ELSE '🟢 OK' END AS earnings_quality_flag
    FROM annual_financials
    WHERE year >= 2022
    ORDER BY cfo_minus_pat ASC
    """
    df_q3 = pd.read_sql(q3, conn)
    print(df_q3.to_string(index=False))

    print("\n" + "=" * 60)
    print("RISK QUERY 4: Borrowings Growth (Last 4 Years)")
    print("Flag: >100% growth in 4 years = Leverage Risk")
    print("=" * 60)

    q4 = """
    WITH base AS (
        SELECT company, borrowings AS base_borrowings
        FROM annual_financials WHERE year = 2021
    ),
    latest AS (
        SELECT company, borrowings AS latest_borrowings
        FROM annual_financials WHERE year = 2024
    )
    SELECT 
        b.company,
        ROUND(b.base_borrowings, 0) AS borrowings_2021,
        ROUND(l.latest_borrowings, 0) AS borrowings_2024,
        ROUND((l.latest_borrowings - b.base_borrowings) / b.base_borrowings * 100, 1) AS growth_pct,
        CASE WHEN (l.latest_borrowings - b.base_borrowings) / b.base_borrowings > 1.0 
             THEN '🔴 HIGH LEVERAGE GROWTH'
             WHEN (l.latest_borrowings - b.base_borrowings) / b.base_borrowings > 0.5 
             THEN '🟡 MODERATE'
             ELSE '🟢 STABLE' END AS leverage_flag
    FROM base b
    JOIN latest l ON b.company = l.company
    ORDER BY growth_pct DESC
    """
    df_q4 = pd.read_sql(q4, conn)
    print(df_q4.to_string(index=False))

    print("\n" + "=" * 60)
    print("RISK QUERY 5: PAT Margin Compression (YoY)")
    print("Flag: Margin falling 3 years in a row")
    print("=" * 60)

    q5 = """
    SELECT 
        company,
        year,
        ROUND(pat, 2) AS pat,
        ROUND(revenue, 2) AS revenue,
        ROUND(CASE WHEN revenue > 0 THEN pat / revenue * 100 ELSE NULL END, 2) AS pat_margin_pct
    FROM annual_financials
    WHERE year >= 2021
    ORDER BY company, year
    """
    df_q5 = pd.read_sql(q5, conn)
    print(df_q5.to_string(index=False))

    return df_q1, df_q2, df_q3, df_q4, df_q5


if __name__ == "__main__":
    conn, df = build_database()
    q1, q2, q3, q4, q5 = run_risk_queries(conn)
    conn.close()
    print("\n✅ All queries done. Run step3_risk_scoring.py next.")
