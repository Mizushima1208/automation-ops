"""Local background image adapter: ComfyUI + FLUX.1 Schnell."""
from comfy_image import generate_image, health_check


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
