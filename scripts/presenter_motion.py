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
        self.hands=[]
        with mp.solutions.hands.Hands(static_image_mode=True,max_num_hands=2,min_detection_confidence=.35) as detector:
            result=detector.process(self.image)
        for hand in result.multi_hand_landmarks or []:
            points=np.array([(p.x*self.w,p.y*self.h) for p in hand.landmark])
            self.hands.append((points.mean(axis=0),max(18,np.ptp(points[:,0])*.85),max(22,np.ptp(points[:,1])*.85)))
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
        mouth=self.field(self.mouth,self.mouth_width*.9,self.mouth_width*.55)
        dy-=mouth*np.maximum(self.yy-my,0)*(.42*level)
        dy-=mouth*level*2.0
        # Brief blinks using detected eye centers.
        blink=math.exp(-((t%4.3-2.1)/.085)**2)
        for eye in self.eyes:
            field=self.field(eye,self.eye_width*.65,self.eye_width*.28)
            dy+=(self.yy-eye[1])*field*blink*1.5
        # Smooth head and upper torso sway; background remains stationary.
        center=self.face.mean(axis=0)
        head=self.field(center,self.mouth_width*3.8,self.mouth_width*5)
        dx-=head*math.sin(t*1.6)*2.6
        dy-=head*math.sin(t*1.1)*1.6
        for i,(center,rx,ry) in enumerate(self.hands):
            field=self.field(center,rx*1.6,ry*1.6)
            dx-=field*math.sin(t*2.0+i)*3.5*level
            dy-=field*(math.sin(t*1.5+i)*3+2)*level
        frame=cv2.remap(self.image,self.xx+dx,self.yy+dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
        return Image.fromarray(frame)
