import unittest
from guard_trips import trips,STATION,SHAFT,HALL

def example():
    def state(room,j):
        return dict(scene=room,x=29.34,hp=5,mode=0,control=False,geo=j)
    rooms=[STATION,SHAFT,HALL,HALL,HALL,SHAFT,STATION,STATION]
    amounts=[343,343,343,343,388,388,388,388]
    states=[state(*x) for x in zip(rooms,amounts)]
    seqs=['r:5700:room','l:1200:room','a:178','l:900','r:900:room','l:1653:room','u:122']
    return [dict(n=i,initial=states[i].copy(),final=states[i+1].copy(),
                 seq=seq,ack='observed' if i==2 else 'done') for i,seq in enumerate(seqs)]

class TripTests(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(len(list(trips(example()))),1)
    def test_unfinished(self):
        self.assertFalse(list(trips(example()[:-1])))
    def test_death(self):
        seq=example()
        seq[3]['final']['hp']=0
        self.assertFalse(list(trips(seq)))
    def test_gap(self):
        seq=example()
        seq.pop(1)
        self.assertFalse(list(trips(seq)))
    def test_unrelated(self):
        seq=example()
        seq[5]['final']['geo']=390
        self.assertFalse(list(trips(seq)))
    def test_missing_fight(self):
        seq=example()
        seq[2]['ack']='done'
        self.assertFalse(list(trips(seq)))
