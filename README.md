# Xconquere Arena
An original, group-based Telegram game bot. Six playable modes, inline buttons, host-controlled lobbies, rounds and timers, XP, levels, profile themes, daily virtual coins, group/global leaderboards, and match history. No wagering, purchases, real-money prizes or personal appearance ratings.

## Quick start (local)
1. Create a bot in Telegram via the official @BotFather using /newbot. Pick a unique username ending in bot. Keep the token private. For the display name use Xconquere Arena.
2. Install Python 3.12 and run `python -m pip install -r requirements.txt` in this folder.
3. Copy `.env.example` to `.env`. Set `BOT_TOKEN` to your token. Leave the other variables blank for local polling/SQLite.
4. Run `python bot.py`. Add your bot to your Telegram group; it needs permission to send messages. Privacy mode can remain enabled because all actions use slash commands and inline buttons.
5. Send `/arena` in the group, select a game, let friends join, and press Start. Only the host can start, and the host or group admin can cancel. Lobbies auto-start when the timer expires if enough players joined.

## Render hosting (webhook)
1. Upload this folder's contents to a private GitHub repository (not the .env file or local database).
2. In Render, create a PostgreSQL database (or use another PostgreSQL provider). Copy its connection URL. Use an internal URL if the database and web service share the Render region. A free Render database currently expires after 30 days; check the plan before choosing it.
3. Create a Web Service connected to the repository. Use Python, build command `pip install -r requirements.txt`, start command `python bot.py`, health path `/health`. The included render.yaml can also be used via Blueprint; it prompts for the database URL instead of creating a database.
4. Add environment variables `BOT_TOKEN`, `DATABASE_URL`, and `WEBHOOK_SECRET` (generate a random secret of at least 16 characters, letters/numbers/_/- only; e.g. locally run `python -c "import secrets; print(secrets.token_urlsafe(32))"`). Render supplies `RENDER_EXTERNAL_URL` automatically. If not using Render, set `WEBHOOK_URL` to your public HTTPS service URL.
5. Deploy and check logs. The app sets its own Telegram webhook on startup. Open the public service URL to check the health response; then test `/arena` in Telegram. No custom domain is required. Stop any local instance before deploying the same token.

Free Render web services can sleep after inactivity and may take time to wake. A cold start can delay a Telegram update. For reliable operation use an always-on plan. SQLite is for local testing, or a host with a durable disk; Render's default filesystem is ephemeral. PostgreSQL is recommended for hosted persistent player stats. Active games live in memory and end when a service restarts. Run only one replica/instance for this bot. Group admin status is used for cancellation if Telegram allows the bot to check it; host cancellation always works.

## Game modes
- Aura Battle: 2 players, 5 rounds of Spark/Wave/Stone choices (rock-paper-scissors). Choices remain hidden until the round ends.
- Battle Royale: 3–12 players, 3 quiz rounds, highest score wins.
- Speed Battle: 2–8 players, 3 arithmetic rounds; first correct answer scores.
- Brain Battle: 2–8 players, 5 general knowledge rounds.
- Dice Duel: 2 players, 3 virtual rolls; highest total wins, no stakes.
- Mystery Battle: 2–8 players, 3 mixed arithmetic/quiz rounds with bonus points.

## Commands
`/arena` (also `/games`, `/help`), `/profile`, `/top`, `/global`, `/daily`, `/history`, `/style`, `/cancel`.

XP: 30 for a win, 15 for a draw, 10 for a loss. Daily coins: 50, once per UTC day. Coins are display-only collectibles; cannot be spent or exchanged. Profile styling is free. Player names, Telegram user IDs, group IDs and gameplay stats are stored; no ordinary chat messages are logged by the app. Keep database access restricted and inform players about stored data. Use only your own bot token.

## Tests
`python -m unittest -v` exercises the game rules and local SQLite persistence without Telegram credentials. Live Telegram interaction and hosted PostgreSQL require your own deployment to verify.
