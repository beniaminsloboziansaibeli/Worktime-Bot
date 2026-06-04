from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO
from typing import Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from db import get_all_active_employees, get_all_sessions_by_period
from utils import calculate_work_hours, format_duration, get_month_range

logger = logging.getLogger(__name__)

GREEN_FILL = PatternFill(fill_type="solid", fgColor="C6EFCE")
YELLOW_FILL = PatternFill(fill_type="solid", fgColor="FFEB9C")
RED_FILL = PatternFill(fill_type="solid", fgColor="FFC7CE")
HEADER_FILL = PatternFill(fill_type="solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)
BOLD_FONT = Font(bold=True)

RO_DAYS = ["Luni", "Marți", "Miercuri", "Joi", "Vineri", "Sâmbătă", "Duminică"]


def _style_header(row_cells) -> None:
    for cell in row_cells:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _color_for_minutes(total_minutes: int, is_weekend: bool):
    if is_weekend:
        return None
    if total_minutes >= 8 * 60:
        return GREEN_FILL
    if total_minutes >= 6 * 60:
        return YELLOW_FILL
    return RED_FILL


def _build_session_map(sessions):
    session_map = defaultdict(dict)
    for session in sessions:
        session_map[session.employee_id][session.date] = session
    return session_map


def _autosize_columns(sheet) -> None:
    for column_cells in sheet.columns:
        max_length = 0
        column_letter = column_cells[0].column_letter
        for cell in column_cells:
            if cell.value is not None:
                max_length = max(max_length, len(str(cell.value)))
        sheet.column_dimensions[column_letter].width = max(12, min(max_length + 2, 32))


def _week_days(start_date: date, end_date: date) -> list[date]:
    days = []
    current = start_date
    while current <= end_date:
        days.append(current)
        current += timedelta(days=1)
    return days


def generate_weekly_report(start_date: date, end_date: date) -> BytesIO:
    """Generează raportul săptămânal în format Excel."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Raport Săptămânal"

    employees = get_all_active_employees()
    sessions = get_all_sessions_by_period(start_date, end_date)
    session_map = _build_session_map(sessions)
    days = _week_days(start_date, end_date)

    headers = ["Angajat"] + RO_DAYS + ["TOTAL"]
    ws.append(headers)
    _style_header(ws[1])

    for row_index, employee in enumerate(employees, start=2):
        total_minutes = 0
        row = [employee.full_name]
        for day in days:
            session = session_map.get(employee.id, {}).get(day)
            if session is None:
                row.append("")
                continue
            worked_hours, _ = calculate_work_hours(session)
            worked_minutes = int(round(worked_hours * 60))
            total_minutes += worked_minutes
            row.append(format_duration(worked_minutes))
        row.append(format_duration(total_minutes))
        ws.append(row)

        for day_index, day in enumerate(days, start=2):
            session = session_map.get(employee.id, {}).get(day)
            if session is None:
                continue
            worked_hours, _ = calculate_work_hours(session)
            fill = _color_for_minutes(int(round(worked_hours * 60)), day.weekday() >= 5)
            if fill is not None:
                ws.cell(row=row_index, column=day_index).fill = fill

    total_row_index = ws.max_row + 1
    ws.cell(row=total_row_index, column=1, value="TOTAL").font = BOLD_FONT
    for day_index, day in enumerate(days, start=2):
        total_minutes = 0
        for employee in employees:
            session = session_map.get(employee.id, {}).get(day)
            if session is None:
                continue
            worked_hours, _ = calculate_work_hours(session)
            total_minutes += int(round(worked_hours * 60))
        ws.cell(row=total_row_index, column=day_index, value=format_duration(total_minutes) if total_minutes else "").font = BOLD_FONT
    ws.cell(row=total_row_index, column=len(days) + 2, value=format_duration(sum(
        int(round(calculate_work_hours(session)[0] * 60))
        for session in sessions
    ))).font = BOLD_FONT

    _autosize_columns(ws)
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def generate_monthly_report(year: int, month: int) -> BytesIO:
    """Generează raportul lunar în format Excel."""
    wb = Workbook()
    ws = wb.active
    ws.title = f"Raport Lunar {month:02d} {year}"

    start_date, end_date = get_month_range(date(year, month, 1))
    employees = get_all_active_employees()
    sessions = get_all_sessions_by_period(start_date, end_date)
    session_map = _build_session_map(sessions)
    days = _week_days(start_date, end_date)

    headers = ["Angajat"] + [day.strftime("%d.%m") for day in days] + ["Zile lucrate", "Total ore luna"]
    ws.append(headers)
    _style_header(ws[1])

    analysis_data = []
    for employee in employees:
        row = [employee.full_name]
        worked_days = 0
        total_minutes = 0
        for day in days:
            session = session_map.get(employee.id, {}).get(day)
            if session is None:
                row.append("")
                continue
            worked_hours, _ = calculate_work_hours(session)
            worked_minutes = int(round(worked_hours * 60))
            if worked_minutes > 0:
                worked_days += 1
                total_minutes += worked_minutes
            row.append(format_duration(worked_minutes))
        row.extend([worked_days, format_duration(total_minutes)])
        analysis_data.append({"employee": employee.full_name, "minutes": total_minutes, "days": worked_days})
        ws.append(row)

    for row_index, employee in enumerate(employees, start=2):
        for day_index, day in enumerate(days, start=2):
            session = session_map.get(employee.id, {}).get(day)
            if session is None:
                continue
            worked_hours, _ = calculate_work_hours(session)
            fill = _color_for_minutes(int(round(worked_hours * 60)), day.weekday() >= 5)
            if fill is not None:
                ws.cell(row=row_index, column=day_index).fill = fill

    ws.freeze_panes = "B2"
    _autosize_columns(ws)

    analysis = wb.create_sheet("Analiză")
    analysis.append(["Top angajați după ore lucrate"])
    analysis.append(["Angajat", "Total ore"])
    _style_header(analysis[2])
    for entry in sorted(analysis_data, key=lambda item: item["minutes"], reverse=True):
        analysis.append([entry["employee"], format_duration(entry["minutes"])])

    analysis.append([])
    analysis.append(["Medie ore/zi per angajat"])
    analysis.append(["Angajat", "Medie ore/zi"])
    _style_header(analysis[analysis.max_row])
    for entry in sorted(analysis_data, key=lambda item: item["minutes"], reverse=True):
        average_minutes = int(round(entry["minutes"] / max(entry["days"], 1))) if entry["days"] else 0
        analysis.append([entry["employee"], format_duration(average_minutes)])

    analysis.append([])
    analysis.append(["Zile cu prezență sub 50% din echipă"])
    analysis.append(["Data", "Prezență", "Avertisment"])
    _style_header(analysis[analysis.max_row])
    total_employees = max(len(employees), 1)
    for day in days:
        present = 0
        for employee in employees:
            session = session_map.get(employee.id, {}).get(day)
            if session is None:
                continue
            worked_hours, _ = calculate_work_hours(session)
            if int(round(worked_hours * 60)) > 0:
                present += 1
        if present < total_employees / 2:
            analysis.append([day.strftime("%d.%m.%Y"), f"{present}/{total_employees}", "ALERTĂ"])

    _autosize_columns(analysis)
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output

