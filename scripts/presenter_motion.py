"""CPU-only portrait motion review; no paid model or external generation."""
import math
import cv2
import mediapipe as mp
import numpy as np
from PIL import Image

class PresenterMotion:
    def __init__(self, photo):
        self.image=np.asarray(photo.convert("RGB")).copy()
        self.h,self.w=self.image.shape[:2]
        self.yy,self.xx=np.mgrid[:self.h,:self.w].astype(np.float32)
        with mp.solutions.face_mesh.FaceMesh(static_image_mode=True,max_num_faces=1,refine_landmarks=True,min_detection_confidence=.35) as detector:
            result=detector.process(self.image)
        if not result.multi_face_landmarks:
            raise RuntimeError("No presenter face detected; refusing inaccurate mouth animation")
        self.face=np.array([(p.x*self.w,p.y*self.h) for p in result.multi_face_landmarks[0].landmark])
        # For the approved portrait only: mirror the resting forearm into the raised-arm
        # region. Blend the upper sleeve and center seam; retain the original face.
        u=self.xx/self.w; v=self.yy/self.h
        mask=np.clip((v-.665)/.035,0,1)*np.clip((.50-u)/.018,0,1)
        mirrored=self.image[:,::-1].copy()
        self.image=np.uint8(self.image*(1-mask[...,None])+mirrored*mask[...,None])
        # Remove only the duplicate watch introduced by mirroring the resting arm.
        watch=np.zeros((self.h,self.w),np.uint8)
        pts=np.array([(.235,.910),(.265,.897),(.310,.900),(.337,.925),(.337,.974),(.270,.978),(.235,.953)])
        cv2.fillPoly(watch,[np.int32(pts*[self.w,self.h])],255)
        self.image=cv2.inpaint(self.image,watch,9,cv2.INPAINT_TELEA)
        # Animate the existing blue world-map display, not the anchor or logo.
        with mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=0) as seg:
            person=seg.process(self.image).segmentation_mask
        background=np.float32(person<.12)
        background=cv2.erode(background,np.ones((13,13),np.uint8))
        background=cv2.GaussianBlur(background,(0,0),3)
        rgb=self.image.astype(np.float32)
        blue=np.clip((rgb[:,:,2]-rgb[:,:,0]-35)/65,0,1)
        logo_guard=1-np.clip((u-.65)/.035,0,1)*np.clip((.25-v)/.025,0,1)
        self.map_mask=background*blue*logo_guard*np.clip((.88-v)/.08,0,1)
        from scripts.studio_globe import StudioGlobe
        self.globe=StudioGlobe(self.w,self.h)
        self.hands=[]
        self.inner_lip=self.face[[78,191,80,81,82,13,312,311,310,415,308,324,318,402,317,14,87,178,88,95]]
        self.lip_color=tuple(int(c) for c in self.image[int(self.face[0,1]),int(self.face[0,0])])
        self.mouth=(self.face[13]+self.face[14])/2
        self.mouth_width=np.linalg.norm(self.face[61]-self.face[291])
        self.eyes=[(self.face[a]+self.face[b])/2 for a,b in [(33,133),(362,263)]]
        self.eye_width=np.linalg.norm(self.face[33]-self.face[133])
        print("Face landmarks detected; hands detected:",len(self.hands))
    def field(self, center, rx, ry):
        x,y=center
        return np.exp(-2*((self.xx-x)/max(rx,1))**2-2*((self.yy-y)/max(ry,1))**2)
    def frame(self,t,level,width=1.0,emphasis=0.0):
        mx,my=self.mouth
        dx=np.zeros_like(self.xx);dy=np.zeros_like(self.yy)
        # Expand lower lip and jaw locally, centered on detected lips.
        # Piecewise lip mapping: move the two inner lip edges together at
        # pauses instead of stretching the whole face or painting over teeth.
        level=max(0.,min(1.,float(level)))
        width=max(.78,min(1.14,float(width)))
        upper=self.face[[78,191,80,81,82,13,312,311,310,415,308]]
        lower=self.face[[78,95,88,178,87,14,317,402,318,324,308]]
        upper=upper[np.argsort(upper[:,0])]
        lower=lower[np.argsort(lower[:,0])]
        xs=np.arange(self.w,dtype=np.float32)
        u=np.interp(xs,upper[:,0],upper[:,1])[None,:]
        l=np.maximum(u+.1,np.interp(xs,lower[:,0],lower[:,1])[None,:])
        mid=(u+l)*.5
        half=(l-u)*.5
        # Absolute, landmark-scaled aperture instead of multiplying the
        # nearly closed source mouth. Taper to zero at the lip corners.
        left=max(upper[0,0],lower[0,0])
        right=min(upper[-1,0],lower[-1,0])
        q=np.clip((xs-left)/max(right-left,1.),0.,1.)[None,:]
        taper=np.sin(np.pi*q)**1.2
        opening=max(0.,min(1.,level))
        target_gap=.025*(l-u)+opening*np.maximum(1.35*(l-u),self.mouth_width*.28*taper)
        # Jaw opens further than the upper lip; retain a stable nose.
        top=np.minimum(u-1,np.maximum(self.face[2,1]+3,u-self.mouth_width*.13))
        bottom=l+self.mouth_width*.33
        tu=np.maximum(top+.25,mid-target_gap*.35)
        tl=np.minimum(bottom-.25,mid+target_gap*.65)
        tl=np.maximum(tu+.025,tl)
        Y=self.yy
        mapped=np.where(Y<tu,top+(Y-top)*(u-top)/np.maximum(tu-top,.1),
                  np.where(Y<=tl,u+(Y-tu)*(l-u)/np.maximum(tl-tu,.1),
                  l+(Y-tl)*(bottom-l)/np.maximum(bottom-tl,.1)))
        active=(self.xx>=max(upper[0,0],lower[0,0]))&(self.xx<=min(upper[-1,0],lower[-1,0]))&(Y>top)&(Y<bottom)&(Y>self.face[2,1]+2)
        dy+=np.where(active,mapped-Y,0).astype(np.float32)
        # Smooth lateral rounding/spreading with support beyond lip corners.
        lipfield=self.field(self.mouth,self.mouth_width*.78,self.mouth_width*.29)
        lipfield*=np.clip((Y-self.face[2,1]-2)/max(self.mouth_width*.08,1.),0.,1.)
        dx+=((self.xx-mx)*(1/width-1)*lipfield).astype(np.float32)
        blink=max(math.exp(-((t%3.1-1.35)/.105)**2),.85*math.exp(-((t%7.3-5.8)/.095)**2))
        for eye in self.eyes:
            field=self.field(eye,self.eye_width*.65,self.eye_width*.28)
            dy+=(self.yy-eye[1])*field*blink*3.1
        # Subtle cheek muscle movement outside the lips and nose.
        # Compact support keeps the accepted lip mapping untouched.
        for idx in (205,425):
            cx,cy=self.face[idx]
            rr=((self.xx-cx)/(self.mouth_width*.48))**2+((self.yy-cy)/(self.mouth_width*.43))**2
            cheek=np.maximum(0.,1.-rr)**2
            cheek*=((self.yy>self.face[2,1]+3)&(~active))
            direction=1 if cx>mx else -1
            dx+=cheek*direction*(width-1)*self.mouth_width*.21
            dy-=cheek*level*self.mouth_width*.025
        # Independent slow vertical nods and depth motion, with gentle emphasis.
        # Do not tie head movement to individual syllables.
        center=self.face.mean(axis=0)
        head=self.field(center,self.mouth_width*3.0,self.mouth_width*3.9)
        nod=self.mouth_width*(.033*math.sin(t*1.65)+.014*math.sin(t*.73)+.020*max(0.,min(1.,emphasis)))
        depth=.012*math.sin(t*1.05)+.004*math.sin(t*.49)
        dx-=head*(self.xx-center[0])*depth
        dy-=head*((self.yy-center[1])*depth+nod)
        # Slow display motion and travelling light across the original map.
        dx+=self.map_mask*(2.8*math.sin(t*.55)+1.1*math.sin(t*.23))
        dy+=self.map_mask*.9*math.sin(t*.48)
        frame=cv2.remap(self.image,self.xx+dx,self.yy+dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
        phase=(self.xx/self.w+.20*self.yy/self.h-t*.12)%1.
        sweep=np.exp(-((phase-.5)/.085)**2)
        glow=self.map_mask*(.045*math.sin(t*.8)+.12*sweep)
        frame=np.uint8(np.clip(frame.astype(np.float32)*(1+glow[...,None]),0,255))
        return Image.fromarray(self.globe.apply(frame,self.map_mask,t))
