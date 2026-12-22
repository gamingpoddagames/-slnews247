"""Rotating globe using Natural Earth public-domain coastline geometry."""
import numpy as np
import cv2
import json
from pathlib import Path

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
        self.tex=np.zeros((360,720),np.uint8)
        data=json.loads(Path("assets/ne_110m_land.geojson").read_text())
        for feature in data["features"]:
            geom=feature["geometry"]
            polygons=geom["coordinates"] if geom["type"]=="MultiPolygon" else [geom["coordinates"]] if geom["type"]=="Polygon" else []
            for polygon in polygons:
                for i,ring in enumerate(polygon):
                    pts=np.array([((a+180)*2,(90-b)*2) for a,b,*_ in ring],np.int32)
                    cv2.fillPoly(self.tex,[pts],255 if i==0 else 0)
    def apply(self,frame,mask,t):
        r=self.r;x=self.x;y=self.y
        lon=(np.degrees(self.lon)+180+t*18)%360
        lat=90-np.degrees(self.lat)
        land=cv2.remap(self.tex,(lon*2).astype(np.float32),(lat*2).astype(np.float32),cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)/255.
        grid=np.maximum(np.exp(-((np.sin(np.radians(lon*6)))/.09)**2),np.exp(-((np.sin(np.radians(lat*6)))/.09)**2))
        rgb=np.stack((24+land*112+grid*15,65+land*105+grid*15,145-land*75+grid*18),axis=-1)*self.light[...,None]
        sl=np.s_[y-r:y+r+1,x-r:x+r+1]
        a=(self.alpha*mask[sl]*.94)[...,None]
        frame[sl]=np.uint8(np.clip(frame[sl]*(1-a)+rgb*a,0,255))
        return frame
