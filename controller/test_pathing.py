"""Offline safety checks. No live inputs or disk access to game data."""
import unittest
from unittest.mock import patch
import play
import pathing


class TestNavigation(unittest.TestCase):
    def sample(self, **changes):
        fields=dict(scene="Tutorial_01",paused=False,game="PLAYING",
                    dead=False,mode=0,hp=5,x=50,y=11,ground=True,control=True,bench=False,enemies=[])
        fields.update(changes)
        return fields

    def test_gameplay_does_not_toggle_pause(self):
        with patch.object(play,'read',return_value=self.sample()), patch.object(play,'run') as runner:
            self.assertFalse(play.resume()['paused'])
            runner.assert_not_called()

    def test_wrong_menu_rejected(self):
        with patch.object(play,'read',return_value=self.sample(paused=True,ui="other")), \
             patch.object(play,'status',return_value='invalid'), patch.object(play,'run') as runner:
            self.assertRaises(ValueError,play.resume)
            runner.assert_not_called()

    def test_resume_requires_confirmation(self):
        a=self.sample(game="PAUSED",paused=True,ui="ContinueButton")
        with patch.object(play,'read',return_value=a), patch.object(play,'status',return_value='paused'), \
             patch.object(play,'run',return_value=a) as runner:
            self.assertRaises(RuntimeError,play.resume)
            self.assertEqual(sum('p:' in act.args[0] for act in runner.call_args_list),1)
            self.assertTrue(all('j' not in act.args[0] for act in runner.call_args_list))
            self.assertTrue(all(act.args[0].isdigit() for act in runner.call_args_list[1:]))

    def test_missed_landing_or_damage(self):
        for end in [self.sample(x=55), self.sample(x=55,y=14,hp=4,interrupted=True)]:
            a=self.sample()
            with patch.object(pathing,'read',return_value=a), patch.object(pathing,'resume',return_value=a), \
                 patch.object(pathing,'run',return_value=end) as run, patch.object(pathing,'pause') as pause, \
                 patch('builtins.print'):
                pathing.travel("j55@14 j60")
                self.assertEqual(run.call_count,1)
                self.assertTrue(run.call_args.kwargs['guard'])
                pause.assert_called_once()

    def test_pass_by_zote(self):
        a=self.sample(scene="Fungus1_20_v02")
        with patch.object(pathing,'read',return_value=a), patch.object(pathing,'resume',return_value=a), \
             patch.object(pathing,'run') as run, patch.object(pathing,'pause'):
            for key in ['la:75','f','fight/3']:
                self.assertRaises(ValueError,pathing.travel,key)
            run.assert_not_called()

    def test_raw_inputs(self):
        from ctl import check_path
        for room in ('Fungus1_20','Fungus1_20_v02'):
            check_path(room,'l:2250:x<120 j:325 -:720:land photo')
            for command in ('l:90 ra:70','df:87','b:1500','x:88','n:1500'):
                self.assertRaises(ValueError, check_path,room,command)
        check_path('Fungus1_21','l:90 ra:70')

    def test_stop_for_nearby_enemy_or_last_masks(self):
        for a in [self.sample(hp=1), self.sample(hp=2),
                  self.sample(enemies=[dict(name='Mosquito',kind='enemy',x=58,y=15)])]:
            with patch.object(pathing,'read',return_value=a), patch.object(pathing,'resume',return_value=a), \
                 patch.object(pathing,'run',return_value=a), patch.object(pathing,'pause') as pause:
                pathing.travel('30',stop=False)
                pause.assert_called_once()


if __name__=='__main__':unittest.main()
