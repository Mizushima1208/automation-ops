"""Create a local portrait HyperFrames project with VOICEVOX Nemo narration.

Consumes the existing three-scene Codex storyboard. Does not upload, post,
or access the FX engine. Only the supplied loopback port is contacted.
"""
import argparse
import html
import json
import math
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path
from urllib.parse import urlencode
import wave

from hamster_reel import hamster_cards, build_hamster_html
from ponchan_opening import OPENING_ROLES

NEMO_UUID = "208cf94d-43d2-4cf5-abc0-9783cac36d29"
FPS = 30
NARRATION_SPEED = .85
SCENE_PADDING_SECONDS = .8

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request(port, path, data=None):
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data,
        headers={"Content-Type": "application/json"} if data is not None else {})
    reader = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with reader.open(request, timeout=25) as response:
        result = response.read(8_000_001)
    if len(result)>8_000_000:
        raise ValueError("oversize Nemo response")
    return result

def card_data(story):
    scenes = story.get("scenes")
    if not isinstance(scenes,list) or len(scenes)!=3:
        raise ValueError("three storyboard scenes required")
    values=[]
    for n,s in enumerate(scenes,1):
        if s.get("id") != n:
            raise ValueError("scene order changed")
        fields=[]
        for key,limit in (("primary_text",28),("secondary_text",40),("narration",60)):
            val=s.get(key)
            if not isinstance(val,str) or not val.strip() or not len(val.strip())<=limit:
                raise ValueError(f"missing or too long: {key}")
            fields.append(val.strip())
        values.append(fields)
    return values

def spoken_japanese(text):
    return re.sub(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)",
                  lambda m:f"{int(m[1])}時{int(m[2])}分",text)

def synthesize(port, voice, voice_lines, assets):
    identity=json.loads(request(port,"/engine_manifest"))
    if identity.get("uuid")!=NEMO_UUID:
        raise ValueError("VOICEVOX Nemo required; different engine on configured port")
    speakers=json.loads(request(port,"/speakers"))
    style=next((style for row in speakers for style in row["styles"] if style["id"]==voice), None)
    if style is None:
        raise ValueError("Nemo style not offered on this engine")
    durations=[]
    for idx,text in enumerate(voice_lines,1):
        params=urlencode({"text":spoken_japanese(text),"speaker":voice})
        query=json.loads(request(port,"/audio_query?"+params,b""))
        query.update(speedScale=NARRATION_SPEED,outputStereo=False,prePhonemeLength=.12,postPhonemeLength=.25)
        audio=request(port,"/synthesis?"+urlencode({"speaker":voice}),json.dumps(query).encode())
        wav=assets/f"voice-{idx}.wav"
        wav.write_bytes(audio)
        with wave.open(str(wav)) as wf:
            seconds=wf.getnframes()/wf.getframerate()
        if not .6<=seconds<=15:
            raise ValueError(f"Nemo audio duration outside bounds for scene {idx}")
        durations.append(seconds)
    return identity["name"],style["name"],durations

def build_html(cards, durations, demo=False):
    elements=[]
    timeline=[]
    cuts=[]
    start=0
    labels=("異常を見つける", "理由を切り分ける", "確かめる") if demo else ("ハイライト", "ポイント", "つづき")
    gap = """<div class="sample" aria-label="09:00あり、09:01欠損、09:02あり">
<div><b>✓</b><span>09:00</span></div><div class="missing"><b>?</b><span>09:01</span></div><div><b>✓</b><span>09:02</span></div>
</div>""" if demo else ""
    for n,((title,sub,narration),voice_seconds) in enumerate(zip(cards,durations),1):
        frames=max(105,math.ceil((voice_seconds+SCENE_PADDING_SECONDS)*FPS))
        duration=frames/FPS
        offset=start/FPS
        scene=f"scene-{n}"
        elements.append(f'''<section id="{scene}" class="clip scene scene-{n}" data-start="{offset:.6f}" data-duration="{duration:.6f}" data-track-index="0">
<div class="grid"></div><div class="module">
<div class="meta"><b>ぽんちゃん / FX LAB</b><span>0{n} / 03</span></div>
<div class="signal" aria-hidden="true"><svg viewBox="0 0 800 160"><path class="ghost" d="M0 129 L135 102 234 122 356 72 455 91 568 30 667 52 800 15"/><path class="trace" d="M0 129 L135 102 234 122 356 72 455 91 568 30 667 52 800 15" /></svg></div>
<div class="topic"><div class="chip">{labels[n-1]}</div><div class="primary">{html.escape(title).replace(chr(10),'<br>')}</div><div class="secondary">{html.escape(sub)}</div></div>
{gap}
<div class="subtitle"><span>●</span><div>{html.escape(narration)}</div></div>
<div class="footer"><span>{'架空デモ・実績ではありません' if demo else 'くわしくはプロフィールのnoteへ'}</span><span>VOICEVOX Nemo</span></div>
</div></section><audio id="audio-{n}" class="clip" src="assets/voice-{n}.wav" data-start="{offset+.15:.6f}" data-duration="{voice_seconds:.6f}" data-track-index="1" data-volume="1"></audio>''')
        timeline.append(f'''tl.fromTo("#{scene} .topic",{{y:32,opacity:0}},{{y:0,opacity:1,duration:.42,ease:"power2.out"}},{offset:.6f});
tl.fromTo("#{scene} .trace",{{strokeDashoffset:950}},{{strokeDashoffset:0,duration:1.15,ease:"power2.out"}},{offset:.6f});
tl.fromTo("#{scene} .subtitle",{{y:16,opacity:0}},{{y:0,opacity:1,duration:.25}},{offset+.08:.6f});''')
        cuts.append({"scene":n,"startSeconds":offset,"durationSeconds":duration,"narrationSeconds":voice_seconds})
        start+=frames
    h='''<!doctype html><html lang="ja"><head><meta charset="utf-8">
<title>ぽんちゃん FX LAB</title><script src="assets/gsap.min.js"></script>
<style>
@font-face{font-family:"Reel JP";src:url("assets/NotoSansJP.ttf") format("truetype");font-weight:100 900;font-display:block}
*{box-sizing:border-box} body{margin:0;background:#071721;color:#eefbfa;font-family:"Reel JP",sans-serif}
.stage{position:relative;width:1080px;height:1920px;overflow:hidden}
.scene{position:absolute;inset:0;background:radial-gradient(ellipse at top right,#194651 0%,#0b2631 48%,#071721 82%);--accent:#72f6c5}
.scene-2{--accent:#ffc46c}.scene-3{--accent:#9ad7ff}
.grid{position:absolute;inset:0;opacity:.32;background-image:linear-gradient(#8ab8c426 1px,transparent 1px),linear-gradient(90deg,#8ab8c426 1px,transparent 1px);background-size:64px 64px}
.module{position:absolute;inset:185px 110px 235px}
.meta,.footer{display:flex;justify-content:space-between;align-items:center;gap:24px;letter-spacing:.1em}
.meta{font-size:27px;border-top:2px solid #73949d;padding-top:30px;color:#b9d8d8}
.meta b{color:#fff}.signal{margin-top:94px;height:175px}
.signal svg{width:100%;height:100%;overflow:visible}
.signal path{fill:none;stroke-width:4;stroke-linecap:round;stroke-linejoin:round}
.ghost{stroke:#87a1a4;opacity:.35}.trace{stroke:var(--accent);stroke-dasharray:950;stroke-dashoffset:950}
.topic{margin-top:66px;min-height:570px}
.chip{display:inline-block;background:var(--accent);color:#062428;border-radius:99px;font-size:29px;font-weight:800;padding:9px 23px}
.primary{margin:30px 0 24px;color:var(--accent);font-weight:900;font-size:85px;line-height:1.16;overflow-wrap:anywhere}
.secondary{font-size:40px;line-height:1.36;font-weight:650;overflow-wrap:anywhere}
.sample{position:absolute;bottom:340px;display:grid;grid-template-columns:repeat(3,1fr);gap:18px;width:100%;font-size:24px;color:#b9d8d8}
.sample>div{border:1px solid #54767f;border-radius:16px;min-height:100px;display:flex;justify-content:center;align-items:center;gap:12px}
.sample>div b{font-size:30px;color:#9ee9d3}.sample>.missing{border:2px dashed var(--accent);color:var(--accent)}.sample>.missing b{color:var(--accent)}
.subtitle{position:absolute;bottom:108px;width:100%;min-height:150px;border:1.5px solid #58838a;background:#092731;padding:29px 34px;border-radius:24px;display:flex;gap:25px;align-items:flex-start;font-size:35px;line-height:1.4;overflow-wrap:anywhere}
.subtitle span{font-size:22px;color:var(--accent);line-height:2.3}.footer{position:absolute;bottom:0;width:100%;color:#bdd8d8;font-size:21px;border-top:1px solid #57727a;padding-top:25px}
</style></head><body>'''
    h+=f'<div id="fxlab" class="stage" data-composition-id="fxlab" data-start="0" data-duration="{start/FPS:.6f}" data-width="1080" data-height="1920" data-fps="{FPS}">'
    h+='\n'.join(elements)+'</div><script>const tl=gsap.timeline({paused:true});\n'+'\n'.join(timeline)
    h+=f'\ntl.to({{}},{{duration:.01}},{start/FPS-.01:.6f});window.__timelines={{fxlab:tl}};</script></body></html>'
    return h,cuts

def main():
    p=argparse.ArgumentParser()
    for x in ("story","project","gsap","font","hyperframes","output"):
        p.add_argument("--"+x,type=Path,required=True)
    p.add_argument("--nemo-port",type=int,required=True)
    p.add_argument("--voice",type=int,required=True)
    p.add_argument("--demo",action="store_true")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--hamster",action="store_true")
    modes.add_argument("--opening",action="store_true")
    a=p.parse_args()
    if not 1024<=a.nemo_port<=65535:
        p.error("invalid local port")
    project=a.project.resolve()
    assets=project/"assets"
    assets.mkdir(parents=True,exist_ok=False)
    storyboard=json.loads(a.story.read_text(encoding="utf-8"))
    if a.opening:
        cards=hamster_cards(storyboard,OPENING_ROLES)
    else:
        cards=hamster_cards(storyboard) if a.hamster else card_data(storyboard)
    hamster_mode=a.hamster or a.opening
    lines=[s for x in cards for s in x["phrases"]] if hamster_mode else [x[2] for x in cards]
    name,style,durations=synthesize(a.nemo_port,a.voice,lines,assets)
    shutil.copyfile(a.gsap,assets/"gsap.min.js")
    shutil.copyfile(a.font,assets/"NotoSansJP.ttf")
    markup,cuts=(build_hamster_html(cards,durations,FPS,SCENE_PADDING_SECONDS,opening=a.opening) if hamster_mode else build_html(cards,durations,a.demo))
    (project/"index.html").write_text(markup,encoding="utf-8")
    cmd=[str(a.hyperframes.absolute()),"render",str(project),"--format","mp4","--fps",str(FPS),
         "--workers","2","--strict","--no-best-effort","--output",str(a.output.resolve())]
    subprocess.run(cmd,check=True,timeout=240,env={**os.environ,"HYPERFRAMES_NO_TELEMETRY":"1"})
    manifest={"title":"HyperFrames / VOICEVOX Nemo", "engine":name,"voiceStyleId":a.voice,
              "voiceStyle":style,"narrationSpeed":NARRATION_SPEED,"scenePaddingSeconds":SCENE_PADDING_SECONDS,"credit":"VOICEVOX Nemo","size":[1080,1920],"fps":FPS,"scenes":cuts}
    (project/"reel-manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
