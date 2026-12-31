"""苍绿黄蜂女首战，25 ms 一次。只把当前观察转为一组普通手柄按键。"""

from dataclasses import dataclass
from math import hypot, isfinite


@dataclass(frozen=True)
class Tuning:
    """距离用世界单位，lead 用秒，ticks 按每帧 25 ms 计。

    迎面受伤时将对应 lead 增加 .025，落地过早则反向调整。
    看不到针且回程起跳偏晚时，throw_return_tick 逐次减一。
    近战挥空可收短 nail_reach，每次 .15。可用 use_spells=False 保留全部灵魂。
    """

    # 世界坐标为右、上正。边缘留出半个身位，避免把逃跑方向选在墙里。
    left: float = 15.65
    right: float = 37.4
    run: float = 8.3
    max_hp: int = 5
    nail_reach: float = 2.78
    slash_ticks: int = 19
    cast_ticks: int = 23
    heal_ticks: int = 56
    sphere_clear: float = 5.6
    dash_lead: float = 0.215
    needle_lead: float = 0.20
    throw_speed: float = 38.0
    throw_return_tick: int = 21  # 仅在看不到针时使用
    use_spells: bool = True


def _sign(v):
    return (v > 0) - (v < 0)


def _key(s):
    return "".join(c for c in str(s).lower() if c.isalnum())


def _phase(clip):
    if clip.startswith(("death", "wounded", "defeat", "dead")):
        return "end"
    if "recover" in clip or clip in ("land", "hardland", "flourish"):
        return "recover"
    if clip.startswith(("stun", "stagger")):
        return "stun"
    if clip.startswith(("sphere", "threadstorm", "gossamer")):
        return "sphere_prep" if "antic" in clip else "sphere"
    if clip.startswith(("throw", "needlethrow")):
        return "throw_prep" if "antic" in clip else "throw"
    if clip.startswith(("gdash", "grounddash", "lunge")):
        return "dash_prep" if "antic" in clip else "dash"
    if clip.startswith(("adash", "airdash", "aeriallunge", "dive")):
        return "aim" if "antic" in clip else "dive"
    if clip in ("jump", "fall", "wallimpact", "leap"):
        return "air"
    return "normal"


class Hornet:
    """每次交战使用同一实例。step() 返回本帧全部按键，空串表示全部松开。"""

    def __init__(self, tuning=None):
        self.cfg = tuning or Tuning()
        self.reset()

    def reset(self):
        self.tick = self.since = self.blanks = 0
        self.phase = self.reason = "off"
        self.next_a = self.next_f = self.jump_end = self.next_j = 0
        self.focus = self.healed = False
        self.escape = self.cross = self.landing = 0
        self.thrown = self.returning = False
        self.needle_tick = -10
        self.last_x = self.floor = None
        self.last_dir = self.block_ticks = self.block_side = self.block_until = 0

    def step(self, s: dict) -> str:
        enemies = [e for e in (s.get("enemies") or ()) if isinstance(e, dict)]
        boss = next((e for e in enemies if _key(e.get("name")) in (
            "hornetboss1", "hornetboss1clone", "hornet", "hornetprotector",
            "黄蜂女", "大黄蜂", "守护者大黄蜂")), None)
        if not boss or not self._observe(s, boss):
            self.reset()
            return ""
        clip = _key(boss.get("anim") or "")
        needle = self._needle(enemies, clip)
        self._update_phase(clip, needle)
        if self.phase == "end":
            self.reset()
            return ""

        if self._heal():
            return self._press("focus", focus=True)
        if self.phase in ("throw", "throw_prep"):
            return self._throw(needle)
        if self.phase in ("sphere", "sphere_prep"):
            return self._sphere()
        if self.phase in ("dash", "dash_prep"):
            return self._dash()
        if self.phase in ("air", "aim", "dive") or self.ey - self.floor > 2.0:
            return self._air()
        return self._fight()

    def _observe(self, s, boss):
        try:
            self.x, self.y, self.vx, self.vy, self.hp, self.mp, face = (
                float(s[k]) for k in ("x", "y", "vx", "vy", "hp", "mp", "face"))
            self.ex, self.ey, self.evx, self.evy = (
                float(boss[k]) for k in ("x", "y", "vx", "vy"))
            self.ground = bool(s["ground"])
        except (KeyError, TypeError, ValueError):
            return False
        if self.hp <= 0 or not all(map(isfinite, (
                self.x, self.y, self.vx, self.vy, self.hp, self.mp, face,
                self.ex, self.ey, self.evx, self.evy))):
            return False
        self.tick += 1
        self.face = _sign(face) or 1
        if self.ground or self.floor is None:
            self.floor = self.y
        self.dx, self.dy = self.ex - self.x, self.ey - self.y
        self.d = abs(self.dx)
        self.toward = _sign(self.dx) or self.face
        self.away = -self.toward
        # 受击、顶墙、移动未生效都可能表现为坐标不变。仅短暂避让。
        if (self.ground and self.last_dir and self.last_x is not None
                and (self.x - self.last_x) * self.last_dir < 0.025):
            self.block_ticks += 1
            if self.block_ticks >= 8:
                self.block_side = self.last_dir
                self.block_until = self.tick + 10
                self.block_ticks = 0
        else:
            self.block_ticks = 0
        self.last_x = self.x
        if self.ground and self.tick >= self.jump_end:
            self.cross = 0
        return True

    def _needle(self, enemies, clip):
        throwing = _phase(clip) == "throw" or not clip and self.phase == "throw"
        for e in enemies:
            named = (_key(e.get("name")) in ("needle", "hornetneedle", "needleclone")
                     or _key(e.get("anim")) == "needle")
            if not named and not (throwing and e.get("kind") == "projectile"):
                continue
            try:
                x, y = float(e["x"]), float(e["y"])
                vx, width = float(e.get("vx") or 0), float(e.get("w") or 2)
            except (KeyError, TypeError, ValueError):
                continue
            if not all(map(isfinite, (x, y, vx, width))):
                continue
            if not throwing and abs(vx) <= 1 and abs(x - self.ex) < 2.5:
                continue
            return x, y, vx, width
        return None

    def _update_phase(self, clip, needle):
        new = _phase(clip)
        self.blanks = self.blanks + 1 if not clip else 0
        if not clip and self.blanks <= 3 and self.phase != "off":
            new = self.phase
        if new != "end" and needle:
            new = "throw"
        elif not clip or new in ("normal", "dash_prep", "aim", "air", "dive"):
            if self.evy < -12 and self.ey > self.floor + 0.8:
                new = "dive"
            elif abs(self.evx) >= 18 and abs(self.evy) < 4 and self.ey < self.floor + 1.45:
                if not clip.startswith("evade"):
                    new = "dash"
        if new != self.phase:
            if new != "throw":
                self.thrown = self.returning = False
                self.needle_tick = -10
            if not (new == "sphere" and self.phase == "sphere_prep"):
                self.healed = False
            self.phase, self.since, self.escape = new, self.tick, 0
        self.age = self.tick - self.since

    def _room(self, side):
        if side == self.block_side and self.tick < self.block_until:
            return 0.0
        if not self.cfg.left - 1 <= self.x <= self.cfg.right + 1:
            return 100.0  # 无可靠边界时只依赖移动反馈
        return max(0.0, self.cfg.right - self.x if side > 0 else self.x - self.cfg.left)

    def _jump(self, hold, cross=0):
        if self.ground and self.tick >= self.next_j:
            self.jump_end = self.tick + hold
            self.next_j = self.jump_end + 2
            self.cross, self.landing = cross, 0
            return True
        return False

    def _press(self, why, side=0, strike="", cast=False, focus=False):
        self.reason = why
        self.last_dir = side
        if focus:
            return "b"
        keys = "r" if side > 0 else "l" if side < 0 else ""
        if self.tick < self.jump_end:
            keys += "j"
        if cast:
            self.next_f = self.tick + self.cfg.cast_ticks
            self.next_a = max(self.next_a, self.tick + 15)
            return keys + "f"
        if strike and self.tick >= self.next_a:
            self.next_a = self.tick + self.cfg.slash_ticks
            self.next_f = max(self.next_f, self.tick + 9)
            keys += strike
        return keys

    def _spell(self):
        missing = self.cfg.max_hp - self.hp
        reserve = 0 if missing <= 0 else 33 if missing <= 2 else 66
        return (self.cfg.use_spells and self.ground and self.tick >= self.jump_end
                and self.mp >= 33 + reserve and self.tick >= self.next_f
                and 2.2 <= self.d <= 11.0 and abs(self.dy) <= 1.15
                and abs(self.evy) < 2 and abs(self.evx) < 5)

    def _fire(self):
        if self.face != self.toward:
            return self._press("face-spell", self.toward)
        return self._press("spell", cast=True)

    def _heal(self):
        if self.focus:
            if (self.ground and self.hp == self.focus_hp
                    and self.tick - self.focus_start < self.cfg.heal_ticks
                    and self.phase in ("stun", "sphere_prep", "sphere")
                    and self.d >= (1.4 if self.phase == "stun" else self.cfg.sphere_clear)):
                return True
            self.focus = False
            self.healed = True
        if (self.healed or not self.ground or self.tick < self.jump_end
                or self.hp >= self.cfg.max_hp or self.mp < 33):
            return False
        stunned = self.phase == "stun" and self.age < 30 and self.d >= 1.65
        clear = (self.phase == "sphere_prep" and self.age <= 7
                 and self.d >= self.cfg.sphere_clear + 1.4 and self.ey < self.floor + 1.6)
        if stunned or clear:
            self.focus = True
            self.focus_start, self.focus_hp = self.tick, self.hp
            return True
        return False

    def _pogo(self, dx, dy, vx):
        # 对准下一帧落点。只在空中下劈，地面按下会改变手柄输入含义。
        if (not self.ground and -3.45 <= dy <= -0.8
                and min(abs(dx), abs(dx + (vx - self.vx) * 0.05)) < 1.0):
            return "da"
        return ""

    def _throw(self, needle):
        if self.phase == "throw_prep":
            if self.age <= 8 and self.d >= 3.0 and self._spell():
                return self._fire()
            # 先计算起跳，避免仍在后退时漏掉贴脸出针。
            arrival = .775 - self.age * .025 + max(0.0, self.d - 1.8) / self.cfg.throw_speed
            if arrival <= self.cfg.needle_lead + .025 and not self.thrown:
                self.thrown = self._jump(7)
            if self.d < 5.6 and self._room(self.away) > 0.2:
                return self._press("needle-space", self.away)
            if self.d >= 13.5 and self._room(self.away) > 0.1:
                return self._press("needle-far", self.away)
            if 7.0 < self.d < 13.5 and self.age < 29:
                return self._press("needle-approach", self.toward)
            return self._press("needle-ready")

        strike = ""
        if needle:
            self.needle_tick = self.tick
            x, y, vx, width = needle
            nx, ny = x - self.x, y - self.y
            edge = min(2.2, max(0.7, width / 2)) + 0.45
            back = (self.ex - x) * vx > 0
            closing = nx * vx < 0 or abs(nx) < edge
            if closing and abs(ny) <= 1.9 and abs(nx) <= edge + abs(vx) * self.cfg.needle_lead:
                if back and not self.returning:
                    self.returning = self._jump(10)
                elif not back and not self.thrown:
                    self.thrown = self._jump(16 if self.d >= 11 else 7)
            if self.vy <= 0 or abs(ny) < 1.6:
                strike = self._pogo(nx, ny, vx)
        elif self.tick - self.needle_tick > 3:
            # 少数观察源只报首领。根据松针后的距离估算去程，回程另起一跳。
            eta = (self.d - 1.5) / self.cfg.throw_speed - self.age * 0.025
            if not self.thrown and eta <= self.cfg.needle_lead:
                self.thrown = self._jump(16 if self.d >= 11 else 7)
            elif self.thrown and self.age >= self.cfg.throw_return_tick and not self.returning:
                self.returning = self._jump(18)
        # 越过来针后靠近投针者，延长回针抵达前的落地时间。
        advance = 4.0 < self.d < 11 and self.thrown and self.y > self.floor + 1.6
        return self._press("needle-back" if self.returning else "needle-out",
                           self.toward if advance else 0, strike)

    def _sphere(self):
        if hypot(self.d, self.dy * 0.80) < self.cfg.sphere_clear:
            return self._press("sphere-exit", self.away)
        if self._spell() and (self.phase == "sphere_prep" or self.age < 8):
            return self._fire()
        return self._press("sphere-wait")

    def _dash(self):
        if self.phase == "dash_prep":
            if self.d <= 6.6 and self.age >= 16:
                self._jump(10, self.toward)
            elif self.d < 5.1 and self._room(self.away) > 0.25:
                return self._press("dash-space", self.away)
            if not self.cross:
                return self._press("dash-ready")
        incoming = self.dx * self.evx < 0 or abs(self.evx) < 1
        if self.phase == "dash" and incoming:
            speed = abs(self.evx) if abs(self.evx) > 5 else 25.0
            if self.d < 2.1 + speed * self.cfg.dash_lead:
                self._jump(10, self.toward)
        if self.cross:
            # 不在仍贴地时迎着针尖走。经过头顶再下劈，随后立即收方向。
            side = self.cross if self.dy < -1.4 and self.dx * self.cross > -0.6 else 0
            return self._press("dash-jump", side, self._pogo(self.dx, self.dy, self.evx))
        if not self.ground:
            return self._press("dash-pogo", strike=self._pogo(self.dx, self.dy, self.evx))
        return self._press("dash-ready" if incoming else "dash-follow",
                           0 if incoming else self.toward)

    def _escape_side(self):
        # 只用可见速度。比较两种跑法从现在到落地的最小间距，限制可用墙边距离。
        time = min(0.48, max(0.10, (self.ey - self.floor) / max(1.0, -self.evy)))

        def clearance(side):
            room = self._room(side)
            closest = float("inf")
            for k in range(1, 11):
                t = time * k / 10
                dx = self.dx + self.evx * t - side * min(room, self.cfg.run * t)
                dy = self.dy + self.evy * t
                closest = min(closest, dx * dx + 0.65 * dy * dy)
            return closest

        return max((self.away, self.toward), key=clearance)

    def _air(self):
        strike = ""
        if self.phase == "dive":
            if not self.escape:
                self.escape = self._escape_side()
            side = self.escape
            why = "dive-exit"
        elif self.phase == "aim":
            side = self.away if self.d < 2.9 else 0
            if self._room(self.away) < 1.0 and self.dy > 3:
                side = self.toward
            why = "dive-ready"
        else:
            # 普通跳落地时留出身位，头顶经过时上劈，避免跟跳相撞。
            predicted = self.dx + self.evx * 0.14
            if abs(predicted) < 2.1 and self.evy < 1:
                side = -_sign(predicted) or self.away
                if self._room(side) < 0.35:
                    side = -side
            elif abs(predicted) > 4.2 and self.evy < -2:
                side = _sign(predicted)
            else:
                side = 0
            why = "leap"
        if 1.25 <= self.dy <= 3.1 and abs(self.dx + (self.evx - self.vx) * 0.04) < 1.14:
            strike = "ua"
        return self._press(why, side, strike)

    def _fight(self):
        if self.cross and not self.ground:
            if not self.landing:
                self.landing = self.cross if self.d < .65 else self.away
            side = self.landing if self.dx * self.landing > -2.10 else 0
            if side == self.cross and self.dy > -1.25 and self.vy > 0:
                side = 0
            return self._press("cross", side, self._pogo(self.dx, self.dy, self.evx))
        if not self.ground:
            return self._press("land", self.away if self.d < 1.6 else 0,
                               self._pogo(self.dx, self.dy, self.evx))

        closing = self.dx * self.evx < 0 and abs(self.evx) > 5.0
        wall = self._room(self.away) < 0.35
        if self.phase == "stun" and self.d < 1.65 and not wall:
            return self._press("stun-space", self.away)
        if self.phase == "normal" and ((closing and self.d < 3.15) or (wall and self.d < 3.0)):
            if self._jump(11, self.toward):
                self.landing = self.toward
            return self._press("jump-over", self.toward if self.dy < -1.25 else 0)
        if self._spell() and (self.phase in ("stun", "recover") or self.d >= 3.7):
            return self._fire()
        # 面向错误时多退一步，避免在贴身阈值两侧来回转身。
        min_gap = 1.55 if self.face == self.toward else 1.95
        if self.d < min_gap and not wall:
            return self._press("separate", self.away)
        if self.d <= self.cfg.nail_reach and abs(self.dy) <= 1.35 and self.tick >= self.next_a:
            if self.face != self.toward:
                return self._press("face-nail", self.toward)
            return self._press("nail", strike="a")
        if self.d > self.cfg.nail_reach and (self.d > 3.0 or self.tick >= self.next_a - 4):
            if self._room(self.toward) < 0.15:
                return self._press("unstick", self.away)
            return self._press("close", self.toward)
        if self.phase == "normal" and self.d < 2.8 and not wall:
            return self._press("backstep", self.away)
        return self._press("wait")
