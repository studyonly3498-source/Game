import unittest
from game import Game, MODES, rank
from db import DB

class GameTests(unittest.TestCase):
    def test_aura(self):
        g=Game(1,1,'aura',{1:'A',2:'B'}); g.next_round()
        self.assertTrue(g.answer(1,0)); self.assertFalse(g.answer(1,1)); self.assertFalse(g.answer(3,0)); self.assertTrue(g.answer(2,1)); self.assertTrue(g.ready()); g.settle(); self.assertEqual(g.winners(),[1])
    def test_modes(self):
        for mode,(_,rounds,minimum,maximum) in MODES.items():
            g=Game(1,1,mode,{i:str(i) for i in range(minimum)})
            for _ in range(rounds):
                g.next_round()
                for i in g.players: self.assertTrue(g.answer(i,i%3 if mode=="aura" else max(0,g.correct)))
                self.assertTrue(g.ready()); g.settle()
            self.assertEqual(g.round,rounds); self.assertTrue(g.winners())
    def test_speed(self):
        g=Game(1,1,'speed',{1:'A',2:'B'}); g.next_round(); g.answer(2,g.correct); self.assertTrue(g.ready()); g.settle(); self.assertEqual(g.winners(),[2])
    def test_rank(self): self.assertIn('Legend',rank(3000))

class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_stats(self):
        db=DB(path=':memory:'); await db.open()
        try:
            await db.register(1,'A'); await db.register(2,'B')
            self.assertEqual((await db.daily(1))['coins'],50); self.assertIsNone(await db.daily(1))
            g=Game(7,1,'aura',{1:'A',2:'B'}); g.scores={1:2,2:0}
            await db.save(g); await db.save(g)
            p=await db.register(1,'A'); self.assertEqual((p['xp'],p['wins'],p['streak']),(30,1,1)); self.assertEqual((await db.top(7))[0]['xp'],30)
            self.assertEqual(len(await db.history(1)),1); await db.style(1,'royal'); self.assertEqual((await db.register(1,'A'))['style'],'royal')
        finally: await db.close()
