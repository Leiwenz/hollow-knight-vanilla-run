import unittest
from copy import deepcopy

from aspid import Aspid


def target(x, y, name="Spitter", kind="enemy", vx=0., vy=0.):
    return dict(x=x, y=y, name=name, kind=kind, vx=vx, vy=vy, anim="Idle")


def state(*enemies, **extra):
    s = dict(scene="Crossroads_08", x=19., y=12.408, face=1, ground=True,
             hp=3, mp=33, control=True, enemies=list(enemies))
    s.update(extra)
    return s


class TestAspid(unittest.TestCase):
    def test_turn_first(self):
        foe = target(16.55, 12.2)
        a = Aspid()
        self.assertEqual(a.step(state(foe)), "l")
        self.assertEqual(a.step(state(foe, face=-1)), "a")

    def test_vertical_aim(self):
        self.assertEqual(Aspid().step(state(target(19.2, 14.7))), "ua")
        self.assertEqual(Aspid().step(state(target(19.2, 14.7), y=17, ground=False)), "da")
        self.assertIn("j", Aspid().step(state(target(19.2, 17.1))))
        self.assertIn("j", Aspid().step(state(target(21.3, 15.5))))

    def test_avoid_incoming(self):
        low = target(21.7, 11.7, "Enemy Shot", "projectile", -12, 0)
        high = target(19, 15.8, "Enemy Shot", "projectile", 0, -12)
        self.assertIn("j", Aspid().step(state(low)))
        self.assertEqual(Aspid(home=19).step(state(high)), "l")
        low["vx"] = 12
        self.assertEqual(Aspid(home=19).step(state(low)), "")

    def test_hold_then_release(self):
        a = Aspid()
        seq = [a.step(state(target(21.3, 12.4), now=.025*i)) for i in range(30)]
        self.assertEqual(seq[:3], ["a", "a", "a"])
        self.assertFalse(any("a" in k for k in seq[3:19]))
        self.assertEqual(seq[19], "a")

    def test_safety(self):
        foe = target(21.4, 12.2)
        for flag in (dict(dead=True), dict(transition=True), dict(control=False),
                     dict(paused=True), dict(hp=0), dict(scene="Town")):
            a = Aspid()
            self.assertEqual(a.step(state(foe)), "a")
            self.assertEqual(a.step(state(foe, **flag)), "")

    def test_quiet_gap(self):
        a = Aspid()
        s = state(target(21.4, 12.1), target(17.8, 16.4))
        before = deepcopy(s)
        self.assertEqual(a.step(s), "a")
        self.assertEqual(s, before)
        self.assertTrue(a.seen)
        for _ in range(40):
            self.assertNotIn("b", a.step(state()))
        self.assertAlmostEqual(a.quiet, 1.)
        a.step(state(target(26.5, 13.2)))
        self.assertEqual(a.quiet, 0.)

    def test_no_chase_over_edge(self):
        self.assertNotIn("r", Aspid().step(state(target(29., 13.), x=21.1)))
        self.assertNotIn("l", Aspid().step(state(target(10., 13.), x=16.1)))

    def test_opening_jump(self):
        foe = target(31.55, 15.32)
        a = Aspid()
        self.assertEqual(a.step(state(foe, x=16.428, now=0.)), "r")
        self.assertEqual(a.step(state(foe, x=21.38, now=.025)), "rj")
        for i in range(1, 26):
            keys = a.step(state(foe, x=21.38+.2075*i, y=17.8, ground=False,
                                vy=15.7 if i < 10 else -1., now=(i+1)*.025))
            self.assertEqual(keys, "rj")
        strike = state(foe, x=26.78, y=17.55, vy=-7.6, ground=False, now=.675)
        self.assertEqual(a.step(strike), "rja")
        a.step(state(foe, x=27.46, y=15.328, now=.89))
        self.assertEqual(a.platform, (26.63, 27.45, 28.28))
        self.assertEqual(a.crossing, 0.)

    def test_custom_lane(self):
        a = Aspid(home=20.4, left=16., right=21.)
        self.assertEqual(a.step(state(target(31.55, 15.3), x=21.1)), "")
        self.assertEqual(a.step(state(x=20.4)), "")

    def test_elevated_wall(self):
        foe = target(27.3, 10.6)
        a = Aspid()
        self.assertEqual(a.step(state(foe, x=33.83, y=8.408, face=-1)), "j")
        self.assertIn("l", a.step(state(foe, x=33.83, y=10.45, vy=15.7, ground=False, face=-1)))

    def test_approaching_target(self):
        a = Aspid()
        foe = target(36.8, 14.45, vx=4., vy=1.2)
        self.assertIn("j", a.step(state(foe, x=31.6, y=10.408)))
        strike = state(foe, x=32.975, y=13.77, vx=8.3, vy=14.75, ground=False)
        self.assertIn("a", a.step(strike))

    def test_two_shots_no_opposing_keys(self):
        a = Aspid()
        for i in range(28):
            t = .025*i
            shots = [target(33.85+13.4*t, 10.56-6.9*t, "Spitter Shot R", "projectile", 13.4, -6.9),
                     target(31.1+13.7*t, 12.9-6.2*t, "Spitter Shot R", "projectile", 13.7, -6.2)]
            inputs = a.step(state(*shots, target(31.3, 11.4), x=37.66, y=8.408, face=-1, now=t))
            self.assertLessEqual(len(set(inputs) & set("lr")), 1)
            self.assertLessEqual(len(set(inputs) & set("ud")), 1)
            self.assertLessEqual(set(inputs), set("lrudja"))


if __name__ == "__main__":
    unittest.main()
