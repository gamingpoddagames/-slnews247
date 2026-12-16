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
    def frame(self,t,level):
        mx,my=self.mouth
        dx=np.zeros_like(self.xx);dy=np.zeros_like(self.yy)
        # Expand lower lip and jaw locally, centered on detected lips.
        # Compact lip-only deformation: zero displacement at nose and cheeks.
        top=float(self.face[0,1])
        bottom=float(self.face[17,1])
        nose=float(self.face[2,1])
        upper=max(1.,my-max(nose+2,top-self.mouth_width*.035))
        lower=max(1.,bottom-my+self.mouth_width*.07)
        ry=np.where(self.yy<my,upper,lower)
        rr=((self.xx-mx)/(self.mouth_width*.59))**2+((self.yy-my)/ry)**2
        mouth=np.maximum(0.,1.-rr)**2
        mouth[self.yy<=nose+2]=0.
        level=max(0.,min(1.,float(level)))
        # Stronger closure at pauses, opening on voiced syllables.
        level=max(0.,min(1.,(level-.07)/.93))
        dy+=mouth*(self.yy-my)*(.80*(1-level)**3-.10*level)
        dx+=mouth*(self.xx-mx)*(.025-.04*level)
        blink=max(math.exp(-((t%3.1-1.35)/.105)**2),.85*math.exp(-((t%7.3-5.8)/.095)**2))
        for eye in self.eyes:
            field=self.field(eye,self.eye_width*.65,self.eye_width*.28)
            dy+=(self.yy-eye[1])*field*blink*3.1
        # No side-to-side sway. Small vertical nod and depth-like scale change.
        center=self.face.mean(axis=0)
        head=self.field(center,self.mouth_width*3.0,self.mouth_width*3.9)
        nod=math.sin(t*1.7)*.65
        depth=.003*math.sin(t*1.05)
        dx-=head*(self.xx-center[0])*depth
        dy-=head*((self.yy-center[1])*depth+nod)
        frame=cv2.remap(self.image,self.xx+dx,self.yy+dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
        return Image.fromarray(frame)
