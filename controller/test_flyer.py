import unittest
from flyer import Intercept

def obs(x,y,anim='Attack Antic'):
    return dict(control=True,x=10,y=10,enemies=[dict(name='Mantis Flyer Child',anim=anim,x=x+10,y=y+10)])

class InterceptChecks(unittest.TestCase):
    def test_horizontal(self):
        bot=Intercept()
        self.assertEqual([bot(obs(-4.5,2),t) for t in (0,.2,.4,.58,.64,.78)],['','','j','d','da',''])
    def test_vertical(self):
        bot=Intercept()
        self.assertEqual([bot(obs(1,4),t) for t in (0,.39,.55,.59,.81)],['','','ua','ua',''])
    def test_lost(self):
        bot=Intercept()
        bot(obs(2,3),0)
        self.assertEqual(bot(obs(2,3,'Fly'),.4),'')
        self.assertEqual(bot(obs(2,3),.61),'')
        self.assertIsNone(bot(obs(2,3,'Death'),.62))
        self.assertEqual(bot(dict(control=False),1),'')
