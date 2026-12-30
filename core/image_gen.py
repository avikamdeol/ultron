"""
U.L.T.R.O.N. High-Quality AI Image Generator
- Groq Prompt Enhancer (expands short requests into rich cinema-grade prompts)
- High-res Pollinations Flux / Flux-Realism rendering (1024+ native)
- Saves locally to ~/.ultron/generated/ with gallery & variation support
"""
import datetime
import random
import re
import urllib.parse

import requests

from config import GENERATED_DIR, ensure_config_dir, get_groq_api_key

STYLE_PRESETS = {
    "photorealistic": (
        "award-winning photorealistic photograph, shot on Sony A7R V 85mm f/1.4 lens, "
        "natural volumetric lighting, crisp micro-textures, subtle film grain, true-to-life color grading, sharp focus"
    ),
    "scifi": (
        "Hollywood blockbuster sci-fi CGI keyframe, Unreal Engine 5 path-traced render, "
        "brushed metallic micro-scratches, dramatic volumetric god-rays, rich atmospheric depth, ultra-sharp"
    ),
    "cyberpunk": (
        "cinematic cyberpunk night scene, rain-slicked reflections, moody anamorphic lens flares, "
        "vivid neon contrast, blade runner cinematography, ultra-detailed textures"
    ),
    "cinematic": (
        "35mm IMAX cinema film still, Arri Alexa color science, dramatic chiaroscuro lighting, "
        "shallow depth of field, atmospheric haze, hyper-detailed"
    ),
    "anime": (
        "feature-film anime key visual, makoto shinkai lighting, crisp detailed linework, "
        "luminous atmospheric clouds, vivid painterly colors, masterwork composition"
    ),
    "minimal": (
        "refined luxury industrial design studio render, soft diffused rim lighting, "
        "clean dark seamless backdrop, razor-sharp geometric perfection, ultra-clean"
    ),
    "none": "",
}

QUALITY_MODELS = {
    "ultra": ("flux-realism", "flux"),
    "flux": ("flux", "flux-realism"),
    "fast": ("turbo", "flux"),
}


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return (s[:38] or "ultron_render")


def enhance_image_prompt(raw_prompt: str, style: str = "photorealistic") -> str:
    """Use Groq to expand a short prompt into a vivid, high-detail image generation prompt."""
    key = get_groq_api_key()
    if not key:
        return raw_prompt
    try:
        sys_msg = (
            "You are a master visual prompt engineer for Flux photorealistic image generation. "
            "Expand the user's idea into ONE single vivid, concrete, visually breathtaking English prompt "
            "(max 55 words). Describe the subject, materials/textures, lighting direction, camera angle, lens, "
            "color palette, atmosphere, and background. Do NOT include quality buzzwords like '8k', 'best quality', "
            "'masterpiece', quotes, labels, or explanations. Output ONLY the enhanced prompt."
        )
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "openai/gpt-oss-20b",
                "messages": [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": f"Idea: {raw_prompt}\nTarget style: {style}"},
                ],
                "temperature": 0.72,
                "max_tokens": 520,
                "reasoning_effort": "low",
            },
            timeout=15,
        )
        if resp.status_code == 200:
            content = ((resp.json().get("choices") or [{}])[0].get("message") or {}).get("content", "")
            cleaned = re.sub(r"<think>[\s\S]*?</think>", "", content).strip().strip('"').strip("'")
            if len(cleaned) >= 12:
                return cleaned
    except Exception:
        pass
    return raw_prompt


def generate_ai_image(
    prompt: str,
    style: str = "photorealistic",
    width: int = 1024,
    height: int = 1024,
    quality: str = "ultra",
    enhance: bool = True,
    seed: int = None,
) -> dict:
    """
    Generate a high-resolution, Groq-enhanced AI image via Pollinations Flux/Flux-Realism.
    Saves cleanly to ~/.ultron/generated/ and returns rich metadata.
    """
    ensure_config_dir()
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return {"error": "Image prompt cannot be empty."}

    width = max(512, min(1440, int(width)))
    height = max(512, min(1440, int(height)))
    chosen_seed = int(seed) if seed is not None else random.randint(1, 9999999)

    style_key = (style or "photorealistic").lower().strip()
    style_suffix = STYLE_PRESETS.get(style_key, STYLE_PRESETS["photorealistic"])

    enhanced_prompt = enhance_image_prompt(clean_prompt, style_key) if enhance else clean_prompt
    full_prompt = f"{enhanced_prompt}, {style_suffix}" if style_suffix else enhanced_prompt

    encoded = urllib.parse.quote(full_prompt)
    models = QUALITY_MODELS.get((quality or "ultra").lower(), QUALITY_MODELS["ultra"])

    # Try preferred high-quality models with fallback chain
    candidates = [
        (m, f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true&enhance=true&seed={chosen_seed}&model={m}")
        for m in models
    ]
    candidates.append(
        ("default", f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true&seed={chosen_seed}")
    )

    headers = {"User-Agent": "Mozilla/5.0 (Ultron-AI-Desktop-Studio)"}
    last_err = ""
    for model_used, url in candidates:
        try:
            resp = requests.get(url, headers=headers, timeout=65)
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if resp.status_code == 200 and ctype.startswith("image/") and len(resp.content) > 6000:
                ext = ".png" if "png" in ctype else (".webp" if "webp" in ctype else ".jpg")
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                fname = f"{stamp}_{_slugify(clean_prompt)}{ext}"
                out_path = GENERATED_DIR / fname
                out_path.write_bytes(resp.content)
                return {
                    "success": True,
                    "prompt": clean_prompt,
                    "enhanced_prompt": enhanced_prompt,
                    "model_used": model_used,
                    "style": style_key,
                    "quality": quality,
                    "width": width,
                    "height": height,
                    "seed": chosen_seed,
                    "filename": fname,
                    "path": str(out_path),
                    "bytes": len(resp.content),
                    "preview_url": f"/api/generated?file={fname}",
                }
            last_err = f"{model_used}: HTTP {resp.status_code} ({ctype}, {len(resp.content)}B)"
        except Exception as e:
            last_err = f"{model_used}: {e}"

    return {"error": f"Image generation failed: {last_err}"}


def list_generated_images(limit: int = 24) -> list:
    ensure_config_dir()
    items = []
    files = sorted(
        [p for p in GENERATED_DIR.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for p in files[:limit]:
        items.append({
            "filename": p.name,
            "preview_url": f"/api/generated?file={p.name}",
            "path": str(p),
            "bytes": p.stat().st_size,
            "created": datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%b %d · %H:%M"),
        })
    return items
