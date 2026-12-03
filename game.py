"""Pure game rules; no Telegram or database dependencies."""
from dataclasses import dataclass, field
import random
import secrets

MODES = {
    'aura': ('⚡ Aura Battle', 5, 2, 2),
    'royale': ('👑 Battle Royale', 3, 3, 12),
    'speed': ('⏱ Speed Battle', 3, 2, 8),
    'brain': ('🧠 Brain Battle', 5, 2, 8),
    'dice': ('🎲 Dice Duel', 3, 2, 2),
    'mystery': ('🔮 Mystery Battle', 3, 2, 8),
}
QUESTIONS = [
 ('Which planet is known as the Red Planet?', ['Mars','Venus','Jupiter','Mercury'], 0),
 ('What is the largest ocean?', ['Atlantic','Pacific','Indian','Arctic'], 1),
 ('Which gas do plants absorb for photosynthesis?', ['Oxygen','Helium','Carbon dioxide','Hydrogen'], 2),
 ('How many sides does a hexagon have?', ['5','6','7','8'], 1),
 ('What is the capital of Japan?', ['Tokyo','Kyoto','Osaka','Seoul'], 0),
 ('Which animal is the fastest on land?', ['Lion','Horse','Cheetah','Wolf'], 2),
 ('Which instrument has black and white keys?', ['Violin','Drum','Flute','Piano'], 3),
 ('What is the square root of 144?', ['11','12','13','14'], 1),
 ('Which is a prime number?', ['21','27','29','33'], 2),
 ('Which element has the symbol O?', ['Gold','Oxygen','Osmium','Iron'], 1),
 ('How many minutes are in 3 hours?', ['120','150','180','200'], 2),
 ('Which is the largest planet in our solar system?', ['Saturn','Earth','Jupiter','Neptune'], 2),
 ('What is the main language used to style web pages?', ['SQL','CSS','Python','C'], 1),
 ('How many bytes are in 1 KiB?', ['100','1000','1024','2048'], 2),
 ('Which continent is Egypt mostly in?', ['Asia','Africa','Europe','Australia'], 1),
 ('Which number is binary 101?', ['3','4','5','6'], 2),
 ('Which organ pumps blood?', ['Lung','Heart','Kidney','Brain'], 1),
 ('Which material is attracted to a magnet?', ['Paper','Wood','Glass','Iron'], 3),
]

def rank(xp):
    return next(name for threshold,name in [(3000,'👑 Legend'),(1500,'💎 Diamond'),(750,'🔷 Platinum'),(300,'🥇 Gold'),(100,'🥈 Silver'),(0,'🥉 Bronze')] if xp >= threshold)

@dataclass
class Game:
    chat: int
    host: int
    mode: str
    players: dict[int,str]
    id: str = field(default_factory=lambda: secrets.token_hex(4))
    message_id: int = 0
    round: int = 0
    scores: dict[int,int] = field(default_factory=dict)
    answers: dict[int,int] = field(default_factory=dict)
    prompt: str = ''
    options: list[str] = field(default_factory=list)
    correct: int = -1
    bonus: int = 1
    used: set[int] = field(default_factory=set)
    participants: set[int] = field(default_factory=set)
    previous: str = ''
    timer: object = None

    def next_round(self):
        self.round += 1
        self.answers.clear()
        self.bonus = 1
        if self.mode == 'aura':
            self.prompt = 'Choose your energy. Spark beats Wave, Wave beats Stone, Stone beats Spark.'
            self.options = ['✨ Spark','🌊 Wave','🪨 Stone']
            self.correct = -1
        elif self.mode == 'dice':
            self.prompt = 'Roll your virtual die! No coins or stakes.'
            self.options = ['🎲 Roll']
            self.correct = -1
        elif self.mode == 'speed' or (self.mode == 'mystery' and self.round % 2 == 1):
            a,b = random.randint(2,19), random.randint(2,12)
            ans = a*b if self.round % 2 else a+b
            self.prompt = f'{a} {"×" if self.round % 2 else "+"} {b} = ?'
            values = [ans, ans+1, ans+2, max(0,ans-1)]
            random.shuffle(values)
            self.options = list(map(str,values)); self.correct = values.index(ans)
            self.bonus = 2 if self.mode == 'mystery' else 1
        else:
            available = list(set(range(len(QUESTIONS))) - self.used)
            i = random.choice(available); self.used.add(i)
            prompt, opts, correct = QUESTIONS[i]
            order = list(range(len(opts))); random.shuffle(order)
            self.prompt = prompt; self.options = [opts[j] for j in order]; self.correct = order.index(correct)
            self.bonus = 2 if self.mode == 'mystery' else 1

    def answer(self, user, choice):
        if user not in self.players or user in self.answers or not 0 <= choice < len(self.options):
            return False
        self.participants.add(user)
        self.answers[user] = random.randint(1,6) if self.mode == 'dice' else choice
        return True

    def ready(self):
        return len(self.answers) == len(self.players) or (self.mode == 'speed' and self.correct in self.answers.values())

    def settle(self):
        pts = {u:0 for u in self.players}
        if self.mode == 'aura':
            for u,a in self.answers.items():
                for v,b in self.answers.items():
                    if u != v and (b-a)%3 == 1: pts[u] += 2
            if len(self.answers) == 1: pts[next(iter(self.answers))] = 1
            detail = ' • '.join(f'{self.players[u]}: {self.options[a]}' for u,a in self.answers.items())
        elif self.mode == 'dice':
            pts.update(self.answers)
            detail = ' • '.join(f'{self.players[u]}: 🎲 {a}' for u,a in self.answers.items())
        else:
            for u,a in self.answers.items():
                if a == self.correct:
                    pts[u] = self.bonus
                    if self.mode == 'speed': break
            detail = 'Correct answer: ' + self.options[self.correct]
        for u,p in pts.items(): self.scores[u] = self.scores.get(u,0)+p
        return detail or 'No answers this round.'

    def winners(self):
        high = max(self.scores.values(),default=0)
        return [u for u,v in self.scores.items() if v == high] if high > 0 else []
