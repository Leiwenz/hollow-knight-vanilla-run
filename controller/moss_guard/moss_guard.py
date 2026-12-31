"""Greenpath input policy. No I/O. Call step(Pad observation) every 25 ms.

Optional bounds are the safe left/right *hero centre* positions on one platform.
An empty result is also a valid decision while active (wait, release, or recover).
"""
from dataclasses import dataclass
from math import isfinite
import re


_TYPES = {
    "mossknight": "knight", "mossknightb": "knight", "mossknightc": "knight",
    "mossmanrunner": "runner", "mosskin": "runner",
    "mossmanshaker": "shaker", "volatilemosskin": "shaker",
    "mosswalker": "walker", "mosscrawler": "walker", "mosscreep": "walker",
    "mosscharger": "charger", "grassball": "thorn",
    "corpsemossmanshaker": "corpse", "gasattack": "gas",
    "gashitbox": "gas", "sporecloud": "gas",
}
_SLASH = {"slash", "slash quick", "slash 2", "unshield front", "unshield top"}
_EXPOSED = {"stun", "get up", "turnrun", "run"}


def _num(value):
    return isinstance(value, (int, float)) and isfinite(value)


def _dir(dx):
    return 1 if dx > 0 else -1


@dataclass(frozen=True)
class _Seen:
    kind: str
    anim: str
    x: float
    y: float
    vx: float
    vy: float
    h: float


def _observe(data):
    for e in data or ():
        if not isinstance(e, dict) or not _num(e.get("x")) or not _num(e.get("y")):
            continue
        name = re.sub(r"[_\s]+", "", str(e.get("name", "")).casefold())
        name = re.sub(r"(?:\d+|\(\d+\)|\(clone\))+$", "", name)
        kind = _TYPES.get(name)
        if not kind or (kind not in ("thorn", "gas", "corpse") and e.get("kind", "enemy") != "enemy"):
            continue
        anim = str(e.get("anim", "")).strip().casefold()
        if anim.startswith("death"):
            if kind == "shaker":
                kind = "corpse"
            elif kind not in ("gas", "corpse"):
                continue
        vx, vy, h = (e.get(k) if _num(e.get(k)) else 0 for k in ("vx", "vy", "h"))
        yield _Seen(kind, anim, e["x"], e["y"], vx, vy, min(h, 4.0))


class MossKnight:
    """Ordinary inputs only. Use a fresh instance per platform when supplying bounds."""

    def __init__(self, bounds=None):
        if bounds is not None and (len(bounds) != 2 or not all(map(_num, bounds))
                                   or not bounds[0] < bounds[1]):
            raise ValueError("bounds must be a finite increasing pair")
        self.bounds = bounds
        self.reset()

    def reset(self):
        self.active = False
        self.scene = ""
        self.now = self.ready = self.jump_to = self.gas_to = self.shell_to = -1.0
        self.shaker = self.corpse = self.home = self.floor = self.duel = None
        self.air = self.repeat = ""
        self.landing = 0
        self.gas_x = self.gas_y = 0.0

    def step(self, s):
        scene = str(s.get("scene", "")).strip().casefold()
        # Absolute veto. Never carry held buttons, spells or combat state into Zote's room.
        if not scene.startswith("fungus1_") or "fungus1_20" in scene:
            self.reset()
            return ""
        t = s.get("now")
        if not _num(t):
            t = max(0.0, self.now + .025)
        if self.scene != scene or t < self.now:
            self.reset()
        self.scene = scene
        if (not s.get("control", True) or any(s.get(k) for k in
                ("dead", "transition", "paused", "bench")) or (s.get("hp", 1) or 0) <= 0
                or not all(_num(s.get(k)) for k in ("x", "y"))):
            self.active = False
            self.jump_to = -1.0
            self.air = self.repeat = ""
            self.home = self.floor = self.duel = None
            return ""
        if t == self.now:
            # One missed refresh may occur at 40 Hz. Maintain jump pressure once,
            # never replay an attack, and release completely on a stale feed.
            keys, self.repeat = self.repeat, ""
            return keys
        self.now = t
        keys = self._choose(s, t)
        self.repeat = "j" if "j" in keys else ""
        return keys

    def _choose(self, s, t):
        self.x, self.y = s["x"], s["y"]
        self.ground = bool(s.get("ground"))
        self.vy = s.get("vy") or 0.0
        self.face = s.get("face", 0)
        self.free = t >= self.ready and not s.get("attacking")
        self.can_cast = (s.get("spells") or 0) >= 1 and (s.get("mp") or 0) >= (
            66 if s.get("hp", 5) <= 2 else 33)
        if self.ground:
            self.floor = self.y
            if t >= self.jump_to:
                self.air = ""
                self.landing = 0
        if self.home is None:
            self.home = self.x
        # The visible sprite is not its collider. Use a broad same-floor filter.
        base = self.floor if self.floor is not None else self.y
        seen = tuple(_observe(s.get("enemies")))
        near = [e for e in seen if e.kind != "thorn" and abs(e.y - base) <= 1.8
                and abs(e.x - self.x) <= (9 if e.kind in ("knight", "charger") else 6.5)]
        self._track_gas(near, base)
        foes = [e for e in near if e.kind not in ("gas", "corpse")]
        shots = [e for e in seen if e.kind == "thorn" and self._incoming(e)]
        self.active = bool(foes or shots or t < self.gas_to or t < self.jump_to)
        if not self.active:
            self.home = self.floor = self.duel = None
            self.air = ""
            return ""
        if t < self.gas_to and abs(base - self.gas_y) < 2 and abs(self.gas_x - self.x) < 4.3:
            return self._escape(_dir(self.gas_x - self.x))
        if shots:
            return self._parry(min(shots, key=lambda e: abs(e.x - self.x) / max(1, abs(e.vx))))
        if not foes or self.now < self.gas_to:
            return self._held()
        enemy = min(foes, key=lambda e: abs(e.x - self.x) -
                    (2 if e.anim in _SLASH or e.anim in ("attack lunge", "charge") else 0))
        dx = enemy.x - self.x
        side, dist = _dir(dx), abs(dx)
        if (self.ground and enemy.kind == "knight" and not self.bounds and self.duel is None
                and not enemy.anim.startswith("dormant") and enemy.anim != "lake idle"):
            # Fallback for a single duel on level ground. This is a limit on travel,
            # not a platform measurement. Use explicit bounds if there is an edge.
            self.duel = min(self.x, enemy.x) - 1.9, max(self.x, enemy.x) + 1.9
        if not self.ground:
            return self._airborne(enemy, side, dist)
        if t < self.jump_to:
            return self._held()
        if enemy.kind == "knight":
            return self._knight(enemy, side, dist)
        return self._small(enemy, side, dist)

    def _limits(self):
        return self.bounds or self.duel or (self.home - 2.5, self.home + 2.5)

    def _move(self, side):
        left, right = self._limits()
        if side == 1 and self.x + .4 < right:
            return "r"
        if side == -1 and self.x - .4 > left:
            return "l"
        return ""

    def _held(self):
        return "j" if self.now < self.jump_to else ""

    def _jump(self, purpose):
        if self.ground and self.now >= self.jump_to:
            self.air = purpose
            self.landing = 0
            self.jump_to = self.now + .255
        return self._held()

    def _escape(self, side):
        key = self._move(-side)
        return key + (self._held() if key else self._jump("avoid"))

    def _strike(self, side=0, key="a"):
        if not self.free:
            return self._held()
        if side and self.face != side:
            return self._move(side) + self._held()
        self.ready = self.now + (.55 if key == "f" else .425)
        return self._held() + key

    def _spell(self, side):
        left, right = self._limits()
        if (self.x - left if side > 0 else right - self.x) < .9:
            return self._move(side)
        return self._strike(side, "f")

    def _track_gas(self, near, base):
        # A volatile corpse may stop producing observations before its last cloud.
        shakers = [e for e in near if e.kind == "shaker"]
        if self.shaker is not None and not shakers:
            self.gas_x, self.gas_y = self.shaker
            self.gas_to = self.now + 1.6
        self.shaker = (min(shakers, key=lambda e: abs(e.x - self.x)).x, base) if shakers else None
        corpse = min((e for e in near if e.kind == "corpse"),
                     key=lambda e: abs(e.x - self.x), default=None)
        if corpse and (self.corpse is None or abs(corpse.x - self.corpse) > .2):
            self.gas_x, self.gas_y = corpse.x, base
            self.gas_to = self.now + 1.6
            self.corpse = corpse.x
        if not corpse:
            self.corpse = None
        danger = [e for e in near if e.kind == "gas" or
                  (e.kind == "shaker" and e.anim in ("attack", "attack end", "shake"))]
        if danger:
            self.gas_x = min(danger, key=lambda e: abs(e.x - self.x)).x
            self.gas_y = base
            self.gas_to = max(self.gas_to, self.now + 1.1)

    def _incoming(self, e):
        dx, dy = e.x - self.x, e.y - self.y
        if dx * e.vx > 0 and abs(dx) > .9:
            return False
        dt = min(.3, abs(dx) / max(.5, abs(e.vx)))
        return abs(dx) <= 1.5 + .3 * abs(e.vx) and -1.4 < dy + e.vy * dt < 3.3

    def _parry(self, e):
        dx, dy = e.x - self.x, e.y - self.y
        side = _dir(dx)
        if self.free and abs(dx) < 1.2 and 1.1 <= dy <= 3.1:
            return self._strike(key="ua")
        if self.free and -.9 < dy + .055 * e.vy < 1.35 and abs(dx) <= 2.45 + .07 * abs(e.vx):
            if self.face == side or abs(dx) > 1.35:
                return self._strike(side)
        if abs(dx) <= 1.35 + .16 * abs(e.vx):
            if dy > 1.4:
                return self._escape(side)
            return self._jump("avoid")
        return self._move(side) if self.face != side and self.ground else self._held()

    def _knight(self, e, side, dist):
        if e.anim.startswith("dormant") or e.anim == "lake idle":
            return self._move(side) if dist > 3.25 else ""
        if e.anim in _SLASH:
            return self._jump("knight") if dist <= 5.8 else ""
        if e.anim == "evade":
            return ""  # A disengage can immediately chain into a second attack.
        if e.anim in ("slash end", "shoot end", "shoot", "wake") and dist <= 2.9 and self.free:
            return self._strike(side)
        if dist < 2.4:
            return self._move(-side) or self._jump("knight")
        if self.can_cast and dist >= 3.8 and e.anim != "wake":
            return self._spell(side)
        if e.anim == "shoot" or (self.can_cast and dist < 3.8):
            return self._move(-side)
        if dist > 3.25 and self.free:
            return self._move(side)
        # Bait a swing instead of repeatedly bouncing the nail off the shield.
        return ""

    def _small(self, e, side, dist):
        closing = max(0, -e.vx * side)
        if e.kind == "runner" and e.anim == "attack anticipate" and closing <= 5:
            return self._move(-side) if dist < 3.6 else ""
        if e.kind == "runner" and (e.anim == "attack lunge" or closing > 5):
            if e.vx * side > .5 and dist > .9:
                return ""
            return self._jump("runner") if dist < max(4.3, .27 * closing + 1) else ""
        if e.kind == "charger":
            if e.anim in ("escape", "disappear"):
                return ""
            if e.anim in _EXPOSED:
                if self.can_cast and dist > 2.5:
                    return self._spell(side)
                return self._strike(side) if dist <= 2.5 else ""
            if dist <= 2.65 + min(1.4, .08 * closing):
                if self.now < self.shell_to and dist > max(1.7, 1. + .065 * closing):
                    return ""  # Let the first nail contact strip the leaves.
                if self.free and (self.face == side or dist > 2):
                    if self.face == side:
                        self.shell_to = self.now + .11
                    return self._strike(side)
                return self._jump("avoid")
            return self._move(side) if self.face != side else ""
        if e.kind == "shaker" and self.can_cast and dist >= 3.8:
            return self._spell(side)
        if dist <= 2.55 and self.free:
            return self._strike(side)
        if (e.kind == "shaker" and not self.free) or dist < 2.05:
            return self._escape(side)
        return self._move(side) if self.free and dist > 2.55 else ""

    def _airborne(self, e, side, dist):
        held = self._held()
        if self.air not in ("knight", "runner") or self.floor is None:
            return held
        above = self.y - e.y
        if self.air == "runner":
            # The runner continues through a nail hit. Let it pass underneath.
            if self.free and dist < 1.25 and 1.6 <= above <= 2.1 + .5 * e.h:
                return self._strike(key="da")
            return held
        if self.landing:
            # Keep the chosen landing side through the whole descent. A newly
            # ready nail is not a reason to steer back into the second swing.
            if above < 1.4 and self.landing == side:
                self.landing = -side
            return (self._move(self.landing) if self.landing == side or dist < 4.5 else "") + held
        if self.y - self.floor < 2.25 and self.vy > 0:
            return held
        if e.anim.startswith("shield") or self.vy < 0 and above < 1.15:
            return self._move(-side) + held
        if self.free and dist < 1.35 and 1.15 <= above <= 2.1 + .5 * e.h:
            left, right = self._limits()
            space = right - e.x if side == 1 else e.x - left
            room = space >= 4.3 or space + 1.0 >= right - left - space
            self.landing = side if room and above > 2.4 and self.vy > -6 else -side
            return self._move(self.landing) + self._strike(key="da")
        if (not self.free and dist < 1.35) or self.vy < 0 and above < 2.2:
            return self._move(-side) + held
        if dist > .8 and self.y - self.floor >= 2.25:
            return self._move(side) + held
        return held
