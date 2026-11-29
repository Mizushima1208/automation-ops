"""Original visual parts for the reusable cage-to-work opening."""
OPENING_ROLES=("departure","escape","work")
OPENING_LABELS=("主人が出社","ケージを脱出","本日の実務担当")

def hero():
    """Same white-grey dwarf hamster design across all cuts."""
    return '''<g class="hero">
<ellipse cx="4" cy="192" rx="116" ry="20" fill="#211f2a" opacity=".24"/>
<path d="M-108 106C-103 42-67 24 7 24c75 0 108 39 109 89 0 49-36 79-107 77-76-1-124-28-117-84z" fill="#8d96a6" stroke="#424956" stroke-width="6"/>
<path d="M-69 135c-4-42 37-68 81-64 54 5 80 29 74 69-6 30-31 48-75 47-45 0-75-19-80-52z" fill="#fff7ea"/>
<circle cx="-67" cy="-63" r="35" fill="#929bad" stroke="#545966" stroke-width="6"/><circle cx="71" cy="-63" r="34" fill="#a8adbb" stroke="#545966" stroke-width="6"/>
<circle cx="-67" cy="-62" r="21" fill="#d9a3ab"/><circle cx="71" cy="-62" r="20" fill="#d9a3ab"/>
<path d="M-111 29C-116-31-69-66 2-73 64-75 112-34 113 30c1 52-49 92-112 92-70 0-113-41-112-93z" fill="#f6f1e8" stroke="#4d5361" stroke-width="6"/>
<path d="M-108 15c7-46 47-84 105-87 45-3 80 15 104 44-23 0-39 5-54 17C17-35-9-44-39-23-67 0-78 25-108 15z" fill="#8994a6"/>
<path d="M-59-13q19-16 43-15m40-10q20 5 33 15m-121 5 11-15m154 67-23 12m-157 3 18 13" fill="none" stroke="#bdc3cf" stroke-width="4" stroke-linecap="round" opacity=".85"/>
<ellipse cx="-45" cy="36" rx="17" ry="21" fill="#252938"/><ellipse cx="47" cy="36" rx="17" ry="21" fill="#252938"/>
<circle cx="-50" cy="29" r="6" fill="#fff"/><circle cx="42" cy="29" r="6" fill="#fff"/>
<ellipse cx="-75" cy="65" rx="21" ry="10" fill="#e7afaf"/><ellipse cx="77" cy="65" rx="21" ry="10" fill="#e7afaf"/>
<path d="M-12 59q13-9 26 0-13 20-26 0z" fill="#9a677d"/>
<path d="M1 70v8m-11 6q10 12 22 0m-89-5-26 4m184-4 25 4" fill="none" stroke="#725a6a" stroke-linecap="round" stroke-width="4"/>
</g>'''

def cage(gate=False):
    return f'''<g stroke-linecap="round">
<rect x="32" y="52" width="445" height="364" rx="48" fill="#f0d9ae" stroke="#4a4353" stroke-width="12"/>
<path d="M54 367q82-46 156-2t247-12v46H51z" fill="#c69c79"/>
<path d="M85 67v307m54-307v307m54-307v307m54-307v307m54-307v307m54-307v308m54-308v308m50-307v307" stroke="#62586b" stroke-width="7" opacity=".65"/>
<rect x="315" y="195" width="137" height="147" rx="13" fill="{('#413845' if gate else '#d5ac8a')}" stroke="#564960" stroke-width="9"/>
<g class="gate"><rect x="315" y="195" width="137" height="147" rx="13" fill="#dfc4a6" stroke="#65536a" stroke-width="8"/><path d="M347 207v122m37-122v122m37-122v122" stroke="#7b657d" stroke-width="6"/><path d="M448 257h19" stroke="#423b4b" stroke-width="9"/></g>
<rect x="21" y="382" width="469" height="51" rx="17" fill="#545367"/><path d="M49 405h410" stroke="#85859c" stroke-width="5"/>
</g>'''

def art(role):
    if role=="departure":
        scene=f'''<rect x="726" y="78" width="303" height="569" rx="21" fill="#624b46" stroke="#3a323b" stroke-width="13"/>
<rect x="753" y="99" width="240" height="518" rx="11" fill="#ffe1a4"/>
<path class="door" d="M750 99h241v517H750z" fill="#b58c71" stroke="#67515a" stroke-width="9"/>
<circle cx="946" cy="343" r="10" fill="#49374b"/>
<g class="owner" transform="translate(763 349)" stroke="#3f3542" stroke-width="8" stroke-linecap="round" stroke-linejoin="round">
<path d="M-40 104l-14 128 42 29m70-150 27 124 43 2" fill="none" stroke="#46475a" stroke-width="23"/>
<path d="M-48-32q37-48 110-20l13 161H-49z" fill="#54627a"/>
<path d="M-6-42l26 62 23-69" fill="#ebe3d6"/><path d="M18-13l5 47" stroke="#a25b67"/>
<path d="M-43-18l-31 96m143-97 23 69" fill="none" stroke-width="22"/>
<rect x="-100" y="75" width="74" height="61" rx="11" fill="#65505b"/><path d="M-80 77V57h28v20" fill="none"/>
<ellipse cx="18" cy="-92" rx="42" ry="49" fill="#d0a084"/><path d="M-26-95q-2-66 74-43l14 20-21 18H-18z" fill="#433744"/>
</g>
<g transform="translate(29 252) scale(1.05)">{cage()}<g transform="translate(212 251) scale(.65)">{hero()}</g><path d="M194 94v245m52-245v245" stroke="#62586b" stroke-width="7" opacity=".75"/></g>'''
    elif role=="escape":
        scene=f'''<g transform="translate(77 115) scale(1.22)">{cage(True)}</g>
<path d="M595 512l165 126" stroke="#715066" stroke-width="27" stroke-linecap="round"/><path d="M597 505l166 127" stroke="#d9a684" stroke-width="12" stroke-linecap="round"/>
<g transform="translate(517 473)"><g class="run"><g transform="scale(.83) rotate(7)">{hero()}</g></g></g>
<path class="streak" d="M626 466l-27 14m60-31l-38 18m-79 94l-48 14" fill="none" stroke="#fff1c7" stroke-width="9" stroke-linecap="round"/>'''
    else:
        scene=f'''<g transform="translate(44 110)">
<rect x="3" y="0" width="390" height="242" rx="25" fill="#334252" stroke="#e7bd90" stroke-width="10"/><rect x="22" y="21" width="350" height="200" rx="12" fill="#1f2937"/>
<path d="M68 69h121m-121 34h196m-196 31h115m-115 34h181" stroke="#6d9b98" stroke-width="9" stroke-linecap="round"/><path d="M275 164l21 17 35-45" fill="none" stroke="#ace8b3" stroke-width="9" stroke-linecap="round"/>
</g>
<path d="M70 623h990" stroke="#5d4b54" stroke-width="96" stroke-linecap="round"/><path d="M75 580h960" stroke="#d4a080" stroke-width="35" stroke-linecap="round"/>
<g transform="translate(661 363) scale(1.02)">{hero()}</g>
<path d="M417 550h307l115 50H359z" fill="#ded2c9" stroke="#665466" stroke-width="8"/>
<path d="M422 569h276m-229 13h261" stroke="#917c82" stroke-width="8" stroke-linecap="round"/>
<ellipse class="paw1" cx="601" cy="554" rx="31" ry="17" fill="#f2e8df" stroke="#685c6b" stroke-width="5"/>
<ellipse class="paw2" cx="686" cy="552" rx="29" ry="17" fill="#f2e8df" stroke="#685c6b" stroke-width="5"/>
<path class="streak" d="M497 444l-38-28m38 79l-66-10m350-66l50-31m-33 77l61-13" stroke="#ffe2ab" stroke-width="9" stroke-linecap="round"/>
<g transform="translate(902 475)"><rect width="55" height="76" rx="10" fill="#a77884"/><path d="M55 17q35 0 26 23-4 11-26 13" fill="none" stroke="#a77884" stroke-width="8"/></g>'''
    return f'''<svg viewBox="0 0 1080 710" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<defs><linearGradient id="wall-{role}" x2="0" y2="1"><stop stop-color="#a88887"/><stop offset="1" stop-color="#544659"/></linearGradient></defs>
<rect width="1080" height="710" rx="24" fill="url(#wall-{role})"/><path d="M0 578h1080v132H0" fill="#684d59"/>
<path d="M0 586h1080" stroke="#c29382" stroke-width="11"/>{scene}</svg>'''

def action_tweens(n, role, t):
    prefix=f"#act-{n}"
    if role=="departure":
        return f'tl.to("{prefix} .owner",{{x:220,opacity:0,duration:.9,ease:"power1.in"}},{t+.6:.4f});tl.to("{prefix} .door",{{opacity:.35,duration:.28,yoyo:true,repeat:1}},{t+.3:.4f});'
    if role=="escape":
        return f'tl.to("{prefix} .gate",{{x:-75,scaleX:.5,duration:.52}},{t+.12:.4f});tl.fromTo("{prefix} .run",{{x:-145,y:-67}},{{x:198,y:30,duration:1.16,ease:"power2.inOut"}},{t+.27:.4f});'
    return f'tl.to("{prefix} .paw1",{{y:-19,duration:.13,yoyo:true,repeat:16}},{t+.33:.4f});tl.to("{prefix} .paw2",{{y:-19,duration:.13,yoyo:true,repeat:16}},{t+.46:.4f});tl.to("{prefix} .streak",{{opacity:.25,duration:.16,yoyo:true,repeat:12}},{t+.35:.4f});'
