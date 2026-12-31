"""纯输入/输出回归，无需安装游戏。python -B -m unittest discover -s fight"""

import copy
import random
import unittest

if __package__:
    from .false_knight import FalseKnight, Tuning
else:
    from false_knight import FalseKnight, Tuning


def enemy(anim="Idle", x=4.5, y=2, w=9.57, h=6.1, name="False Knight New", **kw):
    return dict(name=name, x=x, y=y, anim=anim, w=w, h=h, vx=0, vy=0, kind="enemy") | kw


def head(x=1.9, **kw):
    return enemy("Head Idle", x=x, y=.4, w=1.83, h=1.86, name="Head", **kw)


def wave(x, vx, y=0):
    return enemy("", x=x, y=y, vx=vx, w=1.2, h=1.2, name="Shockwave Wave(Clone)", kind="projectile")


def barrel(x, y=3, vy=-11):
    return enemy("", x=x, y=y, vy=vy, w=1.1, h=1.1, name="Falling Barrel", kind="hazard")


def frame(*objects, **kw):
    return dict(x=0, y=0, vx=0, vy=0, hp=5, mp=0, ground=True, face=1, enemies=list(objects)) | kw


class Battle(unittest.TestCase):
    def setUp(self):
        self.fk = FalseKnight()

    def test_neutral_and_no_mutation(self):
        for s in (None, {}, frame(), frame(enemy(name="Zombie Hornhead")),
                  frame(enemy(), paused=True), frame(enemy(), hp=0),
                  frame(enemy(), x=float("inf")), frame({"x": None, "y": 0, "name": "Head"})):
            self.assertEqual("", self.fk.step(s))
        s = frame(enemy(), wave(20, -10), barrel(5))
        backup = copy.deepcopy(s)
        self.fk.step(s)
        self.assertEqual(s, backup)

    def test_nail_interval_and_release(self):
        out = [self.fk.step(frame(enemy())) for _ in range(49)]
        self.assertEqual([0, 1, 15, 16, 30, 31, 45, 46], [i for i, v in enumerate(out) if v == "a"])
        self.fk.reset()
        self.assertEqual("a", self.fk.step(frame(enemy())))
        self.assertEqual("l", self.fk.step(frame(enemy("Attack Antic", x=6.0))))

    def test_body_spacing_and_turn(self):
        for sign, approach, retreat in ((1, "r", "l"), (-1, "l", "r")):
            fk = FalseKnight()
            self.assertEqual(approach, fk.step(frame(enemy(x=sign * 7), face=sign)))
            self.assertEqual(approach, fk.step(frame(enemy(x=sign * 4.5), face=-sign)))
            self.assertEqual("a", fk.step(frame(enemy(x=sign * 4.5), face=sign)))
            self.assertEqual(retreat, fk.step(frame(enemy(x=sign * 3.7), face=sign)))
            self.assertEqual(retreat, fk.step(frame(enemy("Run", x=sign * 6), face=sign)))

    def test_windup_swing_recover_body_is_stationary(self):
        for a, x, w, h in (("Idle", 7.9, 9.57, 6.1), ("Attack Antic", 9.3, 8.5, 5.8),
                           ("Attack", 4.75, 8.3, 5.3), ("Attack Recover", 8.45, 7.88, 7.67)):
            key = self.fk.step(frame(enemy(a, x=x, w=w, h=h)))
            self.assertAlmostEqual(self.fk._body_x, 7., places=2)
            self.assertEqual("l" if a in {"Attack", "Attack Antic"} else "r", key)

    def test_jump_timed_against_wave(self):
        self.assertEqual("", self.fk.step(frame(wave(6, -14))))
        out = [self.fk.step(frame(wave(3, -14)))] + [
            self.fk.step(frame(enemy(x=12), ground=False, vy=12)) for _ in range(7)]
        self.assertEqual(["j"] * 7, out[:7])
        self.assertNotIn("j", out[7])
        self.assertEqual("", self.fk.step(frame(wave(2, -14))))
        for obj in (wave(-2, -12), wave(2, 12), wave(2, -12, 8)):
            self.assertNotIn("j", FalseKnight().step(frame(obj)))
        self.assertEqual("j", FalseKnight().step(frame(wave(-2, 0))))
        self.assertEqual("j", FalseKnight().step(frame(wave(-3.8, 18))))

    def test_slam_is_not_rage_or_jump_attack(self):
        for a in ("Attack", "Rage", "Jump Attack Hit 2", "Attack Antic"):
            fk = FalseKnight()
            out = [fk.step(frame(enemy(a, x=6.25, w=8.4, h=5.5))) for _ in range(7)]
            self.assertEqual(a == "Attack", any("j" in v for v in out))

    def test_jump_under_requires_clearance_and_commitment(self):
        self.assertEqual("l", self.fk.step(frame(enemy("Jump Attack Up", x=5, y=3, vy=6, vx=-8))))
        self.assertEqual("r", self.fk.step(frame(enemy("Jump Attack Up", x=5, y=6, vy=6, vx=-8))))
        self.assertEqual("r", self.fk.step(frame(enemy("Jump Attack Up", x=1, y=6, vy=-5, vx=-8))))
        self.assertEqual("", self.fk.step(frame(enemy("Jump Attack Hit 3", x=-5, y=4, vy=-8, vx=-8))))
        self.assertEqual("l", FalseKnight().step(frame(enemy("Jump Attack Up", x=5, y=6, vy=-5, vx=-8))))

    def test_dont_walk_into_early_landing(self):
        airborne = enemy("Jump Attack Up", x=5.9, y=6.5, vy=6, vx=-9)
        landing = enemy("Jump Attack Up", x=5.9, y=3.5, vy=-11, vx=0)
        self.assertEqual("r", self.fk.step(frame(airborne)))
        self.assertEqual("l", self.fk.step(frame(landing, head(), hp=1, mp=99)))
        self.assertEqual("abort_cross", self.fk.reason)
        trapped = FalseKnight(Tuning(right=1.))
        self.assertNotEqual("r", trapped.step(frame(airborne)))

    def test_focus_holds_through_drain_and_releases_on_heal(self):
        for i in range(40):
            key = self.fk.step(frame(head(), hp=3, mp=max(0, 33-i)))
            self.assertEqual("b", key)
        self.assertNotIn("b", self.fk.step(frame(head(), hp=4, mp=50)))
        self.assertNotIn("b", self.fk.step(frame(head(), hp=4, mp=50)))
        for _ in range(15):
            self.assertEqual("l", self.fk.step(frame(enemy("Stun Recover"), hp=4, mp=60)))
        self.assertEqual("b", self.fk.step(frame(head(), hp=4, mp=60)))

    def test_focus_guard_and_timeout(self):
        for kw in (dict(hp=5, mp=99), dict(hp=3, mp=32), dict(hp=3, mp=99, ground=False),
                   dict(hp=3, mp=99, vx=8.3)):
            self.assertNotIn("b", FalseKnight().step(frame(head(), **kw)))
        self.assertNotIn("b", FalseKnight().step(frame(enemy(), hp=1, mp=99)))
        keys = [self.fk.step(frame(head(), hp=3, mp=50)) for _ in range(95)]
        self.assertLessEqual(keys.count("b"), 50)
        self.assertIn("a", keys[52:])

    def test_focus_cancel_on_danger_and_damage(self):
        for hazard in (wave(2, -13), barrel(.5)):
            fk = FalseKnight()
            self.assertEqual("b", fk.step(frame(head(), hp=3, mp=55)))
            key = fk.step(frame(head(), hazard, hp=3, mp=40))
            self.assertNotIn("b", key)
            self.assertTrue(key)
        self.assertEqual("b", self.fk.step(frame(head(), hp=4, mp=40)))
        self.assertNotIn("b", self.fk.step(frame(head(), hp=3, mp=39)))

    def test_rage_retreat_before_focus(self):
        self.assertEqual("l", self.fk.step(frame(enemy("Rage", x=7), hp=2, mp=33)))
        for i in range(1, 16):
            self.fk.step(frame(enemy("Rage", x=7), x=-i*.249, vx=-8.3, hp=2, mp=33))
        self.assertEqual("b", self.fk.step(frame(enemy("Rage", x=7), x=-4, hp=2, mp=33)))
        self.assertNotIn("b", self.fk.step(frame(enemy("Rage", x=7), barrel(-4), x=-4, hp=2, mp=20)))

    def test_barrel_direction_and_escape(self):
        self.assertEqual("l", self.fk.step(frame(enemy(x=10), barrel(.55, y=4.5))))
        self.assertEqual("r", self.fk.step(frame(enemy(x=10), barrel(-.55, y=4.5))))
        self.assertEqual("ua", FalseKnight().step(frame(enemy(x=10), barrel(0, y=1.6))))
        self.assertEqual("a", FalseKnight().step(frame(enemy(), barrel(0, y=2, vy=8))))

    def test_wave_and_falling_barrel_same_tick(self):
        for offset, key in ((.7, "lj"), (-.7, "rj")):
            fk = FalseKnight()
            self.assertEqual(key, fk.step(frame(wave(2, -10), barrel(offset, y=6))))
        # 不能闪进锤下。即使桶在左侧，右侧仍为近身砸锤时也要向左跳。
        out = FalseKnight().step(frame(enemy("Attack Antic", x=7), wave(2, -10), barrel(-.7, y=6)))
        self.assertEqual("lj", out)

    def test_drop_takes_priority_over_healing(self):
        below = head(-5) | {"y": -6}
        self.assertEqual("l", self.fk.step(frame(below, hp=2, mp=77)))
        self.assertEqual("drop", self.fk.phase)
        self.assertEqual("b", self.fk.step(frame(below, x=-3.3, y=-6, hp=2, mp=77)))

    def test_high_head_and_false_targets(self):
        high = head() | {"y": 2.4}
        self.assertEqual("r", self.fk.step(frame(high)))
        self.assertEqual("ua", self.fk.step(frame(high, x=1.0)))
        for n in ("Staff Head", "Death Head", "Mace Head Bug", "Zombie Hornhead", "Ghost False Knight NPC"):
            self.assertEqual("", self.fk.step(frame(enemy(name=n), hp=2, mp=77)))

    def test_follow_drop_and_ignore_death(self):
        self.assertEqual("r", self.fk.step(frame(enemy("Death Fall", x=5, y=-5))))
        self.assertEqual("a", self.fk.step(frame(enemy("Stun Opened", x=6), head())))
        self.assertEqual("", self.fk.step(frame(enemy("Death Spaz"), head())))
        self.assertEqual("", self.fk.step(frame(enemy("Mace Emerge", name="Mace Head Bug"))))

    def test_run_in_recoil_and_no_body_contact(self):
        x = 0.
        attacks = []
        for i in range(160):
            cmd = self.fk.step(frame(enemy(x=9.9), x=x))
            x += .03 * 8.3 * (int("r" in cmd) - int("l" in cmd))
            if cmd == "a" and (not attacks or i - attacks[-1] > 1):
                self.assertLessEqual(9 - x, 3.8)
                attacks.append(i)
                x -= .55
            self.assertGreater(9 - x, 3.1)
        self.assertGreaterEqual(len(attacks), 9)

    def test_seeded_stream_has_legal_keys(self):
        rng = random.Random(397)
        fk = FalseKnight(Tuning(dt=.033, left=-10, right=10))
        for _ in range(1200):
            a = rng.choice(["Idle", "Attack", "Attack Antic", "Rage", "Stun Opened", "Stun Recover", "Jump", ""])
            objects = [enemy(a, x=rng.uniform(-12, 12), y=rng.uniform(1, 8), vy=rng.uniform(-4, 4))]
            if rng.random() < .2:
                objects.append(wave(rng.uniform(-7, 7), rng.choice([-13, 13])))
            if rng.random() < .3:
                objects.append(barrel(rng.uniform(-3, 3), rng.uniform(-1, 9)))
            out = fk.step(frame(*objects, hp=rng.randint(1, 5), mp=rng.randint(0, 99)))
            self.assertRegex(out, r"^(?:b|[lr]?j?|a|ua)$")


if __name__ == "__main__":
    unittest.main()
