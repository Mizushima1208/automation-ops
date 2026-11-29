"""
note.com記事用の画像セット生成 + article.json 出力
- 配色: ネイビー × シルバー × ティール (Instagramと統一)
- fal.ai FLUX schnell で背景画像
- アフィリエイトブロック自動挿入 (config/affiliates.json)

Usage: python3 generate-note-article.py <title> <body_text_file> <out_dir> [--options]
"""
import sys
import os
import re
import json
import math
import random
from pathlib import Path
from note_affiliate_policy import decide, read_catalog, read_proposal
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# fx-instagram-bot/src を path に追加
from image_provider import generate as fal_generate  # noqa: E402

# 同ディレクトリの note_data_loader を import
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import note_data_loader  # noqa: E402

CONFIG_PATH = os.path.join(os.environ.get("NOTE_RUNTIME_ROOT", os.path.expanduser("~/src/note-mcp-server")), "config/affiliates.json")
ASSETS_DIR = os.path.join(os.environ.get("NOTE_RUNTIME_ROOT", os.path.expanduser("~/src/note-mcp-server")), "assets")
BG_STOCK_DIR = os.path.join(ASSETS_DIR, "bg_stock")

FONT_REG = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FONT_BOLD = "/System/Library/Fonts/ヒラギノ角ゴシック W8.ttc"

# ── パレット (Instagram と統一) ──
NAVY_DEEP = (11, 20, 38)
NAVY_MID = (22, 34, 54)
TEAL = (0, 217, 178)
TEAL_DIM = (0, 150, 120)
SILVER = (192, 198, 204)
SILVER_BRIGHT = (224, 230, 236)
WHITE = (240, 240, 245)
GRAY = (130, 138, 150)
CRIMSON = (235, 95, 110)
GOLD = (240, 190, 90)


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def gradient_bg(size, c1, c2):
    """縦方向グラデ。c1=上、c2=下。"""
    w, h = size
    img = Image.new("RGB", (w, h), c1)
    px = img.load()
    for y in range(h):
        r = int(c1[0] + (c2[0] - c1[0]) * y / h)
        g = int(c1[1] + (c2[1] - c1[1]) * y / h)
        b = int(c1[2] + (c2[2] - c1[2]) * y / h)
        for x in range(w):
            px[x, y] = (r, g, b)
    return img


def _stock_pick(prefix: str):
    """assets/bg_stock/{prefix}_*.jpg からランダム選出。なければ None。"""
    if not os.path.isdir(BG_STOCK_DIR):
        return None
    candidates = [
        f for f in os.listdir(BG_STOCK_DIR)
        if f.startswith(prefix + "_") and f.lower().endswith((".jpg", ".jpeg", ".png"))
    ]
    if not candidates:
        return None
    return os.path.join(BG_STOCK_DIR, random.choice(candidates))


def fetch_bg(prompt: str, size, role: str = "section"):
    """AI背景生成 → 失敗時 bg_stock → 失敗時グラデ。
    role: "eyecatch" or "section" (bg_stock のプレフィックス)
    """
    w, h = size
    photo = fal_generate(prompt, width=1024, height=1024)
    if photo is not None:
        return photo
    print(f"[warn] fal.ai failed, falling back. prompt='{prompt[:60]}...'")
    stock = _stock_pick(role)
    if stock and os.path.exists(stock):
        try:
            img = Image.open(stock).convert("RGB")
            print(f"[warn] using bg_stock: {os.path.basename(stock)}")
            return img
        except Exception as e:
            print(f"[warn] bg_stock load failed: {e}")
    print("[warn] using gradient fallback")
    return gradient_bg((w, h), NAVY_MID, NAVY_DEEP)


def extract_kpi_from_title(title: str):
    """タイトルから「キメ数字」を抽出。マッチしなければ None。
    返り値: {"label": str, "value": str, "color": tuple, "is_positive": bool} or None
    優先度: 中間損益 > 通常損益(±円) > 勝率% > pips > 第N週 > N円(符号なし)
    """
    if not title:
        return None

    # 中間損益 (例: 中間-4,650円, 中間+652円)
    m = re.search(r"中間\s*([+\-])([\d,]+)\s*円", title)
    if m:
        sign, num = m.group(1), m.group(2)
        return _kpi_pnl_yen("中間損益", sign, num)

    # 累計/通算 (例: 累計+14,500円)
    m = re.search(r"(?:累計|通算)\s*([+\-])([\d,]+)\s*円", title)
    if m:
        sign, num = m.group(1), m.group(2)
        return _kpi_pnl_yen("累計損益", sign, num)

    # 損益(明示符号、円)
    m = re.search(r"([+\-])([\d,]+)\s*円", title)
    if m:
        sign, num = m.group(1), m.group(2)
        n = int(num.replace(",", ""))
        if n >= 100:
            # 「第N週 ... -71円」のように小額でも記事の核
            return _kpi_pnl_yen("損益", sign, num)
        if n >= 1:
            return _kpi_pnl_yen("損益", sign, num)

    # 勝率 (例: 勝率57.3%, 勝率が15%上がった)
    m = re.search(r"勝率\s*が?\s*([+\-]?)(\d+(?:\.\d+)?)\s*%", title)
    if m:
        sign, num = m.group(1) or "", m.group(2)
        is_positive = sign != "-"
        return {
            "label": "勝率",
            "value": f"{sign}{num}%",
            "color": TEAL if is_positive else CRIMSON,
            "is_positive": is_positive,
        }

    # pips
    m = re.search(r"([+\-])(\d+(?:\.\d+)?)\s*pips", title)
    if m:
        sign, num = m.group(1), m.group(2)
        is_positive = sign == "+"
        return {
            "label": "pips",
            "value": f"{sign}{num}pips",
            "color": TEAL if is_positive else CRIMSON,
            "is_positive": is_positive,
        }

    # 第N週 (運用レポート)
    m = re.search(r"第\s*(\d+)\s*週", title)
    if m:
        return {
            "label": "WEEK",
            "value": f"#{m.group(1)}",
            "color": TEAL,
            "is_positive": True,
        }

    return None


def _kpi_pnl_yen(label, sign, num_str):
    is_positive = sign == "+"
    return {
        "label": label,
        "value": f"{sign}{num_str}円",
        "color": TEAL if is_positive else CRIMSON,
        "is_positive": is_positive,
    }


def clean_display_title(title: str, kpi: dict = None) -> str:
    """アイキャッチ表示用にタイトルから装飾を除去。
    - 「【FX自動売買】」「【FX自動売買入門】」プレフィックス除去
    - KPIが抽出できたらそのKPI部分を末尾から削る
    """
    s = title
    s = re.sub(r"^【[^】]+】\s*", "", s)
    if kpi:
        # KPI値そのものと前後のセパレータをまとめて削る
        # 例: "今週前半レビュー（4/27〜29）中間-4,650円" → "今週前半レビュー（4/27〜29）"
        s = re.sub(r"\s*[ーー―—–\-、,]\s*中間\s*[+\-][\d,]+\s*円\s*$", "", s)
        s = re.sub(r"\s*中間\s*[+\-][\d,]+\s*円\s*$", "", s)
        s = re.sub(r"\s*[ーー―—–\-、,]\s*[+\-][\d,]+\s*円\s*$", "", s)
        s = re.sub(r"\s*[+\-][\d,]+\s*円\s*$", "", s)
    return s.strip(" ーー―—–-、,。")


def add_noise(img, alpha=18):
    noise = Image.effect_noise(img.size, 15).convert("RGBA")
    n_alpha = Image.new("L", img.size, alpha)
    noise.putalpha(n_alpha)
    out = Image.alpha_composite(img.convert("RGBA"), noise)
    return out.convert("RGB")


def vignette(img, strength=0.5):
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    max_r = int(math.sqrt((w / 2) ** 2 + (h / 2) ** 2))
    for r in range(max_r, 0, -6):
        alpha = int(255 * (r / max_r) * strength)
        d.ellipse((w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r), fill=alpha)
    mask = mask.filter(ImageFilter.GaussianBlur(60))
    dark = Image.new("RGB", (w, h), (0, 0, 0))
    base = img.copy()
    base.paste(dark, (0, 0), mask)
    return base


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


def wrap_text_by_chars(text, fnt, max_width, draw):
    """
    日本語+英数混在対応: 英数語(Fib, 1,384 等)は単語単位で折り返し、
    日本語は1文字ずつ折り返す。
    """
    import re
    # 英数+記号(連続) / 個別文字にトークン化
    tokens = re.findall(r"[A-Za-z0-9+\-.,%$]+|.", text)
    lines = []
    cur = ""
    for tok in tokens:
        test = cur + tok
        if draw.textlength(test, font=fnt) > max_width and cur:
            lines.append(cur)
            cur = tok
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


# ── セクション見出しから「内容に即した」ビジュアルプロンプトを選ぶキーワードマップ ──
# 優先度: 具体的キーワード(上) > 抽象キーワード(下)
# 見出しテキストでまず判定、ヒットしなければコンテキストで判定
SECTION_VISUAL_MAP = [
    # --- 具体技術名・固有名詞 (最優先) ---
    (["maxHold", "保有時間", "保有期間", "期限", "duration", "timer"],
     "abstract clock face with teal arrow extending outward representing extended duration, deep navy background, minimal illustration, no text, no logo"),
    (["Fib", "Fibonacci", "フィボナッチ"],
     "abstract golden fibonacci spiral overlaid on candlestick chart, teal and navy palette, minimal elegant illustration, no text, no logo"),
    (["Volman", "scalp", "スキャル"],
     "abstract rapid short trades with teal lightning bolts on candlestick chart, navy background, scalping concept, minimal, no text"),
    (["TrailingStop", "trailing", "トレーリング"],
     "abstract trailing stop line following price chart upward, teal dashed line, navy background, minimal, no text"),
    (["連敗", "連勝", "カウンタ", "counter", "streak"],
     "abstract numerical counter resetting to zero, teal digits floating on navy dark background, minimal, no text"),
    (["ConsecutiveLoss", "連敗停止"],
     "abstract broken chain with teal links, navy background, abandoned rule concept, minimal, no text"),

    # --- 問題系 ---
    (["バグ", "エラー", "障害", "不具合", "破壊", "壊れ"],
     "abstract glitch warning symbol over broken candlestick chart lines, red and teal accent on deep navy background, minimal editorial illustration, no text, no logo"),
    (["リスク", "損失", "SL", "stop loss", "損切"],
     "abstract protective shield with red warning triangle over trading chart, navy background with teal accent, minimal risk concept, no text"),

    # --- 対応・改善系 ---
    (["修正", "fix", "patch", "修復"],
     "abstract wrench and gear mechanism repairing chart line, teal glow accent, deep navy background, clean editorial illustration, no text"),
    (["テスト", "test", "検証", "QA"],
     "abstract floating checklist cards with teal checkmarks on navy background, minimal diagnostic illustration, no text"),

    # --- 構造系 ---
    (["アーキ", "architecture", "構造", "構成"],
     "abstract blueprint diagram with connected teal nodes and lines on navy background, minimal technical illustration, no text"),
    (["マルチ", "並列", "multi", "parallel"],
     "abstract multiple parallel data streams converging into one, teal ribbons on navy, minimal flow illustration, no text"),
    (["ポジション", "position"],
     "abstract trade position markers on candlestick chart timeline, teal entry and exit points, navy dark, minimal, no text"),

    # --- 文脈・ナラティブ系 ---
    (["はじめに", "背景", "intro", "前提"],
     "abstract opening doorway with soft teal light spilling out into dark navy space, minimal narrative illustration, no text"),
    (["次回", "予告", "今後", "next"],
     "abstract forward-pointing arrow through geometric frame, teal motion blur on navy background, minimal, no text"),
    (["考察", "まとめ", "insight", "総括", "結論", "まず"],
     "abstract lightbulb concept with connected teal dots radiating outward, navy background, thoughtful minimal illustration, no text"),
    (["ルール", "rule", "方針", "policy"],
     "abstract rulebook with teal highlighted guidelines, navy background, minimal editorial, no text"),

    # --- Before/After 改善系 (具体キーワードの後) ---
    (["Before", "問題点", "以前"],
     "abstract downward trending chart line in red on deep navy background, before-state visualization, minimal, no text"),
    (["After", "改善後"],
     "abstract upward trending chart line in teal on deep navy background, after-state visualization, minimal, no text"),
    (["改善", "改良", "最適化", "optimize", "アップデート"],
     "abstract ascending optimization curve from low to high, teal gradient glow on navy background, minimal performance visualization, no text"),

    # --- 結果系 ---
    (["結果", "成績", "performance", "result"],
     "abstract ascending bar chart with glowing teal highlights on deep navy background, performance visualization, no text"),
    (["データ", "data", "分析"],
     "abstract floating data points and lines forming a chart, teal and navy, data analysis concept, minimal, no text"),

    # --- 時間・通貨 ---
    (["USD", "JPY", "GBP", "EUR", "通貨", "currency"],
     "abstract currency symbols floating in geometric space, teal glow on navy background, global trading concept, minimal, no text"),
    (["深夜", "朝", "タイミング"],
     "abstract time-of-day visualization with teal clock hands on navy background, minimal, no text"),

    # --- 実装系 ---
    (["コード", "code", "実装", "implementation"],
     "abstract stylized code lines in teal on deep navy background, minimal programming illustration, no text"),
    (["monitor", "監視", "watch", "観察"],
     "abstract radar scanning concept with teal signal waves on navy background, minimal surveillance illustration, no text"),
]

DEFAULT_SECTION_PROMPT = (
    "abstract minimal editorial illustration, deep navy background, teal accent, "
    "financial tech aesthetic, no text, no logo"
)


def build_section_prompt(heading: str, context: str = "") -> str:
    """
    見出しからキーワード検出してビジュアルプロンプトを返す。
    優先: 見出しそのもの → ダメならコンテキスト → デフォルト
    """
    heading_lower = heading.lower()
    # Pass 1: 見出しのみで判定(精度高)
    for keywords, prompt in SECTION_VISUAL_MAP:
        for kw in keywords:
            if kw.lower() in heading_lower:
                return prompt
    # Pass 2: 見出し+コンテキストで判定
    combined = (heading + " " + context).lower()
    for keywords, prompt in SECTION_VISUAL_MAP:
        for kw in keywords:
            if kw.lower() in combined:
                return prompt
    return DEFAULT_SECTION_PROMPT


def extract_section_context(body_text: str, heading: str, chars: int = 120) -> str:
    """見出し直後の段落冒頭 chars 文字を返す(キーワードヒット率UP用)"""
    idx = body_text.find(heading)
    if idx < 0:
        return ""
    after = body_text[idx + len(heading):idx + len(heading) + 400]
    # 最初の非空行を返す
    for line in after.split("\n"):
        line = line.strip()
        if line and not line.startswith(("#", "■", "◆", "▼")):
            return line[:chars]
    return ""


# 曜日別 AI背景プロンプト (ネイビー+ティール統一)
DAY_PROMPTS = {
    "monday": "dark navy strategic planning desk, chess pieces and trading charts, subtle teal accent lighting, cinematic editorial style, no text, no logo",
    "tuesday": "dark navy server room with teal LED lights, code lines on dark screens, cloud infrastructure visualization, cinematic, no text, no logo",
    "wednesday": "dark navy engineering desk with tools and improvement charts, teal accent glow, before-after concept, minimal, no text, no logo",
    "thursday": "dark navy mid-week trading desk with calendar and partial chart data, teal ambient light, analytical mood, no text, no logo, cinematic",
    "friday": "dark navy classroom desk with open books and fibonacci diagrams, soft teal desk lamp, educational scholarly mood, no text, no logo, cinematic",
    "saturday": "dark navy executive desk with weekly planner and bar chart monitor, teal highlight, professional analysis mood, no text, no logo, cinematic",
    "sunday": "peaceful dark navy home office at dusk, single monitor off, journal on desk, contemplative mood, teal window light, no text, no logo",
}


def _eyecatch_bg(W, H, day_prompt):
    """アイキャッチ用 背景生成 (AI → 失敗時 stock → グラデ) + クロップ + 軽めオーバーレイ"""
    photo = fetch_bg(day_prompt, (W, H), role="eyecatch")
    # カバー収める (アスペクト維持でクロップ)
    ratio = max(W / photo.size[0], H / photo.size[1])
    new_size = (int(photo.size[0] * ratio), int(photo.size[1] * ratio))
    photo = photo.resize(new_size, Image.LANCZOS)
    left = (photo.size[0] - W) // 2
    top = (photo.size[1] - H) // 2
    photo = photo.crop((left, top, left + W, top + H))

    # ダークオーバーレイ(175→110に緩和: AI画像が見えるように)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 110))
    img = Image.alpha_composite(photo.convert("RGBA"), overlay).convert("RGB")
    img = vignette(img, strength=0.50)
    img = add_noise(img, alpha=15)
    return img


def _draw_eyecatch_chrome(img, W, H):
    """アイキャッチ共通の枠装飾 (上部ラベル + アカウントバッジ)"""
    d = ImageDraw.Draw(img)
    # 上部ラベル (ティール)
    label_fnt = font(22, bold=True)
    d.text((60, 50), "FX AUTO TRADING", font=label_fnt, fill=TEAL)
    d.line((40, 45, 40, 110), fill=TEAL, width=3)

    # アカウントバッジ (右下)
    handle = os.environ.get("NOTE_ARTICLE_HANDLE", "")
    hfnt = font(22, bold=True)
    hw = d.textlength(handle, font=hfnt)
    d.rounded_rectangle((W - hw - 50, H - 55, W - 20, H - 20),
                        radius=18, fill=NAVY_DEEP, outline=TEAL, width=1)
    d.text((W - hw - 35, H - 50), handle, font=hfnt, fill=TEAL)
    return img


def generate_eyecatch(title, subtitle, day_prompt, out_path):
    """1280x670 アイキャッチ: タイトルからキメ数字が抽出できれば数字ヒーロー型、
    抽出できなければタイトル中心型。
    """
    W, H = 1280, 670
    kpi = extract_kpi_from_title(title)
    img = _eyecatch_bg(W, H, day_prompt)

    if kpi:
        img = _eyecatch_hero_kpi(img, title, subtitle, kpi, W, H)
    else:
        img = _eyecatch_title_centered(img, title, subtitle, W, H)

    img = _draw_eyecatch_chrome(img, W, H)
    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] eyecatch: {out_path} (kpi={kpi['value'] if kpi else 'none'})")
    return out_path


def _eyecatch_hero_kpi(img, title, subtitle, kpi, W, H):
    """KPI数字を中央にデカく載せる: 上=タイトル、中=KPI、下=サブラベル+sub"""
    display_title = clean_display_title(title, kpi)
    d = ImageDraw.Draw(img)

    # 上部: 表示タイトル(小さめ、SILVER_BRIGHT)
    if len(display_title) <= 24:
        ttl_size = 36
    elif len(display_title) <= 36:
        ttl_size = 30
    else:
        ttl_size = 26
    ttl_fnt = font(ttl_size, bold=True)
    title_max_w = W - 120
    title_lines = wrap_text_by_chars(display_title, ttl_fnt, title_max_w, d)[:2]
    line_h = ttl_size + 12
    y = 145
    for line in title_lines:
        d.text((60, y), line, font=ttl_fnt, fill=SILVER_BRIGHT)
        y += line_h

    # 中央: KPI値(巨大、glow)
    kpi_value = kpi["value"]
    # 文字数で巨大フォントサイズ自動調整
    if len(kpi_value) <= 6:
        kpi_size = 200
    elif len(kpi_value) <= 9:
        kpi_size = 160
    else:
        kpi_size = 130
    kpi_fnt = font(kpi_size, bold=True)
    kw = d.textlength(kpi_value, font=kpi_fnt)
    # 中央 (上タイトル分下げる)
    kx = (W - kw) // 2
    ky = int(H * 0.42) - kpi_size // 2
    img = glow_text(img, (kx, ky), kpi_value, kpi_fnt,
                    color=kpi["color"], glow=kpi["color"], radius=12, alpha=160)

    # 下部: KPIラベル(小、TEAL or 色付き)
    d = ImageDraw.Draw(img)
    label_fnt = font(28, bold=True)
    label_text = kpi["label"]
    lw = d.textlength(label_text, font=label_fnt)
    lx = (W - lw) // 2
    ly = ky + kpi_size + 16
    d.text((lx, ly), label_text, font=label_fnt, fill=kpi["color"])

    # 最下部: サブタイトル
    sub_fnt = font(24)
    sw = d.textlength(subtitle, font=sub_fnt)
    sx = (W - sw) // 2
    sy = H - 90
    d.text((sx, sy), subtitle, font=sub_fnt, fill=SILVER)
    return img


def _eyecatch_title_centered(img, title, subtitle, W, H):
    """タイトル中心型(現行レイアウト準拠)"""
    d = ImageDraw.Draw(img)
    if len(title) <= 24:
        ttl_size = 56
    elif len(title) <= 36:
        ttl_size = 46
    else:
        ttl_size = 40
    ttl_fnt = font(ttl_size, bold=True)
    title_max_w = W - 120
    lines = wrap_text_by_chars(title, ttl_fnt, title_max_w, d)[:3]

    line_h = ttl_size + 16
    total_h = len(lines) * line_h
    y = (H - total_h) // 2 - 30
    for line in lines:
        d.text((60, y), line, font=ttl_fnt, fill=SILVER_BRIGHT)
        y += line_h

    sub_fnt = font(26)
    d.text((60, y + 10), subtitle, font=sub_fnt, fill=SILVER)
    return img


SELECTED_AFFILIATES_PATH = os.environ.get("NOTE_AFFILIATE_SELECTION") or os.path.expanduser(
    os.path.join(os.environ.get("NOTE_TRADE_ROOT", os.path.expanduser("~/src/trade-automate-gmo")), "tmp/note_affiliates.txt")
)


def build_affiliate_block(aff: dict, include_disclosure: bool = True) -> str:
    """
    本文末尾に追加するアフィリエイトテキストブロック1個分。
    複数アフィリエイト時は include_disclosure=False を中間ブロックで使い、
    最後の1つだけ True にして1回だけ免責表示する。
    """
    lines = []
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"## {aff['headline']}")
    lines.append("")
    lines.append(aff["description"])
    lines.append("")
    for url_item in aff.get("urls", []):
        # 同一行に text + URL でインラインリンク化 (カード化回避)
        lines.append(f"▶ {url_item['label']}: {url_item['url']}")
    lines.append("")
    if include_disclosure:
        lines.append("---")
        lines.append("")
        lines.append(f"※{aff.get('disclosure', '本記事にはプロモーション（アフィリエイトリンク）が含まれます。')}")
    return "\n".join(lines)


def build_multi_affiliate_block(selected: list) -> tuple:
    """複数アフィリエイトのテキストブロック + フッター画像パス一覧を返す。
    返り値: (combined_text, footer_image_paths)
    """
    if not selected:
        return "", []
    text_parts = []
    footer_images = []
    for i, (key, aff) in enumerate(selected):
        is_last = (i == len(selected) - 1)
        text_parts.append(build_affiliate_block(aff, include_disclosure=is_last))
        # banner image
        banner_rel = aff.get("banner_image", "")
        if banner_rel:
            banner_path = os.path.join(ASSETS_DIR, os.path.basename(banner_rel))
            if os.path.exists(banner_path):
                footer_images.append(banner_path)
            else:
                print(f"[warn] banner image not found for {key}: {banner_path}")
    return "\n".join(text_parts), footer_images


# ════════════════ データ駆動セクション画像 ════════════════

SECTION_W, SECTION_H = 1280, 500


def detect_section_type(heading: str, context: str = "", body: str = ""):
    """見出し+コンテキストから種別判定。データ画像化できる種別を返す。
    返り値: "strategy_bar" | "session_bar" | "dow_bar" | "best_worst" | "overview" | None
    """
    h = (heading or "").lower()
    ctx = (context or "")[:300].lower()
    combined = h + " " + ctx

    # 戦略別 (最優先)
    if any(k in h for k in ["戦略別", "by_strategy", "銘柄別", "ペア別"]):
        return "strategy_bar"
    if "戦略" in h and any(k in h for k in ["成績", "結果", "パフォーマンス"]):
        return "strategy_bar"

    # セッション別
    if any(k in combined for k in ["セッション別", "セッション分析", "by_session"]):
        return "session_bar"

    # 曜日別
    if any(k in combined for k in ["曜日別", "by_day_of_week", "曜日分析"]):
        return "dow_bar"

    # ベスト/ワースト
    if any(k in h for k in ["ベスト", "ワースト", "best", "worst"]):
        return "best_worst"
    if "最大" in h and any(k in h for k in ["利益", "損失", "勝ち", "負け"]):
        return "best_worst"

    # 概況・サマリー
    if any(k in h for k in ["運用概況", "概況", "サマリ", "サマリー", "全体結果", "今週の成績"]):
        return "overview"

    return None


# ── 共通描画ヘルパー ──

def _section_canvas(W=SECTION_W, H=SECTION_H):
    """データ画像用の単色キャンバス(グラデ + 軽いノイズ)"""
    img = gradient_bg((W, H), (16, 26, 44), NAVY_DEEP)
    img = add_noise(img, alpha=10)
    return img


def _draw_section_header(d, section_num, title_text, W):
    """データ画像上部の SECTION 番号 + 見出し"""
    # SECTION 番号 (左)
    num_fnt = font(56, bold=True)
    d.text((50, 30), f"{section_num:02d}", font=num_fnt, fill=TEAL_DIM)
    d.line((130, 36, 130, 86), fill=TEAL, width=3)

    # 見出し (右)
    if len(title_text) <= 18:
        h_size = 36
    elif len(title_text) <= 26:
        h_size = 30
    else:
        h_size = 26
    head_fnt = font(h_size, bold=True)
    d.text((155, 35), "SECTION", font=font(18, bold=True), fill=TEAL)
    d.text((155, 60), title_text, font=head_fnt, fill=SILVER_BRIGHT)


def _draw_bar_row(img, y, label, pnl, sub_text, max_abs, x0, bar_max_w, label_w):
    """1行の横棒: ラベル(左) | バー(中央) | 数値(右)
    max_abs: バー長正規化用の |pnl| 最大値 (>=1)
    """
    d = ImageDraw.Draw(img)
    # ラベル
    lbl_fnt = font(22, bold=True)
    sub_fnt = font(16)
    # 文字溢れ対策: ラベルを label_w 内に収める(切り詰め)
    label_text = label
    while d.textlength(label_text, font=lbl_fnt) > label_w and len(label_text) > 4:
        label_text = label_text[:-2] + "…"
    d.text((x0, y - 8), label_text, font=lbl_fnt, fill=SILVER_BRIGHT)
    if sub_text:
        d.text((x0, y + 22), sub_text, font=sub_fnt, fill=GRAY)

    # バー
    bar_x = x0 + label_w + 20
    bar_y = y + 4
    bar_h = 32
    color = TEAL if pnl >= 0 else CRIMSON
    # バー枠 (薄い)
    d.rectangle((bar_x, bar_y, bar_x + bar_max_w, bar_y + bar_h),
                outline=(60, 70, 90), width=1)
    # バー中身
    if max_abs > 0:
        bar_len = int(bar_max_w * abs(pnl) / max_abs)
    else:
        bar_len = 0
    if bar_len > 0:
        d.rectangle((bar_x, bar_y, bar_x + bar_len, bar_y + bar_h), fill=color)

    # 数値 (右端)
    val_text = f"{pnl:+,}円"
    val_fnt = font(24, bold=True)
    vw = d.textlength(val_text, font=val_fnt)
    d.text((bar_x + bar_max_w + 16, y + 2), val_text, font=val_fnt, fill=color)
    return y + bar_h + 24


def render_strategy_bar(section_num, heading, out_path):
    """戦略別 横棒グラフ。データなしなら None を返す。"""
    items = note_data_loader.load_strategy_summary()
    if not items:
        return None
    img = _section_canvas()
    d = ImageDraw.Draw(img)
    _draw_section_header(d, section_num, heading or "戦略別成績", SECTION_W)

    max_abs = max((abs(it["pnl"]) for it in items), default=1) or 1
    y = 150
    label_w = 380
    bar_max_w = 480

    for it in items[:5]:
        pnl = it["pnl"]
        label = it["display_name"]
        sub = f"{it['trades']}件 / 勝率{it['win_rate']:.1f}%"
        y = _draw_bar_row(img, y, label, pnl, sub, max_abs, 50, bar_max_w, label_w)

    # フッター: 期間
    overall = note_data_loader.load_overall()
    if overall:
        period = f"{overall.get('from_date','')} → {overall.get('generated_at','')[:10]}  /  全{overall.get('total_trades',0)}件"
        d.text((50, SECTION_H - 32), period, font=font(16), fill=GRAY)

    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] section{section_num}: {out_path} (data: strategy_bar, {len(items)}本)")
    return out_path


def render_session_bar(section_num, heading, out_path):
    """セッション別 横棒グラフ"""
    items = note_data_loader.load_session_summary()
    if not items:
        return None
    img = _section_canvas()
    d = ImageDraw.Draw(img)
    _draw_section_header(d, section_num, heading or "セッション別成績", SECTION_W)
    max_abs = max((abs(it["pnl"]) for it in items), default=1) or 1
    y = 150
    for it in items[:5]:
        sub = f"{it['trades']}件 / 勝率{it['win_rate']:.1f}%"
        y = _draw_bar_row(img, y, it["label"], it["pnl"], sub, max_abs, 50, 580, 200)
    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] section{section_num}: {out_path} (data: session_bar)")
    return out_path


def render_dow_bar(section_num, heading, out_path):
    """曜日別 横棒グラフ"""
    items = note_data_loader.load_dow_summary()
    if not items:
        return None
    img = _section_canvas()
    d = ImageDraw.Draw(img)
    _draw_section_header(d, section_num, heading or "曜日別成績", SECTION_W)
    max_abs = max((abs(it["pnl"]) for it in items), default=1) or 1
    y = 150
    for it in items[:7]:
        sub = f"{it['trades']}件 / 勝率{it['win_rate']:.1f}%"
        y = _draw_bar_row(img, y, it["label"] + "曜日", it["pnl"], sub, max_abs, 50, 600, 180)
    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] section{section_num}: {out_path} (data: dow_bar)")
    return out_path


def render_best_worst(section_num, heading, out_path, n=3):
    """ベスト・ワースト 左右分割カード"""
    bw = note_data_loader.load_best_worst_trades(n)
    if not bw["best"] and not bw["worst"]:
        return None

    img = _section_canvas()
    d = ImageDraw.Draw(img)
    _draw_section_header(d, section_num, heading or "ベスト & ワースト", SECTION_W)

    col_w = (SECTION_W - 90) // 2  # 左右の各カラム幅
    col_y = 150

    def draw_col(x, title, color, items):
        # カラムタイトル
        d.text((x, col_y), title, font=font(24, bold=True), fill=color)
        d.line((x, col_y + 36, x + col_w - 30, col_y + 36), fill=color, width=2)
        ry = col_y + 50
        for t in items:
            pnl_text = f"{t['pnl']:+,}円"
            d.text((x, ry), pnl_text, font=font(28, bold=True), fill=color)
            sub = f"{t['strategy_name']} {t['instrument']}"
            if d.textlength(sub, font=font(16)) > col_w - 40:
                sub = sub[:24] + "…"
            d.text((x, ry + 36), sub, font=font(16), fill=SILVER)
            d.text((x, ry + 56), t["date"], font=font(14), fill=GRAY)
            ry += 90

    draw_col(50, "▲ BEST", TEAL, bw["best"])
    draw_col(50 + col_w + 20, "▼ WORST", CRIMSON, bw["worst"])

    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] section{section_num}: {out_path} (data: best_worst)")
    return out_path


def render_overview(section_num, heading, out_path):
    """概況: 取引数・勝率・累計損益 を3カラムで巨大表示"""
    overall = note_data_loader.load_overall()
    if not overall:
        return None

    img = _section_canvas()
    d = ImageDraw.Draw(img)
    _draw_section_header(d, section_num, heading or "運用概況", SECTION_W)

    cards = [
        ("取引件数", f"{overall['total_trades']}", "件", SILVER_BRIGHT),
        ("勝率", f"{overall['win_rate']:.1f}", "%",
         TEAL if overall['win_rate'] >= 50 else CRIMSON),
        ("累計損益",
         f"{overall['total_pnl']:+,}", "円",
         TEAL if overall['total_pnl'] >= 0 else CRIMSON),
    ]
    col_w = SECTION_W // 3
    cy = 220

    for i, (label, value, unit, color) in enumerate(cards):
        cx = i * col_w + col_w // 2
        # 値(大)
        v_fnt = font(72, bold=True)
        vw = d.textlength(value, font=v_fnt)
        # ユニット(小)
        u_fnt = font(28, bold=True)
        uw = d.textlength(unit, font=u_fnt)
        gap = 6
        total_w = vw + gap + uw
        d.text((cx - total_w / 2, cy - 30), value, font=v_fnt, fill=color)
        d.text((cx - total_w / 2 + vw + gap, cy + 16), unit, font=u_fnt, fill=color)
        # ラベル(下)
        l_fnt = font(20, bold=True)
        lw = d.textlength(label, font=l_fnt)
        d.text((cx - lw / 2, cy + 80), label, font=l_fnt, fill=GRAY)

    # フッター: 期間
    period = f"{overall.get('from_date','')} → {overall.get('generated_at','')[:10]}"
    d.text((50, SECTION_H - 32), f"集計期間: {period}", font=font(16), fill=GRAY)

    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] section{section_num}: {out_path} (data: overview)")
    return out_path


def generate_data_section(heading, context, body, section_num, out_path):
    """見出し+コンテキストからデータ駆動画像を生成。
    マッチしないか、データが取れない場合は None を返す(呼び出し元が抽象テンプレにフォールバック)。
    """
    section_type = detect_section_type(heading, context, body)
    if section_type is None:
        return None
    try:
        if section_type == "strategy_bar":
            return render_strategy_bar(section_num, heading, out_path)
        if section_type == "session_bar":
            return render_session_bar(section_num, heading, out_path)
        if section_type == "dow_bar":
            return render_dow_bar(section_num, heading, out_path)
        if section_type == "best_worst":
            return render_best_worst(section_num, heading, out_path)
        if section_type == "overview":
            return render_overview(section_num, heading, out_path)
    except Exception as e:
        print(f"[warn] data section render failed ({section_type}): {e}")
        return None
    return None


def generate_section_card(heading: str, section_num: int, day_prompt: str, out_path: str):
    """
    本文中のセクション区切り用の画像 (1280x500 ワイド) — 抽象テンプレ。
    データが取れないセクションのフォールバックとして使用される。
    """
    W, H = 1280, 500

    photo = fetch_bg(day_prompt, (W, H), role="section")
    ratio = max(W / photo.size[0], H / photo.size[1])
    new_size = (int(photo.size[0] * ratio), int(photo.size[1] * ratio))
    photo = photo.resize(new_size, Image.LANCZOS)
    left = (photo.size[0] - W) // 2
    top = (photo.size[1] - H) // 2
    photo = photo.crop((left, top, left + W, top + H))

    # 強めダークオーバーレイ
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 195))
    img = Image.alpha_composite(photo.convert("RGBA"), overlay).convert("RGB")
    img = vignette(img, strength=0.5)
    img = add_noise(img, alpha=12)

    d = ImageDraw.Draw(img)

    # セクション番号 (大、薄ティール)
    num_str = f"{section_num:02d}"
    num_fnt = font(170, bold=True)
    img = glow_text(img, (60, 80), num_str, num_fnt, TEAL_DIM, glow=TEAL, radius=8, alpha=120)
    d = ImageDraw.Draw(img)

    # 縦ラインアクセント
    d.line((290, 100, 290, 380), fill=TEAL, width=3)

    # 見出しテキスト (折返し対応、右側)
    head_max_w = W - 350
    if len(heading) <= 18:
        head_size = 50
    elif len(heading) <= 30:
        head_size = 42
    else:
        head_size = 36
    head_fnt = font(head_size, bold=True)
    lines = wrap_text_by_chars(heading, head_fnt, head_max_w, d)[:3]
    line_h = head_size + 18
    total_h = len(lines) * line_h
    y = (H - total_h) // 2 - 10
    for line in lines:
        d.text((320, y), line, font=head_fnt, fill=SILVER_BRIGHT)
        y += line_h

    # 上部小ラベル
    d.text((320, max(60, y - total_h - 60)), "SECTION", font=font(20, bold=True), fill=TEAL)

    img.save(out_path, "JPEG", quality=92)
    print(f"[note-img] section{section_num}: {out_path}")
    return out_path


HEADING_PREFIXES = ("## ", "■ ", "■", "◆ ", "◆", "▼ ", "▼", "【")


def is_heading(line: str) -> bool:
    """日本語スタイル含む見出し判定 (## / ■ / ◆ / ▼ / 【)"""
    s = line.strip()
    if not s:
        return False
    if s.startswith("## "):
        return True
    # 日本語見出し記号は短めに(章タイトル相当)
    if any(s.startswith(p) for p in ("■", "◆", "▼")) and len(s) < 60:
        return True
    return False


def extract_heading_text(line: str) -> str:
    """見出しから記号を除いたテキストを取得"""
    s = line.strip()
    for prefix in ("## ", "■ ", "◆ ", "▼ ", "■", "◆", "▼"):
        if s.startswith(prefix):
            return s[len(prefix):].strip()
    return s


def insert_section_markers(body_text: str, section_count: int) -> str:
    """
    本文中の見出し直前に [IMG:N] マーカーを挿入する。
    最大 section_count 個まで。
    """
    lines = body_text.split("\n")
    out = []
    img_idx = 0
    for line in lines:
        if is_heading(line) and img_idx < section_count:
            if out and out[-1].strip():
                out.append("")
            out.append(f"[IMG:{img_idx}]")
            out.append("")
            img_idx += 1
        out.append(line)
    return "\n".join(out)


def build_article_json(title, body_text, eyecatch_path, section_image_paths,
                       footer_image_paths, tags, out_dir,
                       publish=True, affiliate_block="", affiliate_selection=None):
    """
    article.json 生成。
    - eyecatch_image: 専用「見出し画像」フィールドにアップロードされる
    - section_images: 本文中の [IMG:N] マーカー位置に挿入される
    - footer_images: 本文末尾に貼り付けられる
    - body: 本文 + マーカー + アフィリエイトテキストブロック
    """
    body_with_markers = insert_section_markers(body_text.rstrip(), len(section_image_paths))
    if affiliate_block:
        body_with_markers = f"{body_with_markers}\n{affiliate_block}"

    article = {
        "title": title,
        "eyecatch_image": eyecatch_path,
        "section_images": section_image_paths or [],
        "footer_images": footer_image_paths or [],
        "body": body_with_markers,
        "tags": tags,
        "publish": publish,
        "affiliate_selection": affiliate_selection,
    }

    out_path = os.path.join(out_dir, "article.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(article, f, ensure_ascii=False, indent=2)
    print(f"[article] saved: {out_path}")
    return out_path


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("title")
    parser.add_argument("body_file")
    parser.add_argument("out_dir")
    parser.add_argument("--subtitle", default="自動売買日記")
    parser.add_argument("--illustrative-only", action="store_true",
                        help="Do not load actual trade data for section images")
    parser.add_argument("--day", default="saturday")
    parser.add_argument("--tags", default="FX自動売買,自動売買,アルゴリズムトレード,システムトレード,FX")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--no-affiliate", action="store_true", help="アフィリエイト挿入をスキップ")
    parser.add_argument("--affiliate-series", choices=("ai_updates","experiment","methodology_fallback"))
    parser.add_argument("--affiliate-slot",type=int,default=0,help="JST weekday number; 2/5 only")
    parser.add_argument("--max-sections", type=int, default=5, help="セクション画像の最大枚数")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    body = open(args.body_file, "r", encoding="utf-8").read()

    first, _, remaining = body.partition("\n")
    if first.lstrip("# ").strip() == args.title.strip():
        body = remaining.lstrip()

    # 1. アイキャッチ生成
    day_prompt = DAY_PROMPTS.get({"progress": "tuesday", "education": "friday"}.get(args.day, args.day), DAY_PROMPTS["saturday"])
    eyecatch_path = generate_eyecatch(
        args.title, args.subtitle, day_prompt,
        os.path.join(args.out_dir, "eyecatch.jpg")
    )

    # 2. セクション画像生成: データ駆動優先 → 取れなければ抽象テンプレ
    headings = [
        extract_heading_text(line)
        for line in body.split("\n")
        if is_heading(line)
    ]
    max_sections = min(len(headings), args.max_sections)
    section_image_paths = []
    for i in range(max_sections):
        heading = headings[i]
        context = extract_section_context(body, heading)
        out_path = os.path.join(args.out_dir, f"section_{i + 1:02d}.jpg")

        # まずデータ駆動を試す
        path = None if args.illustrative_only else generate_data_section(heading, context, body, i + 1, out_path)
        if path:
            section_image_paths.append(path)
            continue

        # フォールバック: 抽象テンプレ
        section_prompt = build_section_prompt(heading, context)
        print(f"[section-prompt] #{i+1} '{heading}' → abstract: {section_prompt[:60]}...")
        path = generate_section_card(
            heading, i + 1, section_prompt, out_path
        )
        section_image_paths.append(path)

    # 3. A single proposed key must pass media approval and exact article fit.
    # Unknown, missing or rejected selection never chooses another campaign.
    slot = 0 if args.no_affiliate else args.affiliate_slot
    decision, offer=decide(read_catalog(Path(CONFIG_PATH)),
                           read_proposal(Path(SELECTED_AFFILIATES_PATH)),
                           args.title, body, slot, series=args.affiliate_series)
    affiliate_block=build_affiliate_block(offer,include_disclosure=True) if offer else ""
    footer_images=[]
    print(f"[affiliate] {decision['reason']}")

    # 4. article.json 組み立て
    build_article_json(
        args.title, body, eyecatch_path, section_image_paths, footer_images,
        args.tags, args.out_dir, args.publish, affiliate_block, decision,
    )


if __name__ == "__main__":
    main()
