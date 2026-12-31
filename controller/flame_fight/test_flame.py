import unittest
from copy import deepcopy

from flame_fight import Flame


def enemy(**kw):
    return dict(dict(kind="enemy", name="Flamebearer Small", anim="Idle",
                     x=12., y=8., vx=0., vy=0.), **kw)


def frame(*enemies, **kw):
    return dict(dict(scene="Fungus1_10", game="PLAYING", x=10., y=8.,
                     vx=0., vy=0., hp=5, ground=True, control=True, face=1,
                     nail=5, mp=33, spells=1, dash=True, enemies=list(enemies)), **kw)


def pilot(**kw):
    return Flame(0, 20, 8, **kw)


class TestFlame(unittest.TestCase):
    def test_target_and_frame_unchanged(self):
        for name in ("Flamebearer Small", "Flamebearer Med(Clone)", "Grimmkin Master"):
            s = frame(enemy(name="Grimmchild", x=9), enemy(name=name), nail=9)
            saved = deepcopy(s)
            self.assertEqual(pilot()(s, 0), "a")
            self.assertEqual(saved, s)
        self.assertEqual(pilot(names="Custom")(frame(enemy(name="Custom")), 0), "a")

    def test_exclusions(self):
        for fields in [dict(name="Grimmchild"), dict(name="Grimm Child Lv 2"),
                       dict(kind="projectile"), dict(name="Flamebearer Large"),
                       dict(name="Flamebearer Spawn"), dict(invincible=True),
                       dict(invulnerable=True), dict(vulnerable=False),
                       *(dict(anim=a) for a in ("Tele In", "Tele Out", "Death",
                                               "Spawn", "Invul", "Unknown", ""))]:
            self.assertFalse(pilot()(frame(enemy(**fields)), 0), fields)

    def test_quick_cast(self):
        s = frame(enemy(x=17))
        p = pilot()
        self.assertEqual(p(dict(s, face=-1), 0), "r")
        self.assertEqual(p(s, .03), "f")
        self.assertEqual(p(s, .06), "")
        for args in (dict(mp=32), dict(spells=0), dict(attacking=True)):
            self.assertNotIn("f", pilot()(dict(s, **args), 0))
        self.assertNotIn("f", pilot(cast=False)(s, 0))

    def test_cooldown(self):
        p = pilot()
        s = frame(enemy())
        self.assertEqual([p(s, t) for t in (0, .025, .10, .35, .48)],
                         ["a", "a", "", "", "a"])

    def test_jump_and_upslash(self):
        e = enemy(x=10.5, y=12.)
        p = pilot()
        self.assertEqual(p(frame(e), 0), "j")
        self.assertEqual(p(frame(e, ground=False, y=8.8), .05), "j")
        self.assertEqual(p(frame(e, ground=False, y=9.6), .12), "ua")
        self.assertEqual(p(frame(e, ground=False, y=9.2), .22), "")
        self.assertNotIn("j", pilot(jump=False)(frame(e), 0))

    def test_dodge_paths(self):
        self.assertEqual(pilot()(frame(enemy(anim="Dash", x=15, vx=-20)), 0), "j")
        shot = enemy(kind="projectile", name="Flameball Shot", x=6, vx=18)
        self.assertEqual(pilot()(frame(shot, enemy(anim="Tele Out")), 0), "j")
        dive = enemy(anim="Dash", x=10.2, y=11, vy=-21)
        self.assertEqual(pilot()(frame(dive), 0), "lc")
        self.assertEqual(pilot()(frame(dive, dash=False), 0), "l")
        self.assertEqual(Flame(5, 15, 8)(frame(dive), 0), "l")
        self.assertEqual(Flame(0, 12, 8)(frame(dive, face=1), 0), "l")

    def test_interrupts(self):
        p = pilot()
        self.assertEqual(p(frame(enemy()), 0), "a")
        self.assertEqual(p(frame(enemy(), hp=4), .025), "")
        self.assertEqual(p(frame(enemy(), hp=4, control=False), .05), "")
        self.assertEqual(p(frame(enemy(), hp=4, control=False), .3), "")
        self.assertEqual(p(frame(enemy(), hp=4, control=False), .6), "")
        self.assertIsNone(p(frame(enemy(), hp=4, control=False), .91))
        self.assertEqual(p.reason, "lost-control")
        p = pilot()
        self.assertEqual(p(frame(enemy(x=10, y=12)), 0), "j")
        self.assertIsNone(p(frame(enemy(anim="Death")), .025))
        self.assertEqual(p.reason, "death-animation")

    def test_platform_margins(self):
        for left, right in ((0, 20), (8.5, 11.5), (9.3, 10.7)):
            for i in range(41):
                x = left+(right-left)*i/40
                for direction in (-1, 1):
                    for e in (enemy(x=x+direction*5),
                              enemy(x=x+direction*.2, y=11, vy=-21, anim="Dash")):
                        key = Flame(left, right, 8, cast=False)(frame(e, x=x), 0) or ""
                        margin = 7.2 if "c" in key else 2.
                        if "l" in key:
                            self.assertGreaterEqual(x-left, margin)
                        if "r" in key:
                            self.assertGreaterEqual(right-x, margin)

    def test_stop_latches(self):
        for s in (frame(enemy(), hp=2), frame(enemy(), x=20.1),
                  frame(enemy(), y=7, ground=False), frame(enemy(), paused=True),
                  frame(enemy(), scene="Town"), frame(enemy(), x=float("nan")),
                  frame(enemy(), enemy()), frame(enemy(anim="Death")), {}):
            p = pilot()
            self.assertIsNone(p(s, 0))
            self.assertIsNone(p(frame(enemy()), .03))
        p = pilot()
        p(frame(enemy()), 0)
        self.assertIsNone(p(frame(enemy()), .4))

    def test_absence_not_victory(self):
        p = pilot()
        self.assertEqual(p(frame(enemy()), 0), "a")
        for i in range(1, 11):
            self.assertEqual(p(frame(), i*.25), "")
        self.assertIsNone(p(frame(), 2.75))
        self.assertEqual(p.reason, "lost")

    def test_fast_dash_bounce(self):
        p = pilot()
        def dive(x):
            return enemy(x=x, y=9, vx=-35, vy=-21, anim="Dash")
        self.assertEqual(p(frame(dive(19)),0), "")
        self.assertEqual(p(frame(dive(17)),.052), "j")
        self.assertEqual(p(frame(dive(14),ground=False,y=9),.15),"da")
        self.assertIsNotNone(p(frame(ground=False,y=13.25),.36))

    def test_face_spell_before_low_dash(self):
        p=pilot()
        aim=enemy(x=18,y=9,anim="Dash Antic")
        self.assertEqual(p(frame(aim,face=-1),0),"r")
        self.assertEqual(p(frame(aim),.035),"f")
        self.assertNotEqual(pilot()(frame(aim,mp=30),0),"f")
