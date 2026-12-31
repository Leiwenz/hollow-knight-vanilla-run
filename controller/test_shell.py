import unittest
from ctl import check_path, check_shell

class MaskGuard(unittest.TestCase):
    def setUp(self):
        self.s=dict(scene='Fungus1_20_v02',game='PLAYING',control=True,mode=0,dead=False,
                    paused=False,claw=True,dash=True,ground=True,x=44.908,y=13.408,
                    face=1,enemies=[dict(name='Buzzer')])
        self.seq='a:95 -:259 photo'
    def test_path(self):
        for seq in [self.seq,'a:90','f:80','n:1600','b:651','la:59']:
            with self.assertRaises(ValueError):
                check_path(self.s['scene'],seq)
        check_path(self.s['scene'],'l:361 j:474 photo')
    def test_mask(self):
        check_shell(self.s,self.seq)
        for change in [dict(x=46),dict(y=12),dict(mode=1),dict(face=-1),dict(ground=False),
                       dict(claw=False),dict(dash=False),dict(paused=True),dict(control=False),
                       dict(dead=True),dict(scene='Fungus1_21'),dict(enemies=[dict(name='Big Buzzer')])]:
            with self.assertRaises(ValueError):
                check_shell(dict(self.s,**change),self.seq)
    def test_one_strike(self):
        for seq in ['a:95','f:95 -:259','a:95 -:259 a:95','a:95 -:259 photo a:95']:
            with self.assertRaises(ValueError):
                check_shell(self.s,seq)
