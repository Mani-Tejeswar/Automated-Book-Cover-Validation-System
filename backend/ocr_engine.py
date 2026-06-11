"""
ocr_engine.py — EasyOCR wrapper for book cover text detection.

Why EasyOCR?
  - Works fully offline / on CPU (no API key needed)
  - Returns bounding boxes as 4-corner polygons (not just rectangles)
    which handles rotated/skewed text correctly
  - Confidence scores per detection (we use these to flag low-confidence text)
  - Supports English by default; can add more languages easily
"""

import easyocr
import numpy as np
from typing import List, Tuple, Dict, Any

# ── Module-level reader (initialized once, reused for all requests) ──────────
# Loading the EasyOCR model takes ~3-5 seconds on first call.
# By making it a module-level singleton, we load it once when the server
# starts, not on every API request.
_reader: easyocr.Reader = None


def get_reader() -> easyocr.Reader:
    """Return the EasyOCR reader, initializing it if not already done."""
    global _reader
    if _reader is None:
        print("[OCR] Loading EasyOCR model (first time — takes ~5 seconds)...")
        _reader = easyocr.Reader(
            ["en", "hi"],  # English + Hindi support
            gpu=False,     # CPU mode — works on any machine
            verbose=False, # Suppress EasyOCR's own logs
        )
        print("[OCR] EasyOCR model loaded and ready.")
    return _reader


def detect_text(img_array: np.ndarray) -> List[Dict[str, Any]]:
    """
    Run OCR on the cover image and return all detected text blocks.

    Args:
        img_array : numpy array (H, W, 3) in RGB format

    Returns:
        List of dicts, one per detected text block
    """
    reader = get_reader()

    # Run EasyOCR
    # paragraph=False → each word/phrase returned separately (better for
    #                   precise bounding box checks)
    raw_results = reader.readtext(img_array, paragraph=False)

    # raw_results format: [ (bbox, text, confidence), ... ]
    # bbox format: [[x1,y1], [x2,y2], [x3,y3], [x4,y4]] — 4 corners

    results = []
    for (bbox, text, confidence) in raw_results:
        # Extract coordinates from the 4-corner polygon
        xs = [pt[0] for pt in bbox]
        ys = [pt[1] for pt in bbox]

        results.append({
            "text"      : text.strip(),
            "confidence": round(float(confidence), 4),
            "bbox"      : bbox,          # original 4-corner polygon
            "xmin"      : float(min(xs)),
            "xmax"      : float(max(xs)),
            "ymin"      : float(min(ys)),
            "ymax"      : float(max(ys)),
        })

    return results


def filter_front_cover_text(
    ocr_results: List[Dict],
    fc_x_start: float,
) -> List[Dict]:
    """
    Keep only text blocks that are on the FRONT COVER section.

    The cover spread = [Back Cover | Spine | Front Cover]
    Front cover starts at fc_x_start and goes to the right edge (W).
    Text on the back cover or spine is irrelevant for our validation rules.

    Args:
        ocr_results : full list from detect_text()
        fc_x_start  : x-pixel where front cover begins

    Returns:
        Filtered list — only text blocks whose center x is on the front cover
    """
    front_cover_text = []
    for block in ocr_results:
        center_x = (block["xmin"] + block["xmax"]) / 2
        if center_x >= fc_x_start:
            front_cover_text.append(block)
    return front_cover_text
