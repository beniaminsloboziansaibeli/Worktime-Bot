# Worktime Bot

Telegram bot for employee time tracking, built with `python-telegram-bot` v20, SQLite and SQLAlchemy.

## Features

- automatic employee registration on `/start`
- persistent buttons for `START`, `START MASĂ` (lunch start), `STOP MASĂ` (lunch end), `STOP`
- local storage in SQLite
- weekly and monthly Excel reports
- automatic scheduled reports with APScheduler

## Local setup

1. Create a `.env` file from `.env.example`.
2. Fill in `BOT_TOKEN`, `ADMIN_CHAT_ID` and `TIMEZONE`.
3. Install the dependencies with `pip install -r requirements.txt`.
4. Start the bot with `python main.py`.

## Deploy on Railway

1. Create the bot in Telegram with [@BotFather](https://t.me/BotFather) and save the token as `BOT_TOKEN`.
2. Get your `ADMIN_CHAT_ID` from [@userinfobot](https://t.me/userinfobot).
3. Upload or fork the project to GitHub.
4. Connect Railway.app to your repository.
5. In the Railway dashboard, add the `BOT_TOKEN`, `ADMIN_CHAT_ID` and `TIMEZONE` environment variables.
6. Check the build and start the service with `python main.py`.

## How to check it works

1. Send `/start` to the bot in Telegram.
2. Press the time-tracking buttons and check the confirmation messages.
3. From the admin account, run `/echipa` (team), `/azi` (today) or `/raport @username` (report).
4. Check that the Excel files arrive correctly for both scheduled and manual commands.

## License

Code: MIT, see [LICENSE](LICENSE).
