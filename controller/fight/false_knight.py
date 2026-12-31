"""初代假骑士。每次 step 对应一个普通手柄采样周期，只返回该周期应按住的键。

同一场战斗复用实例，切换房间后调用 reset()。输入来自可见精灵的中心和完整
宽高，所有数值皆为 Unity 世界单位。此模块不接触游戏、输入设备、文件或时钟。
"""

from dataclasses import dataclass
from math import isfinite, sqrt


@dataclass(frozen=True, slots=True)
class Tuning:
    dt: float = .030
    masks: int = 5
    speed: float = 8.3
    nail_interval: float = .45  # 初始骨钉冷却 0.41s，留输入和停顿余量
    nail_gap: float = 1.48      # 距估算身体边缘，近战和投射物阈值需实战标定
    contact_gap: float = .94
    body_radius: float = 2.30   # 对应 Idle 外框原宽约 9.57 的可见体型
    mace_range: float = 7.20
    wave_speed: float = 14.0    # 只在传感器第一帧没有速度时使用
    wave_lead: float = .21
    jump_hold: float = .21
    focus_limit: float = 1.47  # 首次聚集约 1.141s，收到血量变化即松开
    barrel_gravity: float = 29.0
    left: float | None = None   # 可选，角色中心能到达的最左/右位置
    right: float | None = None


def _key(v):
    return "".join(c for c in str(v or "").casefold() if c.isalnum()).removesuffix("clone")


def _num(v, default=0.0):
    try:
        n = float(v)
        return n if isfinite(n) else default
    except (TypeError, ValueError):
        return default


def _sign(v):
    return (v > 0) - (v < 0)


def _move(direction):
    return "r" if direction > 0 else "l" if direction < 0 else ""


@dataclass(frozen=True, slots=True)
class _Sprite:
    name: str
    kind: str
    anim: str
    x: float
    y: float
    vx: float
    vy: float
    w: float
    h: float
    face: int

    @classmethod
    def read(cls, obj):
        return cls(*(_key(obj.get(k)) for k in ("name", "kind", "anim")),
                   *(_num(obj.get(k)) for k in ("x", "y", "vx", "vy", "w", "h")),
                   _sign(_num(obj.get("face"))))

    @property
    def role(self):
        n, a, k = self.name, self.anim, self.kind
        if n in {"staffhead", "deathhead", "maceheadbug"} or a.startswith("mace"):
            return ""
        if "shockwave" in n or k in {"wave", "shockwave"} or n == "wave":
            return "wave"
        if "barrel" in n or k in {"barrel", "rock", "debris"} or n in {"rock", "debris"}:
            return "barrel"
        if a in {"headidle", "headhit"} or n in {"head", "fkhead", "falseknighthead", "maggot"} or k == "head":
            return "head"
        if n in {"falseknight", "falseknightnew", "fk", "fkarmour", "假骑士", "假騎士"} or k in {"fk", "falseknight"}:
            return "body"
        return ""


# 本机原版 tk2d 可见动作名。收招、起身不与主动攻击、露头混用。
_OPEN = {"stunopen", "stunopened", "stunhit", "stunned", "stagger", "staggered", "stun"}
_ROLL = {"stunroll", "stunrollend", "deathland"}
_EXIT = {"stunrecover", "getup"}
_ANTIC = {"attackantic", "slamantic", "windup"}
_SLAM = {"attack", "slam"}
_RECOVER = {"attackrecover", "recover"}
_DEAD = {"deathspaz", "headspaz", "deathhead1", "deathhead2", "body", "dead"}


class FalseKnight:
    """默认 30ms。reason 说明本次输出，phase 为当前判断的战斗阶段。"""

    def __init__(self, tuning: Tuning | None = None):
        self.cfg = tuning or Tuning()
        if self.cfg.dt <= 0 or self.cfg.barrel_gravity <= 0 or self.cfg.wave_speed <= 0:
            raise ValueError("dt, barrel_gravity and wave_speed must be positive")
        self.reset()

    def reset(self):
        self.tick = 0
        self.phase = self.reason = "idle"
        self._phase_start = self._anim_start = 0.0
        self._anim = ""
        self._last_attack = self._jump = self._hurt = self._rage = -100.0
        self._hold = ""
        self._focus_hp = self._last_hp = None
        self._focus_start = 0.0
        self._tried_focus = False
        self._body_x = self._last_x = None
        self._face = self._cross = self._walk = 0
        self._blocked_time = 0.0
        self._scale = 1.0
        self._last_seen = -100.0

    def _out(self, keys, why):
        self.reason = why
        if "b" not in keys:
            self._focus_hp = None
        if "a" not in keys:
            self._hold = ""
        direction = int("r" in keys) - int("l" in keys)
        if direction != self._walk:
            self._blocked_time = 0.0
        self._walk = direction
        self._last_x = self.x
        return keys

    def _room(self, direction):
        if direction == self._walk and self._blocked_time >= .15:
            return 0.0
        wall = self.cfg.right if direction > 0 else self.cfg.left
        return max(0.0, (wall - self.x) * direction) if wall is not None else 100.0

    def _body(self, body):
        """移除可见精灵在抡锤时的大幅左右偏移，保持静止动作中的躯干位置。"""
        a = body.anim
        if a in {"idle", "jump", "jumpantic", "land", "attackantic"} and body.w > 0:
            nominal = {"idle": 9.57, "jump": 9.34, "attackantic": 8.5}.get(a, 9.1)
            self._scale = max(.56, min(1.30, body.w / nominal))
        if a.startswith("jumpattack") and body.w>11: self._scale=1.295
        s = self._scale
        near = _sign(self.x - body.x) or self._face or 1
        if body.face:
            self._face = body.face
        elif not self._face or a in {"idle", "turn", "runantic", "attackantic", "jumpantic"}:
            self._face = near
        # 本机原版原尺度 Idle 向后约 0.9，蓄力向后约 2.3，锤落向前约 2.25。
        offset = {"idle": -.9, "jump": -1.97, "jumpantic": -.52, "land": -.52,
                  "jumpattackup": -3.21 if body.w>11 else -2.55, "jumpattackhit1": .0,
                  "run": -1.0, "runantic": -1.0}.get(a, 0.)
        if a in _ANTIC:
            offset = -2.3
        elif a in _SLAM:
            offset = 2.25 if body.h < 8.7 * s else .18
        bx = body.x - offset * s * self._face if body.w >= 5 else body.x
        if self._body_x is not None and self.t - self._last_seen <= .12:
            if a in _SLAM | _RECOVER | _ANTIC | {"rage", "turn"} and abs(body.vx) < 1:
                if abs(self._body_x - bx) < 4.8 * s:
                    bx = self._body_x
        self._body_x, self._last_seen = bx, self.t
        return bx

    def _phase(self, phase):
        if self.phase != phase:
            self._phase_start = self.t
            self._tried_focus = False
            self._focus_hp = None
            if phase != "leap":
                self._cross = 0
            self.phase = phase

    def _focus(self):
        if not self.ground or self.hp >= self.max_hp or self.t - self._hurt < .40:
            return False
        if self._focus_hp is not None:
            # 聚集过程中魂量会逐渐降至零，只用血量、威胁和时间判断是否结束。
            return self.hp == self._focus_hp and self.t - self._focus_start < self.cfg.focus_limit
        if (self._tried_focus or self.mp < 33 or self.t - self._last_attack < .39
                or self.t - (self._anim_start if self._anim=="stunrollend" else self._phase_start) > 1.15 or abs(self.vx) > 1.0):
            return False
        self._focus_hp = self.hp
        self._focus_start = self.t
        self._tried_focus = True
        return True

    def _strike(self, aim, why):
        gap = self.t - self._last_attack
        if self._hold and gap < .06 - 1e-6:
            return self._out(self._hold, why)
        if gap + 1e-6 >= self.cfg.nail_interval:
            self._last_attack = self.t
            self._hold = aim + "a"
            return self._out(self._hold, why)
        return self._out("", "nail_cooldown")

    def _duel(self, target_x, radius, head=False):
        dx = target_x - self.x
        direction = _sign(dx) or self.face
        gap = abs(dx) - radius
        if not head and gap < self.cfg.contact_gap:
            return self._out(_move(-direction), "clear_body")
        if gap > self.cfg.nail_gap:
            return self._out(_move(direction), "approach_head" if head else "approach")
        if self.face != direction:
            return self._out(_move(direction), "turn")
        return self._strike("", "nail_head" if head else "nail")

    def _wave_eta(self, wave):
        dx = wave.x - self.x
        if abs(wave.vx) > .5 and dx * wave.vx > 0:
            return 100.0
        if abs(wave.y - self.y) > max(2.0, wave.h * .5 + .85):
            return 100.0
        speed = abs(wave.vx) if abs(wave.vx) > .5 else self.cfg.wave_speed
        # 退到墙角时会突然停下，不把持续后撤计入可用时间。
        closing = speed + max(0.0, self.vx * _sign(dx))
        return max(0.0, abs(dx) - min(1.25, .5 * wave.w) - .40) / closing

    def _barrels(self, objects, ascent=0.0):
        impacts = []
        for b in objects:
            height = b.y - self.y
            if b.vy > 1 or height < -.85:
                continue
            radius = min(1., max(.36, .5 * b.w))
            fall = max(0., height - .75 - min(1., .5 * b.h))
            g = self.cfg.barrel_gravity
            speed = b.vy - ascent
            eta = (speed + sqrt(speed ** 2 + 2 * g * fall)) / g
            if eta <= .75:
                impacts.append((eta, b.x + b.vx * eta - self.x, radius + .55, height))
        return sorted(impacts)

    def _barrel_lane(self, impacts, away, clearance):
        danger = next((it for it in impacts if it[0] <= .32 and
                       abs(it[1] - self.vx * min(.12, it[0])) < it[2] + .15), None)
        if danger is None:
            return None
        _, dx, radius, height = danger
        def score(d):
            room = self._room(d)
            if d == -away:
                room = min(room, max(0., clearance))
            gap = min(abs(offset - d * min(room, self.cfg.speed * min(.25, t))) - rad
                      for t, offset, rad, _ in impacts if t <= .4)
            return gap + (.04 if d == away else 0.)
        best = max((-1, 1), key=score)
        hit = score(best) < 0 and abs(dx) < radius and .3 <= height <= 2.85
        if best == -away and clearance < .35:
            best = away
        return best, hit

    def _leap(self, body, dx, radius):
        toward = _sign(dx) or -self._face
        gap_y = body.y - .5 * body.h - self.y
        # 仅在底部确已越过头顶、对方正冲来且有穿出空间时跑到身后。
        if (not self._cross and gap_y > 1.4 and body.vy >= -2
                and body.vx * toward < -2 and self.ground and self._room(toward) > radius + 1
                and abs(dx) + radius + 1.1 < (.47 if body.vy > 3 else .34)
                * (self.cfg.speed + abs(body.vx))):
            self._cross = toward
        if self._cross:
            if (body.vy < -2 and gap_y < 1.2 and dx * self._cross > radius + .9):
                # 横向进度不足，仍在身体外侧，不能朝已经落下的盔甲继续走。
                self._cross = 0
                return self._out(_move(-toward), "abort_cross")
            if -dx * self._cross < radius + 1.45:
                return self._out(_move(self._cross), "run_under")
            return self._out("", "behind")
        separation = abs(dx)
        # A plain jump does not need the hammer-slam clearance.
        if body.anim=="jump" and body.vx*toward>2 and self.ground:
            if separation>10.5:
                return self._out(_move(toward),"follow_jump")
            if separation>radius+1.4:
                return self._out("","keep_jump_lane")
        if body.anim=="jumpantic" and separation > 4.15 and self.ground:
            if separation<4.5 and self.face==toward:
                return self._strike("","nail_antic")
            return self._out("","watch_takeoff")
        if body.anim=="jump" and body.vy < -5 and abs(body.vx)<9.5 and self.ground and separation > radius+3.5:
            return self._out(_move(toward),"follow_landing")
        if body.anim in ("jumpattackhit2","jumpattackhit3") and separation > self.mace+1.5:
            return self._out(_move(toward),"after_impact")
        if separation < self.mace + (1.38 if body.anim.startswith("jumpattack") else 0) + max(0., -body.vx * toward * .18):
            return self._out(_move(-toward), "evade_leap")
        return self._out("", "wait_land")

    def step(self, s: dict) -> str:
        self.tick += 1
        self.t = self.tick * self.cfg.dt
        if (not isinstance(s, dict) or s.get("paused") or _num(s.get("hp")) <= 0
                or any(_num(s.get(k), None) is None for k in ("x", "y"))):
            self.reset()
            return ""
        self.x, self.y = _num(s["x"]), _num(s["y"])
        self.vx, self.vy = _num(s.get("vx")), _num(s.get("vy"))
        self.face = _sign(_num(s.get("face"))) or 1
        self.ground = bool(s.get("ground"))
        self.hp, self.mp = _num(s["hp"]), _num(s.get("mp"))
        self.max_hp = _num(s.get("max_hp", s.get("maxHp", s.get("maxhp"))), self.cfg.masks)
        if self._last_hp is not None and self.hp < self._last_hp:
            self._hurt = self.t
        self._last_hp = self.hp
        if self._walk and self.ground and self._last_x is not None and abs(self.x - self._last_x) < .025:
            self._blocked_time += self.cfg.dt
        else:
            self._blocked_time = 0.
        groups = {"body": [], "head": [], "wave": [], "barrel": []}
        for entry in s.get("enemies") or ():
            if not isinstance(entry, dict) or any(_num(entry.get(k), None) is None for k in ("x", "y")):
                continue
            sprite = _Sprite.read(entry)
            role = sprite.role
            if role:
                groups[role].append(sprite)
        body = max(groups["body"], key=lambda b: (bool(b.anim), b.w * b.h), default=None)
        head = min(groups["head"], key=lambda b: abs(b.x - self.x), default=None)
        a = body.anim if body else ""
        if a != self._anim:
            self._anim_start, self._anim = self.t, a
        bx = self._body(body) if body else (head.x if head else self.x)
        dx = bx - self.x
        away = -_sign(dx) or self._face or 1
        radius = self.cfg.body_radius * self._scale
        self.mace = self.cfg.mace_range * self._scale + .78
        if a=="blank" and body and abs(body.vx)<.5 and abs(body.vy)<1 and body.y-self.y>3.2:
            a="rage"
        if a == "rage":
            self._rage = self.t
        if a in _DEAD or (head and head.anim in _DEAD):
            self._phase("done")
            return self._out("", "done")
        if a in _EXIT or a in _ANTIC | _SLAM or a in {"run", "runantic"}:
            self._phase("windup")
        elif a == "rage" or (self.t - self._rage < .21 and a in {"idle", "turn", ""} and body):
            self._phase("rage")
        elif (a == "deathfall" or (body and body.y < self.y - 4 and a in _OPEN | _ROLL)
              or (head and head.y < self.y - 3.5)):
            self._phase("drop")
        elif a.startswith(("jump", "leap")):
            self._phase("leap")
        elif head or a in _OPEN:
            self._phase("open")
        elif a in _ROLL:
            self._phase("roll")
        elif body and abs(body.vy) > 2.5:
            self._phase("leap")
        else:
            self._phase("duel" if body else "missing")

        eta = min((self._wave_eta(w) for w in groups["wave"]), default=100.)
        # 可见近距离砸地末段预跳，远距等波靠近。跳砸和狂暴不套用此规则。
        near_slam = (a in _SLAM and .10 <= self.t - self._anim_start < .24
                     and self.mace - 1.3 <= abs(dx) <= self.mace + 1.8)
        if self.ground and self.t - self._jump > .48 and (eta <= self.cfg.wave_lead or near_slam):
            self._jump = self.t
        jumping = self.t - self._jump < self.cfg.jump_hold - 1e-6
        impacts = self._barrels(groups["barrel"], max(13. if jumping else 0., self.vy))
        limit = self.mace if self.phase in {"windup", "rage"} else radius + self.cfg.contact_gap
        lane = self._barrel_lane(impacts, away, abs(dx) - limit if body else 100.)
        if jumping:
            direction = lane[0] if lane else 0
            if body and abs(dx) < self.mace and self.phase == "windup":
                direction = away
            return self._out(_move(direction) + "j", "jump_wave")
        if lane:
            direction, hit = lane
            if hit and (self.t - self._last_attack >= self.cfg.nail_interval or self._hold == "ua"):
                return self._strike("u", "deflect_barrel")
            return self._out(_move(direction), "dodge_barrel")
        if self.phase == "missing":
            return self._out("", "no_target")
        if self.phase == "drop":
            return self._out(_move(_sign(dx)) if abs(dx) > .55 else "", "follow_drop")
        if self.phase == "leap":
            return self._leap(body, dx, radius)
        if self.phase == "windup":
            if abs(dx)>self.mace+1.68 and eta>.35:
                return self._out(_move(-away), "close_after_windup")
            return self._out(_move(away) if abs(dx) < self.mace + .7 else "", "out_of_mace")
        if self.phase == "rage" and abs(dx) < self.mace + 1.55:
            return self._out(_move(away), "rage_retreat")
        if self.phase in {"rage", "open"}:
            safe = eta > 1.35 and not any(abs(x) < r + .3 for _, x, r, _ in impacts)
            if safe and self._focus():
                return self._out("b", "focus")
            if self.phase == "rage":
                return self._out("", "wait_rage")
            if head:
                hdx = head.x - self.x
                if head.y > self.y + 1.55:
                    if abs(hdx) > 1.1:
                        return self._out(_move(_sign(hdx)), "under_head")
                    return self._strike("u", "high_head")
                return self._duel(head.x, min(.9, max(.5, head.w * .38)), True)
            # 单帧露头动画可先于独立 Head 出现。只沿当前侧靠近，不猜另一侧位置。
            return self._duel(bx + away * 2.0 * self._scale, .6, True)
        if self.phase == "roll":
            if a=="stunrollend" and eta>1.35 and not impacts and self._focus():
                return self._out("b","focus_on_roll")
            return self._out(_move(-away) if abs(dx) > radius + 2.6 else "", "wait_open")
        if not a:
            return self._out(_move(away) if abs(dx) < self.mace else "", "unknown_clip")
        return self._duel(bx, radius)
