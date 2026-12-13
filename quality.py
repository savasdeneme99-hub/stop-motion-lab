"""Scene-local stop motion checks. Only correct small, reversible disturbances."""
import numpy as np
import motion
from PIL import Image

W, H = 256, 144
WINDOW = (np.hanning(H//2)[:,None]*np.hanning(W//2)).astype(np.float32)


def sample(path):
    with Image.open(path) as src:
        src.draft('RGB',(W,H))
        rgb = np.array(src.convert('RGB').resize((W,H), Image.Resampling.BILINEAR),dtype=np.float32)
    grey = rgb.mean(axis=2)
    blocks = rgb.reshape(9,16,16,16,3).mean(axis=(1,3)).reshape(-1,3)
    # Four independent votes keep local body movement from dragging the camera.
    tiles = grey.reshape(2,H//2,2,W//2).transpose(0,2,1,3).reshape(4,H//2,W//2)
    fft = np.fft.rfft2((tiles-tiles.mean(axis=(1,2),keepdims=True))*WINDOW)
    return grey,blocks,fft


def displacement(prev,cur):
    product = cur * prev.conj()
    corr = np.fft.irfft2(product / np.maximum(np.abs(product),1e-5))
    votes = []
    for tile in corr:
        y,x = np.unravel_index(tile.argmax(),tile.shape)
        if tile[y,x] < .085:
            continue
        size = np.array([tile.shape[1],tile.shape[0]])
        v = (np.array([x,y])+size//2)%size-size//2
        if abs(v[0])<=5 and abs(v[1])<=3:
            votes.append(v)
    if len(votes)<3:
        return None
    middle = np.median(votes,axis=0)
    agree = [v for v in votes if np.max(abs(v-middle)) <= 0.75]
    return np.median(agree,axis=0) if len(agree)>=3 else None


def light_delta(a,b):
    delta=b-a
    step=np.median(delta,axis=0)
    # Accept only a global change supported by most of the image.
    agreeing=np.mean(np.max(abs(delta-step),axis=1)<(3+.5*np.max(abs(step))))
    return step if agreeing>=.60 and np.max(abs(step))<=19 else None


def reversal(a,b,threshold,limit):
    if a is None or b is None:
        return None
    peak=max(np.max(abs(a)),np.max(abs(b)))
    if peak<threshold or np.max(abs(a+b))>peak*.48:
        return None
    return np.clip((b-a)*.5,-limit,limit)


def analyze(paths):
    """Read one source at a time. Never compare across a cut or change frame counts."""
    fixes=[{} for _ in paths]
    scores=[]
    before=None
    last_shift=last_light=None
    for k,path in enumerate(paths):
        cur=sample(path)
        if before is not None:
            scores.append(float(np.abs(cur[0]-before[0]).mean()))
            shift=displacement(before[2],cur[2])
            light=light_delta(before[1],cur[1])
            move=reversal(last_shift,shift,1,2)
            rgb=reversal(last_light,light,2.5,9)
            if move is not None:
                fixes[k-1]['offset']=move.tolist()
            if rgb is not None:
                fixes[k-1]['color']=np.rint(rgb).astype(int).tolist()
            last_shift,last_light=shift,light
        before=cur
    # In a run of alternating impulses, full correction would just reverse the flicker.
    for kind in ('color','offset'):
        indices={i for i,f in enumerate(fixes) if kind in f}
        for i in indices:
            if i-1 in indices or i+1 in indices:
                fixes[i][kind]=[v*.5 for v in fixes[i][kind]]
    flags=[]
    if scores:
        typical=float(np.median(scores))
        spread=float(np.median(abs(np.asarray(scores)-typical)))
        threshold=max(10.0,typical*1.9,typical+4*spread)
        for k,value in enumerate(scores,1):
            if value>threshold:
                flags.append({'frame':k,'score':round(value,1)})
    return fixes,flags


def corrected(src,fix,reference=None):
    """Use a small reflected edge for translations. No blending between poses."""
    with Image.open(src) as im:
        out=im.convert('RGB')
    if 'zoom' in fix:
        scale,cx,cy=fix['zoom']
        # Symmetric padding avoids black borders around a small scale correction.
        pad=round(max(out.size)*.06)+3
        data=np.pad(np.asarray(out),((pad,pad),(pad,pad),(0,0)),mode='reflect')
        a=1/scale
        out=Image.fromarray(data).transform(out.size,Image.Transform.AFFINE,
            (a,0,pad+cx*out.width*(1-a),0,a,pad+cy*out.height*(1-a)),Image.Resampling.BICUBIC)
    if 'offset' in fix:
        x,y=fix['offset']
        dx=round(x*out.width/W)
        dy=round(y*out.height/H)
        pad=max(abs(dx),abs(dy))
        if pad and reference is not None and max(abs(x),abs(y))>3.5:
            # Recover uncovered border pixels from the actual static plate, not a mirror.
            with Image.open(reference) as plate:
                canvas=plate.convert('RGB').resize(out.size)
            matte=np.full((out.height,out.width),255,dtype=np.uint8)
            for t in range(min(10,pad)):
                if dx>0:matte[:,t]=t*25
                if dx<0:matte[:,-1-t]=t*25
                if dy>0:matte[t,:]=t*25
                if dy<0:matte[-1-t,:]=t*25
            canvas.paste(out,(dx,dy),Image.fromarray(matte))
            out=canvas
        elif pad:
            data=np.pad(np.asarray(out),((pad,pad),(pad,pad),(0,0)),mode='reflect')
            out=Image.fromarray(data[pad-dy:pad-dy+out.height,pad-dx:pad-dx+out.width])
    if 'color' in fix:
        lut=[max(0,min(255,n+round(change))) for change in fix['color'] for n in range(256)]
        out=out.point(lut)
    return out


def refine(fixes, edges, anchors):
    # Correct short shifts at sheet boundaries only when both sides agree.
    # Preserve sustained camera movements, lighting ramps and intentional cuts.
    bounds=set(anchors)
    for k in range(1,len(fixes)-1):
        a,b=edges[k-1:k+1]
        for field,kind,threshold,limit in [('shift','offset',.55,2),('color','color',2.5,8)]:
            if a[field] is None or b[field] is None:continue
            prev,nxt=np.array(a[field]),np.array(b[field])
            value=reversal(prev,nxt,threshold,limit)
            if value is None:
                if kind=='offset':fixes[k].pop(kind,None)
                continue
            if k in bounds or kind not in fixes[k]:
                fixes[k][kind]=value.tolist()
    for l,r in zip(anchors,anchors[1:]):
        if r-l<4:continue
        for field,kind,threshold,limit in [('shift','offset',.7,2),('color','color',3,7)]:
            # A uniform mismatch in a generated group shows opposite steps on its two edges.
            values=[edge[field] for edge in edges[l:r]]
            if any(v is None for v in values):continue
            v=np.array(values)
            delta=reversal(v[0],v[-1],threshold,limit)
            if delta is None or np.max(abs(v[1:-1]))>threshold*.7:continue
            if np.max(abs(v.sum(axis=0)))>threshold:continue
            if any(kind in f for f in fixes[l:r+1]):continue
            for k in range(l+1,r):fixes[k][kind]=delta.tolist()


def inspect(s, source, tracks=None):
    report=dict(flags=[],color=0,offset=0,zoom=0,identity=0,compared=0)
    adjustments={}
    report.update(tracked=0,engines=[],boundaries=0)
    start=0
    for i,scene in enumerate(s['scenes']):
        n=scene['frames']
        if scene.get('motion')!='hold' and n>1:
            slots,anchors=motion.layout(s,i)
            n=len(slots)
            fixes,flags=analyze([source(i,k) for k in slots])
            subjects=[]
            track=tracks[i] if tracks else None
            if track:
                report['tracked']+=track['tracked']
                if track['engine'] not in report['engines']:report['engines'].append(track['engine'])
                edges=track['edges']
                refine(fixes,edges,anchors)
                subjects=track.get('subjects',[])
                report['compared']+=sum(bool(item) for item in subjects)
                if scene.get('fixedCamera') is False:
                    for fix in fixes:fix.pop('offset',None)
                for k,item in enumerate(subjects):
                    if not item:continue
                    shift=item.get('registration')
                    if scene.get('fixedCamera') and shift and .4<=max(map(abs,shift))<=8:
                        fixes[k]['offset']=[-v for v in shift]
                    if item['distance']>.42 and k>0:
                        report['identity']+=1
                        if not any(f['frame']==k for f in flags):
                            flags.append({'frame':k,'score':round(item['distance']*100,1)})
                    if not scene.get('fixedScale') or not k or not subjects[0]:continue
                    x,y,w,h=item['box']
                    _,_,w0,h0=subjects[0]['box']
                    ratio=h0/h
                    if .018<abs(1-ratio)<.09 and abs(w0/w-ratio)<.055:
                        fixes[k]['zoom']=[min(1.04,max(.96,ratio)),(x+w/2)/W,(y+h/2)/H]
                # A whole sheet may be shifted. Use consensus, never bridge a cut.
                if scene.get('fixedCamera') and subjects:
                    for l,r in zip(anchors,anchors[1:]):
                        region=range(l+1,r)
                        offsets=[subjects[t].get('registration') for t in region if subjects[t] and subjects[t].get('registration')]
                        if len(offsets)<max(3,.75*len(region)):continue
                        center=np.median(offsets,axis=0)
                        if 3.5<max(abs(center))<=8 and np.max(abs(np.array(offsets)-center))<=1.5:
                            for t in region:
                                fixes[t]['offset']=(-center).tolist()
                seen={flag['frame'] for flag in flags}
                for field in ('body','set'):
                    values=[e[field] for e in edges if e[field]!=None]
                    if len(values)<4:continue
                    cutoff=max(16,float(np.median(values))*2.4)
                    for k,e in enumerate(edges,1):
                        if k not in seen and (e[field] or 0)>cutoff:
                            flags.append({'frame':k,'score':e[field]})
                            seen.add(k)
            for k,fix in enumerate(fixes):
                if fix:
                    adjustments[f'{i}:{slots[k]}']=fix
                    for kind in fix:
                        report[kind]+=1
            for flag in sorted(flags,key=lambda v:v['frame']):
                k=flag['frame']
                boundary=k in anchors or k-1 in anchors
                report['boundaries']+=int(boundary)
                reason='Transition'
                if track:
                    edge=edges[k-1]
                    if edge['body'] is not None and edge['set'] is not None:
                        reason='Character' if edge['body']>edge['set']*1.35 else 'Setting' if edge['set']>edge['body']*1.35 else 'General'
                # Prefer the unapproved gap pose for repair, protecting the fixed pose.
                target=k-1 if k in anchors else k
                if subjects and subjects[k] and subjects[k]['distance']>.42:
                    reason='Appearance'
                    if k not in anchors:target=k
                report['flags'].append(dict(index=start+slots[k],scene=i,score=flag['score'],
                    boundary=boundary,reason=reason,target=start+slots[target]))
        start+=scene["frames"]
    return report,adjustments


def preview(path):
    with Image.open(path) as im:
        return np.asarray(im.convert('RGB').resize((128,72),Image.Resampling.BILINEAR),dtype='float32')


def error(a,b):
    return float(np.abs(a-b).mean())


def verify(s,source,report,fixes,tmp):
    """Compare corrected runs to their unmodified neighbours and fixed reference."""
    accepted={}
    report.update(rejected=0,checked=0,color=0,offset=0,zoom=0)
    for i,sc in enumerate(s['scenes']):
        slots,_=motion.layout(s,i)
        base=preview(source(i,0))
        run=[]
        for j in range(len(slots)+1):
            k=slots[j] if j<len(slots) else None
            fix=fixes.get(f'{i}:{k}')
            if fix:
                dest=tmp/f'checked-{i}-{k}.jpg'
                corrected(source(i,k),fix,source(i,0)).save(dest,quality=98,subsampling=0)
                run.append((k,dest,fix))
                continue
            if not run:continue
            left=j-len(run)-1
            prev=preview(source(i,slots[left])) if left>=0 else None
            end=preview(source(i,k)) if k is not None else None
            def score(processed):
                last=prev
                temporal=static=0
                for pos,dest,_ in run:
                    image=preview(dest if processed else source(i,pos))
                    if last is not None:temporal+=error(image,last)
                    if sc.get('fixedCamera'):
                        static+=error(image[:,np.r_[0:22,106:128]],base[:,np.r_[0:22,106:128]])
                    last=image
                if end is not None:temporal+=error(last,end)
                return temporal,static
            t0,b0=score(False)
            t1,b1=score(True)
            report['checked']+=len(run)
            if t1<=t0*1.015 and b1<=b0*1.01 and t1+.4*b1<(t0+.4*b0)*.995:
                for pos,dest,settings in run:
                    accepted[i,pos]=dest
                    for key in settings:report[key]+=1
            else:
                report['rejected']+=len(run)
            run=[]
    return accepted


def repair_target(s,report):
    """Only an isolated outlier with two anomalous edges warrants a paid-in-quota retry."""
    flags={f['index']:f for f in report['flags']}
    best=None
    start=0
    for i,sc in enumerate(s['scenes']):
        if sc['motion']=='action' and not sc.get('speaker') and sc.get('stride',1)==1:
            _,keys=motion.layout(s,i)
            for k in range(1,sc['frames']-1):
                pair=(flags.get(start+k),flags.get(start+k+1))
                if k in keys or not all(pair):continue
                if start+k-1 in flags or start+k+2 in flags:continue
                severity=min(f['score'] for f in pair)
                if severity>=18 and (not best or severity>best[0]):best=(severity,i,k)
        start+=sc['frames']
    return best[1:] if best else None


def improvement(previous,original,alternative,following):
    left,old,new,right=map(preview,(previous,original,alternative,following))
    before=[error(left,old),error(old,right)]
    after=[error(left,new),error(new,right)]
    # Never replace a moving pose by a copy of either neighbour or a blurred patch.
    detail=lambda a:float(np.abs(np.diff(a,axis=1)).mean())
    return (sum(after)<.88*sum(before) and max(after)<max(before)
            and min(after)>1.4 and detail(new)>=.8*min(detail(left),detail(right)))
