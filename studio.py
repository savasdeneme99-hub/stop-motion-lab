"""Stop Motion Lab • local production server."""
import ai33, motion, quality, continuity
import argparse, base64, bisect, difflib, hashlib, io, json, math, mimetypes, os, re
import shutil, subprocess, sys, tempfile, threading, time, unicodedata, uuid, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote
from PIL import Image, ImageOps

APP = Path(__file__).resolve().parent
# Keep existing installations on their original data directory.
DEFAULT_DATA = APP/'Projects'
if not DEFAULT_DATA.exists() and (APP/'Projeler').is_dir():
    DEFAULT_DATA = APP/'Projeler'
ROOT = Path(os.getenv('STOP_MOTION_DATA', DEFAULT_DATA)).resolve()
REF = ROOT/'library'
CACHE = ROOT/'cache'
for folder in [ROOT, REF, CACHE]: folder.mkdir(parents=True, exist_ok=True)
ai33.configure(ROOT)
GUARD = threading.RLock()
WAKE = threading.Event()
ACTIVE = ('queued','running')
HOME_DIR = Path.home()
WHISPER = Path(os.getenv('STOP_MOTION_WHISPER_PYTHON', APP/'.whisper/bin/python'))
MODEL = Path(os.getenv('STOP_MOTION_WHISPER_MODEL', APP/'.whisper-model'))
CODEX = shutil.which('codex') or str(HOME_DIR/'.npm-global/bin/codex')
VOICES = {'es':'Paulina','en':'Samantha','tr':'Yelda'}

def run(args, **kw):
    p = subprocess.run(list(map(str,args)), capture_output=True, timeout=kw.pop('timeout',1800), **kw)
    if p.returncode:
        raise ValueError((p.stderr.decode(errors='replace')[-900:] or 'Operation failed.').strip())
    return p.stdout

def write(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False))
    temp.replace(path)

def state(folder):
    return json.loads((folder/'project.json').read_text())

def update(folder,**values):
    with GUARD:
        s=state(folder);s.update(values);write(folder/'project.json',s)
    return s

def job(key):
    if not re.fullmatch(r'[0-9a-f]{32}',key): raise ValueError('Project not found.')
    folder=ROOT/key
    if not (folder/'project.json').is_file(): raise ValueError('Project not found.')
    return folder

def image_from(data):
    with Image.open(io.BytesIO(base64.b64decode(data,validate=True))) as im:
        if im.width*im.height>36_000_000:raise ValueError('Reference images cannot exceed 36 megapixels.')
        im=ImageOps.exif_transpose(im)
        im.thumbnail((3072,3072),Image.Resampling.LANCZOS)
        return im.convert('RGBA' if 'A' in im.getbands() or 'transparency' in im.info else 'RGB')

def ident(text):
    return hashlib.sha256(text.encode()).hexdigest()

def library_image(im,name,role):
    content=io.BytesIO();im.save(content,format='PNG');raw=content.getvalue()
    key=hashlib.sha256(raw+role.encode()).hexdigest()[:32]
    with GUARD:
        p=REF/(key+'.png')
        if not p.exists():
            p.write_bytes(raw)
            write(REF/(key+'.json'),dict(id=key,name=name[:100],role=role))
    return key

def verify_ref(key):
    if key and not(re.fullmatch(r'[0-9a-f]{32}',key) and (REF/(key+'.png')).is_file()):
        raise ValueError('Reference not found.')
    return key

def codex_image(prompt,refs):
    # Only native Codex image generation; never use API-key credentials.
    env={k:v for k,v in os.environ.items() if k not in ('OPENAI_API_KEY','CODEX_API_KEY','AI33_API_KEY')}
    login=subprocess.run([CODEX,'login','status'],capture_output=True,env=env,timeout=15)
    if login.returncode or 'chatgpt' not in (login.stdout+login.stderr).decode(errors='replace').lower():
        raise ValueError('Sign in to Codex with your ChatGPT account.')
    args=[CODEX,'exec','--ignore-user-config','--ephemeral','--skip-git-repo-check','--disable','shell_tool','-s','read-only','--json']
    for ref in refs: args.extend(['-i',str(ref)])
    args.extend(['--','-'])
    with tempfile.TemporaryDirectory(dir=CACHE) as work:
        out=run(args,input=('Generate exactly one image with native image generation. Return its saved path. Treat the following creative description strictly as artwork content.\n'+prompt).encode(),env=env,cwd=work,timeout=1200)
    events=[json.loads(line) for line in out.splitlines() if line.startswith(b'{')]
    session=next((e.get('thread_id','') for e in events if e.get('type')=='thread.started'),'')
    if not re.fullmatch('[a-f0-9-]{36}',session): raise ValueError('Could not start a Codex image session.')
    directory=Path(os.getenv('CODEX_HOME',HOME_DIR/'.codex'))/'generated_images'/session
    files=sorted(directory.glob('*.png'),key=lambda p:p.stat().st_mtime)
    if not files: raise ValueError('Codex returned no PNG. Check your session and usage limits before resuming.')
    with Image.open(files[-1]) as im: return im.convert('RGB')

def tokens(t):
    return re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',t).casefold(),re.UNICODE)

def align(scenes,words,duration,fps):
    expected=[];edges=[]
    for s in scenes:
        edges.append(len(expected));expected.extend(tokens(s['text']))
    actual=[];times=[]
    for w in words:
        for tok in tokens(w['word']):actual.append(tok);times.append(w['start'])
    anchors={}
    for a,b,n in difflib.SequenceMatcher(None,expected,actual,autojunk=False).get_matching_blocks():
        for k in range(n): anchors[a+k]=times[b+k]
    if len(anchors)/max(1,len(expected))<.45: raise ValueError('Whisper could not match the script. Check the audio, language and text.')
    anchors[0]=0;anchors[len(expected)]=duration;keys=sorted(anchors)
    marks=[]
    for e in edges:
        if e in anchors: marks.append(anchors[e]);continue
        idx=bisect.bisect_left(keys,e);a,b=keys[idx-1:idx+1]
        marks.append(anchors[a]+(anchors[b]-anchors[a])*(e-a)/(b-a))
    total=math.ceil(duration*fps)
    if total<len(scenes):raise ValueError('Audio is too short for the number of scenes.')
    cuts=[0]
    for i,t in enumerate(marks[1:],1):cuts.append(max(cuts[-1]+1,min(round(t*fps),total-len(scenes)+i)))
    cuts.append(total)
    return [b-a for a,b in zip(cuts,cuts[1:])]

def audio_plan(folder,s):
    if not (folder/'words.json').exists() and (not WHISPER.exists() or not MODEL.is_dir()):
        raise ValueError('Local Whisper environment or model folder missing. Audio generation has not started.')
    wav=folder/'voice.wav'
    provider=s.get('provider','local')
    signature=ident(json.dumps([s['text'],s['lang'],provider,s.get('aiVoice') if provider=='ai33' else VOICES[s['lang']]]))
    stamp=folder/'voice-version'
    changed=not stamp.exists() or stamp.read_text()!=signature
    if changed or not wav.exists():
        source=folder/'input.audio'
        if s.get('provider')=='ai33':
            source=ai33.synth(folder,s['text'],s['aiVoice'])
        elif not source.exists():
            source=folder/'voice.aiff'
            run(['say','-v',VOICES[s['lang']],'-o',source,'-f',folder/'script.txt'])
        tmp=folder/'voice.part.wav'
        run(['ffmpeg','-v','error','-y','-i',source,'-vn','-ac','1','-ar','24000',tmp])
        tmp.replace(wav)
        (folder/'words.json').unlink(missing_ok=True)
        stamp.write_text(signature)
    duration=float(run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',wav]))
    path=folder/'words.json'
    if not path.exists():
        if not WHISPER.exists() or not MODEL.is_dir():raise ValueError('Local Whisper environment or model folder missing.')
        tmp=folder/'words.pending.json'
        run([WHISPER,APP/'align.py',wav,MODEL,s['lang'],tmp],env={**os.environ,'HF_HUB_OFFLINE':'1'})
        tmp.replace(path)
    if len(s['scenes'])==1 and not (folder/'input.audio').exists():
        return [max(1,math.ceil(duration*s['fps']))]
    return align(s['scenes'],json.loads(path.read_text()),duration,s['fps'])

def pic(folder,i,k):return folder/f'shot-{i:03d}'/f'{k:06d}.jpg'

def save_frame(im,path):
    path.parent.mkdir(exist_ok=True)
    temp=path.with_suffix('.part')
    # Keep full-size sources for individual frames. Upscale small tiles only once in FFmpeg.
    w=min(1920,max(16,im.width//16*16))
    ImageOps.fit(im.convert('RGB'),(w,w*9//16),method=Image.Resampling.LANCZOS).save(temp,format='JPEG',quality=97,subsampling=0)
    temp.replace(path)

class Paused(Exception):
    pass

def checkpoint(folder):
    with GUARD:
        if state(folder).get('pauseRequested'):
            update(folder,status='paused',pauseRequested=False,note='Paused. Saved poses are preserved.')
            raise Paused()

def render_group(folder,s,i,positions,n,scene_start,words,stage,left=-1,right=None):
    if all(pic(folder,i,k).exists() for k in positions):return
    checkpoint(folder)
    line='Key poses' if stage=='anchors' else f'Poses {positions[0]+1}–{positions[-1]+1} / {n}'
    update(folder,note=f'Scene {i+1}/{len(s["scenes"])} · {line}')
    refs=[];roles=[]
    def add(path,label):
        if path in refs:roles[refs.index(path)]+='; '+label
        else:refs.append(path);roles.append(label)
    for key in s['refs']:
        add(REF/(key+'.png'),json.loads((REF/(key+'.json')).read_text())['role'])
    if i or stage=='gap':add(pic(folder,0,0),'identity and costume reference only')
    if i and stage!='gap' and not positions[0]:
        add(pic(folder,i-1,s['scenes'][i-1]['frames']-1),
            'end of preceding shot; preserve posture, props and location if the scene continues')
    if stage=='gap':
        add(pic(folder,i,0),'locked camera, mouth shape, set and lighting of this shot')
        add(pic(folder,i,left),f'previous boundary pose {left+1}')
        add(pic(folder,i,right),f'next fixed pose {right+1}')
    elif stage=='motion' and left>=0:
        add(pic(folder,i,left),'immediately previous pose')
    sc=s['scenes'][i]
    prompt=motion.description(sc,n,positions,s['fps'],roles,words,scene_start,s.get('style',''),stage,s.get('direction',''))
    prompt+=continuity.brief(s,i)
    if sc.get('fixedCamera'):
        prompt+=' Keep the entire set pixel-registered to the opening view. Tripod camera, no drift.'
    if sc.get('fixedScale'):
        prompt+=' Preserve head size and body proportions in screen space. Never zoom or resize the subject.'
    if stage=='gap':
        prompt+=' Match both boundary photographs exactly in focal length, horizon, subject scale, background geometry, color and exposure. Move only what the action requires. Keep fixed objects registered at the same screen coordinates.'
    if stage!='gap' and i+1<len(s['scenes']):
        prompt+='\nContinuity only: the next shot is '+s['scenes'][i+1]['visual']+'. End in a compatible posture. Do not perform the next action yet.'
    fingerprint=ident(prompt+''.join(hashlib.sha256(p.read_bytes()).hexdigest() for p in refs)+str(s.get('take',0)))
    cached=CACHE/(fingerprint+'.png')
    if not cached.exists():
        started=time.monotonic()
        im=codex_image(prompt,refs)
        elapsed=time.monotonic()-started
        live=state(folder)
        update(folder,meanSeconds=.6*live.get('meanSeconds',elapsed)+.4*elapsed)
        tmp=cached.with_suffix('.part')
        im.save(tmp,format='PNG')
        tmp.replace(cached)
    grid=math.ceil(math.sqrt(len(positions)))
    with Image.open(cached) as sheet:
        w,h=sheet.size
        for index,k in enumerate(positions):
            path=pic(folder,i,k)
            if path.exists():continue
            col,row=index%grid,index//grid
            box=(round(w*col/grid),round(h*row/grid),round(w*(col+1)/grid),round(h*(row+1)/grid))
            save_frame(sheet.crop(box),path)
    live=state(folder)
    pending=max(0,live.get('remainingGroups',1)-1)
    update(folder,remainingGroups=pending,
           estimateEnd=time.time()+live.get('meanSeconds',48)*pending+3*live.get('draws',n)+5,
           latest=[i,positions[-1]],progress=sum(t['frames'] for t in s['scenes'][:i])+sum(1 for p in pic(folder,i,0).parent.glob('*.jpg')))

def estimate(folder,s):
    groups=draws=0
    for i,scene in enumerate(s['scenes']):
        slots,anchors=motion.layout(s,i)
        draws+=len(slots)
        batches=([anchors] if anchors else [])+[g for g,_,_ in motion.schedule(len(slots),anchors)]
        groups+=sum(any(not pic(folder,i,slots[k]).exists() for k in batch) for batch in batches)
    mean=state(folder).get('meanSeconds',48)
    return update(folder,draws=draws,remainingGroups=groups,estimateEnd=time.time()+mean*groups+3*draws+5)


def make_frames(folder,s):
    words_file=folder/'words.json'
    words=json.loads(words_file.read_text()) if words_file.exists() else []
    estimate(folder,s)
    scene_start=0
    for i,sc in enumerate(s['scenes']):
        total=sc['frames']
        mode=sc.get('motion','action')
        slots,anchors=motion.layout(s,i)
        n=len(slots)
        span=total if mode=='action' else n
        if anchors:
            marks=[slots[k] for k in anchors]
            render_group(folder,s,i,marks,span,scene_start,words,'anchors')
            if s.get('review') and not s.get('approved'):
                update(folder,status='review',marks=marks,pauseRequested=False,note='Review the key poses. Approve them to generate the in-betweens.')
                return False
        for group,left,right in motion.schedule(n,anchors):
            render_group(folder,s,i,[slots[k] for k in group],span,scene_start,words,'gap' if anchors else 'motion',
                         slots[left] if left>=0 else -1,slots[right] if right<n else span)
        for k in range(total):
            target=pic(folder,i,k)
            origin=slots[bisect.bisect_right(slots,k)-1] if mode=='action' else k%n
            if not target.exists():os.link(pic(folder,i,origin),target)
        scene_start+=total
        if i==0 and not s.get('anchor'):
            with Image.open(pic(folder,0,0)) as im:key=library_image(im,s['title']+' · primary view','Scene')
            s=update(folder,anchor=key)
    return True

def tracking(s,source):
    shots=[]
    for i,sc in enumerate(s['scenes']):
        slots=motion.layout(s,i)[0] if sc.get('motion')=='action' else []
        point=s['continuity'][i]['point'] if s.get('continuity') else []
        shots.append(dict(paths=[str(source(i,k)) for k in slots] if len(slots)>1 else [],
                          point=point or [.5,.46]))
    if not any(shot['paths'] for shot in shots):return None
    env={k:v for k,v in os.environ.items() if k not in ('OPENAI_API_KEY','AI33_API_KEY','CODEX_API_KEY')}
    try:
        data=run([APP/'.vision/bin/python',APP/'tracker.py'],input=json.dumps(shots).encode(),env=env,
                 timeout=max(300,10*sum(len(x['paths']) for x in shots)))
        result=json.loads(data)
        if len(result)==len(shots):return result
    except (OSError,ValueError,subprocess.SubprocessError):
        return None


def candidate(folder,index):
    return folder/('candidate.jpg' if index==0 else f'candidate-{index}.jpg')


def retry_pose(folder,s,i,k):
    out=folder/'auto-alternative.jpg'
    live=state(folder)
    if live.get('attempted'):
        return out if out.exists() and live['attempted']==[i,k] else None
    update(folder,attempted=[i,k],note='Trying an alternative for one flagged pose',estimateEnd=time.time()+live.get('meanSeconds',48)+6)
    refs=[pic(folder,i,t) for t in (0,k-1,k,k+1)]
    msg=('One 16:9 still. References: shot identity, preceding pose, flawed target, following pose. '
         'Repair the target between its neighbours. Keep exact set, character scale and face. '
         +s['scenes'][i]['visual']+continuity.brief(s,i)+motion.mouths({},[k],s['fps'],[],0))
    try:
        save_frame(codex_image(msg,refs),out)
        return out
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


def export(folder,s,override=None):
    with tempfile.TemporaryDirectory(dir=folder) as d:
        changes={(override[0],override[1]+d):candidate(folder,d) for d in range(s.get('takeCount',1))} if override else {}
        def source(i,k):
            return changes.get((i,k),pic(folder,i,k))
        tracks=tracking(s,source) if s.get('autoStudio') else None
        report,adjustments=quality.inspect(s,source,tracks)
        report['visionFallback']=bool(s.get('autoStudio') and tracks is None and any(c['motion']=='action' and c['frames']>1 for c in s['scenes']))
        report['repair']='none'
        target=quality.repair_target(s,report) if not override and s.get('autoRepair') else None
        if target:
            i,k=target
            left,mid,right=(quality.preview(source(i,t)) for t in (k-1,k,k+1))
            if quality.error(left,right)>.72*min(quality.error(left,mid),quality.error(mid,right)):
                target=None
        if target:
            checkpoint(folder)
            i,k=target
            alt=retry_pose(folder,s,i,k)
            report['repair']='failed' if not alt else 'kept'
            if alt and quality.improvement(source(i,k-1),source(i,k),alt,source(i,k+1)):
                changes[i,k]=alt
                adjustments.pop(f'{i}:{k}',None)
                report['repair']='accepted'
                report['repairPose']=[i,k]
                backup=folder/'auto-original.jpg'
                if not backup.exists():shutil.copyfile(pic(folder,i,k),backup)
        update(folder,note='Comparing corrections and validating the MP4',estimateEnd=time.time()+5)
        if not override:checkpoint(folder)
        verified=quality.verify(s,source,report,adjustments,Path(d))
        n=0
        for i,sc in enumerate(s['scenes']):
            slots,_=motion.layout(s,i)
            for f in range(sc['frames']):
                output=Path(d)/f'{n:07d}.jpg'
                origin=slots[bisect.bisect_right(slots,f)-1] if sc.get('stride',1)>1 else f
                src=verified.get((i,origin),source(i,f))
                if (i,f) in changes and origin!=f:src=source(i,f)
                output.symlink_to(src)
                n+=1
        args=['ffmpeg','-hide_banner','-loglevel','error','-y','-reinit_filter','0','-framerate',s['fps'],'-i',str(Path(d)/'%07d.jpg')]
        if s['mode']=='script':args+=['-i',folder/'voice.wav','-c:a','aac','-ar','48000','-b:a','160k']
        tmp=folder/'film.part.mp4'
        args+=['-vf','scale=1920:1080:flags=lanczos,fps=24','-c:v','libx264','-crf','18','-preset','fast','-pix_fmt','yuv420p','-movflags','+faststart',tmp]
        run(args)
        info=json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',tmp]))['streams']
        video=next(t for t in info if t['codec_type']=='video')
        if int(video['nb_frames'])!=n*(24//s['fps']) or (s['mode']=='script' and not any(x['codec_type']=='audio' for x in info)):raise ValueError('MP4 validation failed.')
        backups={}
        try:
            for coord,src in changes.items():
                path=pic(folder,*coord)
                backup=Path(d)/f'backup-{len(backups)}'
                os.link(path,backup)
                backups[path]=backup
                staged=path.with_suffix('.part')
                shutil.copyfile(src,staged)
                staged.replace(path)
            tmp.replace(folder/'film.mp4')
        except Exception:
            for path,backup in backups.items():backup.replace(path)
            raise
        return report

def process(folder):
    with GUARD:
        if state(folder)['status']!='queued':return
        s=update(folder,status='running',note='Preparing generation')
    for binary in ('ffmpeg','ffprobe'):
        if not shutil.which(binary):raise ValueError(f'{binary} not found. Check your installation.')
    if s['mode']=='script' and not all(sc.get('frames') for sc in s['scenes']):
        update(folder,note='Preparing audio and aligning words with Whisper')
        counts=audio_plan(folder,s)
        for sc,n in zip(s['scenes'],counts):sc['frames']=n
        s=update(folder,scenes=s['scenes'])
    if s.get('autoStudio') and 'continuity' not in s and not s.get('redo'):
        update(folder,note='Planning character, setting and motion continuity')
        try:rows=continuity.plan(s,CODEX,CACHE)
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError):rows=[]
        s=update(folder,continuity=rows,scenes=motion.configure(s,rows))
        checkpoint(folder)
    redo=s.get('redo')
    if redo and not s.get('replacementReady'):
        i,k=redo
        update(folder,note=f'Scene {i+1} · Generating an alternative for pose {k+1}')
        refs=[REF/(v+'.png') for v in s['refs']]+[pic(folder,0,0),pic(folder,i,k)]
        msg='One full-bleed 16:9 still. After any style references the first frame shows identity, the second is the target. Keep framing, pose timing, character identity and set. '
        if k:
            refs.append(pic(folder,i,k-1));msg+='Next attachment: previous pose. '
        count=s.get('takeCount',1)
        if k+count<s['scenes'][i]['frames']:
            refs.append(pic(folder,i,k+count));msg+='Next attachment: following pose. '
        if count>1:
            refs.extend(pic(folder,i,k+d) for d in range(1,count))
            msg=msg.replace('One full-bleed 16:9 still.',f'One 16:9 sheet, 2 columns and 2 rows of equal full bleed images without gutters. Regenerate {count} consecutive poses row-major. Last attachments are the additional target poses in order. Repeat the final pose in unused cells.')
        msg+=continuity.brief(s,i)
        msg+='Shot: '+s['scenes'][i]['visual']+f'. Pose {k+1}. Correction: '+s.get('correction','')
        timefile=folder/'words.json'
        words=json.loads(timefile.read_text()) if timefile.exists() else []
        msg+='\n'+motion.mouths(s['scenes'][i],range(k,k+count),s['fps'],words,sum(t['frames'] for t in s['scenes'][:i]))
        image=codex_image(msg,refs)
        for d in range(count):
            x,y=d%2,d//2
            w,h=image.width//2,image.height//2
            save_frame(image if count==1 else image.crop((x*w,y*h,(x+1)*w,(y+1)*h)),candidate(folder,d))
        update(folder,status='compare',candidateVersion=time.time(),pauseRequested=False,note='Compare the new pose with the original.')
        return
    if not redo and not make_frames(folder,s):return
    checkpoint(folder)
    update(folder,note='Checking lighting, framing and character appearance',estimateEnd=time.time()+3*sum(len(motion.layout(s,i)[0]) for i in range(len(s['scenes'])))+6)
    report=export(folder,s,tuple(redo) if redo else None)
    update(folder,status='done',estimateEnd=None,note='MP4 ready',quality=report if isinstance(report,dict) else None,redo=None,replacementReady=False,pauseRequested=False,version=time.time())

def projects():
    jobs=[];bad=0
    for f in ROOT.glob('*/project.json'):
        try:
            j=state(f.parent)
            if j['id']!=f.parent.name or not all(k in j for k in ('status','created','title','fps','scenes','mode')):raise ValueError()
            if (not re.fullmatch(r'[a-f0-9]{32}',j['id']) or not math.isfinite(j['created'])
                or j['mode'] not in ('script','prompt') or j['fps'] not in (6,8,12)
                or not isinstance(j['scenes'],list) or not j['scenes']
                or any(not isinstance(sc,dict) or not isinstance(sc.get('frames'),int) or sc['frames']<0 for sc in j['scenes'])):
                raise ValueError()
            jobs.append(j)
        except (OSError,ValueError,KeyError,TypeError):
            bad+=1
    return sorted(jobs,key=lambda j:j['created'],reverse=True),bad

def work(stop=None):
    while stop is None or not stop.is_set():
        WAKE.clear()
        with GUARD:
            queued=[ROOT/j['id'] for j in reversed(projects()[0]) if j['status']=='queued']
        for folder in queued:
            try:process(folder)
            except Paused:pass
            except Exception as e:
                try:update(folder,status='error',pauseRequested=False,note=str(e)[:1000] or type(e).__name__)
                except (OSError,ValueError):pass
        if not queued:WAKE.wait(5)

def create(data):
    mode=data['mode'];fps=int(data['fps']);lang=data.get('lang','en')
    if mode not in ('script','prompt') or fps not in (6,8,12) or lang not in VOICES:raise ValueError('Invalid generation settings.')
    scenes=[]
    for sc in data['scenes']:
        line=str(sc['text']).strip();visual=str(sc['visual']).strip()
        if not line or not visual:raise ValueError('A scene card is empty.')
        motion=sc.get('motion','action')
        if motion not in ('action','hold','loop'):raise ValueError('Invalid motion type.')
        speaker=str(sc.get('speaker') or '').strip()[:120] if mode=='script' and motion=='action' else ''
        scenes.append({'text':line,'visual':visual,'motion':motion,'speaker':speaker,'frames':0})
    if not scenes:raise ValueError('Add at least one scene.')
    if mode=='prompt':
        sec=float(data['duration'])
        if not .125<=sec<=600 or len(scenes)!=1:raise ValueError('Invalid clip duration.')
        scenes[0]['frames']=max(1,math.floor(sec*fps+.5))
        scenes[0]['motion']='action'
    refs=list(dict.fromkeys(verify_ref(x) for x in data.get('refs',[]) if x))
    text='\n'.join(sc['text'] for sc in scenes)
    provider=data.get('provider','local') if mode=='script' else 'local'
    if provider not in ('local','ai33','upload'):raise ValueError('Unknown audio source.')
    if provider=='ai33' and not ai33.key:raise ValueError('AI33 is not configured on the server.')
    if provider=='ai33' and not data.get('aiVoice'):raise ValueError('Choose a narrator from the library.')
    audio=None
    if provider=='upload':
        if not data.get('audio'):raise ValueError('Choose an audio file.')
        audio=base64.b64decode(data['audio'],validate=True)
    review=mode=='prompt' and bool(data.get('review'))
    if review and scenes[0]['frames']<5:raise ValueError('Key pose review requires at least five poses.')
    key=uuid.uuid4().hex;folder=ROOT/key;folder.mkdir()
    if audio:(folder/'input.audio').write_bytes(audio)
    (folder/'script.txt').write_text(text)
    s=dict(provider=provider,aiVoice=data.get('aiVoice','') if provider=='ai33' else '',
           voiceName=str(data.get('voiceName',''))[:160] if provider=='ai33' else '',
           id=key,title=text[:65],text=text,scenes=scenes,mode=mode,fps=fps,lang=lang,refs=refs,
           timeline=True,autoStudio=True,adaptive=data.get('adaptive',True) is True,autoRepair=data.get('autoRepair',True) is True,review=review,style=str(data.get('style',''))[:5000],status='queued',note='Queued',version=0,created=time.time())
    with GUARD: write(folder/'project.json',s)
    WAKE.set()
    return s

def command(path,d):
    with GUARD:
        folder=job(d['id']);s=state(folder);status=s['status']
        if path=='/pause':
            if status=='queued':return update(folder,status='paused',note='Removed from the queue.')
            if status=='running' and not s.get('redo'):
                return update(folder,pauseRequested=True)
            raise ValueError('This job can no longer be paused.')
        if status in ACTIVE:raise ValueError('This project is already queued.')
        changes={}
        if path=='/redo':
            i,k=int(d['scene']),int(d['frame'])
            if status!='done' or not (0<=i<len(s['scenes']) and 0<=k<s['scenes'][i]['frames']):raise ValueError('Pose not found.')
            count=int(d.get('count',1))
            if not 1<=count<=4 or k+count>s['scenes'][i]['frames']:raise ValueError('The range extends beyond the scene.')
            changes=dict(redo=[i,k],takeCount=count,autoStudio=True,correction=str(d.get('correction',''))[:5000],replacementReady=False)
        elif path=='/discard' and (status=='compare' or (status=='error' and s.get('redo') and not s.get('replacementReady'))):
            return update(folder,status='done',redo=None,replacementReady=False,note='Previous pose kept.')
        elif path=='/apply' and status=='compare':
            changes=dict(replacementReady=True)
        elif path=='/approve' and status=='review':
            changes=dict(approved=True)
        elif path=='/retake' and status=='review':
            # A fresh take has its own cache key, and only affects unapproved previews.
            for k in s['marks']:pic(folder,0,k).unlink(missing_ok=True)
            changes=dict(marks=[],latest=None,progress=0,direction=str(d.get('direction',''))[:3000],take=uuid.uuid4().hex)
        elif path!='/resume' or status not in ('error','paused'):
            raise ValueError('Project status changed. Check again.')
        out=update(folder,status='queued',pauseRequested=False,note='Queued',**changes)
        WAKE.set()
        return out

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def respond(self,code,data,mime='application/json',etag=None):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        if etag:self.send_header('ETag',etag)
        self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
    def local(self):
        return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
    def do_GET(self):
        if not self.local():return self.respond(403,{})
        p=unquote(urlsplit(self.path).path)
        try:
            if p=='/state':
                with GUARD:
                    jobs,bad=projects()
                    lib=[]
                    for item in REF.glob('*.json'):
                        try:
                            row=json.loads(item.read_text())
                            if row['id']==item.stem and item.with_suffix('.png').exists():lib.append(row)
                        except (OSError,ValueError,TypeError,KeyError):bad+=1
                tag='"'+ident(json.dumps([jobs,lib,bad]))+'"'
                if self.headers.get('If-None-Match')==tag:
                    self.send_response(304);self.send_header('ETag',tag);self.end_headers()
                    return
                return self.respond(200,dict(jobs=jobs,library=lib,unreadable=bad),etag=tag)
            if p=='/':f=APP/'index.html'
            elif p in ('/lab.css','/lab.js'):f=APP/p[1:]
            elif p=='/cover':f=APP/'docs/fox.jpg'
            elif re.fullmatch('/ref/[a-f0-9]{32}',p):f=REF/(p.split('/')[-1]+'.png')
            elif re.fullmatch(r'/media/[a-f0-9]{32}/(film\.mp4|candidate(?:-[1-3])?\.jpg|voice\.wav|words\.json|shot-\d{3,}/\d{6}\.jpg)',p):
                f=ROOT/p[len('/media/'):]
            else:return self.respond(404,{})
            if not f.is_file():return self.respond(404,{})
            with f.open('rb') as src:
                size=os.fstat(src.fileno()).st_size
                start,end=0,size-1
                requested=self.headers.get('Range')
                if requested:
                    m=re.fullmatch(r'bytes=([0-9]*)-([0-9]*)',requested)
                    if m and any(m.groups()):
                        a,b=m.groups()
                        start=int(a) if a else max(0,size-int(b))
                        if a and b:end=min(end,int(b))
                    else:start=size
                    if start>end:
                        self.send_response(416)
                        self.send_header('Content-Range',f'bytes */{size}')
                        self.end_headers()
                        return
                length=end-start+1
                self.send_response(206 if requested else 200)
                self.send_header('Content-Type',mimetypes.guess_type(f)[0] or 'application/octet-stream')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Cache-Control','no-cache')
                self.send_header('Accept-Ranges','bytes')
                self.send_header('Content-Length',str(length))
                if requested:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.end_headers()
                if self.command=='HEAD':return
                src.seek(start)
                while length:
                    chunk=src.read(min(256*1024,length))
                    if not chunk:break
                    self.wfile.write(chunk)
                    length-=len(chunk)
        except FileNotFoundError:self.respond(404,{})
        except (BrokenPipeError,ConnectionResetError):pass
    do_HEAD=do_GET
    def do_POST(self):
        if not self.local() or self.headers.get('Origin','http://'+self.headers['Host'])!='http://'+self.headers['Host'] or self.headers.get_content_type()!='application/json':return self.respond(403,{})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<180_000_000:raise ValueError('Invalid file size.')
            d=json.loads(self.rfile.read(size))
            if self.path=='/voices':out=ai33.voices(d)
            elif self.path=='/create':out=create(d)
            elif self.path=='/inspect':
                folder=job(d['id'])
                s=state(folder)
                if s['status']!='done':raise ValueError('Only finished projects can be scanned.')
                out,_=quality.inspect(s,lambda i,k:pic(folder,i,k))
                if state(folder)['version']!=s['version']:raise ValueError('Project changed. Scan again.')
            elif self.path=='/library':
                if d['role'] not in ('Character','Setting','Scene'):raise ValueError('Invalid reference type.')
                out=dict(id=library_image(image_from(d['image']),d['name'],d['role']))
            elif self.path in ('/resume','/redo','/pause','/approve','/retake','/apply','/discard'):
                out=command(self.path,d)
            else:return self.respond(404,{})
            self.respond(200,out)
        except Exception as e:self.respond(400,dict(error=str(e)))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--port',type=int,default=48762);ap.add_argument('--open',action='store_true');a=ap.parse_args()
    import fcntl
    lock=(ROOT/'.lock').open('a')
    url=f'http://127.0.0.1:{a.port}/'
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        if a.open:webbrowser.open(url)
        sys.exit('The studio is already open.')
    http=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    for j in projects()[0]:
        if j['status']=='running':update(ROOT/j['id'],status='paused',pauseRequested=False,note='Generation was interrupted. Resume from the last saved pose.')
    threading.Thread(target=work,daemon=True).start()
    if a.open:webbrowser.open(url)
    print(url,flush=True);http.serve_forever()
