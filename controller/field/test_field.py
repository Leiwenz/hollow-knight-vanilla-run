"""Offline, synthetic observations. No imports from the live pilot."""

import random
import unittest

from field import Field, FieldConfig


def foe(x=2, y=0, **extra):
    return dict({"x": x, "y": y, "vx": 0, "vy": 0, "w": 1.0, "h": 1.0,
                 "name": "Crawler", "anim": "Walk", "kind": "enemy"}, **extra)


def frame(*objects, **extra):
    return dict({"x": 0, "y": 0, "vx": 0, "vy": 0, "ground": True, "face": 1,
                 "hp": 5, "mp": 33, "enemies": list(objects)}, **extra)


class FieldTest(unittest.TestCase):
    def test_pass_through(self):
        for obj in (foe(8), foe(-1.65), foe(1, kind="hazard"), foe(1, kind="projectile"),
                    foe(anim="Death Start"), foe(w=6), foe(x=float("nan")), {}, None):
            self.assertEqual(Field().step(frame(obj), "rj"), "rj", obj)
        for intent in ("", "l", "rj", "d", "ja", "u", "b", "lc", "rf"):
            self.assertEqual(Field().step(frame(), intent), intent)

    def test_explicit_commands(self):
        for intent in ("a", "ub", "ldj", "rc", "df", "ju", "laj"):
            self.assertEqual(Field().step(frame(foe()), intent), intent)
        for state in (frame(foe(), hp=0), frame(foe(), x=None), {"enemies": [foe()]}):
            self.assertEqual(Field().step(state, "r"), "r")

    def test_slash_both_directions(self):
        for dx, key in ((1, "r"), (-1, "l")):
            s = frame(foe(11 + 2.6 * dx, 7), x=11, y=7, vx=dx * 8, face=dx)
            f = Field()
            self.assertEqual(f.step(s, key + "j"), key + "ja")
            self.assertEqual(f.action, "slash")

    def test_turn_first(self):
        f = Field()
        self.assertEqual(f.step(frame(foe(-2)), "l"), "l")
        self.assertEqual(f.action, "turn")
        self.assertEqual(f.step(frame(foe(-2), face=-1), "l"), "la")

    def test_air_and_ground(self):
        self.assertEqual(Field().step(frame(foe(0.3, 2.2)), "rj"), "rjua")
        self.assertEqual(Field().step(frame(foe(0.2, -1.9)), "r"), "r")
        for vy in (0, -5, -16):
            s = frame(foe(0.2, -1.9), ground=False, vy=vy)
            self.assertEqual(Field().step(s, "rj"), "rjda", vy)
        self.assertEqual(Field().step(frame(foe(0.2, -1.9), ground=False, vy=5), "rj"), "rj")

    def test_velocity_and_alignment(self):
        self.assertEqual(Field().step(frame(foe(2.92, vx=-10)), "r"), "ra")
        self.assertEqual(Field().step(frame(foe(2.1, vx=12)), "r"), "r")
        self.assertEqual(Field().step(frame(foe(2.2, 2.1)), "rj"), "rj")
        self.assertEqual(Field().step(frame(foe(0, 2.9, vy=-10)), "r"), "rua")

    def test_cooldown_and_bounded_retreat(self):
        f = Field()
        result = [f.step(frame(foe(1.25)), "r") for _ in range(19)]
        self.assertEqual(result, ["ra"] * 2 + ["l"] * 3 + [""] * 13 + ["ra"])

    def test_no_backstep_towards_second_threat(self):
        for danger in ("enemy", "hazard", "projectile"):
            f = Field()
            s = frame(foe(1.25), foe(-1.3, kind=danger))
            self.assertEqual([f.step(s, "r") for _ in range(3)], ["ra", "ra", ""])
            self.assertEqual(f.action, "brake")

    def test_jump_and_escape_override_retreat(self):
        f = Field()
        s = frame(foe(1.20))
        for _ in range(2):
            f.step(s, "r")
        self.assertEqual(f.step(s, "rj"), "rj")
        self.assertEqual(f.step(s, "l"), "l")
        self.assertEqual(f.step(dict(s, ground=False), "r"), "r")

    def test_whiff_does_not_chase_or_repeat(self):
        f = Field()
        s = frame(foe(2.35))
        self.assertEqual(f.step(s, "r"), "ra")
        self.assertEqual(f.step(frame(), "l"), "l")
        for _ in range(16):
            self.assertNotIn("a", f.step(s, "r"))
        self.assertEqual(f.step(s, "r"), "ra")

    def test_protected_object_vetoes_entire_frame(self):
        for name in ("Zote", "Zote Head", "Buzzer Giant", "Giant Buzzer(Clone)",
                     "Vengefly King", "Vengefly_King", "Giant Fly", "反击蝇之王", "左特"):
            f = Field()
            s = frame(foe(), foe(22, 7, name=name, kind="hazard"))
            self.assertEqual(f.step(s, "rjabfc"), "rj", name)
            self.assertEqual(f.action, "protect")
            self.assertEqual(f.step(frame(foe()), "ra"), "r")
        self.assertEqual(Field().step(frame(foe(name="Vengefly")), "r"), "ra")

    def test_protect_cancels_pending_and_lingers(self):
        f = Field(FieldConfig(guard_ticks=3, cooldown_ticks=4))
        self.assertEqual(f.step(frame(foe()), "r"), "ra")
        self.assertEqual(f.step(frame(foe(), protect_zote=True), "rj"), "rj")
        self.assertEqual([f.step(frame(foe()), "r") for _ in range(4)], ["r"] * 3 + ["ra"])
        self.assertEqual(f.step({"enemies": [{"name": "Zote"}]}, "lf"), "l")

    def test_no_jump_into_king_or_walk_into_zote(self):
        self.assertEqual(Field().step(frame(foe(0.1, 3, name="Giant Buzzer")), "rja"), "r")
        self.assertEqual(Field().step(frame(foe(1, 0, name="Zote")), "ra"), "")
        self.assertEqual(Field().step(frame(foe(1, 0, name="Zote")), "la"), "l")

    def test_config(self):
        with self.assertRaises(ValueError):
            FieldConfig(attack_ticks=2, cooldown_ticks=2)
        f = Field(FieldConfig(reach=1.2, attack_ticks=1, cooldown_ticks=4, retreat_ticks=0))
        self.assertEqual(f.step(frame(foe(2.1)), "r"), "r")
        self.assertEqual([f.step(frame(foe(1.2)), "r") for _ in range(5)], ["ra", "", "", "", "ra"])
        f.reset()
        self.assertEqual(f.step(frame(foe(1.2)), "r"), "ra")

    def test_generated_actions_preserve_jump_and_valid_axes(self):
        rng = random.Random(4267)
        f = Field()
        for _ in range(2500):
            obj = foe(rng.uniform(-4, 4), rng.uniform(-3, 3),
                      vx=rng.uniform(-12, 12), vy=rng.uniform(-12, 12))
            s = frame(obj, face=rng.choice((-1, 1)), ground=rng.choice((True, False)),
                      vx=rng.uniform(-8, 8), vy=rng.uniform(-15, 15))
            intent = rng.choice(("", "l", "r", "j", "lj", "rj"))
            result = f.step(s, intent)
            self.assertTrue(set(result) <= set("lrudja"))
            self.assertEqual(result.count("j"), intent.count("j"))
            self.assertFalse(set("lr") <= set(result) or set("ud") <= set(result))
            self.assertFalse("d" in result and s["ground"])
            self.assertEqual(len(result), len(set(result)))


if __name__ == "__main__":
    unittest.main()
