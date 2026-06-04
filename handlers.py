from __future__ import annotations

import logging
from dataclasses import dataclass

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

from admin import notify_admin
from db import (
    get_employee_by_telegram_id,
    get_employee_status,
    get_or_create_employee,
    get_today_session,
    save_work_session,
)
from utils import calculate_work_hours, format_duration, get_current_time, to_storage_datetime

logger = logging.getLogger(__name__)

WORK_KEYBOARD = ReplyKeyboardMarkup(
    [["▶ START", "☕ START MASĂ"], ["▶ STOP MASĂ", "■ STOP"]],
    resize_keyboard=True,
    is_persistent=True,
)


@dataclass(slots=True)
class ActionResult:
    message: str
    admin_message: str | None = None


def _format_employee_name(first_name: str | None, last_name: str | None) -> str:
    parts = [part.strip() for part in [first_name or "", last_name or ""] if part and part.strip()]
    return " ".join(parts) if parts else "Angajat"


async def _reply_error(update: Update, text: str) -> None:
    if update.effective_message is not None:
        await update.effective_message.reply_text(text, reply_markup=WORK_KEYBOARD)


async def _persist_and_reply(update: Update, context: ContextTypes.DEFAULT_TYPE, employee, session, result: ActionResult) -> None:
    save_work_session(session)
    if update.effective_message is not None:
        await update.effective_message.reply_text(result.message, reply_markup=WORK_KEYBOARD)
    if result.admin_message:
        await notify_admin(context.bot, result.admin_message)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user is None or update.effective_message is None:
        return

    try:
        full_name = _format_employee_name(update.effective_user.first_name, update.effective_user.last_name)
        username = update.effective_user.username
        employee, is_new = get_or_create_employee(update.effective_user.id, full_name, username)
        await update.effective_message.reply_text(
            f"Bine ai venit, {employee.full_name}!\nFolosește butoanele de mai jos pentru pontaj.",
            reply_markup=WORK_KEYBOARD,
        )
        if is_new:
            await notify_admin(
                context.bot,
                f"👤 {employee.full_name} a fost înregistrat la {get_current_time():%H:%M}",
            )
    except Exception:
        logger.exception("Eroare la /start")
        await _reply_error(update, "❌ Nu am putut inițializa contul tău.")


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user is None or update.effective_message is None:
        return

    try:
        status_payload = get_employee_status(update.effective_user.id)
        if status_payload is None:
            await update.effective_message.reply_text("Nu există contul tău înregistrat. Folosește /start.")
            return

        employee = status_payload["employee"]
        session = status_payload["session"]
        status = status_payload["status"]

        if session is None or status == "idle":
            await update.effective_message.reply_text(
                f"Status curent: idle\nAngajat: {employee.full_name}",
                reply_markup=WORK_KEYBOARD,
            )
            return

        if status == "working" and session.start_time is not None:
            live_session = get_today_session(employee.id)
            live_session.end_time = to_storage_datetime(get_current_time())
            worked_hours, break_minutes = calculate_work_hours(live_session)
            worked_minutes = int(round(worked_hours * 60))
            await update.effective_message.reply_text(
                f"Status curent: working\nAngajat: {employee.full_name}\nOre lucrate azi: {format_duration(worked_minutes)}\nPauză: {break_minutes} minute",
                reply_markup=WORK_KEYBOARD,
            )
            return

        worked_hours, break_minutes = calculate_work_hours(session)
        worked_minutes = int(round(worked_hours * 60))
        await update.effective_message.reply_text(
            f"Status curent: {status}\nAngajat: {employee.full_name}\nOre lucrate azi: {format_duration(worked_minutes)}\nPauză: {break_minutes} minute",
            reply_markup=WORK_KEYBOARD,
        )
    except Exception:
        logger.exception("Eroare la /status")
        await _reply_error(update, "❌ Nu am putut citi statusul tău.")


async def _handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE, session, employee) -> ActionResult:
    if session.status != "idle":
        return ActionResult("❌ Nu poți porni ziua acum. Statusul tău nu este idle.")

    now = to_storage_datetime(get_current_time())
    session.start_time = now
    session.end_time = None
    session.break_start = None
    session.break_end = None
    session.status = "working"
    return ActionResult(
        f"✅ Zi de lucru începută la {get_current_time():%H:%M}. Succes!",
        f"👤 {employee.full_name} a început lucrul la {get_current_time():%H:%M}",
    )


async def _handle_start_break(update: Update, context: ContextTypes.DEFAULT_TYPE, session, employee) -> ActionResult:
    if session.status != "working":
        return ActionResult("❌ Pauza de masă poate fi pornită doar când ești în lucru.")

    session.break_start = to_storage_datetime(get_current_time())
    session.break_end = None
    session.status = "on_break"
    return ActionResult(
        f"☕ Pauză de masă începută la {get_current_time():%H:%M}.",
        f"☕ {employee.full_name} a început pauza de masă la {get_current_time():%H:%M}",
    )


async def _handle_stop_break(update: Update, context: ContextTypes.DEFAULT_TYPE, session, employee) -> ActionResult:
    if session.status != "on_break":
        return ActionResult("❌ Nu ești în pauză acum.")

    session.break_end = to_storage_datetime(get_current_time())
    session.status = "working"
    break_minutes = 0
    if session.break_start is not None and session.break_end is not None:
        break_minutes = max(0, int((session.break_end - session.break_start).total_seconds() // 60))

    return ActionResult(
        f"✅ Pauză terminată. Durată: {break_minutes} minute. Continuă lucrul!",
        f"☕ {employee.full_name} a revenit din pauză după {break_minutes} minute",
    )


async def _handle_stop(update: Update, context: ContextTypes.DEFAULT_TYPE, session, employee) -> ActionResult:
    if session.status == "on_break":
        return ActionResult("❌ Ești în pauză. Apasă întâi ▶ STOP MASĂ.")

    if session.status != "working":
        return ActionResult("❌ Nu poți opri ziua acum. Nu ești în lucru.")

    session.end_time = to_storage_datetime(get_current_time())
    session.status = "done"
    worked_hours, break_minutes = calculate_work_hours(session)
    worked_minutes = int(round(worked_hours * 60))
    return ActionResult(
        f"✅ Zi terminată!\n⏱ Ore lucrate: {format_duration(worked_minutes)}\n☕ Pauză masă: {break_minutes} minute",
        f"✅ {employee.full_name} a terminat ziua la {get_current_time():%H:%M}. Ore lucrate: {format_duration(worked_minutes)}. Pauză: {break_minutes} minute",
    )


async def work_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user is None or update.effective_message is None:
        return

    try:
        employee = get_employee_by_telegram_id(update.effective_user.id)
        if employee is None:
            await update.effective_message.reply_text("Folosește /start pentru a te înregistra.", reply_markup=WORK_KEYBOARD)
            return

        session = get_today_session(employee.id)
        text = (update.effective_message.text or "").strip().upper()

        if text == "▶ START":
            result = await _handle_start(update, context, session, employee)
        elif text == "☕ START MASĂ":
            result = await _handle_start_break(update, context, session, employee)
        elif text == "▶ STOP MASĂ":
            result = await _handle_stop_break(update, context, session, employee)
        elif text == "■ STOP":
            result = await _handle_stop(update, context, session, employee)
        else:
            await update.effective_message.reply_text("Folosește butoanele de pontaj.", reply_markup=WORK_KEYBOARD)
            return

        if result.message.startswith("❌"):
            await update.effective_message.reply_text(result.message, reply_markup=WORK_KEYBOARD)
            return

        await _persist_and_reply(update, context, employee, session, result)
    except Exception:
        logger.exception("Eroare la procesarea butonului")
        await _reply_error(update, "❌ A apărut o eroare la procesarea acțiunii.")

