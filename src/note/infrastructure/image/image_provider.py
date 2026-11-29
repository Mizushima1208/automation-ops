"""
FLUX 画像生成ユーティリティ (ローカル ComfyUI 版)
- ai_image.py (Pollinations版) と同じ generate()/generate_themed() シグネチャで差し替え可能
- 2026-07-05: fal.ai FLUX (クラウド・従量課金) から comfy_image (ローカル ComfyUI + FLUX schnell fp8)
  へ移行。fal 残高切れで生成が止まる問題を根絶するため。ComfyUI が 127.0.0.1:8188 で
  稼働している必要がある (呼び出し側スクリプトが起動を保証すること)。
- tier 引数は後方互換のため受け取るが、ローカルは schnell 固定 (無視)。
"""
import os
from PIL import Image

from comfy_image import generate_image, health_check

# 後方互換: 旧コードが参照する定数を残す (実際の分岐には使わない)
DEFAULT_TIER = os.environ.get("FLUX_TIER", "schnell")


def generate(prompt: str, width=1024, height=1024, seed=None, retries=3, tier=None):
    """
    ローカル ComfyUI + FLUX schnell で画像生成。
    tier は後方互換のため受け取るが無視 (ローカルは schnell 固定)。
    戻り値: PIL.Image (RGB) / 失敗時 None
    """
    if not health_check():
        print("[flux-local] ComfyUI not reachable at 127.0.0.1:8188, returning None")
        return None
    try:
        return generate_image(prompt, width=width, height=height, seed=seed,
                              retries=max(1, retries))
    except Exception as e:
        print(f"[flux-local] generation failed: {e}, returning None")
        return None
