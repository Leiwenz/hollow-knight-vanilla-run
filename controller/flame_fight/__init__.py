"""前两轮格林亲族。只接收观察字典，返回按键字符串或 None。"""

from math import isfinite


ROOMS = {"Fungus1_10", "Ruins1_28", "Mines_10", "Tutorial_01",
         "RestingGrounds_06", "Deepnest_East_03"}
NAMES = ("Flamebearer Small", "Flamebearer Med", "Flamebearer Medium",
         "Grimmkin Novice", "Grimmkin Master")
OPEN = {"idle", "turntoidle", "throwantic", "throw", "dashend", "dashantic"}


def _key(v):
    return "".join(c for c in str(v or "").casefold() if c.isalnum()).removesuffix("clone")


def _num(v):
    return type(v) in (float, int) and isfinite(v)


def _pet(name):
    return name.startswith(("grimmchild", "grimmkinchild", "grimmcompanion"))


class Flame:
    """一处连续实地用一个实例。base_y 是站立状态下的骑士 y。"""

    def __init__(self, left, right, base_y, *, names=NAMES, timeout=32.,
                 stop_hp=2, cast=True, dash=True, jump=True, counter=True):
        if (not all(map(_num, (left, right, base_y, timeout, stop_hp)))
                or right <= left or timeout <= 0 or stop_hp < 0):
            raise ValueError("invalid arena or limit")
        names = [names] if isinstance(names, str) else names
        self.names = {_key(n) for n in names if _key(n) and not _pet(_key(n))}
        if not self.names:
            raise ValueError("no enemy names")
        self.left, self.right, self.base = left, right, base_y
        self.cast, self.dash, self.jump = cast, dash, jump
        self.timeout, self.stop_hp = timeout, stop_hp
        self.scene = self.prev_t = self.last_seen = self.lock_since = None
        self.last_hp = None
        self.stopped = False
        self.reason = "ready"
        self.next_a = self.next_f = self.next_j = self.next_c = 0.
        self.hold_j = self.busy = self.hold_a = 0.
        self.hit = ""
        self.counter = counter
        self.slash = self.counter_end = -10.

    def _stop(self, reason):
        self.reason, self.stopped = reason, True
        return None

    def _out(self, reason, keys=""):
        self.reason = reason
        return keys

    def __call__(self, s, t):
        if self.stopped:
            return None
        if (not _num(t) or t < 0 or t >= self.timeout or
                self.prev_t is not None and not 0 <= t - self.prev_t <= .32):
            return self._stop("timeout-or-gap")
        self.prev_t = t
        if (not isinstance(s, dict) or s.get("scene") not in ROOMS
                or self.scene and self.scene != s["scene"]
                or s.get("game", "PLAYING") != "PLAYING" or not s.get("attached", True)
                or any(s.get(k) for k in ("dead", "paused", "bench", "transition"))):
            return self._stop("scene-or-menu")
        self.scene = s["scene"]
        if (not all(_num(s.get(k)) for k in ("x", "y", "hp", "vx", "vy", "face"))
                or not all(isinstance(s.get(k), bool) for k in ("ground", "control"))
                or not isinstance(s.get("enemies"), (list, tuple))):
            return self._stop("invalid-frame")
        x, y, ground = s["x"], s["y"], s["ground"]
        if s["hp"] <= self.stop_hp:
            return self._stop("low-hp")
        if self.last_hp is not None and s["hp"] < self.last_hp:
            self.hold_j = self.hold_a = 0.
            self.busy = max(self.busy, t+.25)
        self.last_hp = s["hp"]
        if (not self.left <= x <= self.right or not -.42 <= y-self.base <= (7.5 if self.counter and t<self.counter_end+1 else 4.6)
                or ground and abs(y-self.base) > .42):
            return self._stop("outside-platform")
        if not s["control"]:
            if self.lock_since is None:
                self.lock_since = t
            self.hold_a = self.hold_j = 0.
            if t-self.lock_since > .85:
                return self._stop("lost-control")
            return self._out("locked")
        self.lock_since = None
        target, threats = None, []
        for e in s["enemies"]:
            if not isinstance(e, dict):
                return self._stop("invalid-sprite")
            name, anim = _key(e.get("name")), _key(e.get("anim"))
            if _pet(name):
                continue
            if not all(_num(e.get(k)) for k in ("x", "y", "vx", "vy")):
                return self._stop("invalid-sprite")
            if e.get("kind") == "enemy" and name in self.names:
                if target is not None:
                    return self._stop("ambiguous-target")
                if anim.startswith(("death", "dead", "die")):
                    return self._stop("death-animation")
                target = e
                self.last_seen = t
                if anim in ("dash", "flamedash"):
                    threats.append(e)
            elif e.get("kind") == "projectile" or name.startswith("flameball"):
                threats.append(e)
            elif (e.get("kind") in ("enemy", "hazard") and abs(e["x"]-x) < 3.8
                  and abs(e["y"]-y) < 2.4 and not anim.startswith(("death", "dead"))):
                return self._stop("other-danger")
        if target is None and t - (self.last_seen or 0.) > 2.6:
            return self._stop("lost" if self.last_seen is not None else "no-target")

        # 方向输入最长可能延续 178 ms。平跑留约 2 格，冲刺必须另留完整落点。
        room = {-1: x-self.left, 1: self.right-x}
        def move(side, margin=2.0):
            if not ground or room[side] < margin or s.get("wall"):
                return ""
            return "r" if side > 0 else "l"

        if t < self.busy:
            return self._out("recover")
        if self.counter and self.jump:
            # Fast horizontal dives cross the player's line in about a quarter second.
            # Start a short jump, then point the nail down as the enemy passes.
            if t < self.counter_end:
                if t >= self.slash:
                    return self._out("bounce", "da")
                return self._out("takeoff", "j")
            if target and _key(target["anim"]) == "dash" and abs(target["vx"])>25:
                eta=(x-target["x"])/target["vx"]
                early = .227 if abs(target["vy"]) >= 15 else .192
                if ground and early<eta<=.42:
                    return self._out("wait-for-pass")
                if ground and 0<eta<=early:
                    self.slash=t+max(.045,eta-.104)
                    self.counter_end=self.slash+.09
                    self.next_a, self.next_j=t+.55,t+.57
                    return self._out("takeoff", "j")
            if target and _key(target["anim"])=="dashantic" and ground:
                dx,dy=target["x"]-x,target["y"]-y
                side=1 if dx>0 else -1
                if (abs(dx)>5.5 and abs(dy)<1.75 and self.cast and s.get("mp",0)>=33
                        and s.get("spells",0) and t>=self.next_f and room[-side]>1.8):
                    if s["face"]!=side:return self._out("aim",move(side))
                    self.next_f,self.busy=t+.78,t+.31
                    return self._out("counter-spell","f")
            if not target and ground and not threats and self.right-self.left>14:
                pos=(self.left+self.right)*.5
                if abs(x-pos)>2.9:
                    return self._out("center",move(1 if x<pos else -1))
            if target and _key(target["anim"]) in ("telein","idle","throwantic") and ground and not threats:
                dx,dy=target["x"]-x,target["y"]-y
                side=1 if dx>0 else -1
                if (7.55<abs(dx)<11.8 and 1.6<dy<6 and room[side]>9.2
                        and s["face"]==side and self.dash and s.get("dash") and t>=self.next_c):
                    self.next_c,self.busy=t+.89,t+.28
                    return self._out("close",move(side)+"c")
                if 3.0<abs(dx) and 1.8<dy<6.1:
                    return self._out("close",move(side))
                if 1.5<abs(dx)<=3.0 and 2.0<dy<6.1 and t>=self.next_j:
                    self.hold_j,self.next_j=t+.144,t+.66
                    return self._out("approach-jump",move(side)+"j")
        if t < self.hold_j:
            return self._out("rise", "j")
        # 估算短时间内最接近骑士身体中心的时刻。低横冲原地跳，俯冲侧避。
        danger = []
        for e in threats:
            dx, dy = e["x"]-x, e["y"]-y+.55
            vx, vy = e["vx"], e["vy"]
            speed2 = vx*vx + vy*vy
            if speed2 < 1:
                continue
            eta = -(dx*vx+dy*vy)/speed2
            if 0 <= eta <= .32 and abs(dx+eta*vx) < 1.4 and abs(dy+eta*vy) < 1.6:
                danger.append((eta, abs(vy) > .55*abs(vx), dx, vx))
        if danger:
            eta, steep, dx, vx = min(danger)
            if not steep and self.jump and ground and t >= self.next_j:
                self.hold_j, self.next_j = t+.195, t+.55
                return self._out("hop-over", "j")
            if steep and ground:
                side = -1 if dx > 0 else 1
                if not move(side):
                    side = -side
                if (self.dash and s.get("dash") and not s.get("attacking")
                        and eta < .215 and t >= self.next_c and move(side, 7.2)
                        and (s["face"] == side or room[-side] >= 7.2)
                        and dx*side <= 0 and abs(vx) < 7 and len(threats) == 1):
                    self.next_c, self.busy = t+.9, t+.27
                    return self._out("escape", move(side)+"c")
                return self._out("sidestep", move(side))
            return self._out("evade")
        if not target:
            return self._out("wait")
        a = _key(target.get("anim"))
        if (a not in OPEN or any(target.get(k) for k in
                ("invulnerable", "invincible", "invul", "isInvincible", "isInvulnerable"))
                or target.get("vulnerable") is False or target.get("canTakeDamage") is False):
            self.hold_a = 0.
            return self._out("untargetable")
        if t < self.hold_a:
            return self._out("strike", self.hit)
        dx = target["x"]-x + max(-.7, min(.7, target["vx"]*.065))
        dy = target["y"]-y + max(-.7, min(.7, target["vy"]*.065))
        d, side = abs(dx), 1 if dx >= 0 else -1
        if s.get("attacking"):
            return self._out("swing")
        if t >= self.next_a:
            if d <= 1.46 and .8 <= dy <= 2.85:
                strike = "ua"
            elif d <= 2.88 and -1.1 <= dy <= 1.06 and room[-side] >= 1.2:
                strike = "a"
                if s["face"] != side:
                    return self._out("face", move(side))
            else:
                strike = ""
            if strike:
                self.hit, self.hold_a = strike, t+.055
                self.next_a, self.next_f = t+.47, max(self.next_f, t+.30)
                return self._out("strike", strike)
        if not ground or a == "dashantic":
            return self._out("wait-for-dash-or-landing")
        if min(room.values()) < 1.1:
            return self._out("inward", move(1 if room[1] > room[-1] else -1))
        if (self.cast and t >= self.next_f and 3.35 <= d <= 12.5 and -.95 <= dy <= .95
                and room[-side] >= 2.0 and _num(s.get("spells")) and s["spells"] > 0
                and _num(s.get("mp")) and s["mp"] >= 33 and not threats
                and abs(target["vy"]) < 4):
            if s["face"] != side:
                return self._out("aim", move(side))
            self.next_f, self.next_a, self.busy = t+.68, t+.42, t+.32
            return self._out("spell", "f")
        if (self.jump and t >= max(self.next_j, self.next_a) and not threats
                and d <= 1.5 and 2.85 < dy <= 5.9 and min(room.values()) > 1.55):
            self.hold_j, self.next_j = t+(.174 if dy>4.45 else .105), t+.59
            return self._out("hop-up", "j")
        if d < 1.4 and dy < .8:
            return self._out("space", move(-side))
        if d > (1.0 if dy > 1.06 else 2.65) and -1.15 <= dy <= 4.5 and not threats:
            return self._out("approach", move(side))
        return self._out("hold")
