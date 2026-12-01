"""FastSAM instance masks and reference-image SIFT identity, from pixels only.

No color identity, simulator object pose, recognition API, or truth fallback.
The supplied PNG references are object registration, not AERA training.
"""
from pathlib import Path
import time,hashlib
from vision_runtime import MODEL
import cv2
import numpy as np
import onnxruntime as ort
ROOT=Path(__file__).resolve().parent

class FastSAMSIFT:
    def __init__(self,affine_views=False):
        options=ort.SessionOptions();options.intra_op_num_threads=4
        self.net=ort.InferenceSession(str(MODEL),sess_options=options,providers=['CPUExecutionProvider'])
        self.sift=cv2.SIFT_create(nfeatures=600,contrastThreshold=.012,edgeThreshold=15)
        self.matcher=cv2.BFMatcher(cv2.NORM_L2)
        self.references={}
        self.cached_digest=None;self.cached_result=None
        for name in ('atlas','birch','cedar'):
            image=cv2.imread(str(ROOT/'assets'/f'{name}.png'),cv2.IMREAD_GRAYSCALE)
            if image is None:raise RuntimeError('Missing reference label '+name)
            self.references[name]=[]
            # Supplied face-shape/view templates: these blocks have non-square
            # faces. SIFT alone is not invariant to strong perspective squeezing.
            for size in (96,160):
                for aspect in (.25,.4,.6,.85,1.):
                    for shear in (-.45,0,.45):
                        template=cv2.resize(image,(round(size*aspect),size),interpolation=cv2.INTER_AREA)
                        template=cv2.warpAffine(template,np.float32([[1,0,5],[shear,1,max(0,-shear*template.shape[1])+5]]),(template.shape[1]+10,size+round(abs(shear)*template.shape[1])+10),borderValue=40)
                        kp,desc=self.sift.detectAndCompute(template,None)
                        self.references[name].append((kp,desc))
            if affine_views:
                # Wrist views include diagonal foreshortening. Rotate the
                # texture BEFORE compressing it; SIFT's own rotation invariance
                # cannot undo this non-uniform perspective change by itself.
                source=cv2.resize(image,(160,160))
                for angle in (30,60,90,120,150):
                    rotated=cv2.warpAffine(source,cv2.getRotationMatrix2D((80,80),angle,1),(160,160),borderValue=40)
                    for tilt in (.33,.5,.75):
                        template=cv2.resize(rotated,(round(160*tilt),160))
                        kp,desc=self.sift.detectAndCompute(template,None)
                        self.references[name].append((kp,desc))

    def proposals(self,rgb,full_frame=False):
        height,width=rgb.shape[:2]
        # Fixed, documented camera workspace crop; no object position is used.
        x0,y0,x3,y3=round(width*.05),round(height*.30),round(width*.95),round(height*.88)
        if full_frame:x0,y0,x3,y3=0,0,width,height
        crop=rgb[y0:y3,x0:x3];h,w=crop.shape[:2];scale=640/max(h,w)
        nw,nh=round(w*scale),round(h*scale);px,py=(640-nw)//2,(640-nh)//2
        inp=np.full((640,640,3),114,np.uint8);inp[py:py+nh,px:px+nw]=cv2.resize(crop,(nw,nh))
        raw,proto=self.net.run(None,{'image':np.ascontiguousarray(inp.transpose(2,0,1)[None],dtype=np.float32)/255})
        raw=raw[0].T;proto=proto[0];rows=raw[raw[:,4]>.15]
        boxes=[[float(r[0]-r[2]/2),float(r[1]-r[3]/2),float(r[2]),float(r[3])] for r in rows]
        if not boxes:return []
        kept=np.asarray(cv2.dnn.NMSBoxes(boxes,[float(r[4]) for r in rows],.15,.65)).reshape(-1)
        proposals=[]
        for k in kept:
            row=rows[k];x,y,bw,bh=boxes[k]
            a,b=max(0,round((x-px)/scale)),max(0,round((y-py)/scale))
            c,d=min(w,round((x+bw-px)/scale)),min(h,round((y+bh-py)/scale))
            if c<=a or d<=b or not (100<(c-a)*(d-b)<width*height*(.35 if full_frame else .04)):continue
            # Decode all 32 mask coefficients, rather than using boxes only.
            logits=(row[5:]@proto.reshape(32,-1)).reshape(160,160)
            mask640=cv2.resize(logits,(640,640))>0
            mask=cv2.resize(mask640[py:py+nh,px:px+nw].astype(np.uint8),(w,h),interpolation=cv2.INTER_NEAREST)
            boxmask=np.zeros((h,w),np.uint8);boxmask[b:d,a:c]=mask[b:d,a:c]
            full=np.zeros((height,width),np.uint8);full[y0:y3,x0:x3]=boxmask
            if full.sum()<40:continue
            proposals.append(dict(box=[a+x0,b+y0,c+x0,d+y0],mask=full.astype(bool),confidence=float(row[4])))
        return proposals

    def scene_features(self,rgb,proposal):
        """Full descriptors with original-image coordinates for the database."""
        x1,y1,x2,y2=proposal['box'];roi=rgb[y1:y2,x1:x2]
        gray=cv2.cvtColor(cv2.resize(roi,None,fx=3,fy=3),cv2.COLOR_RGB2GRAY)
        mask=cv2.resize(proposal['mask'][y1:y2,x1:x2].astype(np.uint8)*255,(gray.shape[1],gray.shape[0]),interpolation=cv2.INTER_NEAREST)
        points,desc=self.sift.detectAndCompute(gray,mask)
        coords=np.array([[x1+p.pt[0]/3,y1+p.pt[1]/3] for p in points],dtype=float).reshape(-1,2)
        return coords,desc

    def identify(self,rgb,proposal,feature_bank=None):
        x1,y1,x2,y2=proposal['box'];roi=rgb[y1:y2,x1:x2]
        scale=3.;gray=cv2.cvtColor(cv2.resize(roi,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC),cv2.COLOR_RGB2GRAY)
        mask=cv2.resize(proposal['mask'][y1:y2,x1:x2].astype(np.uint8)*255,(gray.shape[1],gray.shape[0]),interpolation=cv2.INTER_NEAREST)
        points,desc=self.sift.detectAndCompute(gray,mask)
        scores={};best_matches={}
        if desc is None:return dict(identity=None,scores={},keypoints=0,inliers=0,points=[],ids=[])
        memberships={}
        for name,refs in self.references.items():
            best=0;best_good=0
            matched_ids=[]
            for template,(kp,ref) in enumerate(refs):
                if ref is None or len(desc)<2:continue
                pairs=self.matcher.knnMatch(ref,desc,k=2)
                good=[p[0] for p in pairs if len(p)==2 and p[0].distance<.72*p[1].distance]
                # Unique scene keypoints avoid counting repeated template features.
                unique={m.trainIdx:m for m in sorted(good,key=lambda m:-m.distance)};good=list(unique.values())
                if len(good)<4:continue
                src=np.float32([kp[m.queryIdx].pt for m in good]);dst=np.float32([points[m.trainIdx].pt for m in good])
                H,inliers=cv2.findHomography(src,dst,cv2.RANSAC,4.)
                n=int(inliers.sum()) if H is not None else 0
                if n>best:
                    best=n;best_good=len(good)
                    if feature_bank is not None:
                        first=feature_bank.offsets[name,template]
                        matched_ids=[(m.trainIdx,first+m.queryIdx) for m,flag in zip(good,inliers.ravel()) if flag]
            for index,feature in matched_ids:
                memberships.setdefault(index,set()).add(feature)
            scores[name]=best;best_matches[name]=best_good
        ordered=sorted(scores,key=scores.get,reverse=True)
        name=ordered[0] if ordered else None;n=scores.get(name,0);runner=scores[ordered[1]] if len(ordered)>1 else 0
        confident=n>=8 and n>=runner+3
        feature_ids=feature_bank.encode(desc,memberships) if feature_bank is not None else []
        return dict(identity=name if confident else None,scores=scores,keypoints=len(points),inliers=n,ids=feature_ids,
                    ratio_matches=best_matches.get(name,0),points=[[x1+p.pt[0]/scale,y1+p.pt[1]/scale] for p in points])

    def detect(self,rgb,requested='atlas',depth=None):
        started=time.perf_counter()
        digest=hashlib.sha256(rgb.tobytes()+(depth.tobytes() if depth is not None else b'')+requested.encode()).hexdigest()
        if digest==self.cached_digest:
            mask,info=self.cached_result
            return mask,dict(info,seconds=time.perf_counter()-started,identical_frame_cache=True)
        candidates=self.proposals(rgb)
        details=[];accepted=[]
        for proposal in candidates:
            if depth is not None:
                from vision import measure_mask,BASE_XY
                try:measurement=measure_mask(proposal['mask'],depth)
                except ValueError:continue
                xyz=measurement['xyz'];radius=np.linalg.norm(np.array(xyz[:2])-BASE_XY)
                if not (.74<xyz[2]<.92 and .20<radius<.65):continue
            match=self.identify(rgb,proposal);proposal.update(match)
            details.append({k:v for k,v in proposal.items() if k!='mask'})
            if match['identity']==requested:accepted.append(proposal)
        metadata=dict(method='FastSAM masks + SIFT reference matching',model=str(MODEL),requested=requested,
                      candidates=details,seconds=time.perf_counter()-started,descriptor_dimensions=128,identical_frame_cache=False,input_sha256=digest)
        if not accepted:return None,metadata
        accepted.sort(key=lambda p:p['inliers'],reverse=True)
        # Multiple confident separated copies of the same identity are ambiguous.
        best=accepted[0]
        for other in accepted[1:]:
            overlap=np.logical_and(best['mask'],other['mask']).sum()/max(1,min(best['mask'].sum(),other['mask'].sum()))
            if overlap<.3 and other['inliers']>=best['inliers']-2:
                metadata['rejection']='Ambiguous duplicate object identity';return None,metadata
        metadata['selected']={k:v for k,v in best.items() if k!='mask'}
        self.cached_digest=digest;self.cached_result=(best['mask'],metadata)
        return best['mask'],metadata
