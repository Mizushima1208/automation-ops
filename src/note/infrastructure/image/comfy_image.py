"""
ローカル ComfyUI + FLUX.1 schnell (GGUF) で txt2img 静止画を生成する共通モジュール。

fal.ai FLUX (クラウド・従量課金) の置き換え。残高切れで投稿が止まる問題を根絶するため、
既に LTX 動画生成で使っている同じ ComfyUI サーバー (127.0.0.1:8188) に txt2img を投げる。

前提:
- ComfyUI が http://127.0.0.1:8188 で稼働中 (呼び出し側が起動を保証すること)
- GGUF UNet/T5、CLIP-L、VAE が配置済み（FLUX_UNET_GGUF 等を参照）

FLUX schnell はガイダンス蒸留済みなので cfg=1.0 / 4 steps で十分。
この関数は i2v_generator.py と同じ ComfyUI prompt-graph API を叩く。
"""
from __future__ import annotations

import io
import os
import json
import time
import uuid
import urllib.parse
import urllib.request
from typing import Optional

from PIL import Image

COMFY_URL = os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")

# Apple Silicon対応のGGUF構成。各モデル名は環境変数で上書き可。
FLUX_UNET_GGUF = os.environ.get("FLUX_UNET_GGUF", "flux1-schnell-Q5_K_S.gguf")
FLUX_T5_GGUF = os.environ.get("FLUX_T5_GGUF", "t5-v1_1-xxl-encoder-Q5_K_M.gguf")
FLUX_CLIP_L = os.environ.get("FLUX_CLIP_L", "clip_l.safetensors")
FLUX_VAE = os.environ.get("FLUX_VAE", "ae.safetensors")

FLUX_STEPS = int(os.environ.get("FLUX_STEPS", "4"))   # schnell は 4 step 蒸留
FLUX_CFG = 1.0                                          # 蒸留モデルは cfg=1.0 固定


def _http_post_json(path: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_get_json(path: str) -> dict:
    with urllib.request.urlopen(f"{COMFY_URL}{path}", timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _round16(v: int) -> int:
    """FLUX の latent は 16 の倍数寸法が安全。最も近い 16 の倍数へ丸める (最低16)。"""
    return max(16, int(round(v / 16)) * 16)


def _build_flux_workflow(positive: str, width: int, height: int, seed: int) -> dict:
    """FLUX.1 schnell txt2img workflow (GGUF 版, ComfyUI prompt-graph JSON)。"""
    return {
        # 1. UNet (GGUF 量子化) -> MODEL
        "1": {
            "class_type": "UnetLoaderGGUF",
            "inputs": {"unet_name": FLUX_UNET_GGUF},
        },
        # 8. デュアル CLIP (t5xxl GGUF + clip_l) -> CLIP。type=flux。
        "8": {
            "class_type": "DualCLIPLoaderGGUF",
            "inputs": {
                "clip_name1": FLUX_T5_GGUF,
                "clip_name2": FLUX_CLIP_L,
                "type": "flux",
            },
        },
        # 9. VAE (ae.safetensors) -> VAE
        "9": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": FLUX_VAE},
        },
        # 2. positive プロンプト
        "2": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": positive, "clip": ["8", 0]},
        },
        # 3. negative (schnell/cfg=1.0 では実質無効だが KSampler の入力に必要)
        "3": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": "", "clip": ["8", 0]},
        },
        # 4. FLUX は SD3 系 16ch latent
        "4": {
            "class_type": "EmptySD3LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        # 5. サンプリング (euler / simple, 4 step, cfg=1.0)
        "5": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
                "seed": seed,
                "steps": FLUX_STEPS,
                "cfg": FLUX_CFG,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        # 6. VAE decode
        "6": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["5", 0], "vae": ["9", 0]},
        },
        # 7. 出力 PNG
        "7": {
            "class_type": "SaveImage",
            "inputs": {"images": ["6", 0], "filename_prefix": "fx_flux"},
        },
    }


def _wait_prompt(prompt_id: str, timeout_sec: int = 600) -> dict:
    """history API で生成完了を待つ。FLUX schnell 4step は M4 で概ね 1-3 分。"""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            hist = _http_get_json(f"/history/{prompt_id}")
        except Exception:
            hist = {}
        if hist and prompt_id in hist:
            return hist[prompt_id]
        time.sleep(2)
    raise TimeoutError(f"ComfyUI prompt {prompt_id} did not finish in {timeout_sec}s")


def _download_output(filename: str, subfolder: str, type_: str) -> bytes:
    q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": type_})
    with urllib.request.urlopen(f"{COMFY_URL}/view?{q}", timeout=120) as resp:
        return resp.read()


def _fit_to_canvas(img: Image.Image, w: int, h: int) -> Image.Image:
    """中央クロップで指定アスペクト比にぴったり合わせる。"""
    src_w, src_h = img.size
    if (src_w, src_h) == (w, h):
        return img
    target = w / h
    src = src_w / src_h
    if abs(src - target) < 0.001:
        return img.resize((w, h), Image.LANCZOS)
    if src > target:
        new_w = int(src_h * target)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    return img.resize((w, h), Image.LANCZOS)


def health_check() -> bool:
    try:
        _http_get_json("/system_stats")
        return True
    except Exception:
        return False


def generate_image(prompt: str, width: int = 720, height: int = 1280,
                   seed: Optional[int] = None, retries: int = 2) -> Image.Image:
    """FLUX schnell でローカル生成し、指定サイズの PIL.Image (RGB) を返す。

    生成寸法は 16 の倍数に丸めて FLUX に投げ、最後に厳密な width×height へ整形する。
    失敗時は RuntimeError を送出する (呼び出し側でフォールバック/通知)。
    """
    gen_w, gen_h = _round16(width), _round16(height)
    last_err = None
    for attempt in range(1, retries + 1):
        s = (int(time.time()) ^ os.getpid() ^ (attempt * 7919)) & 0x7FFFFFFF if seed is None else seed
        try:
            print(f"[comfy-flux] generating {gen_w}x{gen_h} attempt {attempt}/{retries} (seed={s})")
            workflow = _build_flux_workflow(prompt, gen_w, gen_h, s)
            submission = _http_post_json(
                "/prompt", {"prompt": workflow, "client_id": uuid.uuid4().hex}
            )
            prompt_id = submission["prompt_id"]
            result = _wait_prompt(prompt_id)
            files = (result.get("outputs", {}).get("7") or {}).get("images") or []
            if not files:
                raise RuntimeError(f"ComfyUI returned no image for {prompt_id}")
            first = files[0]
            raw = _download_output(first["filename"], first.get("subfolder", ""),
                                   first.get("type", "output"))
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img = _fit_to_canvas(img, width, height)
            print(f"[comfy-flux] OK ({img.size[0]}x{img.size[1]})")
            return img
        except Exception as e:
            last_err = repr(e)
            print(f"[comfy-flux] attempt {attempt} error: {e}")
            time.sleep(3)
    raise RuntimeError(f"comfy FLUX failed after {retries} retries: {last_err}")


if __name__ == "__main__":
    import sys
    if not health_check():
        print("ComfyUI not running on", COMFY_URL)
        sys.exit(2)
    p = sys.argv[1] if len(sys.argv) > 1 else (
        "warm cozy Japanese nursery room, soft morning light, watercolor illustration, "
        "no text, no watermark"
    )
    out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/comfy_flux_test.jpg"
    im = generate_image(p, 720, 1280)
    im.save(out, "JPEG", quality=92)
    print("saved:", out)
