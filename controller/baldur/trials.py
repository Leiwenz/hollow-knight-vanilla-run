"""单枚弹体的离线几何回归。运行 python -B -m baldur.trials。"""

from itertools import product

from . import Baldur
from .test_baldur import add, state


def clears(distance, gravity, flight, offset, delay, stride):
    """输入延迟和敌人观察刷新间隔以 25 ms 为单位。"""
    s = state(x=50.68 + distance, mp=0)
    b = Baldur()
    # 弹体从长老右侧发出，按指定时间落在骑士起始位置 + offset。
    # 重力为 0 时另测低空平射，不套用落地条件。
    height = 3.35 if gravity else .8
    vx = (distance - 2 + offset) / flight
    vy = (.5 * gravity * flight**2 - height + .05) / flight if gravity else 0.
    shot = add(s, 2 - distance, height, vx, vy, size=.75)
    start_x = shot["x"]
    held = 0
    pending = [""] * delay
    t = 0.
    for i in range(70):
        if i % stride == 0:
            shot.update(x=start_x + vx*t, y=20 + height + vy*t - .5*gravity*t*t,
                        vy=vy - gravity*t)
        pending.append(b.step(s))
        k = pending.pop(0)
        s["vx"] = (int("r" in k) - int("l" in k)) * 8.3
        if s["vx"]:
            s["face"] = 1 if s["vx"] > 0 else -1
        held = held + 1 if "j" in k else 0
        if held == 1 and s["ground"]:
            s["ground"] = False
        # 5 ms 子步检测相交。跳跃只模拟控制器采用的短跳。
        for _ in range(5):
            t += .005
            s["x"] += s["vx"] * .005
            if not s["ground"]:
                s["vy"] = 15.7 if 0 < held <= 8 else min(0., s["vy"]) - .005*47.4
                s["y"] += s["vy"] * .005
                if s["y"] <= 21.4:
                    s.update(y=21.4, ground=True, vy=0.)
            dx = start_x + vx*t - s["x"]
            dy = height + vy*t - .5*gravity*t*t
            if dy < .05 or dx > 4:
                return True
            if abs(dx) < .61 and s["y"] - 21.4 - .36 < dy < s["y"] - 20.1 + .36:
                return False
    return True


def cases():
    for distances, gravities, times, lags in (
        ((7.3, 8.5, 10.4), (0, 18, 30, 48), (.35, .45, .55, .65, .75, .9, 1.1), (0, 1)),
        ((6, 8, 12, 15), (0, 10, 28, 48, 56), (.33, .45, .6, .7, .8, .95, 1.2), (1, 2)),
    ):
        for case in product(distances, gravities, times, (-2, -1, 0, 1, 2, 3, 5), lags, (1, 2)):
            d, g, t, end, _, _ = case
            if (g or not end) and 4 <= (d - 2 + end)/t <= 21:
                yield case


if __name__ == "__main__":
    attempts = list(cases())
    failed = [c for c in attempts if not clears(*c)]
    print(f"single-shot synthetic cases={len(attempts)} collisions={len(failed)}")
    if failed:
        print("first collisions", failed[:10])
        raise SystemExit(1)
