"""仿造 Pad.Observe 的纯数字帧，不读游戏文件，不发送输入。"""

from copy import deepcopy
import random
import unittest

from baldur import Baldur


ROOMS = (("Crossroads_ShamanTemple", 50.68, 20), ("Crossroads_11_alt", 75.12, 10))


def state(room=0, anim="Idle", **change):
    scene, center, floor = ROOMS[room]
    elder = dict(kind="enemy", name="Blocker", x=center, y=floor + 2.4, w=4.8, h=4.8,
                 vx=0., vy=0., anim=anim)
    s = dict(scene=scene, x=center + 8.5, y=floor + 1.4, vx=0., vy=0., face=-1,
             control=True, ground=True, hp=5, maxHp=5, mp=99, blue=0,
             spells=1, attacking=False, mode=1, enemies=[elder])
    s.update(change)
    return s


def add(s, dx, dy=.75, vx=9., vy=0., kind="projectile", name="Goop", size=.8):
    e = dict(name=name, kind=kind, anim="Roll" if kind == "enemy" else "",
             x=s["x"] + dx, y=s["y"] - 1.4 + dy, vx=vx, vy=vy, w=size, h=size)
    s["enemies"].insert(0, e)
    return e


def walk(s, keys):
    d = int("r" in keys) - int("l" in keys)
    s["vx"] = d * 8.3
    s["x"] += .025 * s["vx"]
    s["face"] = d or s["face"]


class ControllerTests(unittest.TestCase):
    def test_safe_release(self):
        for changes in (dict(scene="Crossroads_10"), dict(paused=True), dict(control=False),
                        dict(dead=True), dict(transition=True), dict(bench=True), dict(hp=0),
                        dict(ground=None), dict(attached=False), dict(x=float("inf")),
                        dict(vy=float("nan")), dict(face=0), dict(y=31.4), dict(x=48.),
                        dict(enemies=[]), dict(enemies=[{}]), dict(enemies=None)):
            with self.subTest(changes=changes):
                b = Baldur()
                s = state(**changes)
                self.assertTrue(all(b.step(s) == "" for _ in range(8)))
        self.assertEqual(Baldur().step(None), "")

    def test_lost_boss_and_wrong_room(self):
        b = Baldur()
        s = state()
        s["enemies"][0]["x"] = 39.
        self.assertEqual(b.step(s), "")
        self.assertFalse(b.active)
        b.step(state())
        self.assertTrue(b.active)
        s = state(anim="Death")
        self.assertEqual(b.step(s), "")
        add(s, -2.7, vx=14.)
        self.assertIn("j", b.step(s))
        for _ in range(33):
            self.assertEqual(b.step(state(enemies=[])), "")
        self.assertFalse(b.active)
        self.assertEqual(b.step(s), "")

    def test_spell_interval_and_cost(self):
        for i in range(2):
            b, s = Baldur(), state(i, mp=33)
            saved = deepcopy(s)
            keys = [b.step(s) for _ in range(54)]
            self.assertEqual([j for j, k in enumerate(keys) if k == "f"], [2, 25, 48])
            self.assertEqual(saved, s)
            for extra in (dict(mp=32), dict(spells=0), dict(attacking=True), dict(ground=False),
                          dict(vx=5), dict(face=1)):
                b = Baldur()
                self.assertTrue(all("f" not in b.step(dict(s, **extra)) for _ in range(35)))

    def test_turn_must_be_observed(self):
        b, s = Baldur(), state(face=1)
        self.assertEqual({b.step(s) for _ in range(7)}, {"l"})
        s["face"] = -1
        self.assertEqual(b.step(s), "f")
        s["face"], s["x"] = 1, 66.
        self.assertEqual(b.step(s), "l")
        s["x"] = 55.4
        self.assertEqual(b.step(s), "r")

    def test_cast_waits_for_visible_opening(self):
        for clip in ("Closed", "Close1", "Close2", "Shell", "Death", "Unknown", ""):
            b, s = Baldur(), state(anim=clip)
            self.assertTrue(all("f" not in b.step(s) for _ in range(12)))
        for clip in ("Idle", "Open", "Shoot CD", "Shoot Antic"):
            b, s = Baldur(), state(anim=clip)
            self.assertIn("f", [b.step(s) for _ in range(6)])

    def test_repeated_observation_cannot_retrigger(self):
        b, s = Baldur(), state(frame=100)
        self.assertTrue(all(b.step(s) == "" for _ in range(120)))
        for i in (101, 102):
            s["frame"] = i
            keys = b.step(s)
        self.assertEqual(keys, "f")
        self.assertEqual(b.step(s), "")

    def test_spawn_roller_and_slash_cooldown(self):
        for name in ("Spawn Roller v2(Clone)", "Roller", "Roller 2", "Roller B", "Baldur"):
            s, b = state(mp=0), Baldur()
            add(s, -2.95, kind="enemy", name=name)
            self.assertEqual(b.step(s), "a")
            self.assertTrue(all("a" not in b.step(s) for _ in range(18)))
            self.assertEqual(b.step(s), "a")

    def test_roller_priority_over_magic_and_turn(self):
        s, b = state(), Baldur()
        b.step(s)
        b.step(s)
        add(s, 4., vx=-8., name="Spawn Roller v2", kind="projectile")
        self.assertEqual(b.step(s), "r")
        s["enemies"][0]["x"] -= 1.1
        s["face"] = 1
        self.assertEqual(b.step(s), "a")
        s["enemies"][0]["x"] -= 1.
        self.assertIn("j", b.step(s))

    def test_pogo_and_anti_air(self):
        s = state(mp=3, ground=False, y=23.3, vy=-1.)
        add(s, -.7, dy=-1.2, name="Roller", kind="enemy")
        self.assertEqual(Baldur().step(s), "da")
        s = state(mp=3)
        add(s, -.45, dy=3.6, name="Roller", kind="enemy", vy=-6.)
        self.assertEqual(Baldur().step(s), "ua")

    def test_heal_only_in_quiet_confirmed_shell(self):
        s, b = state(anim="Closed", hp=2, mp=33, x=54.9), Baldur()
        self.assertTrue(all("b" not in b.step(s) for _ in range(4)))
        self.assertEqual(b.step(s), "b")
        s["mp"] = 20
        self.assertEqual(b.step(s), "b")
        s["hp"] = 3
        self.assertEqual(b.step(s), "")
        s["hp"], s["mp"] = 1, 45
        for _ in range(19):
            pressed = b.step(s)
        self.assertEqual(pressed, "b")
        add(s, -2.8, vx=13.)
        self.assertIn("j", b.step(s))
        for clip in ("Idle", "Close1", "Close2", "Shoot Antic"):
            s, b = state(anim=clip, hp=1), Baldur()
            self.assertTrue(all("b" not in b.step(s) for _ in range(80)))

    def test_focus_timeout_and_reserve(self):
        b, s = Baldur(), state(anim="Closed", hp=1, x=55.)
        keys = [b.step(s) for _ in range(80)]
        self.assertEqual(keys.count("b"), 63)
        for values in (dict(mp=32), dict(blue=2), dict(attacking=True)):
            b, s = Baldur(), state(anim="Closed", hp=1, x=55., **values)
            self.assertTrue(all("b" not in b.step(s) for _ in range(25)))

    def test_low_health_approaches_and_reserves_last_spell(self):
        for room, (_, cx, _) in enumerate(ROOMS):
            s, b = state(room, hp=1, mp=33), Baldur()
            for _ in range(50):
                k = b.step(s)
                self.assertNotIn("f", k)
                walk(s, k)
                if s["x"] - cx < 4.6:
                    s["enemies"][0]["anim"] = "Closed"
                self.assertGreater(s["x"] - cx, 4.2)
                if k == "b":
                    break
            self.assertEqual(k, "b")
            self.assertEqual(b.step(dict(s, mp=3)), "b")
            self.assertEqual(b.step(dict(s, hp=2, mp=0)), "")
            self.assertEqual(b.step(dict(s, hp=2, mp=0)), "r")

    def test_low_shot_jump_releases(self):
        b, s = Baldur(), state()
        add(s, -2.7, vx=14.)
        self.assertIn("j", b.step(s))
        s = state(ground=False, y=22.1)
        self.assertEqual([b.step(s) for _ in range(8)], ["j"] * 7 + [""])

    def test_arc_and_receding_shot(self):
        s = state()
        add(s, -2., dy=5., vx=12., vy=-15.)
        self.assertEqual(Baldur().step(s), "l")
        s = state()
        add(s, 2., dy=2., vx=12., vy=-1.)
        self.assertEqual(Baldur().step(s), "")

    def test_terrain_edges_and_hazards(self):
        s = state(x=65.4)
        self.assertEqual(Baldur().step(s), "l")
        for view in (dict(ok=False), dict(ok=True, surfaces=[]),
                     dict(ok=True, surfaces=[dict(x0=65., x1=68., y=20.)]),
                     dict(ok=True, hazards=[dict(x0=63., x1=65., y=20.)]),
                     dict(ok=True, walls=[dict(x=65., y=20.7)])):
            s["terrain"] = dict(scene=s["scene"], map=view)
            self.assertEqual(Baldur().step(s), "")
        s["terrain"]["scene"] = "Crossroads_11_alt"
        self.assertEqual(Baldur().step(s), "l")
        add(s, -.65, size=.55, kind="hazard", name="Spikes", vx=0.)
        self.assertEqual(Baldur().step(s), "")
        self.assertEqual(Baldur().step(state(x=65.4, wall=True)), "")

    def test_synthetic_full_encounter(self):
        for r, (_, cx, _) in enumerate(ROOMS):
            for initial in (0, 99):
                s, b = state(r, x=cx + 16.3, mp=initial, face=1), Baldur()
                casts = hits = 0
                for tick in range(800):
                    if s["mp"] < 33 and len(s["enemies"]) == 1:
                        add(s, -5., vx=7., name="Spawn Roller v2", kind="enemy")
                    k = b.step(s)
                    if k == "f":
                        self.assertTrue(s["mp"] >= 33 and s["face"] == -1)
                        casts += 1
                        s["mp"] -= 33
                        s["x"] += .8
                    if len(s["enemies"]) == 2:
                        e = s["enemies"][0]
                        if k == "a":
                            self.assertTrue(-3.9 < e["x"] - s["x"] < -.8)
                            hits += 1
                            s["mp"] += 11
                            if hits % 3:
                                e["x"] -= 3.6  # 假设击退，未作实机标定
                            else:
                                s["enemies"].pop(0)
                        e["x"] += .025 * e["vx"]
                    walk(s, k)
                    self.assertLess(cx + 3., s["x"])
                    self.assertLess(s["x"], cx + 17.)
                    if casts == 4:
                        break
                self.assertEqual((casts, hits), (4, 12 if initial == 0 else 3))

    def test_random_frames_keep_output_contract(self):
        gen = random.Random(713)
        b = Baldur()
        for _ in range(1000):
            s = state(x=gen.uniform(54., 69.), face=gen.choice([-1, 1]), hp=gen.randrange(1, 6),
                      mp=gen.randrange(100), anim=gen.choice(["Close1", "Closed", "Idle"]))
            for j in range(gen.randrange(4)):
                add(s, gen.uniform(-7., 7.), dy=gen.uniform(.25, 8.), vx=gen.uniform(-18., 18.),
                    vy=gen.uniform(-18., 12.), name="Roller" if j == 1 else "Goop")
            out = b.step(s)
            self.assertTrue(set(out) <= set("lrudjafb"))
            self.assertFalse(set("lr") <= set(out) or set("ud") <= set(out))
            self.assertLessEqual(len(set(out).intersection("abf")), 1)
            if "f" in out or "b" in out:
                self.assertEqual(len(out), 1)
            if out.startswith("l"):
                self.assertGreater(s["x"], 54.)


if __name__ == "__main__":
    unittest.main()
