"""Local regression checks. No TTS or image generation service is contacted."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from threading import Event, Thread
import studio as lab
import motion
from PIL import Image


class LabTest(unittest.TestCase):
    def setUp(self):
        for target, result in [('studio.continuity.plan', []), ('studio.tracking', None)]:
            stub = patch(target, return_value=result)
            stub.start()
            self.addCleanup(stub.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        ref, cache = root/'library', root/'cache'
        ref.mkdir()
        cache.mkdir()
        patcher = patch.multiple(lab, ROOT=root, REF=ref, CACHE=cache)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.calls = []
        def render(prompt, refs):
            self.calls.append((prompt, [p.name for p in refs]))
            return Image.new('RGB', (480, 270), (len(self.calls)*25%255, 50, 150))
        patcher = patch.object(lab, 'codex_image', side_effect=render)
        patcher.start()
        self.addCleanup(patcher.stop)

    def create(self, **kwargs):
        settings = dict(mode='prompt', duration=8, fps=8, lang='tr',
                        scenes=[dict(text='Boat', visual='Left to right')])
        job = lab.create({**settings, **kwargs})
        self.d = dict(id=job['id'])
        self.folder = lab.job(job['id'])
        return self.folder

    def test_plan(self):
        for n in list(range(1,105)) + [150, 640, 7200]:
            for review in (True,False):
                anchors = motion.keys(n,review)
                drawn = set(anchors)
                for group,left,right in motion.schedule(n,anchors):
                    self.assertTrue(0<len(group)<=9)
                    self.assertFalse(drawn.intersection(group))
                    if anchors:
                        self.assertIn(left,drawn)
                        self.assertIn(right,drawn)
                        self.assertTrue(left < group[0] <= group[-1] < right)
                    drawn.update(group)
                self.assertEqual(drawn,set(range(n)))

    def test_review_and_retake(self):
        f=self.create(review=True)
        lab.process(f)
        first=lab.state(f)
        self.assertEqual(first['status'],'review')
        self.assertEqual(first['marks'],[0,9,18,27,36,45,54,63])
        self.assertEqual(len(self.calls),1)
        lab.command('/retake',dict(self.d,direction='Slowly'))
        lab.process(f)
        self.assertIn('Slowly',self.calls[-1][0])
        old=[lab.pic(f,0,k).read_bytes() for k in first['marks']]
        lab.command('/approve',self.d)
        with patch.object(lab,'export'):
            lab.process(f)
        self.assertEqual(lab.state(f)['status'],'done')
        self.assertEqual(len(self.calls),9)
        self.assertEqual(len(list((f/'shot-000').glob('*.jpg'))),64)
        self.assertEqual(old,[lab.pic(f,0,k).read_bytes() for k in first['marks']])
        for i,(prompt,refs) in enumerate(self.calls[2:]):
            self.assertIn('previous boundary',prompt)
            self.assertIn(f'{9*i:06}.jpg',refs)
            self.assertIn(f'{9*i+9:06}.jpg',refs)

    def test_pause_resume_and_bad_project(self):
        f=self.create()
        (lab.ROOT/'bad').mkdir()
        (lab.ROOT/'bad/project.json').write_text('{')
        self.assertEqual(lab.projects()[1],1)
        lab.command('/pause',self.d)
        lab.process(f)
        self.assertEqual(lab.state(f)['status'],'paused')
        lab.command('/resume',self.d)
        draw=lab.codex_image.side_effect
        def pause(prompt,refs):
            lab.command('/pause',self.d)
            return draw(prompt,refs)
        lab.codex_image.side_effect=pause
        with self.assertRaises(lab.Paused):lab.process(f)
        self.assertEqual(lab.state(f)['status'],'paused')
        self.assertEqual(len(self.calls),1)
        lab.codex_image.side_effect=draw
        lab.command('/resume',self.d)
        with patch.object(lab,'export'):lab.process(f)
        self.assertEqual(len(self.calls),8)

    def test_alternative_range_without_video(self):
        f=self.create(duration=1)
        with patch.object(lab,'export'):lab.process(f)
        files=[lab.pic(f,0,k) for k in range(8)]
        original=[p.read_bytes() for p in files]
        with self.assertRaises(ValueError):
            lab.command('/redo',dict(self.d,scene=0,frame=7,count=2))
        lab.command('/redo',dict(self.d,scene=0,frame=2,count=3))
        lab.process(f)
        self.assertEqual(lab.state(f)['status'],'compare')
        self.assertEqual(original,[p.read_bytes() for p in files])
        self.assertTrue(all(lab.candidate(f,i).exists() for i in range(3)))
        lab.command('/apply',self.d)
        def fake_run(args,**kwargs):
            if args[0]=='ffmpeg':
                Path(args[-1]).write_bytes(b'test only')
                return b''
            return b'{"streams":[{"codec_type":"video","nb_frames":"24"}]}'
        with patch.object(lab,'run',side_effect=fake_run):lab.process(f)
        self.assertEqual([k for k,p in enumerate(files) if p.read_bytes()!=original[k]],[2,3,4])

    def test_candidate_and_real_mp4(self):
        f=self.create(duration=.5)
        lab.process(f)
        path=lab.pic(f,0,1)
        original=path.read_bytes()
        movie=(f/'film.mp4').read_bytes()
        for decision in ('/discard','/apply'):
            lab.command('/redo',dict(self.d,scene=0,frame=1))
            lab.process(f)
            self.assertEqual(lab.state(f)['status'],'compare')
            self.assertIn('000002.jpg',self.calls[-1][1])
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual((f/'film.mp4').read_bytes(),movie)
            lab.command(decision,self.d)
            if decision=='/apply':
                with patch.object(lab,'run',side_effect=ValueError('export failed')):
                    with self.assertRaises(ValueError):lab.process(f)
                self.assertEqual(path.read_bytes(),original)
                self.assertEqual((f/'film.mp4').read_bytes(),movie)
                lab.update(f,status='error')
                lab.command('/resume',self.d)
                lab.process(f)
                self.assertNotEqual(path.read_bytes(),original)
                self.assertNotEqual((f/'film.mp4').read_bytes(),movie)
            else:self.assertEqual(path.read_bytes(),original)
            self.assertEqual(lab.state(f)['status'],'done')

    def test_voice_timing(self):
        scenes=[dict(text='First scene.'),dict(text='Last scene.')]
        words=[dict(word=w,start=t) for w,t in [('First',0),('scene',.3),('Last',1.25),('scene',1.6)]]
        self.assertEqual(lab.align(scenes,words,2,8),[10,6])
        with self.assertRaises(ValueError):
            lab.align(scenes,[dict(word='other',start=0)],2,8)
        for bad in ['missing','upload']:
            with self.assertRaises(ValueError):self.create(mode='script',provider=bad)
        self.assertEqual(list(lab.ROOT.glob('*/project.json')),[])

    def test_dispatch(self):
        # Exercise the real worker loop, including an exception in the first job.
        first = self.create(review=True)
        second = self.create(review=True)
        done = Event()
        process = lab.process
        def process_job(folder):
            if folder == first:
                raise ValueError('simulated error')
            process(folder)
            done.set()
        with patch.object(lab, 'process', side_effect=process_job):
            worker = Thread(target=lab.work, args=(done,), daemon=True)
            worker.start()
            worker.join(timeout=3)
            if worker.is_alive():
                done.set()
                lab.WAKE.set()
                worker.join(timeout=1)
                self.fail('queue did not complete')
        self.assertEqual(lab.state(first)['status'], 'error')
        self.assertEqual(lab.state(second)['status'], 'review')

    def test_http(self):
        f=self.create(duration=.3125)
        self.assertEqual(lab.state(f)['scenes'][0]['frames'],3)
        (f/'film.mp4').write_bytes(b'abcdef')
        server=lab.ThreadingHTTPServer(('127.0.0.1',0),lab.Handler)
        t=Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url='http://127.0.0.1:'+str(server.server_port)
        movie=url+'/media/'+f.name+'/film.mp4'
        for byte_range, expected in [('0-1',b'ab'),('3-',b'def'),('-1',b'f')]:
            with urlopen(Request(movie,headers={'Range':'bytes='+byte_range})) as r:
                self.assertEqual(r.status,206)
                self.assertEqual(r.read(),expected)
        with self.assertRaises(HTTPError) as e:
            urlopen(Request(movie,headers={'Range':'bytes=6-'}))
        self.assertEqual(e.exception.code,416)
        with urlopen(url+'/state') as r:
            etag=r.headers['ETag']
            self.assertEqual(len(json.load(r)['jobs']),1)
        with self.assertRaises(HTTPError) as e:
            urlopen(Request(url+'/state',headers={'If-None-Match':etag}))
        self.assertEqual(e.exception.code,304)
        with self.assertRaises(HTTPError) as e:
            urlopen(Request(url+'/create',data=b'{}',headers={'Origin':'https://example.org','Content-Type':'application/json'}))
        self.assertEqual(e.exception.code,403)


if __name__=='__main__':
    unittest.main()
