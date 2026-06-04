from __future__ import annotations

import logging
import os
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import InputFile

from admin import notify_admin
from db import close_open_work_sessions, get_active_work_sessions_with_employee
from reports import generate_monthly_report, generate_weekly_report
from utils import get_current_time, get_month_range, get_week_range

logger = logging.getLogger(__name__)


def _get_admin_chat_id() -> int | None:
    value = os.getenv("ADMIN_CHAT_ID")
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        logger.error("ADMIN_CHAT_ID invalid: %s", value)
        return None


def create_scheduler(bot):
    scheduler = AsyncIOScheduler(timezone=str(get_current_time().tzinfo))
    admin_chat_id = _get_admin_chat_id()

    async def weekly_report_job():
        today = get_current_time().date()
        current_week_start, _ = get_week_range(today)
        previous_week_start = current_week_start - timedelta(days=7)
        previous_week_end = current_week_start - timedelta(days=1)
        report = generate_weekly_report(previous_week_start, previous_week_end)
        file_name = f"raport_saptamana_{previous_week_start:%Y_%m_%d}_{previous_week_end:%Y_%m_%d}.xlsx"
        if admin_chat_id is None:
            logger.warning("ADMIN_CHAT_ID nu este configurat; raportul săptămânal nu poate fi trimis automat.")
            return
        await bot.send_document(
            chat_id=admin_chat_id,
            document=InputFile(report, filename=file_name),
            caption=f"📊 Raport săptămânal automat: săptămâna {previous_week_start:%d.%m.%Y} - {previous_week_end:%d.%m.%Y}",
        )

    async def monthly_report_job():
        today = get_current_time().date()
        first_day_current_month = today.replace(day=1)
        previous_month_last_day = first_day_current_month - timedelta(days=1)
        start_date, _ = get_month_range(previous_month_last_day)
        report = generate_monthly_report(start_date.year, start_date.month)
        file_name = f"raport_luna_{start_date:%Y_%m}.xlsx"
        if admin_chat_id is None:
            logger.warning("ADMIN_CHAT_ID nu este configurat; raportul lunar nu poate fi trimis automat.")
            return
        await bot.send_document(
            chat_id=admin_chat_id,
            document=InputFile(report, filename=file_name),
            caption=f"📊 Raport lunar automat: {start_date:%m.%Y}",
        )

    async def reminder_evening_job():
        working_sessions = get_active_work_sessions_with_employee()
        if not working_sessions:
            return

        names = []
        for session in working_sessions:
            employee = session.employee
            if employee is None:
                continue
            names.append(employee.full_name)
            try:
                await bot.send_message(
                    chat_id=employee.telegram_id,
                    text="⚠️ Nu ai apăsat STOP azi. Apasă ■ STOP când termini lucrul.",
                )
            except Exception:
                logger.exception("Nu am putut trimite reminder către %s", employee.telegram_id)

        if names:
            await notify_admin(bot, f"⚠️ Angajați încă în lucru: {', '.join(names)}")

    async def auto_close_night_job():
        closed_sessions = close_open_work_sessions(get_current_time().replace(hour=23, minute=59, second=0, microsecond=0))
        if closed_sessions:
            closed_names = [session.employee.full_name for session in closed_sessions if session.employee is not None]
            await notify_admin(bot, f"🌙 Închidere automată pentru: {', '.join(closed_names)}")

    scheduler.add_job(weekly_report_job, trigger="cron", day_of_week="mon", hour=8, minute=0, id="weekly_report")
    scheduler.add_job(monthly_report_job, trigger="cron", day=1, hour=8, minute=0, id="monthly_report")
    scheduler.add_job(reminder_evening_job, trigger="cron", hour=18, minute=0, day_of_week="mon-fri", id="evening_reminder")
    scheduler.add_job(auto_close_night_job, trigger="cron", hour=23, minute=59, id="auto_close_night")
    return scheduler

