"""Offline decorative rotating globe, schematic continents (not a reference map)."""
import numpy as np
import cv2

class StudioGlobe:
    def __init__(self,w,h):
        self.x=int(w*.155); self.y=int(h*.255); self.r=int(w*.145)
        q=np.arange(-self.r,self.r+1,dtype=np.float32)/self.r
        x,y=np.meshgrid(q,q)
        z=np.sqrt(np.maximum(0,1-x*x-y*y))
        self.lon=np.arctan2(x,z)
        self.lat=np.arcsin(np.clip(-y,-1,1))
        self.alpha=np.clip((1-np.sqrt(x*x+y*y))*18,0,1)
        self.light=.55+.45*z
        self.tex=np.zeros((180,360),np.uint8)
        # Broad stylized continental silhouettes, longitude/latitude.
        for poly in [
          [(-168,68),(-140,72),(-105,78),(-62,56),(-53,48),(-78,25),(-98,17),(-118,30),(-130,50)],
          [(-82,12),(-61,10),(-35,-7),(-48,-27),(-68,-55),(-76,-35)],
          [(-52,82),(-20,76),(-30,60),(-49,59)],
          [(-12,36),(-10,58),(20,71),(48,67),(75,77),(120,72),(178,64),(150,44),(125,22),(105,5),(82,8),(65,25),(43,31),(30,42),(10,36)],
          [(-17,35),(12,37),(34,30),(51,12),(39,-20),(19,-35),(5,-29),(-9,0)],
          [(112,-12),(135,-10),(153,-25),(145,-39),(116,-34)],
          [(46,-13),(51,-17),(48,-26),(44,-23)],
          [(95,5),(118,6),(140,-5),(125,-10),(105,-7)]
        ]:
            pts=np.array([(a+180,90-b) for a,b in poly],np.int32)
            cv2.fillPoly(self.tex,[pts],255)
    def apply(self,frame,mask,t):
        r=self.r;x=self.x;y=self.y
        lon=(np.degrees(self.lon)+180+t*18)%360
        lat=90-np.degrees(self.lat)
        land=cv2.remap(self.tex,lon.astype(np.float32),lat.astype(np.float32),cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)/255.
        grid=np.maximum(np.exp(-((np.sin(np.radians(lon*6)))/.09)**2),np.exp(-((np.sin(np.radians(lat*6)))/.09)**2))
        rgb=np.stack((8+land*38+grid*20,38+land*113+grid*40,100+land*128+grid*38),axis=-1)*self.light[...,None]
        sl=np.s_[y-r:y+r+1,x-r:x+r+1]
        a=(self.alpha*mask[sl]*.94)[...,None]
        frame[sl]=np.uint8(np.clip(frame[sl]*(1-a)+rgb*a,0,255))
        return frame
