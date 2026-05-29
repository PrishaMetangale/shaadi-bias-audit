"""
STEP 3: Altman Z-Score + Custom Risk Scoring + Excel Report
- Requires master_financials.csv + audit_risk.db
- Run: python step3_risk_scoring.py
- Output: audit_risk_report.xlsx (colour-coded, share this with Deloitte)
"""

import pandas as pd
import numpy as np
import sqlite3
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ── COLOURS ───────────────────────────────────────────────────
RED    = "FFCCCC"
AMBER  = "FFF2CC"
GREEN  = "CCFFCC"
DARK_R = "C00000"
DARK_A = "7F6000"
DARK_G = "375623"
HEADER = "1F3864"
WHITE  = "FFFFFF"


def compute_altman_z(df):
    """
    Modified Altman Z-Score for financial firms.
    Uses: X1=Working Capital/Assets, X2=Retained Earnings/Assets,
          X3=EBIT/Assets, X4=Equity/Debt, X5=Revenue/Assets
    Z > 2.6 = Safe | 1.1-2.6 = Grey | < 1.1 = Distress
    """
    latest = df.sort_values('year').groupby('company').last().reset_index()

    # X1: Working Capital proxy (Cash - Short term portion) / Total Assets
    latest['x1'] = latest['cash_bank'] / latest['total_assets']

    # X2: Retained Earnings (Reserves) / Total Assets
    latest['x2'] = latest['reserves'] / latest['total_assets']

    # X3: EBIT / Total Assets  (EBIT = PBT + Interest)
    latest['ebit'] = latest['pbt'] + latest['interest_exp']
    latest['x3'] = latest['ebit'] / latest['total_assets']

    # X4: Equity / Total Debt
    latest['total_equity'] = latest['equity_capital'] + latest['reserves']
    latest['x4'] = np.where(latest['borrowings'] > 0,
                             latest['total_equity'] / latest['borrowings'], 999)

    # X5: Revenue / Total Assets
    latest['x5'] = latest['revenue'] / latest['total_assets']

    # Z-Score (modified weights for financial firms)
    latest['z_score'] = (6.56 * latest['x1'] +
                         3.26 * latest['x2'] +
                         6.72 * latest['x3'] +
                         1.05 * latest['x4'])

    latest['z_zone'] = latest['z_score'].apply(
        lambda z: 'DISTRESS' if z < 1.1 else ('GREY' if z < 2.6 else 'SAFE'))

    return latest[['company', 'z_score', 'z_zone']]


def compute_custom_flags(df):
    """4 custom binary risk signals (0 = OK, 1 = FLAG)."""
    results = []

    for company, grp in df.groupby('company'):
        grp = grp.sort_values('year')
        latest_3 = grp.tail(3)
        latest_2 = grp.tail(2)

        flags = {'company': company}

        # FLAG 1: ICR < 1.5 in latest year
        last = grp.iloc[-1]
        icr = (last['pbt'] + last['interest_exp']) / last['interest_exp'] if last['interest_exp'] > 0 else 999
        flags['flag_low_icr'] = 1 if icr < 1.5 else 0
        flags['icr_value'] = round(icr, 2)

        # FLAG 2: Borrowings grew > 60% in last 3 years
        if len(grp) >= 4:
            borrow_start = grp.iloc[-4]['borrowings']
            borrow_end = grp.iloc[-1]['borrowings']
            if borrow_start > 0:
                borrow_growth = (borrow_end - borrow_start) / borrow_start
                flags['flag_debt_surge'] = 1 if borrow_growth > 0.60 else 0
                flags['debt_growth_pct'] = round(borrow_growth * 100, 1)
            else:
                flags['flag_debt_surge'] = 0
                flags['debt_growth_pct'] = 0
        else:
            flags['flag_debt_surge'] = 0
            flags['debt_growth_pct'] = np.nan

        # FLAG 3: CFO negative while PAT positive (any 2 of last 3 years)
        cfo_pat_diverge = sum(
            1 for _, r in latest_3.iterrows()
            if pd.notna(r['cfo']) and pd.notna(r['pat'])
            and r['cfo'] < 0 and r['pat'] > 0
        )
        flags['flag_cfo_pat_diverge'] = 1 if cfo_pat_diverge >= 2 else 0
        flags['cfo_pat_diverge_years'] = cfo_pat_diverge

        # FLAG 4: PAT margin falling for 2+ consecutive years
        margins = [(r['pat'] / r['revenue'] * 100) if r['revenue'] > 0 else np.nan
                   for _, r in latest_3.iterrows()]
        margins = [m for m in margins if pd.notna(m)]
        falling = sum(1 for i in range(1, len(margins)) if margins[i] < margins[i-1])
        flags['flag_margin_compression'] = 1 if falling >= 2 else 0
        flags['pat_margin_latest'] = round(margins[-1], 2) if margins else np.nan

        # TOTAL CUSTOM SCORE (0-4)
        flags['custom_risk_score'] = (flags['flag_low_icr'] +
                                       flags['flag_debt_surge'] +
                                       flags['flag_cfo_pat_diverge'] +
                                       flags['flag_margin_compression'])
        results.append(flags)

    return pd.DataFrame(results)


def final_risk_tier(z_zone, custom_score):
    """Combine Z-Score zone + custom flags into final tier."""
    if z_zone == 'DISTRESS' or custom_score >= 3:
        return 'RED'
    elif z_zone == 'GREY' or custom_score >= 2:
        return 'AMBER'
    else:
        return 'GREEN'


def build_excel_report(merged):
    wb = openpyxl.Workbook()

    # ── Sheet 1: Risk Summary ───────────────────────────────────
    ws = wb.active
    ws.title = "Risk Summary"

    title_font = Font(name='Arial', bold=True, size=14, color=WHITE)
    header_font = Font(name='Arial', bold=True, size=10, color=WHITE)
    cell_font = Font(name='Arial', size=10)
    center = Alignment(horizontal='center', vertical='center')
    left = Alignment(horizontal='left', vertical='center')

    # Title
    ws.merge_cells('A1:K1')
    ws['A1'] = 'NBFC SECTOR — AUDIT RISK SCREENING REPORT'
    ws['A1'].font = title_font
    ws['A1'].fill = PatternFill('solid', fgColor=HEADER)
    ws['A1'].alignment = center
    ws.row_dimensions[1].height = 28

    ws.merge_cells('A2:K2')
    ws['A2'] = 'Source: Screener.in (Annual Financials) | Model: Altman Z-Score + 4 Custom Risk Flags | All values in ₹ Crores'
    ws['A2'].font = Font(name='Arial', size=9, italic=True, color='595959')
    ws['A2'].alignment = left

    headers = ['Company', 'Z-Score', 'Z-Zone', 'ICR', 'Low ICR?',
               'Debt Growth %', 'Debt Surge?', 'CFO-PAT Diverge Yrs',
               'Margin Compress?', 'Custom Score /4', 'RISK TIER']
    cols = ['company', 'z_score', 'z_zone', 'icr_value', 'flag_low_icr',
            'debt_growth_pct', 'flag_debt_surge', 'cfo_pat_diverge_years',
            'flag_margin_compression', 'custom_risk_score', 'risk_tier']

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = PatternFill('solid', fgColor=HEADER)
        cell.alignment = center

    ws.row_dimensions[3].height = 18

    tier_colors = {'RED': RED, 'AMBER': AMBER, 'GREEN': GREEN}
    tier_font_colors = {'RED': DARK_R, 'AMBER': DARK_A, 'GREEN': DARK_G}

    # Sort by risk tier then custom score
    tier_order = {'RED': 0, 'AMBER': 1, 'GREEN': 2}
    merged['_sort'] = merged['risk_tier'].map(tier_order)
    merged = merged.sort_values(['_sort', 'custom_risk_score'], ascending=[True, False])

    for row_idx, row in enumerate(merged.itertuples(), 4):
        tier = row.risk_tier
        bg = tier_colors.get(tier, WHITE)
        for col_idx, col in enumerate(cols, 1):
            val = getattr(row, col)
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = Font(name='Arial', size=10,
                             bold=(col == 'risk_tier'),
                             color=tier_font_colors.get(tier, '000000') if col == 'risk_tier' else '000000')
            cell.fill = PatternFill('solid', fgColor=bg)
            cell.alignment = center if col_idx > 1 else left

    col_widths = [28, 10, 12, 10, 12, 14, 12, 20, 18, 14, 12]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # ── Sheet 2: Audit Findings ─────────────────────────────────
    ws2 = wb.create_sheet("Audit Findings")
    ws2.column_dimensions['A'].width = 20
    ws2.column_dimensions['B'].width = 90

    red_companies = merged[merged['risk_tier'] == 'RED']

    ws2.merge_cells('A1:B1')
    ws2['A1'] = 'AUDIT FINDINGS — RED TIER COMPANIES'
    ws2['A1'].font = Font(name='Arial', bold=True, size=13, color=WHITE)
    ws2['A1'].fill = PatternFill('solid', fgColor='C00000')
    ws2['A1'].alignment = center
    ws2.row_dimensions[1].height = 24

    row = 3
    for _, r in red_companies.iterrows():
        ws2.cell(row=row, column=1, value=r['company']).font = Font(bold=True, size=11)
        finding = (
            f"Z-Score: {round(r['z_score'],2)} ({r['z_zone']}) | "
            f"ICR: {r['icr_value']}x | Debt Growth: {r['debt_growth_pct']}% | "
            f"CFO-PAT Diverge: {int(r['cfo_pat_diverge_years'])} yrs | "
            f"Custom Risk Score: {int(r['custom_risk_score'])}/4. "
        )
        if r['flag_cfo_pat_diverge']:
            finding += "Negative operating cash flow alongside positive reported profits raises earnings quality concerns. "
        if r['flag_debt_surge']:
            finding += f"Borrowings grew {r['debt_growth_pct']}% in 3 years — leverage risk elevated. "
        if r['flag_low_icr']:
            finding += f"Interest coverage of {r['icr_value']}x is below safety threshold — debt servicing stressed. "

        cell = ws2.cell(row=row, column=2, value=finding)
        cell.font = Font(name='Arial', size=10)
        cell.fill = PatternFill('solid', fgColor=RED)
        cell.alignment = Alignment(wrap_text=True, vertical='top')
        ws2.row_dimensions[row].height = 50
        row += 2

    ws2.merge_cells(f'A{row}:B{row}')
    ws2[f'A{row}'] = 'NOTE: This analysis is based on publicly available BSE/Screener.in data. For audit purposes, findings should be validated against management accounts and RBI filings.'
    ws2[f'A{row}'].font = Font(name='Arial', size=9, italic=True, color='595959')

    wb.save('audit_risk_report.xlsx')
    print("✅ audit_risk_report.xlsx saved — open this file!")


def run():
    df = pd.read_csv('master_financials.csv')

    print("Computing Altman Z-Scores...")
    z_df = compute_altman_z(df)

    print("Computing custom risk flags...")
    flags_df = compute_custom_flags(df)

    merged = z_df.merge(flags_df, on='company')
    merged['risk_tier'] = merged.apply(
        lambda r: final_risk_tier(r['z_zone'], r['custom_risk_score']), axis=1)

    print("\n" + "=" * 55)
    print("FINAL RISK TIERS")
    print("=" * 55)
    for _, r in merged.sort_values('custom_risk_score', ascending=False).iterrows():
        icon = '🔴' if r['risk_tier'] == 'RED' else ('🟡' if r['risk_tier'] == 'AMBER' else '🟢')
        print(f"{icon} {r['company']:<35} Z={round(r['z_score'],2):<8} Custom={int(r['custom_risk_score'])}/4")

    build_excel_report(merged)
    merged.to_csv('risk_scores.csv', index=False)
    print("\n✅ risk_scores.csv also saved.")


if __name__ == "__main__":
    run()
