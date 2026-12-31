"""初代空洞骑士，长老巴德尔。只接受观察字典，返回当前 25 ms 要按的键。"""

from dataclasses import dataclass
from math import isfinite


# 路标来自 route_green/waypoints.md。两场都从右方平地进场。
# x 为长老的地图中心，y 为地面，最后一项为可用平地右端内侧。
_ROOMS = {
    "Crossroads_ShamanTemple": (50.68, 20.0, 70.5),
    "Crossroads_11_alt": (75.12, 10.0, 93.5),
}
_STEP = .025
_SPEED = 8.3
_DEATH = ("death", "dead", "die", "defeat")


def _number(value):
    v = float(value)
    if not isfinite(v):
        raise ValueError("invalid observation")
    return v


def _word(s):
    return "".join(c for c in str(s or "").lower() if c.isalnum())


@dataclass(frozen=True)
class _Sprite:
    role: str
    anim: str
    x: float
    y: float
    vx: float
    vy: float
    w: float
    h: float

    @classmethod
    def read(cls, e):
        name = _word(e.get("name")).removesuffix("clone").rstrip("0123456789")
        kind = e.get("kind")
        if name.startswith("corpse"):
            role = "corpse"
        elif name in ("blocker", "elderbaldur", "巴德尔长者", "长老巴德尔"):
            role = "elder"
        elif name in ("roller", "rollerb", "spawnrollerv", "spawnroller", "baldur", "巴德尔"):
            role = "roller"
        elif kind == "projectile" or name in ("goop", "glob", "venom", "spit", "shot"):
            role = "shot"
        elif kind == "enemy":
            role = "roller"  # 同一条平地上只防御接近的小敌人
        else:
            role = "hazard"
        return cls(role, _word(e.get("anim")), _number(e["x"]), _number(e["y"]),
                   _number(e.get("vx", 0)), _number(e.get("vy", 0)),
                   abs(_number(e.get("w", 1))), abs(_number(e.get("h", 1))))


class Baldur:
    """一场战斗复用一个实例。只在两处长老的平地上接管，reason 供调用方诊断。"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.scene = ""
        self.tick = self.next_a = self.next_f = self.next_j = self.jump_end = 0
        self.quiet = self.closed = self.open = self.missing = 0
        self.heal_hp = self.heal_start = self.no_heal = self.seek = 0
        self.reason = "off"
        self.active = False
        self.prev_frame = None
        self.evade = 0

    def _off(self):
        self.reset()
        return ""

    def step(self, s: dict) -> str:
        if not isinstance(s, dict):
            return self._off()
        scene = s.get("scene")
        if not isinstance(scene, str) or scene not in _ROOMS or any(
                s.get(k) for k in ("paused", "dead", "transition", "bench")):
            return self._off()
        if self.scene != scene:
            self.reset()
            self.scene = scene
        if not s.get("control") or not s.get("attached", True):
            self.heal_hp = self.jump_end = self.quiet = self.open = self.closed = 0
            self.reason = "no-control"
            return ""
        if s.get("frame") is not None and s["frame"] == self.prev_frame:
            self.reason = "duplicate"
            return ""
        self.prev_frame = s.get("frame")
        self.tick += 1
        self.anchor, self.floor, self.right = _ROOMS[scene]
        try:
            self.x, self.y, self.vx, self.vy, self.hp, self.mp, self.face = (
                _number(s[k]) for k in ("x", "y", "vx", "vy", "hp", "mp", "face"))
            self.blue = _number(s.get("blue", 0))
            self.spells = _number(s.get("spells", 0))
            self.ground = s["ground"]
            if (self.hp <= 0 or self.face not in (-1, 1) or self.mp < 0 or
                    not isinstance(self.ground, bool) or
                    not self.anchor + .5 < self.x < self.right + 1.2 or
                    not .75 < self.y - self.floor < (2.05 if self.ground else 7.8)):
                return self._off()
            sprites = [_Sprite.read(e) for e in s["enemies"] if isinstance(e, dict)]
            live = [e for e in sprites if not e.anim.startswith(_DEATH)]
            elder = next((e for e in live if e.role == "elder" and
                          abs(e.x - self.anchor) < 2.8 and .3 < e.y - self.floor < 5), None)
            if elder:
                self.active = True
                self.missing = 0
            elif not self.active or self.missing >= 32:
                return self._off()
            else:
                self.missing += 1
            # 消失时只躲余弹、挡滚虫，绝不向估计位置盲射。
            self.left = self.anchor + 3.3
            if elder:
                self.left = max(self.left, elder.x + min(2.9, elder.w / 2) + .65)
            self._bounds(s, live)
        except (KeyError, TypeError, ValueError, OverflowError):
            return self._off()
        self.attacking = bool(s.get("attacking"))
        self.shots = [e for e in live if e.role == "shot" and
                      abs(e.x - self.x) < 18 and self.floor - 1 < e.y < self.floor + 14]
        self.rollers = [e for e in live if e.role == "roller" and
                        abs(e.x - self.x) < 13 and self.floor - .2 < e.y < self.floor + 7]
        anim = elder.anim if elder else ""
        shut = anim.startswith(("closed", "curled", "hidden", "shellidle", "blocked"))
        opening = anim.startswith(("idle", "open", "uncurl", "attack", "shoot", "fire",
                                   "spit", "goop", "ready", "out", "unroll", "exposed"))
        self.closed = self.closed + 1 if shut else 0
        self.open = self.open + 1 if opening else 0
        self.quiet = 0 if self.shots or self.rollers else self.quiet + 1
        self.dx = self.x - self.anchor
        return self._choose(elder)

    def _bounds(self, s, live):
        # Ground.Scan 为可选的地面快照。只用它缩小地图已知的连续平地区域。
        def avoid(lo, hi):
            if lo > self.x:
                self.right = min(self.right, lo - .42)
            elif hi < self.x:
                self.left = max(self.left, hi + .42)
            else:
                self.left = self.right = self.x

        for e in live:
            if e.role == "hazard" and abs(e.y - self.floor - .7) <= e.h / 2 + .95:
                avoid(e.x - e.w / 2, e.x + e.w / 2)
        view = s.get("terrain")
        if isinstance(view, dict) and view.get("scene", self.scene) == self.scene:
            view = view.get("map", view)
            if not isinstance(view, dict) or not view.get("ok"):
                self.left = self.right = self.x
                return
            for p in view.get("hazards", ()):
                if abs(_number(p["y"]) - self.floor) < 2:
                    avoid(_number(p["x0"]), _number(p["x1"]))
            for p in view.get("walls", ()):
                if abs(_number(p["y"]) - self.floor - .7) < 1.1:
                    avoid(_number(p["x"]), _number(p["x"]))
            if self.ground and "surfaces" in view:
                feet = [(_number(p["x0"]), _number(p["x1"])) for p in view["surfaces"]
                        if abs(_number(p["y"]) - self.floor) <= .35]
                segment = next(((a, b) for a, b in feet if a <= self.x <= b), None)
                if segment:
                    self.left = max(self.left, segment[0] + .38)
                    self.right = min(self.right, segment[1] - .38)
                else:
                    self.left = self.right = self.x
        if s.get("wall"):
            if self.face > 0:
                self.right = min(self.right, self.x)
            else:
                self.left = max(self.left, self.x)

    def _move(self, direction):
        if direction < 0 and self.x - .32 >= self.left:
            return "l"
        if direction > 0 and self.x + .32 <= self.right:
            return "r"
        return ""

    def _press(self, reason, direction=0, action="", jump=0):
        self.reason = reason
        if jump and self.ground and self.tick >= self.next_j:
            self.jump_end = self.tick + jump
            self.next_j = self.jump_end + 4
        if "a" in action:
            self.next_a = self.tick + 19
            self.next_f = max(self.next_f, self.tick + 15)
        if action == "f":
            self.next_f = self.tick + 23
            self.next_a = max(self.next_a, self.tick + 15)
        return self._move(direction) + ("j" if self.tick < self.jump_end else "") + action

    def _choose(self, elder):
        if not elder and not self.shots and not self.rollers:
            self.heal_hp = self.jump_end = self.evade = 0
            return self._press("lost")
        if self.heal_hp:
            if (self.hp == self.heal_hp and self.closed and self.quiet and self.ground and
                    self.tick - self.heal_start < 63):
                return self._press("focus", action="b")
            self.no_heal = self.tick + (12 if self.hp > self.heal_hp else 80)
            self.heal_hp = self.seek = 0
            if self.quiet:
                return self._press("release-focus")
        move = self._dodge()
        if move is not None:
            return move
        if self.rollers:
            move = self._defend()
            if move is not None:
                return move
        if self.shots:
            # 刚从弧线下穿过后，先等弹体越过脚下，避免为回到射程而迎着落点折返。
            return self._press("wait-shot")
        if not elder or not self.ground or self.tick < self.jump_end:
            return self._press("landing" if elder else "lost")
        if self.hp + self.blue <= 2 and self.mp >= 33 and self.tick >= self.no_heal:
            # 引诱闭壳只走到可见外缘以外。没闭壳就退出，避免硬吃接触伤害。
            if self.quiet < 5 or self.attacking or self.tick < self.next_f:
                return self._press("reserve-soul")
            self.seek += 1
            if self.closed >= 5 and abs(self.vx) < .5 and self.x >= self.left - .35:
                self.heal_start = self.tick
                self.heal_hp = self.hp
                return self._press("focus", action="b")
            if self.seek < 65:
                if self._move(-1) and not self.closed and not elder.anim.startswith("close"):
                    return self._press("seek-shell", -1)
                return self._press("wait-shell")
            self.seek = 0
            self.no_heal = self.tick + 160
        if self.dx < 7.15 or (self.closed and self.dx < 9.4):
            return self._press("back-up", 1)
        if self.dx > 10.6:
            return self._press("approach", -1)
        if self.face != -1:
            return self._press("face-elder", -1)
        if self.mp < 33 or self.spells < 1:
            return self._press("wait-roller")
        if (self.open < 2 or self.tick < self.next_f or self.attacking or
                self.quiet < 3 or abs(self.vx) > .6 or self.x + 1.2 > self.right):
            return self._press("wait-opening")
        return self._press("cast", action="f")

    def _defend(self):
        # 始终看最近的来敌，不追逐已经滚远的小巴德尔。
        e = min(self.rollers, key=lambda p: abs(p.x + .08 * p.vx - self.x))
        dx = e.x - self.x
        dy = e.y - self.y
        d = abs(dx)
        side = 1 if dx > 0 else -1
        approaching = side * e.vx <= .5
        attack = not self.attacking and self.tick >= self.next_a
        predicted = dx + .06 * (e.vx - self.vx)
        if attack and abs(predicted) < 1.18:
            if not self.ground and -3.5 < dy < -1.05:
                return self._press("pogo", action="da")
            if .95 < dy <= 3.1 and e.vy <= 0:
                return self._press("upslash", action="ua")
        if d > 5.4 or abs(dy) > 2.45 or (not approaching and d > 2.7):
            return None
        in_reach = -1.65 < dy <= 1.1 and abs(predicted) < 2.8 + min(.45, e.w * .3)
        if attack and in_reach and self.face == side:
            return self._press("slash", action="a",
                               jump=7 if d < 1.45 and approaching else 0)
        if d < 1.55 + min(1.4, max(0., -side * e.vx) * .14) and approaching:
            if self.ground and self.tick >= self.next_j:
                return self._press("hop-roller", jump=7)
            if not self.ground and dy < -1.6:
                return self._press("clear-roller")
            return self._press("avoid-roller", -side)
        if self.face != side:
            return self._press("face-roller", side)
        return self._press("watch-roller")

    def _dodge(self):
        if not self.shots:
            self.evade = 0
            return None
        # 观察没有弹道参数。用 0 至 56 的假设重力覆盖平射和下落弧线。
        # 每个样本描述落到该时刻的危险区域，纵坐标从地面算起。
        samples = []
        for shot in self.shots:
            rx = .46 + min(.68, shot.w / 2)
            ry = .12 + min(.68, shot.h / 2)
            for i in range(1, 17):
                t = i * _STEP
                dx = shot.x + shot.vx * t - self.x
                if abs(dx) > rx + _SPEED * t:
                    continue
                high = shot.y + shot.vy * t - self.floor
                low = high - 28 * t * t
                if high < -ry or low > 8:
                    continue
                samples.append((t, dx, low - ry, high + ry, rx))

        def risk(direction, jump, rollers=False):
            score = 0
            for t, dx, bottom, top, width in samples:
                dt = max(0., t - .04)  # 预留输入和画面采样延迟
                shift = direction * min(2.4, _SPEED * dt)
                shift = min(max(shift, min(0., self.left - self.x)), max(0., self.right - self.x))
                if abs(dx - shift) > width:
                    continue
                if jump:
                    foot = 15.7 * min(.2, dt) - 23.7 * max(0., dt - .2)**2
                elif self.ground:
                    foot = 0.
                else:
                    foot = max(0., self.y - 1.39 - self.floor + self.vy * t - 23.7 * t*t)
                if top >= foot and bottom <= foot + 1.4:
                    score += (1. - t)**2
            if rollers:
                for e in self.rollers:
                    if abs(e.x + e.vx * .15 - self.x - direction * 1.0) < 1.35 and not jump:
                        score += 2
            return score

        if not samples or risk(0, False) == 0:
            self.evade = 0
            return None
        # 尽量从下落物下方穿过，平射再短跳，不因弹道抖动来回反向。
        if self.tick < self.jump_end and self.evade and self._move(self.evade):
            return self._press("jump-line", self.evade)
        choices = []
        for jump in (False, True):
            if jump and (not self.ground or self.tick < self.next_j):
                continue
            for d in (0, -1, 1):
                if d and not self._move(d):
                    continue
                bias = .18 * jump + .03 * abs(d) + .06 * (self.evade * d < 0)
                choices.append((risk(d, jump, True) + bias, d, jump))
        _, direction, jump = min(choices)
        self.evade = direction
        return self._press("dodge", direction, jump=8 if jump else 0)
