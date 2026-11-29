"""Reusable Pon-chan comedy: manual work, instant AI draft, cage chomp."""
from html import escape
import math
import ponchan_opening

ROLES=("manual","instant","chomp")

def hamster_cards(story, roles=ROLES):
    cards=story.get("scenes")
    if not isinstance(cards,list) or len(cards)!=3:
        raise ValueError("three scenes required")
    for i,(scene,role) in enumerate(zip(cards,roles),1):
        if scene.get("id")!=i or scene.get("role")!=role:
            raise ValueError("required sequence: "+", ".join(roles))
        for key,limit in (("primary_text",18),("secondary_text",30)):
            v=scene.get(key)
            if not isinstance(v,str) or not 1<=len(v.strip())<=limit:
                raise ValueError("invalid card title")
        cues=scene.get("phrases")
        if not isinstance(cues,list) or not 2<=len(cues)<=3 or any(
            not isinstance(p,str) or not 3<=len(p.strip())<=22 for p in cues):
            raise ValueError("use 2–3 short subtitle phrases per scene")
    return cards

def art(role):
    manual=role=="manual"; chomp=role=="chomp"
    x=320 if chomp else (290 if manual else 278)
    props=(
        '''<g class="prop" transform="translate(425 510) rotate(8)"><rect width="174" height="132" rx="15" fill="#fff4cf" stroke="#493044" stroke-width="7"/><path d="M26 38h120M26 66h100M26 94h108" fill="none" stroke="#b6998b" stroke-width="5"/><path class="pencil" d="M12 15l105 34-6 15L3 29l-7-13z" fill="#ffc24e" stroke="#633343" stroke-width="4"/></g>''' if manual else
        '''<g class="prop" transform="translate(431 382)"><rect width="184" height="164" rx="25" fill="#513777" stroke="#362447" stroke-width="8"/><rect x="15" y="16" width="154" height="119" rx="14" fill="#e9ffed"/><path d="M58 78l19 19 45-47" fill="none" stroke="#17866c" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/><text x="92" y="158" font-family="sans-serif" font-size="21" font-weight="900" fill="#fff" text-anchor="middle">AI</text></g>''' if not chomp else
        '''<g class="prop" fill="none" stroke="#ff735e" stroke-width="9" stroke-linecap="round"><path d="M460 388l44-26m-31 55l54 5m-59 29l39 31"/><path d="M157 273l-17-40m44 33l9-45"/></g>''')
    face=('''<path d="M-57 -7l34 17m78-17L23 10" stroke="#55313f" stroke-width="8" stroke-linecap="round"/><ellipse cx="-38" cy="17" rx="8" ry="12"/><ellipse cx="38" cy="17" rx="8" ry="12"/><ellipse cx="49" cy="61" rx="30" ry="25"/><path d="M36 49h26l-2 20H41z" fill="#fff3da"/>''' if chomp else
          '''<ellipse cx="-48" cy="6" rx="12" ry="17"/><ellipse cx="48" cy="6" rx="12" ry="17"/><path d="M-13 29Q0 17 13 29Q0 47-13 29Z"/><path d="M-20 49Q-10 62 0 47Q10 62 20 49" fill="none" stroke="#683b46" stroke-width="5" stroke-linecap="round"/>''')
    return f'''<svg viewBox="0 0 720 690" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<rect x="25" y="25" width="670" height="620" rx="56" fill="#5d3b70"/>
<rect x="72" y="77" width="576" height="502" rx="40" fill="#fddcaa"/>
<ellipse cx="357" cy="554" rx="270" ry="42" fill="#d48e77"/>
<path d="M125 82v485M225 82v485M326 82v485M427 82v485M528 82v485M620 82v485" stroke="#985a76" opacity=".20" stroke-width="13"/>
<g transform="translate({x} 416)"><g class="ham">
<ellipse cx="0" cy="68" rx="135" ry="105" fill="#e89858" stroke="#673a49" stroke-width="8"/>
<ellipse cx="0" cy="89" rx="79" ry="68" fill="#ffdfb0"/>
<circle cx="-79" cy="-121" r="44" fill="#db8659" stroke="#673a49" stroke-width="8"/>
<circle cx="79" cy="-121" r="44" fill="#db8659" stroke="#673a49" stroke-width="8"/>
<circle cx="-79" cy="-121" r="24" fill="#f5a7a3"/><circle cx="79" cy="-121" r="24" fill="#f5a7a3"/>
<ellipse cy="-13" rx="131" ry="113" fill="#eea866" stroke="#673a49" stroke-width="8"/>
<path d="M-108 43Q-135 11-105-12Q-63-31 0 3Q63-31 105-12Q135 11 108 43Q78 101 0 96Q-78 101-108 43" fill="#ffe4b7"/>
<ellipse cx="-82" cy="38" rx="21" ry="13" fill="#ee9c9a"/><ellipse cx="82" cy="38" rx="21" ry="13" fill="#ee9c9a"/>
<g fill="#55313f">{face}</g>
<path d="M-68 112q-20 31-52 15m187-16q35 7 62-25" fill="none" stroke="#d17e54" stroke-width="16" stroke-linecap="round"/>
</g></g>{props}
<path d="M68 79v491m586-491v491" stroke="#492f57" stroke-width="16"/>
{('<path d="M372 80v492" stroke="#4c365b" stroke-width="17"/><path d="M367 447v36" stroke="#ffe6a7" stroke-width="5"/>' if chomp else '')}
<rect x="51" y="560" width="618" height="66" rx="24" fill="#372743"/>
<path d="M103 596h514" stroke="#a87791" stroke-width="5" stroke-linecap="round"/>
</svg>'''

def build_hamster_html(cards, audio_lengths, fps, padding, opening=False):
    roles = ponchan_opening.OPENING_ROLES if opening else ROLES
    labels = ponchan_opening.OPENING_LABELS if opening else ("人力でがんばる","AIの出番","ぽんちゃんの反応")
    draw = ponchan_opening.art if opening else art
    sections=[]; media=[]; captions=[]; motion=[]; cuts=[]; t=0.0; index=0
    for n,(card,role) in enumerate(zip(cards,roles),1):
        q=[]; at=t+.17
        for line in card["phrases"]:
            duration=audio_lengths[index]; index+=1
            media.append(f'<audio id="voice-{index}" class="clip" src="assets/voice-{index}.wav" data-start="{at:.6f}" data-duration="{duration:.6f}" data-track-index="1"></audio>')
            display=at+.07
            cap_end=at+duration+.06
            captions.append(f'<div id="cue-{index}" class="clip phrase p{n}" data-start="{display:.6f}" data-duration="{cap_end-display:.6f}" data-track-index="2"><span>{escape(line)}</span></div>')
            q.append({"text":line,"audioStart":at,"audioDuration":duration,"captionStart":display,"captionEnd":cap_end})
            at+=duration+.11
        end=math.ceil((at+padding)*fps)/fps
        sections.append(f'''<section id="act-{n}" class="clip act a{n}" data-start="{t:.6f}" data-duration="{end-t:.6f}" data-track-index="0">
<header>ぽんちゃんのケージ日記 <b>0{n} / 03</b></header>
<div class="headline"><small>{labels[n-1]}</small><h1>{escape(card["primary_text"])}</h1><p>{escape(card["secondary_text"])}</p></div>
<div class="art">{draw(role)}</div><div class="credit">架空のコメディ / VOICEVOX Nemo</div>
</section>''')
        motion.append(f'tl.fromTo("#act-{n} .art",{{scale:.96,opacity:0}},{{scale:1,opacity:1,duration:.35}},{t:.6f});')
        if opening:
            motion.append(ponchan_opening.action_tweens(n,role,t))
        elif role=="manual":
            motion.append(f'tl.to("#act-{n} .pencil",{{x:24,rotation:14,yoyo:true,repeat:5,duration:.28}},{t+.4:.6f});')
        elif role=="instant":
            motion.append(f'tl.fromTo("#act-{n} .prop",{{opacity:0,scale:.8}},{{opacity:1,scale:1,duration:.24}},{t+.37:.6f});')
        else:
            motion.append(f'tl.to("#act-{n} .ham",{{x:11,yoyo:true,repeat:9,duration:.12}},{t+.46:.6f});')
        cuts.append({"role":role,"startSeconds":t,"durationSeconds":end-t,"cues":q})
        t=end
    head='''<!doctype html><html lang="ja"><head><meta charset="utf-8"><title>ぽんちゃんのケージ日記</title>
<script src="assets/gsap.min.js"></script>
<style>
@font-face{font-family:"Reel JP";src:url("assets/NotoSansJP.ttf") format("truetype");font-weight:100 900;font-display:block}
*{box-sizing:border-box}body{margin:0;font-family:"Reel JP",sans-serif;background:#261836;color:#fff8ef}
.stage,.act{width:1080px;height:1920px;position:relative;overflow:hidden}.act{position:absolute;inset:0;background:radial-gradient(ellipse at top,#683f78,#281a3e 63%);--ink:#ffe295}
.a2{background:radial-gradient(ellipse at top,#475780,#251a3e 64%);--ink:#a8f4db}
.a3{background:radial-gradient(ellipse at top,#7a4056,#301939 64%);--ink:#ffb4a5}
header{margin:145px 120px 0;border-bottom:2px solid #e0b6e48c;padding:0 0 25px;font-weight:780;font-size:35px}header b{float:right;font-size:24px;color:var(--ink)}
.headline{margin:49px 120px 0}.headline small{color:#322039;background:var(--ink);padding:7px 21px;border-radius:60px;font-size:27px;font-weight:750}h1{font-size:78px;line-height:1.11;letter-spacing:-.035em;margin:23px 0;color:#fff6e9;font-weight:900}.headline p{font-size:34px;margin:0;color:#f3dce4;font-weight:550}
.art{position:absolute;top:570px;width:850px;height:815px;left:115px}.art svg{width:100%;height:100%}
.opening .art{top:564px;left:30px;width:1020px;height:752px}.opening header,.opening .headline{margin-left:110px;margin-right:110px}
.phrase{position:absolute;z-index:5;left:120px;right:120px;top:1365px;min-height:118px;border:2px solid #d7b9e0;background:#20152cec;border-radius:24px;display:flex;align-items:center;justify-content:center;text-align:center;padding:25px;font-size:43px;font-weight:760;line-height:1.3}
.credit{position:absolute;top:1525px;left:120px;color:#e6d2e9;font-size:21px}
</style></head><body>'''
    root=f'<div class="stage{" opening" if opening else ""}" id="ponchan" data-composition-id="ponchan" data-start="0" data-duration="{t:.6f}" data-width="1080" data-height="1920" data-fps="{fps}">'
    js='</div><script>const tl=gsap.timeline({paused:true});' + ''.join(motion)
    js+=f'tl.to({{}},{{duration:.01}},{t-.01:.6f});window.__timelines={{ponchan:tl}};</script></body></html>'
    return head+root+''.join(sections+media+captions)+js,cuts
