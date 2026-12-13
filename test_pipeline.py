import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import motion,quality,studio


class Pipeline(unittest.TestCase):
    def test_timing(self):
        for kind,stride in [('still',3),('gentle',2),('active',1)]:
            s={'adaptive':True,'timeline':True,'scenes':[dict(motion='action',frames=40)]}
            motion.configure(s,[dict(density=kind)])
            self.assertEqual(s['scenes'][0]['stride'],stride)
            slots,anchors=motion.layout(s,0)
            self.assertEqual((slots[0],slots[-1]),(0,39))
            self.assertTrue(set(anchors)<=set(range(len(slots))))
            s['scenes'][0]['speaker']='Ada'
            motion.configure(s,[dict(density='still')])
            self.assertEqual(len(motion.layout(s,0)[0]),40)

    def test_adaptive_review(self):
        with tempfile.TemporaryDirectory() as d,patch.multiple(studio,ROOT=Path(d),CACHE=Path(d),REF=Path(d)),patch.object(studio,'codex_image',return_value=Image.new('RGB',(640,360))),patch.object(studio.continuity,'plan',return_value=[dict(density='gentle',point=[],fixedCamera=True)]),patch.object(studio,'export',return_value={}):
            j=studio.create(dict(mode='prompt',duration=5,fps=8,review=True,scenes=[dict(text='Fox',visual='Fox')]))
            f=studio.job(j['id'])
            studio.process(f)
            state=studio.state(f)
            self.assertEqual(state['marks'][-1],39)
            self.assertEqual(state['draws'],21)
            self.assertGreater(state['estimateEnd'],0)
            studio.command('/approve',dict(id=j['id']))
            studio.process(f)
            self.assertEqual(len(list((f/'shot-000').glob('*.jpg'))),40)
            self.assertTrue(studio.pic(f,0,0).samefile(studio.pic(f,0,1)))

    def test_retry(self):
        s={'scenes':[dict(frames=40,motion='action')],'timeline':True}
        flags=[dict(index=i,score=25) for i in [10,11,13,14]]
        self.assertEqual(quality.repair_target(s,dict(flags=flags)),(0,13))
        s['scenes'][0]['speaker']='Ada'
        self.assertIsNone(quality.repair_target(s,dict(flags=flags)))

    def test_reject_worse(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/'src.png'
            Image.new('RGB',(64,36),'gray').save(src)
            report={}
            verified=quality.verify(dict(scenes=[dict(motion='action',frames=3)]),lambda i,k:src,report,{'0:1':{'color':[8,8,8]}},root)
            self.assertFalse(verified)
            self.assertEqual(report['rejected'],1)

    def test_drift(self):
        s={'scenes':[dict(frames=2,motion='action',fixedCamera=True,fixedScale=True)]}
        subjects=[dict(box=[10,5,50,50],distance=0),dict(box=[10,5,52,52],distance=.7,registration=[2,1])]
        tracks=[dict(engine='cpu',tracked=2,subjects=subjects,edges=[dict(body=4,set=3)])]
        with patch.object(quality,'analyze',return_value=([{},{}],[])):
            r,fix=quality.inspect(s,lambda i,k:None,tracks)
        self.assertIn('zoom',fix['0:1'])
        self.assertEqual(r['identity'],1)
        self.assertEqual(fix['0:1']['offset'],[-2,-1])
