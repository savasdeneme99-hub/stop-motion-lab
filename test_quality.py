"""Settings and still-frame tests. No models, audio or video export."""
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image
import quality
import motion


class QualityTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(123)
        self.base = rng.integers(40,200,(144,256,3),dtype=np.uint8)
        op = patch('quality.Image.open',side_effect=lambda a:Image.fromarray(a))
        op.start()
        self.addCleanup(op.stop)

    def test_sheet_boundaries(self):
        edges=[dict(shift=[x,0],color=[3*x]*3) for x in [2,0,0,0,-2]]
        fixes=[{} for _ in range(6)]
        quality.refine(fixes,edges,[0,5])
        self.assertEqual(fixes[0],{})
        self.assertEqual(fixes[-1],{})
        self.assertEqual(fixes[2],dict(offset=[-2,0],color=[-6]*3))

    def test_global_shift(self):
        jolt = np.roll(self.base,(1,-2),axis=(0,1))
        fixes,_ = quality.analyze([self.base,jolt,self.base])
        self.assertEqual(fixes[1]['offset'],[2,-1])
        result=np.asarray(quality.corrected(jolt,fixes[1]))
        np.testing.assert_array_equal(result[3:-3,3:-3],self.base[3:-3,3:-3])

    def test_brief_flicker(self):
        pulse = self.base+np.array([6,4,8],np.uint8)
        fixes,_ = quality.analyze([self.base,pulse,self.base])
        result=np.asarray(quality.corrected(pulse,fixes[1]))
        np.testing.assert_array_equal(result,self.base)

    def test_pan_and_fade(self):
        fixes,_ = quality.analyze([np.roll(self.base+i*3,i,axis=1) for i in range(6)])
        self.assertFalse(any(fixes))

    def test_scene_cut_and_outlier(self):
        frames=[self.base]*4+[255-self.base]*4
        _,flags = quality.analyze(frames)
        self.assertEqual([x['frame'] for x in flags],[4])
        report,edits = quality.inspect({'scenes':[{'frames':4},{'frames':4}]},lambda i,k:frames[4*i+k])
        self.assertFalse(report['flags'])
        self.assertFalse(edits)

    def test_silent_actors(self):
        for stage in ['anchors','gap','motion']:
            brief=motion.description({'visual':'A rainy day'},12,[2,3],12,[],
                    [{'start':.1,'end':.4,'word':'narration_word'}],0,stage=stage)
            self.assertNotIn('narration_word',brief)
            self.assertIn('every mouth closed',brief)

    def test_dialogue_only_at_word_times(self):
        words=[{'start':1.1,'end':1.4,'word':'Merhaba'}]
        brief=motion.mouths({'speaker':'Elif'},[0,1,2],10,words,10)
        self.assertIn('Elif',brief)
        self.assertIn('3 Merhaba',brief)
        self.assertNotIn('1 Merhaba',brief)
        self.assertIn('All other characters',brief)
        self.assertIn('every mouth closed',motion.mouths({'speaker':'Elif'},[6],10,words,10))
