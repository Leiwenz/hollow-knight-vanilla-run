import unittest
from geo import Guard

def observe(x=82, enemy=71.6, anim="Dormant", **extra):
    s=dict(scene="Crossroads_21",hp=5,mp=0,face=-1,ground=True,x=x,control=True,
           enemies=[dict(name="Zombie Guard",x=enemy,anim=anim)])
    s.update(extra)
    return s

class TestGuard(unittest.TestCase):
    def test_stop(self):
        for change in (dict(hp=2),dict(scene="Crossroads_03"),dict(x=92),dict(x=68)):
            self.assertIsNone(Guard()(observe(**change),0))
    def test_recoil(self):
        b=Guard()
        self.assertEqual(b(observe(),0),'l')
        self.assertEqual(b(observe(76,anim="Wake"),.7),'la')
        self.assertEqual(b(observe(76,anim="Anticipate"),.82),'rc')
        self.assertEqual(b(observe(79,anim="Anticipate"),1.04),'')
    def test_spells(self):
        self.assertEqual(Guard()(observe(mp=33),0),'lf')
        self.assertEqual(Guard()(observe(mp=32),0),'l')
        self.assertNotIn('f',Guard()(observe(mp=99,face=1),0))
    def test_jump(self):
        b=Guard()
        for t in (0,.05,.1):self.assertEqual(b(observe(anim='Stomp Land'),t),'')
        self.assertEqual(b(observe(anim='Stomp Land'),.30),'j')
        self.assertEqual(b(observe(anim='Idle',ground=False),.58),'j')
    def test_no_guard(self):
        b=Guard()
        self.assertEqual(b(observe(enemies=[]),0),'')
        self.assertIsNone(b(observe(enemies=[]),.4))
        self.assertFalse(b.won)
