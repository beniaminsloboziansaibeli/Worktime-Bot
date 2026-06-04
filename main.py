from __future__ import annotations
import logging
import os
from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler, MessageHandler, filters
from admin import angajati_command, azi_command, echipa_command, raport_command, raport_luna_command, raport_saptamana_command
from db import init_db
from handlers import start_command, status_command, work_button_handler
from scheduler import create_scheduler

def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

async def post_init(application: Application) -> None:
    scheduler = create_scheduler(application.bot)
    scheduler.start()

def main() -> None:
    load_dotenv()
    _setup_logging()
    bot_token = os.getenv("BOT_TOKEN")
    if not bot_token:
        raise RuntimeError("BOT_TOKEN nu este configurat în mediu.")
    init_db()
    application = (
        Application.builder()
        .token(bot_token)
        .post_init(post_init)
        .build()
    )
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("echipa", echipa_command))
    application.add_handler(CommandHandler("azi", azi_command))
    application.add_handler(CommandHandler("raport", raport_command))
    application.add_handler(CommandHandler("raport_saptamana", raport_saptamana_command))
    application.add_handler(CommandHandler("raport_luna", raport_luna_command))
    application.add_handler(CommandHandler("angajati", angajati_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, work_button_handler))
    application.run_polling()

if __name__ == "__main__":
    main()