import os
import unittest
import numpy as np
from sensing import Features, Trigger, estimate, evaluate, measure, normalize, TONES
from app import Sensor


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.a=np.stack((np.linspace(10,30,52),np.linspace(-23,27,52)),axis=1)
    def test_gain_phase_invariant(self):
        rotated=self.a[:,::-1]*[3,-3]
        np.testing.assert_allclose(normalize(self.a),normalize(rotated))
        score,_=measure([normalize(x) for x in [self.a,rotated]*10])
        self.assertAlmostEqual(score,0)
    def test_reject_invalid(self):
        self.assertIsNone(normalize([[0,0]]*52))
        self.assertIsNone(normalize([[0,1]]*48+[None]*4))
        self.assertIsNone(normalize([[0,1]]*51))
    def test_spread_robustness(self):
        a=normalize(self.a)
        b=normalize(self.a[::-1])
        self.assertAlmostEqual(measure([a]*19+[b])[0],0)
        z,tones=measure([a,b]*10)
        self.assertGreater(z,.03)
        self.assertEqual(len(tones),52)
        self.assertNotIn(0,TONES)
    def test_hysteresis_and_interrupt(self):
        t=Trigger()
        for i,s in enumerate([3.99,4,3.99,4,4.01,2.71,2.72,2.71,2.70,2.69]):
            t.step(i,s)
        self.assertEqual(t.total,1)
        self.assertEqual(t.events[0]['start'],3)
        self.assertEqual(t.events[0]['end'],9)
        t.step(10,4)
        t.step(11,4)
        t.step(12,None)
        self.assertTrue(t.events[-1]['interrupted'])
        self.assertIsNone(t.open)
    def test_fourfold_threshold(self):
        sensor=Sensor()
        sensor.origin=0
        sensor.floor=.035
        for i in range(10):
            sensor.on_check(20+.2*i,3.99*sensor.floor,np.zeros(52),20)
        self.assertEqual(sensor.trigger.total,0)
        for t in (22,22.2):
            sensor.on_check(t,4*sensor.floor,np.zeros(52),20)
        self.assertEqual(sensor.trigger.total,1)
        self.assertEqual(sensor.rows[-1]['score'],4)
        snapshot=sensor.data(archive=True)
        self.assertEqual((snapshot['motion_on'],snapshot['motion_off']),(4,2.72))
        self.assertEqual(snapshot['threshold'],.035)
    def test_incomplete_cues(self):
        result=evaluate([],[])
        self.assertFalse(result['valid'])
        self.assertIsNone(result['waves'][0]['hit'])
    def test_gap(self):
        f=Features()
        for k in range(41):res=f.push(k/20,self.a)
        self.assertIsNotNone(res[1])
        f.push(10,self.a)
        self.assertIsNone(f.push(10.2,self.a)[1])
    def test_shared_event(self):
        events=[dict(start=21,confirmed=21.2,end=39,interrupted=False)]
        rows=[dict(t=i*.2,score=1.5,motion=True) for i in range(75,220)]
        result=evaluate(rows,events)
        self.assertTrue(result['valid'])
        self.assertEqual([x['hit'] for x in result['waves']],[True,False])
        self.assertGreater(result['quiet_motion'],0)
    def test_calibration(self):
        self.assertTrue(estimate([.08]*48,True)[1])
        self.assertFalse(estimate([.01]*48,True)[1])
        with self.assertRaises(ValueError):estimate([.02]*4)
    def test_bad_calibration_retains_previous_stable_link(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch('app.CALIBRATION',Path(tmp)/'baseline.json'):
            s=Sensor()
            s.ch=44
            s.now=100
            s.origin=80
            s.wall_offset=10000
            s.baseline=[.013]*50
            s.floor,s.uncertain=estimate(s.baseline,True)
            s.remember()
            old=s.floor
            s.clear()
            s.mode='calibrate'
            s.baseline=[.10]*50
            s.on_check(96,.10,np.zeros(52),20)
            self.assertEqual(s.floor,old)
            self.assertFalse(s.uncertain)
            self.assertIn('noisy',s.notice)
            s.ch=36
            self.assertFalse(s.recall())
            s.ch=44
            s.wall_offset+=150
            self.assertFalse(s.recall())
