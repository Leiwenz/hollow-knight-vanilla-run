"""Synthetic control inputs for the air lunge that ended the first village visit."""
import unittest
from unittest.mock import patch
from stand import Stand


def enemy(name,angle='Attack Antic',shift=3.5,dy=2.45):
    return dict(control=True,face=1,x=9,y=11,enemies=[
        dict(name=name,anim=angle,kind='enemy',x=9+shift,y=11+dy,vx=0,vy=0)])


class TestDivingEnemy(unittest.TestCase):
    @patch('builtins.print')
    def test_lead(self,unused):
        controller=Stand()
        s=enemy('Mantis Flyer Child')
        self.assertEqual('',controller(s,0))
        self.assertEqual('',controller(s,.412))
        self.assertEqual('a',controller(s,.54))

    @patch('builtins.print')
    def test_break(self,unused):
        controller=Stand()
        s=enemy('Mantis Flyer Child')
        controller(s,0)
        controller(enemy('Mantis Flyer Child','Fly'),.3)
        self.assertEqual('',controller(s,.54))

    @patch('builtins.print')
    def test_other(self,unused):
        controller=Stand()
        s=enemy('Mossman_Runner')
        controller(s,0)
        self.assertEqual('',controller(s,.54))

if __name__=='__main__':unittest.main()
