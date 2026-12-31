"""人造平地运动轨迹，仅用于检验输入时序，未包含真实判定、击退或游戏数据。"""

from hornet import Hornet, Tuning


def enemy(x=26, y=28.0, anim="Idle", vx=0.0, vy=0.0, name="Hornet Boss 1", kind="enemy"):
    return dict(x=x, y=y, vx=vx, vy=vy, w=1.85, h=2.2, name=name,
                anim=anim, kind=kind)


def state(boss=None, *, x=20, y=28.0, hp=5, mp=0, ground=True, face=1,
          vx=0.0, vy=0.0, needle=None):
    rows = [enemy() if boss is None else boss]
    if needle:
        rows.insert(0, needle)
    return dict(x=x, y=y, vx=vx, vy=vy, hp=hp, mp=mp, ground=ground,
                face=face, enemies=rows)


def projectile(x, vx, y=28.0):
    return enemy(x, y, "Needle", vx, 0.0, "Needle", "projectile")


class Motion:
    """近似跳跃模型，按住时短时匀速上升，松开后下落。"""

    def __init__(self, x, latency, config):
        self.x = x
        self.y = self.vx = self.vy = 0.0
        self.dt = 0.025
        self.held = 0.0
        self.config = config
        self.queue = [""] * latency
        self.pressed = False
        self.face = 1

    def move(self, keys):
        self.queue.append(keys)
        keys = self.queue.pop(0)
        self.vx = self.config.run * (("r" in keys) - ("l" in keys))
        if self.vx:
            self.face = 1 if self.vx > 0 else -1
        self.x = min(self.config.right, max(self.config.left, self.x + self.vx * self.dt))
        if "j" in keys and not self.pressed and self.y == 0.0:
            self.held = self.dt
        self.pressed = "j" in keys
        if self.held and self.held <= .20 and (self.pressed or self.held < .08):
            self.vy = 16.65
        elif self.held and not self.pressed:
            self.vy = min(0, self.vy)
            self.held = 0.0
        self.vy = max(-20.0, self.vy - 47.4 * self.dt)
        self.y = max(0.0, self.y + self.vy * self.dt)
        if self.held:
            self.held += self.dt
        if self.y == 0:
            self.vy = self.held = 0.0

    def view(self, boss, needle=None):
        return state(boss, x=self.x, y=28 + self.y, ground=self.y == 0, vx=self.vx,
                     vy=self.vy, face=self.face, needle=needle)


def trace(kind, distance, *, side=1, latency=1, visible=True, hold=.15,
          length=16, speed_x=38, config=Tuning(), lag=0, offset=0, debug=False):
    """返回在水平重叠时离地高度不足的采样点、起跳次数、攻击次数。"""
    a = Hornet(config)
    bx = 36.0 if side == 1 else 17.0
    p = Motion(bx - side * distance, latency, config)
    failures, jumps, hits = [], 0, 0
    previous = ""
    buf = []
    for tick in range(90):
        needle = None
        if kind == "dash":
            t = (tick - 22) * p.dt
            pos = bx - side * min(12, 25 * max(0, t))
            speed = -side * 25 if 0 <= t < 12 / 25 else 0
            anim = "G Dash Antic" if t < 0 else "G Dash" if speed else "G Dash Recover1"
            boss = enemy(pos, anim=anim, vx=speed)
            edge = 1.65 if speed else 0.90
            danger = t >= 0 and abs(pos - p.x) <= edge and p.y < 1.85
        elif kind == "needle":
            t = (tick - 31) * p.dt
            back_at = length / speed_x + hold
            end = back_at + length / speed_x
            travel = max(0, min(t, length / speed_x, end - t))
            pos = bx - side * speed_x * travel
            speed = speed_x * side * (-1 if t < length / speed_x
                                                else 1 if t >= back_at else 0)
            anim = "Throw Antic" if t < 0 else "Throw" if t < end else "Throw Recover"
            if visible and anim == "Throw":
                needle = projectile(pos, speed)
            boss = enemy(bx, anim=anim)
            danger = 0 <= t < end and abs(pos - p.x) <= 1.3 and p.y < 1.35
        else:
            raise ValueError(kind)
        if danger:
            failures.append(tick)
        if lag == 0 or (tick + offset) % (lag + 1) == 0 or not buf:
            buf = [boss, needle]
        keys = a.step(p.view(*buf))
        if debug and (-.35 < t < 1.4 or danger):
            print(f"{tick:3} {t:6.3f} dx={pos-p.x:5.2f} y={p.y:4.2f} {keys:5} {a.reason:15}", "*" if danger else "")
        jumps += "j" in keys and "j" not in previous
        hits += "a" in keys
        previous = keys
        p.move(keys)
    return failures, jumps, hits
