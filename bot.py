import asyncio
import logging
import os
import re
from collections import defaultdict
from contextlib import suppress
from html import escape
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.types import BotCommand, CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup as K, Message
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from dotenv import load_dotenv
from db import DB
from game import Game, MODES, rank

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger('arena')
router = Router()
db = DB(os.getenv('DATABASE_URL',''), os.getenv('SQLITE_PATH','arena.db'))
games = {}
locks = defaultdict(asyncio.Lock)
TITLE = '✦ <b>XCONQUERE ARENA</b> ✦'
ROUND_SECONDS = 25
LOBBY_SECONDS = 90
STYLES = {'classic':'✦','neon':'⚡','royal':'👑'}

def safe(s): return escape(str(s))
def keyboard(rows): return K(inline_keyboard=[[B(text=text,callback_data=data) for text,data in row] for row in rows])
def name(user): return user.full_name[:48]
async def reg(user): return await db.register(user.id,name(user))

def menu():
    return keyboard([[(MODES[a][0],f'mode:{a}'),(MODES[b][0],f'mode:{b}')] for a,b in [('aura','royale'),('speed','brain'),('dice','mystery')]] + [[('👤 Profile','view:profile'),('🏆 Leaderboard','view:top')],[('🎁 Daily reward','view:daily'),('📜 History','view:history')],[('🎨 Profile style','view:style'),('🌐 Global ranks','view:global')]])

async def show_menu(m):
    await m.answer(f'{TITLE}\n━━━━━━━━━━━━━━━━━━\n<b>PLAY • COMPETE • CONQUER</b>\n\nChoose a game, invite your group and earn XP.\nAll games are free; no wagers or real-money rewards.',reply_markup=menu())

async def profile(user):
    p = await reg(user); symbol = STYLES.get(p['style'],'✦')
    total = p['wins']+p['losses']+p['draws']
    return (f'{symbol} <b>PLAYER CARD</b> {symbol}\n━━━━━━━━━━━━━━━━━━\n👤 <b>{safe(p["name"])}</b>\n🏅 {rank(p["xp"])}\n⚡ Aura XP: {p["xp"]}  |  Level: {1+p["xp"]//100}\n🪙 Coins: {p["coins"]}\n🏆 Wins: {p["wins"]}  •  Losses: {p["losses"]}\n🤝 Draws: {p["draws"]}  •  🔥 Streak: {p["streak"]}\n🎯 Win rate: {round(100*p["wins"]/total) if total else 0}%')

async def leaderboard(chat=None):
    rows = await db.top(chat)
    header = '🌐 GLOBAL LEADERBOARD' if chat is None else '🏆 GROUP LEADERBOARD'
    lines = [f'<b>{header}</b>','━━━━━━━━━━━━━━━━━━']
    for i,p in enumerate(rows,1): lines.append(f'{["🥇","🥈","🥉"][i-1] if i<=3 else str(i)+"."} {safe(p["name"])} — <b>{p["xp"]} XP</b>')
    return '\n'.join(lines) if rows else '\n'.join(lines+['No matches yet. Start a game!'])

async def daily(user):
    await reg(user); p=await db.daily(user.id)
    return f'🎁 <b>+50 virtual coins!</b>\nBalance: {p["coins"]} 🪙' if p else '✅ Daily reward already claimed. Resets at midnight UTC.'

async def history(user):
    await reg(user); rows=await db.history(user.id)
    return '📜 <b>RECENT MATCHES</b>\n━━━━━━━━━━━━━━━━━━\n'+ ('\n'.join(f'{MODES[r["mode"]][0]} — {r["result"]} • {r["score"]} pts' for r in rows) if rows else 'No matches yet.')

def style_menu(): return keyboard([[('✦ Classic','style:classic'),('⚡ Neon','style:neon'),('👑 Royal','style:royal')]])

@router.message(CommandStart())
@router.message(Command('arena','games','help'))
async def start(m:Message):
    if m.from_user: await reg(m.from_user)
    await show_menu(m)

@router.message(Command('profile','daily','top','global','history','style'))
async def commands(m:Message):
    if not m.from_user: return
    cmd=m.text.split()[0].split('@')[0][1:]
    if cmd=='style': return await m.answer('🎨 Choose your profile style:',reply_markup=style_menu())
    text = await get_view(cmd,m.from_user,m.chat.id)
    await m.answer(text)

async def get_view(action,user,chat):
    if action=='profile': return await profile(user)
    if action=='daily': return await daily(user)
    if action=='top': return await leaderboard(chat)
    if action=='global': return await leaderboard()
    if action=='history': return await history(user)
    return 'Unknown action.'

@router.callback_query(F.data.startswith('view:'))
async def view(q:CallbackQuery):
    await q.answer()
    if not isinstance(q.message,Message): return
    action=q.data.split(':')[1]
    if action=='style': return await q.message.answer('🎨 Choose your profile style:',reply_markup=style_menu())
    await q.message.answer(await get_view(action,q.from_user,q.message.chat.id))

@router.callback_query(F.data.startswith('style:'))
async def change_style(q:CallbackQuery):
    style=q.data.split(':')[1]
    if style not in STYLES: return await q.answer('Invalid style.')
    await reg(q.from_user); await db.style(q.from_user.id,style)
    await q.answer('Style saved!')

async def edit(bot,g,text,markup=None):
    try: await bot.edit_message_text(chat_id=g.chat,message_id=g.message_id,text=text,reply_markup=markup)
    except TelegramBadRequest as e:
        if 'message is not modified' not in str(e).lower(): raise

def lobby_text(g):
    title,rounds,minimum,maximum=MODES[g.mode]
    return (f'{TITLE}\n━━━━━━━━━━━━━━━━━━\n<b>{title} | LOBBY</b>\nHost: {safe(g.players[g.host])}\nPlayers: {len(g.players)}/{maximum} • Rounds: {rounds}\nMinimum: {minimum} • Lobby: {LOBBY_SECONDS}s\n\n'+ '\n'.join(f'• {safe(n)}' for n in g.players.values())+'\n\nTap Join, then the host can start.')

def lobby_keys(g): return keyboard([[('➕ Join',f'g:{g.id}:join'),('▶ Start',f'g:{g.id}:start')],[('🚪 Leave',f'g:{g.id}:leave'),('✖ Cancel',f'g:{g.id}:cancel')]])

def stop_timer(g):
    if g.timer and g.timer is not asyncio.current_task(): g.timer.cancel()
    g.timer=None

def schedule(bot,g,seconds):
    stop_timer(g)
    g.timer=asyncio.create_task(timeout(bot,g,seconds,g.round))

async def timeout(bot,g,seconds,round_no):
    try:
        await asyncio.sleep(seconds)
        async with locks[g.chat]:
            if games.get(g.chat) is not g or g.round!=round_no: return
            if round_no==0:
                if len(g.players)>=MODES[g.mode][2]: await advance(bot,g)
                else: await close_game(bot,g,'⌛ Lobby expired. Not enough players.')
            else: await complete_round(bot,g)
    except asyncio.CancelledError: raise
    except Exception:
        log.exception('Timer error')
        if games.get(g.chat) is g: games.pop(g.chat,None)

async def close_game(bot,g,text):
    stop_timer(g); games.pop(g.chat,None)
    await edit(bot,g,f'{TITLE}\n\n{text}')

@router.callback_query(F.data.startswith('mode:'))
async def create(q:CallbackQuery,bot:Bot):
    if not isinstance(q.message,Message): return await q.answer('Open the arena in a group.')
    mode=q.data.split(':')[1]; chat=q.message.chat.id
    if mode not in MODES: return await q.answer('Unknown game.')
    if q.message.chat.type not in ('group','supergroup'): return await q.answer('Add the bot to a group and use /arena.',show_alert=True)
    async with locks[chat]:
        if chat in games: return await q.answer('A game is already active in this group.',show_alert=True)
        await q.answer('Lobby created!'); await reg(q.from_user)
        g=Game(chat,q.from_user.id,mode,{q.from_user.id:name(q.from_user)})
        msg=await q.message.answer(lobby_text(g),reply_markup=lobby_keys(g)); g.message_id=msg.message_id
        games[chat]=g; schedule(bot,g,LOBBY_SECONDS)

async def advance(bot,g):
    g.next_round()
    scores=' • '.join(f'{safe(n)}: {g.scores.get(u,0)}' for u,n in g.players.items())
    text=(f'{TITLE}\n━━━━━━━━━━━━━━━━━━\n<b>{MODES[g.mode][0]} • ROUND {g.round}/{MODES[g.mode][1]}</b>\n⌛ {ROUND_SECONDS} seconds\n\n'+(f'<i>{safe(g.previous)}</i>\n\n' if g.previous else '')+f'{safe(g.prompt)}\n\n<b>Scores:</b> {scores}')
    rows=[[(opt,f'g:{g.id}:a:{g.round}:{i}') for i,opt in enumerate(g.options) if i//2==r] for r in range((len(g.options)+1)//2)]
    await edit(bot,g,text,keyboard(rows)); schedule(bot,g,ROUND_SECONDS)

async def complete_round(bot,g):
    stop_timer(g); g.previous=g.settle()
    if g.round<MODES[g.mode][1]: return await advance(bot,g)
    if not g.participants:
        # A completely inactive match does not grant participation XP.
        return await close_game(bot,g,'⌛ No scored activity. Match closed without rewards.')
    await db.save(g)
    winners=g.winners()
    result='🏆 WINNER: '+safe(g.players[winners[0]]) if len(winners)==1 else '🤝 DRAW'+ (': '+', '.join(safe(g.players[u]) for u in winners) if winners else '')
    lines=[result,f'<i>{safe(g.previous)}</i>','━━━━━━━━━━━━━━━━━━']
    for u,n in sorted(g.players.items(),key=lambda item:g.scores.get(item[0],0),reverse=True): lines.append(f'{safe(n)} — <b>{g.scores.get(u,0)} pts</b>')
    lines+=['','XP: Win +30 • Draw +15 • Loss +10','Use /arena to play again.']
    await close_game(bot,g,'\n'.join(lines))

async def is_admin(bot,chat,user):
    try: return (await bot.get_chat_member(chat,user)).status in ('administrator','creator')
    except TelegramAPIError: return False

@router.callback_query(F.data.startswith('g:'))
async def game_action(q:CallbackQuery,bot:Bot):
    if not isinstance(q.message,Message): return await q.answer('Game unavailable.')
    data=q.data.split(':'); chat=q.message.chat.id; uid=q.from_user.id
    if len(data)<3: return await q.answer('Invalid action.')
    async with locks[chat]:
        g=games.get(chat)
        if not g or g.id!=data[1] or g.message_id!=q.message.message_id: return await q.answer('This game has ended.',show_alert=True)
        action=data[2]
        if action=='cancel':
            if uid!=g.host and not await is_admin(bot,chat,uid): return await q.answer('Only the host or a group admin can cancel.')
            await q.answer('Cancelled'); return await close_game(bot,g,'Game cancelled.')
        if action=='a':
            if len(data)!=5 or not data[3].isdigit() or not data[4].isdigit() or not g.round or int(data[3])!=g.round: return await q.answer('Round has ended.')
            if not g.answer(uid,int(data[4])): return await q.answer('Join first, or you have already answered.')
            await q.answer('🎲 Rolled!' if g.mode=='dice' else '✅ Answer locked in!')
            if g.ready(): await complete_round(bot,g)
            return
        if g.round: return await q.answer('Game already started.')
        if action=='join':
            if uid in g.players: return await q.answer('You already joined.')
            if len(g.players)>=MODES[g.mode][3]: return await q.answer('Lobby is full.')
            await reg(q.from_user); g.players[uid]=name(q.from_user); await q.answer('Joined!')
        elif action=='leave':
            if uid==g.host: return await q.answer('Host can cancel the game.')
            if uid not in g.players: return await q.answer('You are not in the game.')
            g.players.pop(uid); await q.answer('Left lobby.')
        elif action=='start':
            if uid!=g.host: return await q.answer('Only the host can start.')
            if len(g.players)<MODES[g.mode][2]: return await q.answer('Not enough players yet.',show_alert=True)
            await q.answer('Game started!'); return await advance(bot,g)
        else: return await q.answer('Unknown action.')
        await edit(bot,g,lobby_text(g),lobby_keys(g))

@router.message(Command('cancel'))
async def cancel(m:Message,bot:Bot):
    if not m.from_user: return
    async with locks[m.chat.id]:
        g=games.get(m.chat.id)
        if not g: return await m.answer('No active game.')
        if m.from_user.id!=g.host and not await is_admin(bot,m.chat.id,m.from_user.id): return await m.answer('Only the host or group admins can cancel.')
        await close_game(bot,g,'Game cancelled by host or admin.')

@router.callback_query()
async def unknown(q:CallbackQuery): await q.answer('This button is no longer active.')

async def startup(bot:Bot):
    await db.open()
    await bot.set_my_commands([BotCommand(command=k,description=v) for k,v in [('arena','Open game arena'),('profile','Your player card'),('top','Group leaderboard'),('global','Global leaderboard'),('daily','Claim daily coins'),('history','Recent matches'),('style','Customize player card'),('cancel','Cancel current game (host/admin)')]])

async def shutdown():
    for g in list(games.values()): stop_timer(g)
    games.clear(); await db.close()

async def health(request): return web.Response(text='Xconquere Arena is online')

async def main():
    token=os.getenv('BOT_TOKEN','').strip()
    if not token: raise SystemExit('BOT_TOKEN is required. Set it in .env or your hosting environment.')
    bot=Bot(token,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp=Dispatcher(); dp.include_router(router); dp.startup.register(startup); dp.shutdown.register(shutdown)
    public_url=(os.getenv('WEBHOOK_URL') or os.getenv('RENDER_EXTERNAL_URL') or '').rstrip('/')
    if public_url:
        secret=os.getenv('WEBHOOK_SECRET','')
        if not re.fullmatch(r'[A-Za-z0-9_-]{16,256}',secret): raise SystemExit('Set WEBHOOK_SECRET to a random 16–256 character string (letters, digits, _ or -).')
        async def hook(bot:Bot): await bot.set_webhook(public_url+'/telegram',secret_token=secret,allowed_updates=dp.resolve_used_update_types())
        dp.startup.register(hook)
        app=web.Application(); app.router.add_get('/',health); app.router.add_get('/health',health)
        SimpleRequestHandler(dispatcher=dp,bot=bot,secret_token=secret,handle_in_background=True).register(app,path='/telegram')
        setup_application(app,dp,bot=bot)
        runner=web.AppRunner(app); await runner.setup()
        try:
            await web.TCPSite(runner,'0.0.0.0',int(os.getenv('PORT','10000'))).start()
            await asyncio.Event().wait()
        finally: await runner.cleanup()
    else:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot,allowed_updates=dp.resolve_used_update_types())

if __name__=='__main__':
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
