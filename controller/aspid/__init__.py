"""Crossroads_08 only. One Aspid per fight. Pure observations in, held keys out."""

from math import isfinite


def _side(x, margin=.17):
    return 1 if x > margin else -1 if x < -margin else 0


def _axis(side):
    return "r" if side > 0 else "l" if side < 0 else ""


class Aspid:
    """Use the defaults for an approach from the left. Pass a custom lane to hold it."""

    def __init__(self, home=20.5, left=16.2, right=21.05, *, traverse=None):
        self.lane = (left, home, right)
        self.traverse = self.lane == (16.2, 20.5, 21.05) if traverse is None else traverse
        self.time = None
        self.quiet = self.jump = self.ready = self.hold = self.lock = 0.
        self.swing = self.action = ""
        self.seen = False
        self.floor = None
        self.platform = self.lane
        self.crossing = 0.
        self.crossed = False
        self.follow = 0

    def _entry(self, s, foes, shots):
        """Jump from the left gate to the first floating platform, once only."""
        x, y = s["x"], s["y"]
        if not self.crossing:
            if (self.crossed or not self.traverse or shots or len(foes) != 1 or
                    not s.get("ground") or not 15.5 <= x <= 21.65 or abs(y-12.41) > .25):
                return None
            dx, dy, _, _ = foes[0]
            if not (30.3 < dx+x < 33.5 and 1.4 < dy < 4.5):
                return None
            self.action = "takeoff"
            if x < 21.02:
                return "r"
            self.crossing = 1.08
            self.crossed = True
        if s.get("ground") and self.crossing < .9:
            self.crossing = 0.
            return None
        self.action = "cross"
        if foes:
            dx, dy, _, _ = foes[0]
            if (not self.ready and s.get("vy", 0) < -3 and 0 < dx < 4.85 and
                    -2.5 <= dy < .85 and x > 26.45):
                self.swing, self.hold, self.ready = "a", .08, .47
        return ("r" if x < 27.42 else "") + ("j" if self.crossing > .30 else "") + ("a" if self.hold else "")

    def step(self, s):
        if (s.get("scene", "Crossroads_08") != "Crossroads_08" or
                s.get("paused") or s.get("transition") or s.get("dead") or s.get("bench") or
                s.get("game", "PLAYING") != "PLAYING" or not s.get("attached", True) or
                not s.get("control", True) or not (s.get("hp", 1) or 0)):
            self.jump = self.hold = self.lock = self.quiet = self.crossing = 0.
            self.action = "off"
            return ""
        now = s.get("now")
        dt = min(.10, max(0., now-self.time)) if now is not None and self.time is not None else .025
        self.time = now
        for attr in ("jump", "ready", "hold", "lock", "crossing"):
            setattr(self, attr, max(0., getattr(self, attr)-dt))
        if s.get("attacking"):
            self.ready = max(self.ready, .085)
        x, y, vy = s.get("x"), s.get("y"), s.get("vy", 0)
        if x is None or y is None or not all(map(isfinite, (x, y, vy))):
            return ""
        ground = s.get("ground", False)
        if x > 23.4:
            self.crossed = True
        if ground or self.floor is None:
            self.floor = y
            if not self.traverse or self.lane[0] <= x <= self.lane[2]:
                self.platform = self.lane
            elif x >= 33.5 or x >= 33.1 and y < 9:
                self.platform = (34.95, 36.1, 37.15) if 12.4 < y < 14.2 else (33.92, 37.9, 42.2)
            elif x >= 28.9:
                self.platform = (29.65, 31.1, 32.45)
            elif x >= 23.4 or x >= 22.1 and y < 10.5:
                self.platform = (26.63, 27.45, 28.28) if y > 12 else (23.6, 25.6, 26.9)
            else:
                self.platform = self.lane
        lo, home, hi = self.platform
        foes, shots = [], []
        for obj in s.get("enemies") or ():
            if not isinstance(obj, dict) or "x" not in obj or "y" not in obj:
                continue
            name = str(obj.get("name", "")).lower()
            anim = str(obj.get("anim", "")).lower()
            if anim.startswith(("die", "dead", "death", "splat")):
                continue
            dx, dy = obj["x"]-x, obj["y"]-y
            ux, uy = obj.get("vx", 0), obj.get("vy", 0)
            if not all(map(isfinite, (dx, dy, ux, uy))):
                continue
            if obj.get("kind") == "projectile" or any(n in name for n in ("shot", "bullet", "projectile", "glob")):
                shots.append((dx, dy+.72, ux, uy))
            elif obj.get("kind", "enemy") == "enemy" and any(n in name for n in ("spitter", "aspid", "buzzer")):
                foes.append((dx, dy, ux, uy))
        self.seen |= bool(foes)
        self.quiet = 0. if foes or shots else self.quiet + dt
        entry = self._entry(s, foes, shots)
        if entry is not None:
            return entry
        move, lift, aim = _side(home-x), 0., ""
        self.action = "home"
        if foes:
            dx, dy, ux, uy = min(foes, key=lambda e: abs(e[0])+.68*abs(e[1]))
            px = dx + .065*ux
            py = dy + .065*(uy-vy)
            side = _side(px, 0)
            dist = abs(px)
            self.action = "approach"
            move = side * _side(dist-2.82, .22)
            if abs(py) > 1.38 and dist < 1.8:
                move = _side(px, .4)
            if self.traverse:
                # The two centre steps are safe to descend. Use the right wall
                # of the central block to clear its lip before moving left.
                if 26.5 < lo < 27 and px > 3.6 and py < 1.1:
                    hi = 31.25
                elif 29 < lo < 30 and px < -4.2 and py < 1.0:
                    lo = 26.3
                elif 29 < lo < 30 and px > 3.65:
                    hi = 37.5
                    if ground and 2.15 < py < 5.7 and dist < 6.2 and not self.lock:
                        lift = .46
                elif 33.5 < lo < 34 and px < -4.5 and x < 34.38:
                    if ground and not self.lock and not shots:
                        lift = .235
                    if y > 10.35:
                        lo = 30.95
                    else:
                        move = 0
            if self.ready < .12 and ground and not self.lock and 1.05 < py < 6.45 and 1.3 < dist < 4.4:
                lift = min(.47, max(.09, (py+.35)/15.7))
            if ground and not self.lock and self.ready < .12 and 2.8 < py < 7.6 and dist <= 1.3:
                lift = min(.39, max(.085, (py-1.9)/15.7))
            if py > 5.85:
                move = _side(px, .5)
            if not self.ready and not s.get("attacking"):
                # Allow for the last two or three running frames before contact.
                room = hi-x if side > 0 else x-lo
                run_in = (side*s.get("vx", 0) > 5 and side == move and
                          room > .72 and dist > 3.62)
                # The wider portion of the horizontal arc is at torso height.
                reach = 3.62
                if run_in:
                    reach = 4.62 if -1.35 <= py <= .6 else 4.27
                    if side*ux > 2.5:
                        reach = 4.14
                above = 1.78 if vy > 5 and py > 1.5 else 1.34
                if dist <= above and .8 <= py <= 2.85:
                    aim, lift, move = "u", 0., 0
                elif dist <= 1.3 and -3.55 <= py <= -1.55 and not ground and vy <= 1:
                    aim, move = "d", 0
                elif dist <= reach and -1.77 <= py <= 1.05:
                    lift = 0.
                    if side and s.get("face", side) != side:
                        move = side
                    else:
                        self.follow = side if run_in else 0
                        aim, move = "side", self.follow
            if self.ready > .12 and dist < 1.75 and abs(py+.65) < 1.85:
                move = -side
                self.action = "space"
        if self.hold and self.swing == "a":
            move = self.follow
        if shots:
            # Prefer walking off a steep path and jumping over a flat one.
            def danger(direction, jump):
                worst = 0.
                for tick in range(1, 20):
                    t = tick*.025
                    walk = min(max(0, hi-x), max(min(0, lo-x), direction*8.3*max(0, t-.035)))
                    if jump:
                        u = max(0, t-.035)
                        rise = min(u, .19)*15.7-23.7*max(0, u-.19)**2
                    else:
                        rise = 0 if ground else max(self.floor-y, vy*t-23.7*t*t)
                    for dx, dy, ux, uy in shots:
                        a = abs(dx+ux*t-walk)/.82
                        b = abs(dy+uy*t-rise)/1.19
                        worst = max(worst, (1.4-max(a,b))*(1.-t))
                    if jump:
                        for dx, dy, ux, uy in foes:
                            a = abs(dx+ux*t-walk)/1.0
                            b = abs(dy+.72+uy*t-rise)/1.42
                            worst = max(worst, 1.2-max(a,b))
                return worst
            if danger(move, lift > 0) > .14:
                opts = [(danger(m, j)+.045*j+.02*(m != move), m, j)
                        for m in (0, -1, 1) for j in ((False, True) if ground and not self.lock else (False,))
                        if not m or lo <= x+.35*m <= hi]
                _, move, jump = min(opts)
                lift = .19 if jump else 0.
                if jump or aim == "side" and move:
                    aim = ""
                self.action = "evade"
        if move > 0 and x >= hi-.12 or move < 0 and x <= lo+.12:
            # Make enough room to turn back towards a target at the edge.
            move = -move if foes and s.get("face", move) != move and not shots else 0
        if lift:
            self.jump, self.lock = lift, lift+.13
        if aim:
            self.swing = ("a" if aim == "side" else aim+"a")
            self.hold, self.ready = .062, .47
            self.action = aim
        return _axis(move) + ("j" if self.jump else "") + (self.swing if self.hold else "")
