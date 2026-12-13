"""Local foreground tracking and background-only registration. No network calls."""
import os, sys, json
from pathlib import Path
os.environ['HF_HUB_OFFLINE']='1'
os.environ['PYTORCH_ENABLE_MPS_FALLBACK']='1'
import cv2 as cv
import numpy as np
from PIL import Image

W,H=256,144
model_dir=Path(__file__).resolve().parent/'.sam2'


def register(a,b,mask):
    if mask.mean()<100 or a.std()<4:
        return None
    mat=np.eye(2,3,dtype=np.float32)
    try:
        corr,mat=cv.findTransformECC(a,b,mat,cv.MOTION_TRANSLATION,
             (cv.TERM_CRITERIA_COUNT|cv.TERM_CRITERIA_EPS,24,.0001),mask,3)
    except cv.error:
        return None
    shift=mat[:,2]
    if not np.isfinite(corr) or corr<.8 or np.max(abs(shift))>4:
        return None
    return shift.tolist()


def frames(paths,point,model,processor,device):
    import torch
    session=None
    with torch.inference_mode():
        for k,p in enumerate(paths):
            with Image.open(p) as im:
                img=im.convert('RGB').resize((512,288))
            # Bound memory on long scenes. Re-seed inside the last reliable mask.
            if k%24==0:
                session=processor.init_video_session(inference_device=device,dtype=torch.float32)
            inputs=processor(images=img,device=device,return_tensors='pt')
            if k%24==0:
                processor.add_inputs_to_inference_session(inference_session=session,frame_idx=0,
                    obj_ids=1,input_points=[[[[point[0]*512,point[1]*288]]]],input_labels=[[[1]]],
                    original_size=inputs.original_sizes[0])
            result=model(inference_session=session,frame=inputs.pixel_values[0])
            scores=result.pred_masks.detach().float().cpu().numpy().squeeze()
            mask=(cv.resize(scores,(W,H))>0).astype('uint8')
            if .018<mask.mean()<.62:
                _,_,_,xy=cv.minMaxLoc(cv.distanceTransform(mask,cv.DIST_L2,3))
                point=(xy[0]/W,xy[1]/H)
            else:
                mask.fill(0)
            yield cv.resize(np.asarray(img),(W,H),interpolation=cv.INTER_AREA),mask


def background_shift(first,gray,safe):
    if safe.mean()<.39:return None
    exact=register(first,gray,safe.astype('uint8')*255)
    if exact is not None:return exact
    # Wide search only when the two static edges independently support the same shift.
    votes=[]
    for x in (12,198):
        patch=first[19:122,x:x+45]
        if safe[19:122,x:x+45].mean()<.83 or patch.std()<8:return None
        match=cv.matchTemplate(gray[9:132,x-10:x+55],patch,cv.TM_CCOEFF_NORMED)
        _,score,_,xy=cv.minMaxLoc(match)
        if score<.80:return None
        votes.append(np.array(xy)-10)
    if max(abs(votes[0]-votes[1]))>3:return None
    return np.mean(votes,axis=0).tolist()


def measure(images):
    result=[]
    subjects=[]
    reference=None
    face=None
    prev=None
    count=0
    for rgb,mask in images:
        gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        count+=int(mask.any())
        subject=None
        if mask.any():
            x,y,w,h=cv.boundingRect(mask)
            if w>=14 and h>=20:
                # Compare upper silhouette and clothing separately, independent of screen position.
                crop=rgb[y:y+h,x:x+w]
                region=mask[y:y+h,x:x+w]
                features=[]
                for lo,hi in [(0,h//2),(h//2,h)]:
                    hist=cv.calcHist([crop[lo:hi]],[0,1,2],region[lo:hi],[6]*3,[0,256]*3)
                    features.append(cv.normalize(hist,None,1,0,cv.NORM_L1))
                if reference is None:reference=features
                dist=[cv.compareHist(a,b,cv.HISTCMP_BHATTACHARYYA) for a,b in zip(reference,features)]
                # When a torso-only mask touches the lower edge, also check the area above.
                top=max(0,y-int(.85*h)) if y+h>=H-1 and y>H*.38 else y
                region=gray[top:top+max(8,h//2),x:x+w]
                pattern=cv.resize(region,(16,12),interpolation=cv.INTER_AREA).astype('float32')
                pattern=(pattern-pattern.mean())/max(10,float(pattern.std()))
                if face is None:face=pattern
                dist.append(float(np.abs(pattern-face).mean())*.55)
                subject=dict(box=[x,y,w,h],distance=round(float(max(dist)),4))
        subjects.append(subject)
        if prev is None:base=(gray,mask)
        if subject:
            safe=cv.dilate(base[1]|mask,np.ones((7,7),np.uint8))==0
            subject['registration']=background_shift(base[0],gray,safe)
        if prev is not None:
            old,oldmask,oldrgb=prev
            fg=cv.dilate(oldmask|mask,np.ones((5,5),np.uint8))>0
            bg=~fg
            diff=cv.absdiff(gray,old)
            change=rgb.astype('float32')-oldrgb
            delta=None
            if bg.mean()>.4:
                vals=change[bg][::9]
                med=np.median(vals,axis=0)
                if np.max(abs(med))<=16 and (np.max(abs(vals-med),axis=1)<9).mean()>.63:
                    delta=med.tolist()
            result.append(dict(shift=register(old,gray,bg.astype('uint8')*255),
                color=delta,body=round(float(diff[fg].mean()),2) if fg.any() else None,
                set=round(float(diff[bg].mean()),2) if bg.any() else None))
        prev=gray,mask,rgb
    return dict(edges=result,tracked=count,subjects=subjects)


def plain(paths):
    for p in paths:
        with Image.open(p) as im:
            yield np.asarray(im.convert('RGB').resize((W,H))),np.zeros((H,W),np.uint8)


def track(shots):
    import torch
    from transformers import Sam2VideoModel,Sam2VideoProcessor
    device='mps' if torch.backends.mps.is_available() else 'cpu'
    torch.set_num_threads(3)
    model=Sam2VideoModel.from_pretrained(model_dir,local_files_only=True,use_safetensors=True).eval().to(device)
    proc=Sam2VideoProcessor.from_pretrained(model_dir,local_files_only=True)
    results=[]
    for shot in shots:
        paths=shot['paths']
        if not paths:
            results.append(None)
            continue
        for backend in dict.fromkeys((device,'cpu')):
            try:
                info=measure(frames(paths,shot['point'],model.to(backend),proc,backend))
                info['engine']=backend
                break
            except Exception as e:
                print(str(e)[:220],file=sys.stderr)
        else:
            info=measure(plain(paths))
            info['engine']='opencv'
        results.append(info)
    return results


if __name__=='__main__':
    print(json.dumps(track(json.load(sys.stdin)),allow_nan=False))
