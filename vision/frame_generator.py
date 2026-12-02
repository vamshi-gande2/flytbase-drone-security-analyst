"""Synthetic surveillance frame renderer for visualization and optional BLIP testing."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageDraw

from config import GENERATED_FRAMES_DIR


def render_synthetic_frame(
    frame_id: str,
    timestamp: str,
    location: str,
    description: str,
    objects_detected: List[str],
    object_category: str = "none",
    object_attributes: Optional[Dict[str, Any]] = None,
    output_dir: Optional[Path] = None,
    is_night: Optional[bool] = None,
) -> str:
    """Render a clean annotated 640x360 surveillance PNG frame and return its file path."""
    target_dir = output_dir or GENERATED_FRAMES_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / f"{frame_id}.png"

    attrs = object_attributes or {}
    if is_night is None:
        hour_str = timestamp[11:13] if len(timestamp) >= 13 else "12"
        try:
            hour = int(hour_str)
            is_night = hour >= 22 or hour < 5
        except ValueError:
            is_night = False

    bg_color = (16, 24, 38) if is_night else (42, 62, 82)
    ground_color = (24, 34, 48) if is_night else (68, 84, 96)
    img = Image.new("RGB", (640, 360), bg_color)
    draw = ImageDraw.Draw(img)

    # Horizon & ground plane
    draw.rectangle([(0, 150), (640, 360)], fill=ground_color)
    draw.line([(0, 150), (640, 150)], fill=(90, 115, 140), width=2)

    # Simulated property structures (gate / warehouse silhouette)
    if "gate" in location.lower():
        draw.rectangle([(60, 110), (140, 185)], fill=(110, 120, 130))
        draw.line([(140, 145), (320, 145)], fill=(235, 90, 60), width=5)
    elif "warehouse" in location.lower() or "restricted" in location.lower():
        draw.rectangle([(370, 75), (600, 195)], fill=(70, 82, 98), outline=(140, 160, 180), width=2)
        draw.rectangle([(440, 125), (520, 195)], fill=(45, 55, 68))

    # Draw simulated vehicle or person bounding box
    if object_category == "vehicle":
        color_name = str(attrs.get("color", "blue")).lower()
        fill_rgb = {
            "blue": (45, 115, 225),
            "red": (205, 65, 65),
            "white": (225, 230, 235),
            "black": (35, 40, 48),
            "silver": (165, 175, 185),
        }.get(color_name, (60, 130, 210))
        # Truck/vehicle body
        draw.rectangle([(185, 210), (370, 265)], fill=fill_rgb, outline=(255, 255, 255), width=2)
        draw.rectangle([(215, 182), (315, 212)], fill=fill_rgb, outline=(255, 255, 255), width=2)
        draw.ellipse([(205, 255), (242, 292)], fill=(20, 20, 20), outline=(180, 180, 180), width=2)
        draw.ellipse([(318, 255), (355, 292)], fill=(20, 20, 20), outline=(180, 180, 180), width=2)
        # Detection bounding box
        draw.rectangle([(175, 172), (380, 298)], outline=(0, 230, 140), width=2)
        draw.text((178, 156), f"DETECTED: {' '.join(objects_detected[:2])}", fill=(0, 230, 140))

    elif object_category == "person":
        # Stylized person figure
        draw.ellipse([(292, 175), (320, 203)], fill=(235, 205, 175))
        draw.rectangle([(294, 205), (318, 255)], fill=(230, 130, 50))
        draw.line([(300, 255), (294, 295)], fill=(200, 200, 220), width=5)
        draw.line([(312, 255), (318, 295)], fill=(200, 200, 220), width=5)
        box_color = (255, 80, 80) if "restricted" in location.lower() or is_night else (255, 195, 60)
        draw.rectangle([(280, 165), (332, 302)], outline=box_color, width=2)
        draw.text((280, 149), "PERSON DETECTED", fill=box_color)

    # HUD Header & Footer
    draw.rectangle([(0, 0), (640, 34)], fill=(10, 14, 22))
    draw.text((12, 10), f"FLYTBASE DRONE CAM | {frame_id} | {location} | {timestamp}", fill=(210, 235, 255))
    draw.text((495, 10), "SIMULATED FEED", fill=(255, 190, 70))

    draw.rectangle([(0, 324), (640, 360)], fill=(10, 14, 22))
    short_desc = description[:82] + ("..." if len(description) > 82 else "")
    draw.text((12, 336), short_desc, fill=(220, 230, 240))

    img.save(out_path, format="PNG")
    return str(out_path)
