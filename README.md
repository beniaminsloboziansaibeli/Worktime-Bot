# Worktime Bot

Bot Telegram pentru pontajul angajaților, construit cu `python-telegram-bot` v20, SQLite și SQLAlchemy.

## Funcționalități

- înregistrare automată a angajaților la `/start`
- butoane persistente pentru `START`, `START MASĂ`, `STOP MASĂ`, `STOP`
- stocare locală în SQLite
- rapoarte Excel săptămânale și lunare
- rapoarte automate cu APScheduler

## Configurare locală

1. Creează un fișier `.env` pornind de la `.env.example`.
2. Completează `BOT_TOKEN`, `ADMIN_CHAT_ID` și `TIMEZONE`.
3. Instalează dependențele cu `pip install -r requirements.txt`.
4. Pornește botul cu `python main.py`.

## Deploy pe Railway

1. Creează botul în Telegram cu [@BotFather](https://t.me/BotFather) și salvează tokenul primit ca `BOT_TOKEN`.
2. Obține `ADMIN_CHAT_ID` cu [@userinfobot](https://t.me/userinfobot).
3. Fă upload sau fork al proiectului pe GitHub.
4. Conectează Railway.app la repository-ul tău.
5. În Railway Dashboard, adaugă variabilele de mediu `BOT_TOKEN`, `ADMIN_CHAT_ID` și `TIMEZONE`.
6. Verifică build-ul și pornește serviciul cu command-ul `python main.py`.

## Cum verifici că funcționează

1. Trimite `/start` botului din Telegram.
2. Apasă butoanele de pontaj și verifică mesajele de confirmare.
3. Din contul de admin, rulează `/echipa`, `/azi` sau `/raport @username`.
4. Verifică dacă fișierele Excel sunt trimise corect la comenzile automate sau manuale.

