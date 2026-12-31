"""One Field per route. Call step once per 25 ms controller tick."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class FieldConfig:
    # Initial estimates in world units from the hero to a visible sprite.
    reach: float = 2.05
    vertical_reach: float = 2.30
    side_band: float = 0.78
    vertical_band: float = 0.78
    lookahead: float = 0.065
    retreat_at: float = 1.10
    brake_at: float = 1.70
    max_sprite: float = 4.25
    attack_ticks: int = 2
    cooldown_ticks: int = 18
    retreat_ticks: int = 3
    guard_ticks: int = 80

    def __post_init__(self):
        if not 1 <= self.attack_ticks < self.cooldown_ticks:
            raise ValueError("An attack needs at least one release tick")
        if min(self.retreat_ticks, self.guard_ticks) < 0:
            raise ValueError("Negative timer")


def _protected(obj):
    name = "".join(c for c in str(obj.get("name", "")).casefold() if c.isalnum())
    return (any(word in name for word in ("zote", "左特", "反击蝇王", "反击蝇之王",
                                          "反擊蠅王", "反擊蠅之王"))
            or (any(word in name for word in ("buzzer", "fly", "flies"))
                and any(word in name for word in ("king", "giant", "big"))))


def _axis(intent):
    return int("r" in intent) - int("l" in intent)


def _steer(intent, side):
    return ("r" if side > 0 else "l" if side < 0 else "") + intent.replace("l", "").replace("r", "")


@dataclass(frozen=True)
class _View:
    x: float
    y: float
    px: float
    py: float
    w: float
    h: float
    attackable: bool
    protected: bool

    @property
    def side(self):
        return 1 if self.x > 0 else -1

    @property
    def gap(self):
        return abs(self.px) - self.w

    @property
    def height(self):
        return abs(self.py) - self.h


def _view(hero, obj, cfg):
    """Sprite margins limit the effect of transparent space in animated frames."""
    try:
        x, y = float(obj["x"]) - hero[0], float(obj["y"]) - hero[1]
        vx, vy = float(obj.get("vx", 0)) - hero[2], float(obj.get("vy", 0)) - hero[3]
        w, h = float(obj["w"]), float(obj["h"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not all(map(isfinite, (x, y, vx, vy, w, h))) or min(w, h) <= 0:
        return None
    px = x + max(-1.10, min(1.10, vx * cfg.lookahead))
    py = y + max(-1.35, min(1.35, vy * cfg.lookahead))
    kind = str(obj.get("kind", "enemy")).casefold()
    anim = str(obj.get("anim", "")).casefold()
    protected = _protected(obj)
    active = (not protected and kind in ("enemy", "ground", "flying", "fly", "air")
              and max(w, h) <= cfg.max_sprite
              and not anim.startswith(("death", "dead", "die", "corpse")))
    if active:
        w, h = min(1.05, w * 0.37), min(1.05, h * 0.37)
    else:
        w, h = w / 2, h / 2
    return _View(x, y, px, py, w, h, active, protected)


class Field:
    """Blend visible close-range threats into the navigation input."""

    def __init__(self, config=None):
        self.config = config or FieldConfig()
        self.reset()

    def reset(self):
        """Call at a route restart, never between ordinary controller ticks."""
        self._cooldown = self._hold = self._retreat = self._guard = 0
        self._aim = ""
        self._turn = 0
        self.action = "pass"

    def _transit(self, intent, views):
        # This overrides even explicit attacks and cancels a previously held swing.
        self._hold = self._turn = self._retreat = 0
        self.action = "protect"
        move = "".join(c for c in intent if c in "lrudj")
        for e in views:
            if not e.protected:
                continue
            if e.py > 0 and e.gap < 3.5:
                move = move.replace("j", "")
            if e.side == _axis(move) and e.gap <= 1.40 and e.height <= 1.30:
                move = _steer(move, 0)
        return move

    def _choose(self, e, direction, ground, vy):
        cfg = self.config
        if not e.attackable:
            return None
        # Ignore a trailing enemy that navigation is already leaving behind.
        if direction == -e.side and abs(e.px) >= abs(e.x) and e.gap > 0.40:
            return None
        ahead = int(direction == e.side)
        # A fast fall can put the target beside the hero by the time the
        # swing lands. Retain the current vertical axis while still above it.
        vertical_offset = max(abs(e.py), abs(e.y) if e.y * e.py > 0 else 0.0)
        if (e.gap <= cfg.vertical_band and e.height <= cfg.vertical_reach
                and vertical_offset >= max(1.03, abs(e.px) * 0.92)):
            if e.py > 0:
                aim = "u"
            elif not ground and vy <= 1.0:
                aim = "d"
            else:
                return None
        elif e.height <= cfg.side_band and e.gap <= cfg.reach and e.x * e.px > 0:
            aim = "r" if e.side > 0 else "l"
        else:
            return None
        # Prefer imminent contact, then the intended direction. Never chase.
        score = max(0.0, e.gap) + max(0.0, e.height) - ahead * 0.35
        return score, aim

    def _recover(self, intent, views):
        cfg = self.config
        direction = _axis(intent)
        front = [e for e in views if e.attackable and e.height <= cfg.side_band
                 and e.gap <= cfg.brake_at and direction != -e.side]
        if not front:
            return intent
        threat = min(front, key=lambda e: e.gap)
        blocked = any(e.side != threat.side and e.gap < cfg.brake_at
                      and e.height <= 1.05 for e in views)
        if threat.gap <= cfg.retreat_at and self._retreat and not blocked:
            self._retreat -= 1
            self.action = "retreat"
            return _steer(intent, -threat.side)
        self.action = "brake"
        return _steer(intent, 0)

    def _attack(self, intent):
        self._hold -= 1
        self.action = {"u": "up", "d": "down"}.get(self._aim, "slash")
        if self._aim in ("u", "d"):
            return intent + self._aim + "a"
        return _steer(intent, 1 if self._aim == "r" else -1) + "a"

    def step(self, s: dict, intent: str) -> str:
        cfg = self.config
        self.action = "pass"
        self._cooldown = max(0, self._cooldown - 1)
        objects = [e for e in (s.get("enemies") or ()) if isinstance(e, dict)]
        guard = bool(s.get("protect_zote")) or any(map(_protected, objects))
        if guard:
            self._guard = cfg.guard_ticks
        protected = guard or self._guard > 0
        if not guard:
            self._guard = max(0, self._guard - 1)
        try:
            hero = tuple(float(s.get(k, 0)) for k in ("x", "y", "vx", "vy"))
            ready = ("x" in s and "y" in s and all(map(isfinite, hero))
                     and float(s.get("hp", 1)) > 0)
        except (TypeError, ValueError, OverflowError):
            ready = False
        views = [v for e in objects if (v := _view(hero, e, cfg))] if ready else []
        if protected:
            return self._transit(intent, views)
        if "a" in intent:
            self._cooldown = cfg.cooldown_ticks
        if not ready or not views or any(key in intent for key in "abfcud"):
            self._hold = self._turn = 0
            return intent
        ground = bool(s.get("ground"))
        direction = _axis(intent)
        choices = [a for e in views if (a := self._choose(e, direction, ground, hero[3]))]
        if self._hold and any(aim == self._aim for _, aim in choices):
            return self._attack(intent)
        self._hold = 0
        if self._cooldown or not choices:
            self._turn = 0
            if self._cooldown and ground and "j" not in intent:
                return self._recover(intent, views)
            return intent
        _, self._aim = min(choices)
        if self._aim in ("l", "r"):
            side = 1 if self._aim == "r" else -1
            if s.get("face", side) != side and self._turn != side:
                self._turn = side
                self.action = "turn"
                return _steer(intent, side)
        self._turn = 0
        self._cooldown = cfg.cooldown_ticks
        self._hold = cfg.attack_ticks
        self._retreat = cfg.retreat_ticks
        return self._attack(intent)
