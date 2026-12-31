"""仅对传入的观测值做决策。没有游戏、文件或输入设备接口。"""

from math import isfinite, sqrt


ROOMS = frozenset(f"Fungus2_{i}" for i in (*range(10, 15), 18))
FOOT = 1.390625
GRAVITY = 47.4
TERMINAL = 20.948


def _drop(vy, seconds):
    """估计当前下降速度在接下来几帧内造成的位移，计入落速上限。"""
    v = min(TERMINAL, max(0., -vy))
    dt = min(seconds, (TERMINAL - v) / GRAVITY)
    return v*dt + GRAVITY*dt*dt/2 + TERMINAL*(seconds-dt)


def _plausible(x, foot, points):
    """用偏宽的无障碍轨迹筛掉明显不可能的坐标，不保证路线安全。"""
    for i, (tx, ty) in enumerate(points):
        # 普通跳约 5.59。下一次由菇顶起算，含下劈最远约 2.30 的间距。
        drop = foot + (5.8 if i == 0 else 6.6 + 2.45) - ty
        if drop < 0:
            return False
        to_limit = TERMINAL**2 / (2*GRAVITY)
        fall = sqrt(2*min(drop, to_limit)/GRAVITY) + max(0., drop-to_limit)/TERMINAL
        if abs(tx-x) > 8.3*(.56+fall) + (.80 if i == 0 else 1.55):
            return False
        x, foot = tx, ty
    return True


class Pogo:
    """一段普通跳、逐朵下劈、落台。每个实例只使用一次。"""

    def __init__(self, start_x, mushrooms, landing, *, lead_ms=75, brake_ms=55,
                 scene=None):
        self.start_x = float(start_x)
        path = [*mushrooms, landing]
        self.points = tuple((float(x), float(y)) for x, y in path)
        if len(path) < 2 or not all(isfinite(q) for point in self.points for q in point):
            raise ValueError("至少指定一朵菇和一个落点，坐标须为有限数")
        if not isfinite(self.start_x) or not (35 <= lead_ms <= 125 and 0 <= brake_ms <= 90):
            raise ValueError("检查起跳 x、出刀提前量或收方向提前量")
        if scene is not None and scene not in ROOMS:
            raise ValueError("仅支持 Fungus2_10 至 Fungus2_14 和 Fungus2_18")
        self.scene = scene
        self.lead = lead_ms / 1000
        self.brake = brake_ms / 1000
        self.dash_at = None
        self.index = 0                   # 已确认的强弹次数
        self.reason = None
        self.events = []                 # (动作, 从 0 起的目标序号, 时间, x, 脚底间距, vy)
        self.last = self.down_at = self.strike_at = None
        self.last_attack = -1.
        self.air = self.falling = False
        self.grounded_at = None

    def _stop(self, why):
        self.reason = why
        return None

    def _steer(self, dx, vx, returning=False):
        # 同向运动时提前松开，等按键生效后再纠偏。
        # 折返时尽量在来向一侧停住，给下一跳留出横移余量。
        brake_distance = abs(vx)*self.brake + (.19 if returning else .09)
        if abs(dx) <= .35 or (dx*vx > 0 and abs(dx) <= brake_distance):
            return ""
        return "r" if dx > 0 else "l"

    def __call__(self, s, t):
        if self.reason is not None:
            return None
        if (s.get("scene") not in ROOMS or self.scene not in (None, s.get("scene"))
                or s.get("game", "PLAYING") != "PLAYING" or not s.get("control")
                or s.get("paused") or s.get("dead") or not s.get("attached", True)
                or s.get("bench")):
            return self._stop("interrupted")
        try:
            x, y, vx, vy, hp = (s[k] for k in ("x", "y", "vx", "vy", "hp"))
            blue = s.get("blue", 0)
            ground = s["ground"]
            if not all(isfinite(q) for q in (t, x, y, vx, vy, hp, blue)):
                return self._stop("invalid_state")
        except (KeyError, TypeError):
            return self._stop("invalid_state")
        foot = y - FOOT
        if self.last is None:
            if not ground or abs(x-self.start_x) > .55 or abs(vy) > 1:
                return self._stop("bad_start")
            if not _plausible(x, foot, self.points):
                return self._stop("unreachable")
            self.scene = s["scene"]
            self.from_x, self.from_y, self.since = x, foot, t
            self.hp, self.blue = hp, blue
        elif not 0 < t-self.last <= .135:
            return self._stop("timing_gap")
        if hp <= 0 or hp < self.hp or blue < self.blue:
            return self._stop("damage")
        self.last, self.hp, self.blue = t, hp, blue
        tx, ty = self.points[self.index]
        dx, gap = tx-x, foot-ty
        landing = self.index == len(self.points)-1
        high_next = not landing and self.points[self.index+1][1]-ty > 5.8
        returning = not landing and (tx-self.from_x)*(self.points[self.index+1][0]-tx) < 0
        steer = self._steer(dx, vx, returning)
        age = t-self.since
        if (not min(self.from_x, tx)-1.1 <= x <= max(self.from_x, tx)+1.1
                or foot < min(self.from_y, ty)-.85 or foot > self.from_y+8):
            return self._stop("out_of_bounds")
        if age > 2.25:
            return self._stop("flight_timeout")
        if not self.air:
            if ground:
                if age > .22:
                    return self._stop("no_takeoff")
                return steer+"j"
            if vy < 1:
                return self._stop("bad_takeoff")
            self.air = True
        if ground:
            if not landing or abs(gap) > .50 or abs(dx) > .65:
                return self._stop("wrong_landing")
            if self.grounded_at is None:
                self.grounded_at = t
            if t-self.grounded_at >= .045 and abs(vx) < 1:
                return self._stop("landed")
            return ""
        self.grounded_at = None

        if self.strike_at is not None:
            delay = t-self.strike_at
            if vy >= 17 and abs(dx) <= 1.0 and -.5 <= gap <= 4.1:
                self.events.append(("bounce", self.index, t, x, gap, vy))
                self.index += 1
                self.from_x, self.from_y, self.since = x, foot, t
                self.falling = False
                self.strike_at = self.down_at = None
                return self._steer(self.points[self.index][0]-x, vx)
            if vy > 4:
                return self._stop("weak_or_unexpected_bounce")
            if delay > .235 or gap < -.45:
                return self._stop("no_bounce")
            return steer + ("da" if delay < .055 else "d")

        if self.falling and vy > 4:
            return self._stop("unexpected_bounce")
        if vy < -.1:
            self.falling = True
        if landing:
            if self.falling and gap < -.50:
                return self._stop("missed_platform")
            # 最后一弹的水平距离过长时，升至平台以上再冲刺。
            if self.dash_at is not None:
                if t-self.dash_at < .095:
                    return self.dash_dir+'c'
                if t-self.dash_at < .277:
                    return ''
            elif (s.get('dash') and self.index and abs(tx-self.from_x) >= 7.0 and
                  .337 <= age <= .507 and gap >= .45 and abs(dx) >= 4.52 and steer):
                self.dash_at, self.dash_dir = t, steer
                self.events.append(("dash", self.index, t, x, gap, vy))
                return steer+'c'
            return steer
        if vy > 2.5:
            return steer + ("j" if self.index == 0 else "")
        if self.down_at is None:
            self.down_at = t
        if self.falling:
            if gap <= _drop(vy, max(.035, self.lead-.020)) + .06:
                return self._stop("too_late")
            # 前一帧仍向菇心移动时，计入刀生效前的横移。
            predicted_dx = dx-vx*min(self.lead, .09 if returning else .065)
            aligned = abs(dx) <= .60 or (abs(dx) <= 1.30 and abs(predicted_dx) <= .55)
            if (t-self.down_at >= .015 and aligned
                    and gap - _drop(vy, self.lead) <= (2.20 if high_next else 1.75)
                    and t-self.last_attack >= .43):
                self.strike_at = self.last_attack = t
                self.events.append(("strike", self.index, t, x, gap, vy))
                return steer+"da"
        return steer+"d"
