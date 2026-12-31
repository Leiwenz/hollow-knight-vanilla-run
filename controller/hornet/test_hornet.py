"""离线合成观察。直接执行 python -B -m unittest -v test_hornet。"""

import copy
import random
import unittest

from hornet import Hornet, Tuning


if __package__:
    from .trials import enemy, projectile, state, trace
else:
    from trials import enemy, projectile, state, trace


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.agent = Hornet()

    def test_absent_and_finished(self):
        for row in ({"enemies": []}, state(enemy(name="Hornet Boss 2")),
                    state(enemy(anim="Wounded")), state(enemy(anim="Death Air")),
                    state(hp=0), state(x=float("nan")), {}):
            self.assertEqual(self.agent.step(row), "")
        self.assertIn("j", self.agent.step(state(enemy(x=24, anim="G Dash", vx=-25))))
        self.assertEqual(self.agent.step({}), "")
        self.assertEqual(self.agent.step(state()), "r")

    def test_turn_and_attack(self):
        obs = state(enemy(22, anim="Hard Land"), face=-1)
        self.assertEqual(self.agent.step(obs), "r")
        obs["face"] = 1
        self.assertEqual(self.agent.step(obs), "a")
        for _ in range(18):
            self.assertNotIn("a", self.agent.step(obs))
        self.assertEqual(self.agent.step(obs), "a")

    def test_spell_reserves(self):
        for hp, mp, allowed in [(5, 32, False), (5, 33, True), (4, 33, False),
                                (4, 66, True), (2, 66, False), (2, 99, True)]:
            row = state(enemy(anim="Flourish"), hp=hp, mp=mp)
            self.assertEqual("f" in Hornet().step(row), allowed)
        row = state(enemy(anim="Flourish"), mp=99, face=-1)
        self.assertEqual(self.agent.step(row), "r")
        row["face"] = 1
        self.assertEqual(self.agent.step(row), "f")
        self.assertNotIn("f", self.agent.step(row))
        self.assertNotIn("f", Hornet(Tuning(use_spells=False)).step(row))

    def test_focus_consumes_soul(self):
        obs = state(enemy(anim="Stun"), hp=3, mp=33)
        for i in range(48):
            obs["mp"] = max(0, 33 - i)
            self.assertEqual(self.agent.step(obs), "b")
        obs["hp"] += 1
        self.assertNotIn("b", self.agent.step(obs))
        obs["mp"] = 66
        self.assertNotIn("b", self.agent.step(obs))

    def test_focus_abort_and_timeout(self):
        obs = state(enemy(anim="Stun"), hp=3, mp=66)
        self.assertEqual(self.agent.step(obs), "b")
        self.assertIn("j", self.agent.step(state(enemy(25, anim="G Dash", vx=-25), hp=3)))
        self.agent.reset()
        self.assertEqual(self.agent.step(obs), "b")
        obs["hp"] = 2
        self.assertNotIn("b", self.agent.step(obs))
        self.agent.reset()
        self.assertEqual(sum(self.agent.step(obs) == "b" for _ in range(90)), 56)

    def test_no_bad_focus(self):
        for data in (state(enemy(anim="Stun"), hp=5, mp=99),
                     state(enemy(anim="Stun Recover"), hp=2, mp=33),
                     state(enemy(anim="Stun"), hp=2, mp=32),
                     state(enemy(anim="Stun"), hp=2, mp=33, ground=False),
                     state(enemy(anim="Throw Antic"), hp=2, mp=33),
                     state(enemy(23, anim="Sphere Antic G"), hp=2, mp=33)):
            self.assertNotIn("b", Hornet().step(data))

    def test_sphere(self):
        self.assertEqual(self.agent.step(state(enemy(23, anim="Sphere Antic G"))), "l")
        self.assertEqual(self.agent.step(state(enemy(17, anim="Sphere Attack"))), "r")
        self.assertEqual(self.agent.step(state(enemy(26, anim="Sphere Attack"))), "")
        self.assertEqual(self.agent.step(state(enemy(29, anim="Sphere Antic G"), hp=3, mp=33)), "b")

    def test_dive_sides(self):
        for delta, vx, expected in ((6, -21, "l"), (-6, 21, "r")):
            self.agent.reset()
            for k in range(8):
                e = enemy(26 + delta + vx * .025 * k, 34 - 21 * .025 * k, "A Dash", vx, -21)
                keys = self.agent.step(state(e, x=26))
                self.assertIn(expected, keys)
                self.assertNotIn("j", keys)
        self.agent.reset()
        self.assertIn("r", self.agent.step(state(enemy(22, 34, "A Dash", -21, -21), x=16)))

    def test_air_and_blank(self):
        self.assertIn("ua", self.agent.step(state(enemy(20, 30.5, "Jump"))))
        self.assertIn("l", self.agent.step(state(enemy(23, 28, "Sphere Attack"))))
        self.assertIn("l", self.agent.step(state(enemy(23, 28, ""))))
        self.assertIn("j", self.agent.step(state(enemy(25, 28, "", -25))))
        self.agent.reset()
        self.assertIn("da", self.agent.step(state(enemy(20, 28, "G Dash", -25), y=30, ground=False)))

    def test_two_way_projectile(self):
        boss = enemy(25, anim="Throw")
        self.assertIn("j", self.agent.step(state(boss, needle=projectile(24, -38))))
        for i in range(18):
            self.agent.step(state(boss, y=30, ground=False, needle=projectile(15, -38)))
        self.assertNotIn("j", self.agent.step(state(boss, needle=projectile(16, -38))))
        self.assertIn("j", self.agent.step(state(boss, needle=projectile(16, 38))))

    def test_no_projectile_fallback(self):
        row = state(enemy(26, anim="Throw"))
        jumps = ["j" in self.agent.step(row) for _ in range(46)]
        starts = [i for i, pressed in enumerate(jumps) if pressed and not (i and jumps[i - 1])]
        self.assertEqual(starts, [0, 21])

    def test_wall_and_stuck(self):
        self.assertIn("j", self.agent.step(state(enemy(17), x=15.7)))
        self.agent.reset()
        keys = [self.agent.step(state()) for _ in range(50)]
        self.assertIn("l", keys)
        self.assertEqual(keys[-1], "r")

    def test_input_invariants(self):
        rng = random.Random(55)
        clips = ["G Dash", "A Dash Antic", "Stun", "Throw", "Jump", "A Dash",
                 "Idle", "G Dash Antic", "Sphere Attack", "Evade", "Hard Land", ""]
        for _ in range(1600):
            boss = enemy(rng.uniform(16, 37), rng.uniform(27, 35), rng.choice(clips),
                         rng.uniform(-26, 26), rng.uniform(-20, 20))
            obs = state(boss, x=rng.uniform(16, 37), hp=rng.randint(1, 5),
                        mp=rng.randint(0, 99), ground=rng.choice([True, False]))
            original = copy.deepcopy(obs)
            keys = self.agent.step(obs)
            self.assertEqual(obs, original)
            self.assertTrue(set(keys) <= set("lrudjabf"))
            self.assertFalse("r" in keys and "l" in keys)
            self.assertFalse("d" in keys and "u" in keys)
            self.assertFalse("b" in keys and keys != "b")
            self.assertFalse("f" in keys and set(keys).intersection("aujd"))

    def test_projectile_dropout(self):
        boss = enemy(25, anim="Throw")
        self.assertIn("j", self.agent.step(state(boss, needle=projectile(24, -38))))
        for _ in range(19):
            self.agent.step(state(boss, y=30, ground=False))
        self.assertIn("j", "".join(self.agent.step(state(boss)) for _ in range(4)))

    def test_unrelated_fast_sprite(self):
        row = state(enemy(25, anim="G Dash", vx=-25),
                    needle=enemy(22, anim="G Dash Effect", name="Hit GDash",
                                 kind="projectile", vx=-25))
        self.assertIn("j", self.agent.step(row))
        self.assertEqual(self.agent.phase, "dash")

    def test_invalid_projectile(self):
        obs = state(enemy(27, anim="Throw"), needle=projectile("bad", -38))
        self.assertIn("j", self.agent.step(obs))

    def test_no_weapon_in_sphere(self):
        for phase in ("Sphere Antic G", "Sphere Antic A", "Sphere Attack"):
            self.assertEqual(self.agent.step(state(enemy(23, anim=phase), mp=99)), "l")

    def test_observed_return_only(self):
        row = state(enemy(25, anim="Throw"), needle=projectile(14, 38))
        self.assertIn("j", self.agent.step(row))
        self.assertEqual(self.agent.reason, "needle-back")

    def test_wall_escape_jumps(self):
        row = state(enemy(18.4), x=15.7)
        self.assertIn("j", self.agent.step(row))
        row.update(y=30, vy=15.0, ground=False)
        self.assertIn("r", self.agent.step(row))


    def test_close_turn_does_not_oscillate(self):
        x, face = 20.0, -1
        for _ in range(12):
            keys = self.agent.step(state(enemy(21.6, anim="Hard Land"), x=x, face=face))
            if "a" in keys:
                self.assertEqual(face, 1)
                return
            if "r" in keys or "l" in keys:
                face = 1 if "r" in keys else -1
                x += face * .2075
        self.fail("未能转向并出刀")


class SyntheticTrajectoryTests(unittest.TestCase):
    """高度和碰撞边界都是测试假设。覆盖两侧和 0/25/50 ms 输入延迟。"""

    def test_fixed(self):
        from itertools import product
        distances = [1.6, 2, 3.5, 5, 7, 9, 11, 13, 16, 19]
        for kind, visible in [("dash", True), ("needle", True), ("needle", False)]:
            holds = [.05, .2, .35] if kind == "needle" else [0]
            matrix = product((-1, 1), distances, [(0, 0), (1, 0), (1, 1)], [0, 1, 2], holds)
            for side, d, (lag, offset), delay, hold in matrix:
                with self.subTest(kind=kind, side=side, d=d, lag=lag, offset=offset,
                                  hold=hold, delay=delay, visible=visible):
                    overlaps, _, _ = trace(kind, d, side=side, latency=delay,
                                           visible=visible, lag=lag, offset=offset, hold=hold)
                    self.assertFalse(overlaps)

    def test_seeded(self):
        for kind, visible in [("dash", True), ("needle", True), ("needle", False)]:
            rng = random.Random(714)
            for i in range(600):
                d = round(rng.uniform(1.5, 19.8), 1)
                hold = round(rng.uniform(.02, .45), 2)
                length = round(rng.uniform(14, 18.8), 1)
                lag, offset = rng.choice([0, 1]), rng.choice([0, 1])
                delay, side = rng.randint(0, 2), rng.choice([1, -1])
                with self.subTest(kind=kind, visible=visible, i=i, d=d, hold=hold, length=length):
                    overlaps, _, _ = trace(kind, d, side=side, latency=delay, hold=hold,
                                           visible=visible, lag=lag, offset=offset, length=length)
                    self.assertFalse(overlaps)


if __name__ == "__main__":
    unittest.main()
