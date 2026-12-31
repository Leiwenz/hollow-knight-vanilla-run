"""Offline, deterministic tests. All positions, velocities and attack times are synthetic."""
from itertools import product
import unittest

from moss_guard import MossKnight


def enemy(name="Moss Knight", anim="Shield Front", x=5, y=10.6, **kw):
    return dict({"kind": "enemy", "name": name, "anim": anim,
                 "x": x, "y": y, "vx": 0., "vy": 0., "h": 2.8}, **kw)


def frame(*foes, **kw):
    return dict({"scene": "Fungus1_21", "control": True, "x": 0., "y": 10., "ground": True,
                 "face": 1, "hp": 5, "mp": 0, "spells": 1, "enemies": list(foes)}, **kw)


def duel(direction, mp, combo, gap, dt, speed, bounds, spells=1):
    """Stress a simplified flat-floor duel with one or two lunges per cycle.

    Motion, event durations, contact distances, and recoil are test assumptions.
    Success only means no overlap in this model. No game, file or device access.
    """
    policy = MossKnight(bounds)
    x, y, vy = -.5 * gap * direction, 0., 0.
    foe, hp = -x, 50
    anim, age, attack_side = "Shield Front", 0., 0
    last, nail_at = "", -1.
    for i in range(round(24 / dt)):
        t = dt * i
        side = 1 if foe >= x else -1
        lunging, vx = False, 0.
        if anim == "Shield Front":
            if abs(foe - x) < 3.65:
                anim, age, attack_side = "Slash", 0., side
            else:
                vx = -side * speed
        if anim in ("Slash", "Slash 2"):
            if age > .38:
                anim = "Slash 2" if combo and anim == "Slash" else "Slash End"
                age = 0.
            elif age > .21:
                vx, lunging = -attack_side * 9., True
        elif anim == "Slash End" and age > .43:
            anim, age = "Shield Front", 0.
        key = policy.step(frame(enemy("Moss Knight (1)", anim, foe, vx=vx),
                                now=t, mp=mp, spells=spells, ground=y <= 0., attacking=t - nail_at < .35,
                                x=x, y=10 + y, vy=vy, face=direction))
        assert set(key) <= set("lrudjaf") and not ({"l", "r"} <= set(key))
        assert not ({"u", "d"} <= set(key)) and not ({"a", "f"} <= set(key))
        move = ("r" in key) - ("l" in key)
        direction = move or direction
        if "j" in key and "j" not in last and y <= 0.:
            vy = 21.
        if "f" in key:
            assert spells and mp >= 33 and direction == side
            mp -= 33
            hp -= 15
            x -= .33 * direction
        if "a" in key:
            assert t - nail_at >= .41
            nail_at = t
            if "d" in key:
                if abs(foe - x) <= 1.45 and 1.9 <= y <= 4.1 and anim in ("Slash", "Slash 2", "Slash End"):
                    vy, hp, mp = 15., hp - 5, mp + 11
            else:
                assert direction == side
                if abs(foe - x) < 3. and anim == "Slash End":
                    hp, mp, x = hp - 5, mp + 11, x - .24 * side
        if hp <= 0:
            return "clear"
        if y < 1.9 and abs(foe - x) < 1.14:
            return "body"
        if lunging and y < 2.25 and 0. < attack_side * (foe - x) < 3.25:
            return "blade"
        x += 8.4 * dt * move
        left, right = bounds or (-8, 8)
        if not left <= x <= right:
            return "edge"
        foe += vx * dt
        age += dt
        y = max(0., y + vy * dt - 27 * dt ** 2)
        vy = vy - 54 * dt if y > 0. else 0.
        last = key
    return "timeout"


class MossTests(unittest.TestCase):
    def test_flat_duels(self):
        # 576 runs, varying low/full MP, facing, opening, walking speed and sample period.
        for args in product((-1, 1), (0, 33, 66, 99), (False, True), (5., 6.6, 8.),
                            (.025, .030), (1.2, 1.65, 2.5), (None, (-8., 8.))):
            with self.subTest(args=args):
                self.assertEqual(duel(*args), "clear")

    def test_explicit_edges_and_no_spell(self):
        for args in product((-1, 1), (0, 33, 66, 99), (False, True), (6.6,),
                            (.02, .025, .03, .035), (1.65,), ((-4.25, 4.25), (-4.5, 4.5), (-6., 6.))):
            with self.subTest(args=args):
                self.assertEqual(duel(*args), "clear")
        for sign, combo in product((-1, 1), (False, True)):
            self.assertEqual(duel(sign, 0, combo, 6.6, .025, 1.65, None, spells=0), "clear")

    def test_zote_hard_stop_even_mid_jump(self):
        for room in ("Fungus1_20", "Fungus1_20_v02", "Fungus1_20_alt", "FUNGUS1_20B",
                     " Fungus1_20_v03 ", "Fungus1_20 (Clone)", "Fungus1_200", "", "Town"):
            ai = MossKnight()
            self.assertIn("j", ai.step(frame(enemy(anim="Slash", x=3.4))))
            for t in (0., .025, .2, 10.):
                self.assertEqual(ai.step(frame(enemy(anim="Slash End", x=2), enemy("Grass Ball", x=1),
                                               scene=room, mp=99, now=t)), "")
                self.assertFalse(ai.active)
            self.assertEqual(ai.step(frame()), "")

    def test_stale_jump_and_interrupt(self):
        ai = MossKnight()
        s = frame(enemy(anim="Slash", x=3.), now=1.)
        self.assertEqual([ai.step(s) for _ in range(3)], ["j", "j", ""])
        self.assertEqual(ai.step(dict(s, now=1.025)), "j")
        self.assertEqual(ai.step(dict(s, now=1.025, control=False)), "")
        self.assertEqual(ai.step(dict(s, now=1.025)), "")

    def test_control_gates_and_ignored_targets(self):
        for override in (dict(control=False), dict(dead=True), dict(transition=True),
                         dict(paused=True), dict(bench=True), dict(hp=0), dict(x=float("nan"))):
            ai = MossKnight()
            self.assertEqual(ai.step(frame(enemy(), mp=99, **override)), "")
            self.assertFalse(ai.active)
        ai = MossKnight()
        self.assertEqual(ai.step(frame(enemy("Mega Moss Charger"), enemy("Moss Knight Control"),
                                       enemy("Vengefly King"), enemy(y=15.), enemy(anim="Death Air"),
                                       enemy("Moss Knight", kind="hazard"), mp=99)), "")
        self.assertFalse(ai.active)

    def test_shield_cast_aim_hold_and_cooldown(self):
        for name in ("Moss Knight", "Moss Knight B", "Moss Knight C", "Moss Knight (1)(Clone)"):
            ai = MossKnight()
            foe = enemy(name)
            self.assertEqual(ai.step(frame(foe, mp=99, face=-1, now=0.)), "r")
            self.assertEqual(ai.step(frame(foe, mp=99, now=.025)), "f")
            self.assertEqual(ai.step(frame(foe, mp=99, now=.025)), "")
            self.assertTrue(ai.active)
            self.assertEqual(ai.step(frame(foe, mp=66, now=.2)), "")
            self.assertEqual(ai.step(frame(foe, mp=66, now=.6)), "f")
        for override in (dict(mp=32), dict(mp=99, spells=0), dict(mp=33, hp=2), dict(mp=99, attacking=True)):
            self.assertNotIn("f", MossKnight().step(frame(enemy(), **override)))
        self.assertEqual(MossKnight(bounds=(-.2, 6)).step(frame(enemy(), mp=99)), "r")

    def test_no_chasing_evade_or_front_shield(self):
        ai = MossKnight()
        for anim in ("Evade", "Shield Front", "Shield Top Bump", "Dormant 1", "Dormant 2"):
            self.assertEqual(ai.step(frame(enemy(anim=anim, x=3.1))), "")
        self.assertEqual(ai.step(frame(enemy(anim="Slash End", x=2.6))), "a")
        self.assertIn("j", ai.step(frame(enemy(anim="Slash Quick", x=3.2))))
        self.assertIn("j", ai.step(frame(enemy(anim="Slash 2", x=3.1), ground=False, vy=12, y=11.2)))
        self.assertNotIn("a", ai.step(frame(enemy(anim="Shield Top", x=1.), ground=False, y=13., vy=1)))

    def test_thorn_pair(self):
        ai = MossKnight()
        thorn = enemy("Grass Ball", "", x=2.3, y=10., kind="projectile", vx=-10.)
        self.assertEqual(ai.step(frame(enemy(anim="Shoot"), thorn, mp=99, now=0.)), "a")
        self.assertEqual(ai.step(frame(thorn, now=.25)), "j")
        self.assertIn("j", ai.step(frame(thorn, now=.275, ground=False, y=10.4)))
        self.assertEqual(MossKnight().step(frame(enemy("Grass Ball", x=.3, y=12, vy=-8))), "ua")
        self.assertEqual(MossKnight().step(frame(enemy("Grass Ball", x=2., vx=10))), "")

    def test_runner_and_charger(self):
        for name in ("Mossman_Runner (1)", "MossmanRunner", "Mosskin"):
            self.assertEqual(MossKnight().step(frame(enemy(name, "Attack Lunge", 3., vx=-12))), "j")
            self.assertEqual(MossKnight().step(frame(enemy(name, "Attack Cooldown", 2.2))), "a")
        ai = MossKnight()
        self.assertEqual(ai.step(frame(enemy("Moss Charger 1 (2)", "Charge", 3., vx=-14), mp=99, now=0.)), "a")
        self.assertEqual(ai.step(frame(enemy("Moss Charger", "TurnRun", 4.), mp=99, now=.50)), "f")
        self.assertEqual(ai.step(frame(enemy("Moss Charger", "Escape", 5.), mp=99, now=1.)), "")
        self.assertEqual(ai.step(frame(enemy("Moss Walker (2)", "Walk", 2.2), now=1.5)), "a")

    def test_charging_sequences(self):
        # Eight leaf-removal sequences and 56 runs with different warning durations.
        for sign, speed, warning in product((-1, 1), (8, 12, 16, 20),
                                            (None, 0., .15, .25, .5, .65, .8, 1.)):
            with self.subTest(sign=sign, speed=speed, warning=warning):
                self._crossing(sign, speed, warning)

    def _crossing(self, sign, speed, warning):
        charger = warning is None
        name = "Moss Charger" if charger else "Mossman_Runner"
        ai = MossKnight(bounds=(-5., 5.))
        foe = (5.8 if charger else 3.8) * sign
        x = y = vy = 0.
        face, last, nail_at, stripped = 1, "", -1., None
        dt = .025
        for i in range(120):
            t = i * dt
            if charger:
                if stripped is None:
                    anim, vx = "Charge", -sign * speed
                elif t - stripped < .175:
                    anim, vx = "Stun", 0.
                else:
                    anim, vx = "Run", .75 * sign * speed
            elif t < warning:
                anim, vx = "Attack Anticipate", 0.
            elif abs(foe) < 4:
                anim, vx = "Attack Lunge", -sign * speed
            else:
                anim, vx = "Attack Cooldown", 0.
            obj = enemy(name, anim, foe, y=10.1, h=1.8, vx=vx)
            k = ai.step(frame(obj, now=t, x=x, y=10. + y, vy=vy, ground=y <= 0.,
                              face=face, mp=99 if charger else 0, attacking=t - nail_at < .35))
            if stripped is None and y < 1.65:
                self.assertGreaterEqual(abs(foe - x), 1.25)
            if "a" in k:
                nail_at = t
                if "d" in k and 1.65 < y < 3.3 and abs(foe - x) < 1.45:
                    vy = 15.
            if (charger and stripped is None and .05 <= t - nail_at < .16
                    and 0. < (foe - x) * face <= 2.9 and y < 1.1):
                stripped = t
            if "f" in k:
                self.assertIsNotNone(stripped)
                self.assertGreater((foe - x) * face, 0.)
                self.assertLess(y, 1.1)
                return
            if anim == "Attack Cooldown" and y <= 0.:
                return
            move = ("r" in k) - ("l" in k)
            face = move or face
            if "j" in k and "j" not in last and y <= 0.:
                vy = 21.
            x += move * 8.4 * dt
            y = max(0., y + vy * dt - 27 * dt ** 2)
            vy = vy - 54 * dt if y > 0. else 0.
            foe += vx * dt
            last = k
        self.fail("No clear passage or no spell after stripping the leaves")

    def test_shaker_cloud_and_missing_corpse(self):
        ai = MossKnight()
        self.assertEqual(ai.step(frame(enemy("Mossman_Shaker", "Attack", 2.), now=0.)), "l")
        self.assertEqual(ai.step(frame(now=.1)), "l")
        self.assertEqual(ai.step(frame(x=-2.5, now=.5)), "")
        self.assertTrue(ai.active)
        self.assertEqual(ai.step(frame(now=2.)), "")
        self.assertFalse(ai.active)
        corpse = enemy("Corpse_Mossman_Shaker", "Death Land", -2.5, kind="hazard")
        self.assertEqual(ai.step(frame(corpse, now=2.1)), "r")
        self.assertEqual(ai.step(frame(corpse, now=4.)), "")
        self.assertFalse(ai.active)
        trapped = MossKnight(bounds=(-.1, 3))
        self.assertEqual(trapped.step(frame(enemy("Gas Hit Box", "", 1.8, kind="hazard"))), "j")


if __name__ == "__main__":
    unittest.main()
