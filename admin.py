from __future__ import annotations

import logging
from datetime import date, timedelta
from io import BytesIO

from telegram import Bot, InputFile, Update
from telegram.ext import ContextTypes

from db import get_all_active_employees, get_all_sessions_by_period, get_employee_by_username, get_sessions_by_period
from reports import generate_monthly_report, generate_weekly_report
from utils import calculate_work_hours, format_datetime_hm, format_duration, get_current_time, get_month_range, get_week_range

logger = logging.getLogger(__name__)


def _get_admin_chat_id() -> int | None:
    import os

    value = os.getenv("ADMIN_CHAT_ID")
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        logger.error("ADMIN_CHAT_ID invalid: %s", value)
        return None


async def notify_admin(bot: Bot, message_text: str) -> None:
    """Trimite o notificare simplă către admin."""
    admin_chat_id = _get_admin_chat_id()
    if admin_chat_id is None:
        logger.warning("ADMIN_CHAT_ID nu este configurat; notificarea admin a fost ignorată.")
        return

    try:
        await bot.send_message(chat_id=admin_chat_id, text=message_text)
    except Exception:
        logger.exception("Nu am putut trimite notificarea către admin.")


async def _ensure_admin(update: Update) -> bool:
    admin_chat_id = _get_admin_chat_id()
    if admin_chat_id is None or update.effective_chat is None:
        return False
    return update.effective_chat.id == admin_chat_id


async def echipa_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update):
        return

    try:
        employees = get_all_active_employees()
        today = get_current_time().date()
        sessions = get_all_sessions_by_period(today, today)
        sessions_by_employee = {session.employee_id: session for session in sessions}
        lines = ["👥 Echipa activă:"]
        for employee in employees:
            session = sessions_by_employee.get(employee.id)
            status = session.status if session is not None else "idle"
            lines.append(f"- {employee.full_name} (@{employee.username or 'fără_username'}): {status}")
        if update.effective_message is not None:
            await update.effective_message.reply_text("\n".join(lines))
    except Exception:
        logger.exception("Eroare la /echipa")
        if update.effective_message is not None:
            await update.effective_message.reply_text("❌ Nu am putut genera lista echipei.")


async def azi_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update):
        return

    try:
        today = get_current_time().date()
        employees = get_all_active_employees()
        sessions = get_all_sessions_by_period(today, today)
        sessions_by_employee = {session.employee_id: session for session in sessions}

        lines = ["📅 Rezumatul zilei de azi:", "Nume | Start | Stop | Ore"]
        for employee in employees:
            session = sessions_by_employee.get(employee.id)
            if session is None:
                lines.append(f"{employee.full_name} | - | - | -")
                continue
            worked_hours, break_minutes = calculate_work_hours(session)
            worked_minutes = int(round(worked_hours * 60))
            lines.append(
                f"{employee.full_name} | {format_datetime_hm(session.start_time)} | {format_datetime_hm(session.end_time)} | {format_duration(worked_minutes)}"
            )
        if update.effective_message is not None:
            await update.effective_message.reply_text("\n".join(lines))
    except Exception:
        logger.exception("Eroare la /azi")
        if update.effective_message is not None:
            await update.effective_message.reply_text("❌ Nu am putut genera rezumatul de azi.")


async def raport_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update):
        return

    try:
        if not context.args:
            if update.effective_message is not None:
                await update.effective_message.reply_text("Folosește: /raport @username")
            return

        employee = get_employee_by_username(context.args[0])
        if employee is None:
            if update.effective_message is not None:
                await update.effective_message.reply_text("❌ Nu am găsit angajatul după username.")
            return

        today = get_current_time().date()
        start_date, end_date = get_week_range(today)
        sessions = get_sessions_by_period(employee.id, start_date, end_date)

        lines = [f"📊 Raport săptămânal pentru {employee.full_name} (@{employee.username or 'fără_username'})"]
        total_minutes = 0
        for current_date in (start_date + timedelta(days=index) for index in range(7)):
            session = next((item for item in sessions if item.date == current_date), None)
            if session is None:
                lines.append(f"{current_date:%d.%m.%Y} | - | -")
                continue
            worked_hours, _ = calculate_work_hours(session)
            worked_minutes = int(round(worked_hours * 60))
            total_minutes += worked_minutes
            lines.append(f"{current_date:%d.%m.%Y} | {format_duration(worked_minutes)} | {session.status}")

        lines.append(f"Total: {format_duration(total_minutes)}")
        if update.effective_message is not None:
            await update.effective_message.reply_text("\n".join(lines))
    except Exception:
        logger.exception("Eroare la /raport")
        if update.effective_message is not None:
            await update.effective_message.reply_text("❌ Nu am putut genera raportul angajatului.")


async def raport_saptamana_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update):
        return

    try:
        today = get_current_time().date()
        start_of_week, _ = get_week_range(today)
        previous_week_start = start_of_week - timedelta(days=7)
        previous_week_end = start_of_week - timedelta(days=1)
        report = generate_weekly_report(previous_week_start, previous_week_end)
        file_name = f"raport_saptamana_{previous_week_start:%Y_%m_%d}_{previous_week_end:%Y_%m_%d}.xlsx"
        report.seek(0)
        if update.effective_message is not None:
            await update.effective_message.reply_document(
            document=InputFile(report, filename=file_name),
            caption=f"📊 Raport săptămânal: {previous_week_start:%d.%m.%Y} - {previous_week_end:%d.%m.%Y}",
        )
    except Exception:
        logger.exception("Eroare la /raport_saptamana")
        if update.effective_message is not None:
            await update.effective_message.reply_text("❌ Nu am putut genera raportul săptămânal.")


async def raport_luna_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update):
        return

    try:
        today = get_current_time().date()
        first_day_current_month = today.replace(day=1)
        previous_month_last_day = first_day_current_month - timedelta(days=1)
        start_date, end_date = get_month_range(previous_month_last_day)
        report = generate_monthly_report(start_date.year, start_date.month)
        file_name = f"raport_luna_{start_date:%Y_%m}.xlsx"
        report.seek(0)
        if update.effective_message is not None:
            await update.effective_message.reply_document(
            document=InputFile(report, filename=file_name),
            caption=f"📊 Raport lunar: {start_date:%m.%Y}",
        )
    except Exception:
        logger.exception("Eroare la /raport_luna")
        if update.effective_message is not None:
            await update.effective_message.reply_text("❌ Nu am putut genera raportul lunar.")


async def angajati_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _ensure_admin(update):
        return

    try:
        employees = get_all_active_employees()
        lines = ["🧾 Angajați activi:"]
        for employee in employees:
            lines.append(f"- {employee.full_name} | telegram_id={employee.telegram_id} | @{employee.username or 'fără_username'}")
        if update.effective_message is not None:
            await update.effective_message.reply_text("\n".join(lines))
    except Exception:
        logger.exception("Eroare la /angajati")
        if update.effective_message is not None:
            await update.effective_message.reply_text("❌ Nu am putut lista angajații.")
