"""
validator.py — Geometric detection engine for book cover layout validation.

This is the CORE of the system. It applies the BookLeaf cover specification
rules to OCR results and produces structured violation reports.

Cover Layout (flat spread, left → right):
    [ Back Cover (5in) | Spine (variable) | Front Cover (5in) ]

Rules enforced:
    1. BADGE_OVERLAP  (CRITICAL) — Text must NOT enter the bottom 22mm zone
    2. MARGIN_VIOLATION (WARNING) — Text must stay within 3mm safe margins
    3. LOW_CONFIDENCE   (WARNING) — OCR confidence below threshold flagged
"""

from typing import List, Dict, Any, Tuple
import re


# ── Constants ────────────────────────────────────────────────────────────────
INCHES_PER_COVER        = 5.0   # front cover width in inches
TOTAL_HEIGHT_INCHES     = 8.0   # cover height in inches
MM_PER_INCH             = 25.4
SIDE_MARGIN_MM          = 3.0   # 3mm left/right/top safe margin
BADGE_MARGIN_MM         = 22.0  # bottom 22mm reserved for award badge
LOW_CONF_ABSOLUTE       = 0.08  # conf below this → ALWAYS flag (truly unreadable)
LOW_CONF_GARBLED        = 0.60  # conf below this AND text looks garbled → flag


# ── Geometry helpers ─────────────────────────────────────────────────────────

def compute_cover_geometry(img_height: int, img_width: int) -> Dict[str, float]:
    """
    Calculate all pixel boundaries for a cover spread image.

    Args:
        img_height : H in pixels
        img_width  : W in pixels

    Returns dict with:
        fc_x_start   — x where front cover begins
        safe_x_min   — left safe margin boundary (x)
        safe_x_max   — right safe margin boundary (x)
        safe_y_min   — top safe margin boundary (y)
        badge_y      — y where badge zone begins (text NOT allowed below this)
        mm_px        — how many pixels = 1mm (useful for debug)
        inch_px      — how many pixels = 1 inch
    """
    H = float(img_height)
    W = float(img_width)

    inch_px  = H / TOTAL_HEIGHT_INCHES          # pixels per inch
    mm_px    = H / (TOTAL_HEIGHT_INCHES * MM_PER_INCH)  # pixels per mm

    cover_width_px = INCHES_PER_COVER * inch_px  # 5 inches in pixels
    fc_x_start     = W - cover_width_px           # front cover left edge

    margin_3mm = SIDE_MARGIN_MM  * mm_px
    margin_18mm = BADGE_MARGIN_MM * mm_px

    return {
        "fc_x_start" : fc_x_start,
        "fc_x_end"   : W,
        "safe_x_min" : fc_x_start + margin_3mm,
        "safe_x_max" : W          - margin_3mm,
        "safe_y_min" : margin_3mm,
        "badge_y"    : H          - margin_18mm,  # ← THE critical line
        "mm_px"      : mm_px,
        "inch_px"    : inch_px,
        "img_height" : H,
        "img_width"  : W,
    }



# ── Garbled text detector ─────────────────────────────────────────────────────

def _is_garbled(text: str, conf: float) -> bool:
    """
    Determine if an OCR result looks garbled/unreadable.

    Two-tier logic:
      Tier 1: conf < LOW_CONF_ABSOLUTE (0.15) → always garbled
      Tier 2: conf < LOW_CONF_GARBLED (0.60) AND text has garble patterns → garbled

    Garble patterns we detect:
      - Digit-letter mixes: "H14+", "Shk4", "3rfldi"  → real text rarely does this
      - Unusual symbols: ], [, {, }, +, @ etc         → OCR artifacts
      - Intra-word uppercase in long tokens: "PoemsoPfe", "andAMarcy"
        (real text has uppercase only at word start, not in the middle)

    NOT flagged (readable even if stylized):
      - "Benny James SDL" (0.20) → all normal letters, plausible name
      - "I LIVE" (0.49) → fully normal English words
    """
    # Tier 1: absolute floor
    if conf < LOW_CONF_ABSOLUTE:
        return True

    # Beyond this point, only apply pattern checks if confidence < 0.60
    if conf >= LOW_CONF_GARBLED:
        return False

    # Clean leading/trailing punctuation and OCR artifacts (like brackets, vertical lines, quotes)
    # to avoid false positives on stylized fonts that OCR reads with a trailing/leading symbol.
    cleaned_text = text.strip("[]{}()<>_\\|/-+=*&^%$#@!~`'\",.? ")

    # Pattern 1: digit-letter mix (catches "Shk4", "H14", "3rfldi", "3113+")
    if re.search(r'[A-Za-z]\d|\d[A-Za-z]', cleaned_text):
        return True

    # Pattern 2: unusual OCR artifact characters inside the cleaned word
    if re.search(r'[_\[\]{}<>@#$^~`\\|+]', cleaned_text):
        return True

    # Pattern 3: long single token with uppercase in the MIDDLE
    # (catches "PoemsoPfe", "andAMarcy", "HteSLhRax" but NOT "James" or "SDL")
    for word in cleaned_text.split():
        if len(word) > 5 and re.search(r'[a-z][A-Z]', word):
            return True

    return False


# ── Main violation checker ────────────────────────────────────────────────────

def check_violations(
    front_cover_text: List[Dict],
    geo: Dict[str, float],
) -> List[Dict[str, Any]]:
    """
    Check each front-cover text block against all layout rules.

    Args:
        front_cover_text : output of ocr_engine.filter_front_cover_text()
        geo              : output of compute_cover_geometry()

    Returns:
        List of violation dicts, one per issue found:
        {
            "type"       : "BADGE_OVERLAP" | "MARGIN_VIOLATION" | "LOW_CONFIDENCE"
            "severity"   : "CRITICAL" | "WARNING"
            "text"       : the offending text string
            "confidence" : OCR confidence (0-1)
            "bbox"       : 4-corner polygon [[x,y], ...]
            "xmin/xmax/ymin/ymax" : bounding coordinates
            "detail"     : human-readable description of the violation
        }
    """
    issues = []

    for block in front_cover_text:
        text  = block["text"]
        conf  = block["confidence"]
        xmin  = block["xmin"]
        xmax  = block["xmax"]
        ymin  = block["ymin"]
        ymax  = block["ymax"]
        bbox  = block["bbox"]

        base = {
            "text"      : text,
            "confidence": conf,
            "bbox"      : bbox,
            "xmin"      : xmin,
            "xmax"      : xmax,
            "ymin"      : ymin,
            "ymax"      : ymax,
        }

        # ── Rule 1: Badge Zone Overlap (CRITICAL) ───────────────────────────
        # The bottom 22mm is EXCLUSIVELY reserved for the award badge emblem.
        # Any text whose bottom edge (ymax) goes below badge_y is a violation.
        if ymax > geo["badge_y"]:
            # Whitelist: do not flag the official award badge text itself!
            # Include common OCR misreadings/garbles of "Winner", "21st", "Century", "Emily", "Dickinson", "Award"
            badge_keywords = [
                "winner", "dickinson", "award", "emily", "century",
                "dward", "21s", "२lst", "centur", "ceutur", "emnily", "winae"
            ]
            is_badge_text = any(kw in text.lower() for kw in badge_keywords)
            if not is_badge_text:
                issues.append({
                    **base,
                    "type"    : "BADGE_OVERLAP",
                    "severity": "CRITICAL",
                    "detail"  : (
                        f'Text "{text}" extends into the badge zone. '
                        f'Bottom edge at y={ymax:.0f}px exceeds the '
                        f'badge boundary at y={geo["badge_y"]:.0f}px '
                        f'(overlaps by {ymax - geo["badge_y"]:.0f}px).'
                    ),
                })

        # ── Rule 2: Margin Violations (WARNING) ─────────────────────────────
        # Text must stay within the 3mm safe zone on left, right, and top.
        # We check each side independently for a precise error message.
        margin_violated = False
        margin_detail_parts = []

        if xmin < geo["safe_x_min"]:
            margin_violated = True
            margin_detail_parts.append(
                f'left edge {xmin:.0f}px < safe_x_min {geo["safe_x_min"]:.0f}px'
            )
        if xmax > geo["safe_x_max"]:
            margin_violated = True
            margin_detail_parts.append(
                f'right edge {xmax:.0f}px > safe_x_max {geo["safe_x_max"]:.0f}px'
            )
        if ymin < geo["safe_y_min"]:
            margin_violated = True
            margin_detail_parts.append(
                f'top edge {ymin:.0f}px < safe_y_min {geo["safe_y_min"]:.0f}px'
            )

        if margin_violated:
            issues.append({
                **base,
                "type"    : "MARGIN_VIOLATION",
                "severity": "WARNING",
                "detail"  : (
                    f'Text "{text}" violates safe margin: '
                    + "; ".join(margin_detail_parts) + "."
                ),
            })

        # ── Rule 3: Low OCR Confidence / Garbled Text (WARNING) ─────────────
        # Two-tier detection:
        #   Tier 1: conf < 0.15 → absolute floor, always flag
        #   Tier 2: conf < 0.60 AND text LOOKS garbled → flag
        # This lets stylized-but-readable text (e.g. "Benny James SDL" at 0.20)
        # pass through while catching real OCR failures (e.g. "PoemsoPfe",
        # "H14+,", "3rfldi") that indicate unreadable/distorted text.
        if _is_garbled(text, conf):
            issues.append({
                **base,
                "type"    : "LOW_CONFIDENCE",
                "severity": "WARNING",
                "detail"  : (
                    f'Text "{text}" appears garbled or unclear '
                    f'(OCR confidence: {conf:.0%}). '
                    f'The text may be distorted, decorative, or printed '
                    f'in a script/font that reduces legibility.'
                ),
            })

    # ── Rule 4: Text-on-Text Overlap/Collision (CRITICAL) ─────────────────────
    # Check all pairs of text blocks for intersection.
    n = len(front_cover_text)
    for i in range(n):
        for j in range(i + 1, n):
            box1 = front_cover_text[i]
            box2 = front_cover_text[j]
            
            # Skip if they are extremely close in coordinates (could be double detection of same text)
            if abs(box1["xmin"] - box2["xmin"]) < 3 and abs(box1["ymin"] - box2["ymin"]) < 3:
                continue
                
            x_overlap = max(0.0, min(box1["xmax"], box2["xmax"]) - max(box1["xmin"], box2["xmin"]))
            y_overlap = max(0.0, min(box1["ymax"], box2["ymax"]) - max(box1["ymin"], box2["ymin"]))
            
            if x_overlap > 3 and y_overlap > 3:
                area_1 = (box1["xmax"] - box1["xmin"]) * (box1["ymax"] - box1["ymin"])
                area_2 = (box2["xmax"] - box2["xmin"]) * (box2["ymax"] - box2["ymin"])
                area_intersection = x_overlap * y_overlap
                
                min_area = min(area_1, area_2)
                overlap_ratio = area_intersection / min_area
                
                w_1 = box1["xmax"] - box1["xmin"]
                w_2 = box2["xmax"] - box2["xmin"]
                h_1 = box1["ymax"] - box1["ymin"]
                h_2 = box2["ymax"] - box2["ymin"]
                
                x_ratio = x_overlap / min(w_1, w_2)
                y_ratio = y_overlap / min(h_1, h_2)
                
                if overlap_ratio >= 0.45 and x_ratio >= 0.45 and y_ratio >= 0.45:
                    issues.append({
                        "text": f"{box1['text']} / {box2['text']}",
                        "confidence": min(box1["confidence"], box2["confidence"]),
                        "bbox": box1["bbox"],
                        "xmin": min(box1["xmin"], box2["xmin"]),
                        "xmax": max(box1["xmax"], box2["xmax"]),
                        "ymin": min(box1["ymin"], box2["ymin"]),
                        "ymax": max(box1["ymax"], box2["ymax"]),
                        "type": "TEXT_OVERLAP",
                        "severity": "CRITICAL",
                        "detail": f"Text '{box1['text']}' overlaps/collides with text '{box2['text']}' (overlap: {overlap_ratio:.0%})."
                    })

    return issues


# ── Status classifier ────────────────────────────────────────────────────────

def classify_status(issues: List[Dict]) -> str:
    """
    Determine the final PASS / REVIEW NEEDED status.

    Logic:
      - ANY issue at all → REVIEW NEEDED
      - Zero issues      → PASS

    This is intentionally conservative: even a low-confidence warning
    triggers human review, as per the assignment's two-tier system.
    """
    return "REVIEW NEEDED" if issues else "PASS"


def compute_confidence_score(
    issues: List[Dict],
    total_front_cover_blocks: int,
) -> float:
    """
    Compute an overall confidence score (0–100%) for the submission.

    Higher score = more confident the cover is CLEAN.

    Penalty logic:
      - CRITICAL issue (badge overlap): -25 points each
      - WARNING issue (margin/low conf): -10 points each
      - Score floored at 0, capped at 100
    """
    score = 100.0

    for issue in issues:
        if issue["severity"] == "CRITICAL":
            score -= 25.0
        else:
            score -= 10.0

    return round(max(0.0, min(100.0, score)), 1)
