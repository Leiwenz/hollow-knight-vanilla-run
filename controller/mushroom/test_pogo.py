"""离线模型只模拟跑跳、延迟和假设的命中范围，不访问手柄或游戏。"""

import unittest
from collections import deque

from mushroom import Pogo


FIRST = ((60.5, 59), [(54, 56.9), (48.5, 61.3), (41, 56), (34.5, 58.9)], (29.5, 63))
SECOND = ((29.5, 63), [(22, 60.8), (15, 61.7)], (7.5, 61))
HIGH = ((11.4, 6), [(16, 10)], (22, 15))
RETURN = ((21, 11.9), [(25, 14), (20, 20.7), (25.5, 27.2)], (18, 31))


def state(x=0, foot=0, vy=0, ground=True, **kw):
    data = dict(x=x, y=foot+1.390625, vx=0, vy=vy, hp=5, blue=1, ground=ground,
                scene="Fungus2_10", control=True)
    data.update(kw)
    return data


def simulate(route, scene="Fungus2_10", *, latency=45, intervals=(25,), **params):
    """每 5 ms 更新一次位置，观测与生效之间插入独立的输入延迟。"""
    (x, foot), caps, platform = route
    job = Pogo(x, caps, platform, scene=scene, **params)
    pending = deque()
    key = ""
    vx = vy = 0
    launch = attack = None
    next_tick = k = count = 0
    grounded = True
    for ms in range(0, 10001, 5):
        if ms >= next_tick:
            result = job(state(x, foot, vy, grounded, vx=vx, scene=scene), ms/1000)
            if result is None:
                break
            pending.append((ms+latency, result))
            next_tick += intervals[k % len(intervals)]
            k += 1
        while pending and pending[0][0] <= ms:
            _, new = pending.popleft()
            if "j" in new and "j" not in key and grounded:
                launch = ms
                grounded = False
            if "a" in new and "a" not in key and "d" in key:
                attack = ms
            key = new
        vx = 8.3*(("r" in key)-("l" in key))
        x += .005*vx
        if grounded:
            continue
        if not count and ms-launch < 200 and "j" in key:
            vy = 15.702
        else:
            if not count and "j" not in key:
                vy = min(vy, 0)
            vy = max(-20.948, vy - .005*47.4)
        prev = foot
        foot += .005*vy
        if count < len(caps):
            tx, ty = caps[count]
            if (attack is not None and 30 <= ms-attack <= 105 and
                    abs(x-tx) <= .55 and 0 < foot-ty <= 2.25 and vy < 0):
                count += 1
                vy = 24.65
                attack = None
        elif prev >= platform[1] >= foot and abs(x-platform[0]) < .60:
            vy = 0
            foot = platform[1]
            grounded = True
    return job


class PogoTest(unittest.TestCase):
    def test_chains_with_input_lag(self):
        for route, room in ((FIRST, "Fungus2_10"), (SECOND, "Fungus2_10"), (HIGH, "Fungus2_12")):
            for d in range(-4, 5):
                x = route[0][0] + d/10
                measured = ((x, route[0][1]), *route[1:])
                for latency in (20, 40, 60, 80):
                    for dt in ((25,), (20, 35, 25), (35, 35, 20, 20, 20), (25, 40, 30)):
                        with self.subTest(room=room, x=x, latency=latency, dt=dt):
                            job = simulate(measured, room, latency=latency, intervals=dt)
                            self.assertEqual(job.reason, "landed", job.events)
                            self.assertEqual(job.index, len(route[1]))
                            self.assertEqual([event[0] for event in job.events],
                                             ["strike", "bounce"] * job.index)

    def test_non_monotone_targets(self):
        route = ((5, 3), [(9, 5), (4, 9), (10, 11)], (5, 15))
        for room in ("Fungus2_11", "Fungus2_13", "Fungus2_14"):
            self.assertEqual(simulate(route, room).reason, "landed")

    def test_high_zigzag(self):
        for delay in (20, 30, 40, 45, 50):
            job = simulate(RETURN, "Fungus2_11", latency=delay)
            self.assertEqual(job.reason, "landed", job.events)
        job = simulate(RETURN, "Fungus2_11", latency=60, lead_ms=95)
        self.assertEqual(job.reason, "landed", job.events)
        job = simulate(RETURN, "Fungus2_11", latency=80)
        self.assertNotIn(job.reason, (None, "landed"))

    def test_interruption_latches(self):
        for changes, why in [({"hp": 4}, "damage"), ({"blue": 0}, "damage"),
                             ({"scene": "Fungus2_11"}, "interrupted"),
                             ({"control": False}, "interrupted"),
                             ({"x": -3}, "out_of_bounds"),
                             ({"y": float("nan")}, "invalid_state")]:
            job = Pogo(0, [(3, 0)], (6, 3))
            self.assertEqual(job(state(), 0), "rj")
            self.assertIsNone(job(state(**changes), .025))
            self.assertEqual(job.reason, why)
            self.assertIsNone(job(state(), .050))

    def test_start_and_timing(self):
        for initial, why in [(state(x=1), "bad_start"), (state(ground=False), "bad_start"),
                             (state(scene="Fungus1_20"), "interrupted")]:
            job = Pogo(0, [(1, 0)], (5, 3))
            self.assertIsNone(job(initial, 0))
            self.assertEqual(job.reason, why)
        job = Pogo(0, [(1, 0)], (5, 3))
        job(state(), 0)
        self.assertIsNone(job(state(), .2))
        self.assertEqual(job.reason, "timing_gap")

    def test_strike_and_failure(self):
        for next_frame, why in [(state(0, 1, 10, False), "weak_or_unexpected_bounce"),
                                (state(0, -.6, -20, False), "no_bounce"),
                                (state(0, 0, 0, True), "wrong_landing")]:
            job = Pogo(0, [(0, 0)], (4, 2))
            self.assertEqual(job(state(), 0), "j")
            self.assertEqual(job(state(0, 2.9, 2, False), .025), "d")
            self.assertEqual(job(state(0, 2.6, -17, False), .050), "da")
            self.assertIsNone(job(next_frame, .075))
            self.assertEqual(job.reason, why)
            self.assertEqual(job.index, 0)

    def test_advance(self):
        for lead, output in [(45, "d"), (95, "da")]:
            job = Pogo(0, [(0, 0)], (4, 2), lead_ms=lead)
            job(state(), 0)
            job(state(0, 3.2, 2, False), .025)
            self.assertEqual(job(state(0, 3, -18, False), .050), output)

    def test_late_case(self):
        job = Pogo(0, [(0, 0)], (3, 4))
        job(state(), 0)
        job(state(0, 2, 2, False), .025)
        self.assertIsNone(job(state(0, .50, -19, False), .1))
        self.assertEqual(job.reason, "too_late")

    def test_unreachable_and_no_takeoff(self):
        for caps, landing in [([(2, 6)], (5, 8)), ([(15, 0)], (18, 0)),
                              ([(4, 2)], (7, 12))]:
            job = Pogo(0, caps, landing)
            self.assertIsNone(job(state(), 0))
            self.assertEqual(job.reason, "unreachable")
        job = Pogo(0, [(2, 1)], (5, 3))
        for tick in range(10):
            job(state(), tick*.025)
        self.assertEqual(job.reason, "no_takeoff")


if __name__ == "__main__":
    unittest.main()
