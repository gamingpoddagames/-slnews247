"""Build static browser preview from a completed review render; never publish to social media."""
import json, os, shutil
from pathlib import Path
from html import escape
from urllib.parse import urlencode
from datetime import datetime, timezone
src=Path("output/realistic_presenter_review")
out=Path("preview-site")
out.mkdir(exist_ok=True)
for name in ("news-preview.mp4","contact.jpg"):
    shutil.copyfile(src/name,out/name)
data=json.loads((src/"source.json").read_text())
article=data["article"]
run=os.environ.get("GITHUB_RUN_ID","local")
repo=os.environ.get("GITHUB_REPOSITORY","gamingpoddagames/-slnews247")
base=f"https://github.com/{repo}"
def feedback(decision):
    return base+"/issues/new?"+urlencode({"title":f"Presenter preview {run}: {decision}","body":f"Review run: {base}/actions/runs/{run}\nDecision: {decision}\nFeedback: "})
title=escape(str(article.get("title_si","News preview")))
source=escape(str(article.get("link","")),quote=True)
if not source.startswith(("https://","http://")): source="#"
(out/"index.html").write_text(f"""<!doctype html><html lang="si"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SL NEWS Preview Studio</title><style>body{{margin:0;background:#08192e;color:#f4f7fc;font:16px system-ui,sans-serif}}main{{max-width:780px;margin:auto;padding:20px}}video{{display:block;width:100%;max-height:72vh;background:#000;border-radius:12px}}a{{color:#a9d7ff}}.actions{{display:flex;gap:12px;flex-wrap:wrap;margin:20px 0}}.actions a{{padding:12px 18px;border:1px solid #8da6c2;border-radius:8px;text-decoration:none}}small{{color:#b9c9db}}img{{width:100%}}</style><main><h1>SL NEWS 24/7 · Preview Studio</h1><p>Review only · Not published to social media</p><h2>{title}</h2><video controls playsinline preload="metadata" src="news-preview.mp4"></video><div class="actions"><a href="{escape(feedback('Approved for review'),quote=True)}">✓ හොඳයි</a><a href="{escape(feedback('Needs changes'),quote=True)}">✕ වෙනස් කරන්න</a></div><p>Feedback opens a GitHub issue draft. It does not publish or approve a production release automatically.</p><p><a href="{base}/actions/runs/{run}">Rendering logs</a> · <a href="{source}">News source</a></p><small>Run {escape(run)} · {datetime.now(timezone.utc).isoformat()}</small><details><summary>Frame inspection</summary><img src="contact.jpg" alt="Video frame contact sheet"></details></main></html>""",encoding="utf-8")
(out/".nojekyll").touch()
