"""
アフィリエイトCTAバナー画像を生成する（一度実行してasset化して使い回す）

Usage: python3 generate_affiliate_banner.py <affiliate_key>
例: python3 generate_affiliate_banner.py matsui_fx
"""
import os
import sys
import json
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# fx-instagram-bot/src を path に追加
from image_provider import generate as fal_generate

CONFIG_PATH = os.path.join(os.environ.get("NOTE_RUNTIME_ROOT", os.path.expanduser("~/src/note-mcp-server")), "config/affiliates.json")
ASSETS_DIR = os.path.join(os.environ.get("NOTE_RUNTIME_ROOT", os.path.expanduser("~/src/note-mcp-server")), "assets")

# note推奨CTAサイズ (LPバナー風)
W, H = 1200, 628

# ── パレット (Instagramと統一) ──
NAVY_DEEP = (11, 20, 38)
NAVY_MID = (22, 34, 54)
TEAL = (0, 217, 178)
TEAL_DIM = (0, 150, 120)
SILVER = (192, 198, 204)
SILVER_BRIGHT = (224, 230, 236)
WHITE = (240, 240, 245)

FONT_REG = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FONT_BOLD = "/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc"


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def add_noise(img, alpha=18):
    noise = Image.effect_noise(img.size, 15).convert("RGBA")
    n_alpha = Image.new("L", img.size, alpha)
    noise.putalpha(n_alpha)
    out = Image.alpha_composite(img.convert("RGBA"), noise)
    return out.convert("RGB")


def glow_text(img, xy, text, fnt, color, glow=None, radius=10, alpha=170):
    if glow is None:
        glow = color
    glow_rgba = (*glow[:3], alpha) if len(glow) == 3 else glow
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text(xy, text, font=fnt, fill=glow_rgba)
    outer = layer.filter(ImageFilter.GaussianBlur(radius * 1.5))
    inner = layer.filter(ImageFilter.GaussianBlur(radius * 0.6))
    base = img.convert("RGBA")
    out = Image.alpha_composite(base, outer)
    out = Image.alpha_composite(out, inner)
    ImageDraw.Draw(out).text(xy, text, font=fnt, fill=color)
    return out.convert("RGB")


def build_banner(aff: dict, out_path: str):
    """アフィリエイトCTAバナーを生成"""
    # AI背景
    photo = fal_generate(aff["banner_prompt"], width=1024, height=1024)
    if photo is None:
        photo = Image.new("RGB", (W, H), NAVY_DEEP)
    # リサイズ&クロップ（右半分に配置）
    ratio = max(W / photo.size[0], H / photo.size[1])
    new_size = (int(photo.size[0] * ratio), int(photo.size[1] * ratio))
    photo = photo.resize(new_size, Image.LANCZOS)
    # クロップ
    left = (photo.size[0] - W) // 2
    top = (photo.size[1] - H) // 2
    photo = photo.crop((left, top, left + W, top + H))

    # 左側にグラデーションオーバーレイ（テキスト可読性）
    base = photo.copy()
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    # 左から右への黒グラデ (左=不透明, 右=透明)
    for x in range(W):
        alpha = int(230 * max(0, 1 - x / (W * 0.75)))
        od.line([(x, 0), (x, H)], fill=(NAVY_DEEP[0], NAVY_DEEP[1], NAVY_DEEP[2], alpha))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    base = add_noise(base, alpha=15)

    d = ImageDraw.Draw(base)

    # PRバッジ (左上)
    pr_fnt = font(20, bold=True)
    d.rounded_rectangle((40, 40, 110, 78), radius=19, fill=SILVER)
    d.text((58, 46), "PR", font=pr_fnt, fill=NAVY_DEEP)

    # ヘッドライン小文字 (PRの下) — affiliates.json の banner_label を優先
    d.text((40, 100), aff.get("banner_label", "おすすめの口座"),
           font=font(22, bold=True), fill=TEAL)

    # メインヘッドライン (でかい)
    name = aff["name"]  # "松井証券FX"
    name_fnt = font(84, bold=True)
    base = glow_text(base, (40, 160), name, name_fnt, SILVER_BRIGHT, glow=TEAL_DIM, radius=8)
    d = ImageDraw.Draw(base)

    # サブコピー (タグライン)
    tagline = aff.get("tagline", "")
    tl_fnt = font(28, bold=False)
    d.text((40, 290), tagline, font=tl_fnt, fill=SILVER)

    # CTAボタン風 (下部)
    btn_x, btn_y = 40, 460
    btn_w, btn_h = 420, 76
    d.rounded_rectangle((btn_x, btn_y, btn_x + btn_w, btn_y + btn_h), radius=38, fill=TEAL)
    cta_fnt = font(28, bold=True)
    cta_text = "詳しく見る  →"
    ctw = d.textlength(cta_text, font=cta_fnt)
    d.text((btn_x + (btn_w - ctw) / 2, btn_y + 22), cta_text, font=cta_fnt, fill=NAVY_DEEP)

    # アカウントハンドル (右下)
    handle = os.environ.get("NOTE_ARTICLE_HANDLE", "")
    hfnt = font(20, bold=True)
    hw = d.textlength(handle, font=hfnt)
    d.text((W - hw - 30, H - 40), handle, font=hfnt, fill=SILVER)

    base.save(out_path, "JPEG", quality=92)
    print(f"[banner] saved: {out_path}")
    return out_path


def main():
    if len(sys.argv) < 2:
        print("usage: generate_affiliate_banner.py <affiliate_key>")
        sys.exit(1)
    key = sys.argv[1]

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    if key not in config:
        print(f"ERROR: '{key}' not found in {CONFIG_PATH}")
        sys.exit(1)
    aff = config[key]

    os.makedirs(ASSETS_DIR, exist_ok=True)
    out_path = os.path.join(ASSETS_DIR, f"affiliate_{key}.jpg")
    build_banner(aff, out_path)


if __name__ == "__main__":
    main()
