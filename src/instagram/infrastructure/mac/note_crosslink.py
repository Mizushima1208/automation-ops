"""Public-facing route from the FX Instagram account to its verified note profile."""
from PIL import Image, ImageDraw, ImageFont

NOTE_URL = "https://note.com/magic_gibbon6280"
NOTE_CAPTION = f"詳しい運用・検証記録はnoteへ（プロフィールのリンクから開けます）\n{NOTE_URL}"


def append_note_link(caption):
    if NOTE_URL in caption:
        return caption
    return f"{caption.rstrip()}\n\n{NOTE_CAPTION}".lstrip()


def mark_story_thumbnail(path):
    """Only the Story card changes; the Reel video and audio are untouched."""
    with Image.open(path) as opened:
        image=opened.convert("RGB")
    w,h=image.size
    draw=ImageDraw.Draw(image)
    font=ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", max(18,w//28))
    text="note.com/magic_gibbon6280  |  Link in bio"
    x0,y0,x1,y1=draw.textbbox((0,0),text,font=font)
    edge=max(20,w//40)
    center=int(h*.80)
    width=x1-x0
    draw.rounded_rectangle(((w-width)//2-edge,center-edge,(w+width)//2+edge,center+(y1-y0)+edge),radius=20,fill=(22,23,28))
    draw.text(((w-width)//2,center-y0),text,font=font,fill=(255,255,255))
    image.save(path, quality=92)
