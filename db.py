import asyncio
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone

SCHEMA = [
 '''CREATE TABLE IF NOT EXISTS players (id BIGINT PRIMARY KEY, name TEXT NOT NULL, xp INTEGER NOT NULL DEFAULT 0, coins INTEGER NOT NULL DEFAULT 0, wins INTEGER NOT NULL DEFAULT 0, losses INTEGER NOT NULL DEFAULT 0, draws INTEGER NOT NULL DEFAULT 0, streak INTEGER NOT NULL DEFAULT 0, daily TEXT NOT NULL DEFAULT '', style TEXT NOT NULL DEFAULT 'classic')''',
 '''CREATE TABLE IF NOT EXISTS groupscores (chat BIGINT NOT NULL, player BIGINT NOT NULL, xp INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(chat,player))''',
 '''CREATE TABLE IF NOT EXISTS history (match_id TEXT NOT NULL, player BIGINT NOT NULL, chat BIGINT NOT NULL, mode TEXT NOT NULL, result TEXT NOT NULL, score INTEGER NOT NULL, played TEXT NOT NULL, PRIMARY KEY(match_id,player))''',
]

class Conn:
    def __init__(self, conn, pg): self.conn,self.pg = conn,pg
    def sql(self, query):
        if not self.pg: return query
        parts = query.split('?'); return ''.join(p+(f'${i+1}' if i<len(parts)-1 else '') for i,p in enumerate(parts))
    async def execute(self, query, *args):
        if self.pg: return await self.conn.execute(self.sql(query), *args)
        return self.conn.execute(query,args)
    async def rows(self, query, *args):
        if self.pg: return [dict(r) for r in await self.conn.fetch(self.sql(query),*args)]
        return [dict(r) for r in self.conn.execute(query,args).fetchall()]
    async def one(self, query, *args):
        rows = await self.rows(query,*args); return rows[0] if rows else None

class DB:
    def __init__(self,url='',path='arena.db'):
        self.url,self.path = url,path
        self.pool = None; self.lock = asyncio.Lock(); self.sqlite = None
    async def open(self):
        if self.url:
            import asyncpg
            self.pool = await asyncpg.create_pool(self.url,min_size=1,max_size=5)
        else:
            self.sqlite = sqlite3.connect(self.path); self.sqlite.row_factory = sqlite3.Row
            self.sqlite.execute('PRAGMA journal_mode=WAL')
        async with self.tx() as c:
            for q in SCHEMA: await c.execute(q)
    @asynccontextmanager
    async def tx(self):
        if self.pool:
            async with self.pool.acquire() as raw:
                async with raw.transaction(): yield Conn(raw,True)
        else:
            async with self.lock:
                try:
                    self.sqlite.execute('BEGIN IMMEDIATE')
                    yield Conn(self.sqlite,False)
                    self.sqlite.commit()
                except BaseException:
                    self.sqlite.rollback(); raise
    async def close(self):
        if self.pool: await self.pool.close()
        if self.sqlite: self.sqlite.close()
    async def register(self,u,name):
        async with self.tx() as c:
            await c.execute('INSERT INTO players(id,name) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name',u,name)
            return await c.one('SELECT * FROM players WHERE id=?',u)
    async def daily(self,u):
        today = datetime.now(timezone.utc).date().isoformat()
        async with self.tx() as c:
            return await c.one('UPDATE players SET coins=coins+50,daily=? WHERE id=? AND daily<>? RETURNING coins',today,u,today)
    async def style(self,u,style):
        async with self.tx() as c: await c.execute('UPDATE players SET style=? WHERE id=?',style,u)
    async def top(self,chat=None):
        async with self.tx() as c:
            if chat is None: return await c.rows('SELECT name,xp FROM players WHERE xp>0 ORDER BY xp DESC,id LIMIT 10')
            return await c.rows('SELECT p.name,g.xp FROM groupscores g JOIN players p ON p.id=g.player WHERE g.chat=? ORDER BY g.xp DESC,p.id LIMIT 10',chat)
    async def history(self,u):
        async with self.tx() as c: return await c.rows('SELECT mode,result,score,played FROM history WHERE player=? ORDER BY played DESC LIMIT 5',u)
    async def save(self,g):
        winners = g.winners(); now = datetime.now(timezone.utc).isoformat()
        async with self.tx() as c:
            for u in sorted(g.players):
                result = 'Draw' if len(winners)!=1 and (not winners or u in winners) else ('Win' if u in winners else 'Loss')
                xp = {'Win':30,'Draw':15,'Loss':10}[result]
                inserted = await c.one('INSERT INTO history(match_id,player,chat,mode,result,score,played) VALUES(?,?,?,?,?,?,?) ON CONFLICT(match_id,player) DO NOTHING RETURNING player',g.id,u,g.chat,g.mode,result,g.scores.get(u,0),now)
                if not inserted: continue
                await c.execute('UPDATE players SET xp=xp+?,wins=wins+?,losses=losses+?,draws=draws+?,streak=CASE WHEN ?=1 THEN streak+1 ELSE 0 END WHERE id=?',xp,int(result=='Win'),int(result=='Loss'),int(result=='Draw'),int(result=='Win'),u)
                await c.execute('INSERT INTO groupscores(chat,player,xp) VALUES(?,?,?) ON CONFLICT(chat,player) DO UPDATE SET xp=groupscores.xp+excluded.xp',g.chat,u,xp)
