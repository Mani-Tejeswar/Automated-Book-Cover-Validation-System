"""
annotator.py — Draw violation bounding boxes on cover images.

Produces an annotated PNG that shows exactly where each issue is,
color-coded by severity. This image URL goes into Airtable and
can be linked in the email for visual reference.

Color scheme:
  RED    (#FF4444) — CRITICAL issues (badge zone overlap)
  YELLOW (#FFB800) — WARNING issues  (margin violations, low confidence)
  GREEN  (#00CC66) — Badge zone boundary line (where the 22mm starts)
  BLUE   (#4488FF) — Safe area rectangle (3mm margins shown)
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from typing import List, Dict, Any
import os


# ── Drawing constants ────────────────────────────────────────────────────────
COLOR_CRITICAL  = (255, 68,  68)   # Red
COLOR_WARNING   = (255, 184,  0)   # Amber/Yellow
COLOR_BADGE_LINE= (0,  220, 100)   # Green
COLOR_SAFE_BOX  = (68, 136, 255)   # Blue
COLOR_LABEL_BG_CRITICAL = (200, 0, 0)
COLOR_LABEL_BG_WARNING  = (180, 130, 0)
LINE_WIDTH      = 3
LABEL_FONT_SIZE = 14


def annotate_cover(
    img_array: np.ndarray,
    issues: List[Dict[str, Any]],
    geo: Dict[str, float],
    isbn: str = "UNKNOWN",
    draw_boxes: bool = True,
) -> np.ndarray:
    """
    Draw colored annotations on the cover image.

    Args:
        img_array : original cover image as numpy array (H, W, 3)
        issues    : output of validator.check_violations() or vlm issues
        geo       : output of validator.compute_cover_geometry()
        isbn      : used in the status label overlay
        draw_boxes: whether to draw issue bounding boxes (disabled for VLM results)

    Returns:
        Annotated image as numpy array (H, W, 3)
    """
    # Work on a copy so we never mutate the original
    img_pil = Image.fromarray(img_array.astype("uint8"), "RGB")
    draw    = ImageDraw.Draw(img_pil, "RGBA")  # RGBA for alpha-blend fills

    H = img_array.shape[0]
    W = img_array.shape[1]

    # ── 1. Draw the safe area boundary (blue dashed rectangle) ───────────────
    # Shows the 3mm margins visually — helps human reviewer understand context
    _draw_dashed_rect(
        draw,
        x0=geo["safe_x_min"], y0=geo["safe_y_min"],
        x1=geo["safe_x_max"], y1=geo["badge_y"],
        color=COLOR_SAFE_BOX + (120,),  # semi-transparent
        width=2,
        dash_length=12,
    )

    # ── 2. Draw the badge zone boundary (solid green horizontal line) ─────────
    # The most important visual: the red line authors must not cross
    draw.line(
        [(geo["fc_x_start"], geo["badge_y"]), (W, geo["badge_y"])],
        fill=COLOR_BADGE_LINE + (230,),
        width=3,
    )
    # Semi-transparent red fill for the badge zone itself
    draw.rectangle(
        [(geo["fc_x_start"], geo["badge_y"]), (W, H)],
        fill=(255, 68, 68, 50),   # very transparent red
    )
    # Label the badge zone
    _draw_label(
        draw,
        text="BADGE ZONE (22mm — no other text allowed)",
        x=int(geo["fc_x_start"]) + 8,
        y=int(geo["badge_y"]) + 4,
        bg_color=(200, 0, 0, 180),
        text_color=(255, 255, 255),
        font_size=11,
    )

    # ── 3. Draw issue bounding boxes ──────────────────────────────────────────
    if draw_boxes:
        seen_types = {}  # track labels already drawn to avoid clutter

        for issue in issues:
            bbox = issue.get("bbox")
            if not bbox:
                continue
            severity = issue["severity"]
            itype    = issue["type"]

            color = COLOR_CRITICAL if severity == "CRITICAL" else COLOR_WARNING
            bg_color = COLOR_LABEL_BG_CRITICAL if severity == "CRITICAL" else COLOR_LABEL_BG_WARNING

            # Convert 4-corner polygon to flat list for PIL
            poly = [(int(pt[0]), int(pt[1])) for pt in bbox]

            # Draw filled polygon (semi-transparent)
            draw.polygon(poly, fill=color + (60,))

            # Draw polygon outline (solid)
            draw.polygon(poly, outline=color + (255,), width=LINE_WIDTH)

            # Draw label above the box
            label_map = {
                "BADGE_OVERLAP"    : "❌ BADGE OVERLAP",
                "MARGIN_VIOLATION" : "⚠ MARGIN",
                "LOW_CONFIDENCE"   : "⚠ LOW CONF",
                "TEXT_OVERLAP"     : "❌ TEXT OVERLAP",
            }
            label = label_map.get(itype, itype)
            label_x = int(min(pt[0] for pt in poly))
            label_y = max(0, int(min(pt[1] for pt in poly)) - 20)

            _draw_label(
                draw,
                text=label,
                x=label_x,
                y=label_y,
                bg_color=bg_color + (210,),
                text_color=(255, 255, 255),
                font_size=12,
            )

    # ── 4. Status banner at top ───────────────────────────────────────────────
    has_critical = any(i.get("severity") == "CRITICAL" for i in issues)
    status_text  = "REVIEW NEEDED" if issues else "PASS"
    banner_color = (200, 0, 0, 200) if has_critical else (0, 160, 80, 200) if not issues else (180, 130, 0, 200)

    draw.rectangle([(0, 0), (W, 28)], fill=banner_color)
    _draw_label(
        draw,
        text=f"  BookLeaf Validator  |  ISBN: {isbn}  |  Status: {status_text}  |  Issues: {len(issues)}",
        x=4, y=4,
        bg_color=None,
        text_color=(255, 255, 255),
        font_size=13,
    )

    return np.array(img_pil.convert("RGB"))


# ── Helpers ──────────────────────────────────────────────────────────────────

def _draw_dashed_rect(draw, x0, y0, x1, y1, color, width=2, dash_length=10):
    """Draw a dashed rectangle outline."""
    sides = [
        [(x0, y0), (x1, y0)],  # top
        [(x1, y0), (x1, y1)],  # right
        [(x1, y1), (x0, y1)],  # bottom
        [(x0, y1), (x0, y0)],  # left
    ]
    for (sx, sy), (ex, ey) in sides:
        _draw_dashed_line(draw, sx, sy, ex, ey, color, width, dash_length)


def _draw_dashed_line(draw, x0, y0, x1, y1, color, width, dash_length):
    """Draw a single dashed line between two points."""
    import math
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return
    dx = (x1 - x0) / length
    dy = (y1 - y0) / length
    pos = 0
    drawing = True
    while pos < length:
        end = min(pos + dash_length, length)
        if drawing:
            draw.line(
                [(x0 + dx * pos, y0 + dy * pos),
                 (x0 + dx * end, y0 + dy * end)],
                fill=color, width=width,
            )
        pos += dash_length
        drawing = not drawing


def _draw_label(draw, text, x, y, bg_color, text_color, font_size=12):
    """Draw a text label with optional background rectangle."""
    try:
        # Try to use a system font for cleaner text
        font = ImageFont.truetype("arial.ttf", font_size)
    except Exception:
        font = ImageFont.load_default()

    # Estimate text size
    bbox = draw.textbbox((x, y), text, font=font)
    tw = bbox[2] - bbox[0] + 6
    th = bbox[3] - bbox[1] + 4

    if bg_color is not None:
        draw.rectangle([(x - 2, y - 2), (x + tw, y + th)], fill=bg_color)

    draw.text((x + 1, y + 1), text, fill=text_color, font=font)


def save_annotated_image(
    img_array: np.ndarray,
    isbn: str,
    output_dir: str = "static/annotated",
) -> str:
    """
    Save the annotated image to disk and return its relative URL path.

    Args:
        img_array  : annotated image numpy array
        isbn       : used as part of the filename
        output_dir : directory to save into (relative to backend/)

    Returns:
        URL path string: e.g. "/static/annotated/9789373145068_annotated.png"
    """
    os.makedirs(output_dir, exist_ok=True)
    filename = f"{isbn}_annotated.png"
    filepath = os.path.join(output_dir, filename)

    img_pil = Image.fromarray(img_array.astype("uint8"), "RGB")
    img_pil.save(filepath, "PNG")

    # Return the URL path that FastAPI /static/ will serve
    return f"/static/annotated/{filename}"
