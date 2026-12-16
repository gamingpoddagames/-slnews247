"""Publish bounded, review-only animated frame samples to a dedicated Git ref."""
import io, json, os, subprocess, time
from PIL import Image

class LiveMonitor:
    def __init__(self):
        self.enabled=os.getenv("SLNEWS_LIVE_MONITOR")=="1"
        self.frames=[]
        self.last=0.
        self.run=os.getenv("GITHUB_RUN_ID","local")
    def git(self,*args,data=None):
        return subprocess.check_output(["git",*args],input=data,stderr=subprocess.STDOUT,timeout=25).decode().strip()
    def update(self,frame,i,total,fps,final=False):
        if not self.enabled: return
        if i%max(1,fps//8)==0 or final:
            self.frames.append(frame.resize((270,480),Image.Resampling.LANCZOS).convert("RGB"))
            self.frames=self.frames[-16:]
        if not self.frames or (not final and time.monotonic()-self.last<6): return
        self.last=time.monotonic()
        try:
            buf=io.BytesIO()
            self.frames[0].save(buf,format="GIF",save_all=True,append_images=self.frames[1:],duration=125,loop=0,optimize=True)
            status={"run":self.run,"frame":i+1,"total":total,"percent":round(100*(i+1)/total,1),"state":"encoded" if final else "rendering","updated":time.time()}
            readme=f"# SL NEWS Live Render Monitor\n\nRun {self.run} · {status['percent']}% · {status['state']}\n\nRefresh this page to see new animated samples.\n\n![Latest rendered frames](live.gif)\n\n[Open run / cancel rendering](https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{self.run})\n"
            entries=[]
            for name,data in [("live.gif",buf.getvalue()),("status.json",json.dumps(status).encode()),("README.md",readme.encode())]:
                sha=self.git("hash-object","-w","--stdin",data=data)
                entries.append(f"100644 blob {sha}\t{name}\n")
            tree=self.git("mktree",data="".join(entries).encode())
            commit=self.git("-c","user.name=SL NEWS Preview","-c","user.email=41898282+github-actions[bot]@users.noreply.github.com","commit-tree",tree,"-m",f"Review sample {self.run} {i+1}")
            self.git("push","--force","origin",f"{commit}:refs/heads/live-render-preview")
            print(f"Live preview: {status['percent']}%",flush=True)
        except (OSError,subprocess.SubprocessError) as exc:
            print("Live sample unavailable:",type(exc).__name__,flush=True)
