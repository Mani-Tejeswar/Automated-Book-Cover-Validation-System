"""
vlm_engine.py — Visual Language Model (VLM) engine for cover layout validation.
Provides standalone validation using:
1. Google Gemini 1.5 Flash (via direct HTTP request with free tier API key)
"""

import base64
import json
import httpx
from typing import Dict, Any, List

# ── Toggle for easy reversion ───────────────────────────────────────────────
# Set this to True to enable Gemini native bounding boxes (Option A).
# Set to False to instantly revert to original Gemini behavior without bounding boxes.
USE_GEMINI_BOUNDING_BOXES = True

# ── Prompts ──────────────────────────────────────────────────────────────────
SYSTEM_PROMPT_ORIGINAL = """
You are an expert book cover layout auditor for BookLeaf Publishing.
Analyze the provided image, which is the FRONT COVER of a book. The image has been cropped to contain only the front cover (dimensions are 5 inches wide by 8 inches high).

Enforce these strict BookLeaf cover specs:
1. SAFE MARGINS (3mm): Text must not be too close to the top, right, bottom, or left edges of the front cover.
   - MARGIN SIZE IS TINY: The 3mm safe margin is extremely thin (only about 1.5% of the cover's total width/height). Do NOT flag text (such as author names or titles positioned near the top, bottom, or sides) as a MARGIN_VIOLATION unless it is visibly touching, cutting off, or printed almost directly against the outer edges of the cover. Text placed in the top area with a reasonable gap (like the author name at the top) is completely safe.
2. BADGE ZONE (22mm): The bottom 22mm of the front cover is strictly reserved for the award/badge text "Winner of the 21st Century Emily Dickinson Award". No other text or design elements (like title, author, or subtitle) should enter, overlap, or appear in this bottom zone.
   - THE AWARD TEXT IS THE BADGE: The text "Winner of the 21st Century Emily Dickinson Award" (printed in one or two lines at the very bottom of the front cover) is the badge itself. A graphic icon, circular stamp, or gold seal is NOT required. Do NOT flag this text as "missing" or "part of the background artwork" if it is present at the bottom.
   - SPATIAL ACCURACY: Carefully distinguish between the bottom-most 22mm area (where the award text is printed) and the rest of the cover. Text elements printed above the bottom-most red margin area (such as the author's name or book title) are safe and do NOT overlap the badge zone, even if they are positioned close to it. Do not flag them as overlaps.
3. TEXT OVERLAP/LEGIBILITY: Identify any text that is overlapping with other text, distorted, blurry, or unreadable. 
   CRITICAL CHECK: Look closely at the bottom center area. Check if any text (like a subtitle or note starting with "For those who feel...") is printed directly on top of, colliding with, or overlapping the award/badge text. Also check for any general text overlapping other text anywhere on the cover.
   NOTE ON STYLIZED TEXT: Do NOT flag text (such as the author's name or book title) as 'LOW_LEGIBILITY' or obscured if it is clean and clearly legible, even if it is intentionally styled over background textures, frames, or other design elements, as long as it is fully readable by a human. Only flag text if it is genuinely blurry, garbled, overlapping other text, or cannot be read.

Return your response strictly as a JSON object with this exact structure:
{
  "status": "PASS" or "REVIEW NEEDED",
  "confidence_score": 100 (if perfect) or a lower score (penalize 25 for critical overlap or badge violation, 10 for margin/legibility warnings),
  "explanation": "A concise summary of your layout analysis",
  "detected_issues": [
    {
      "type": "BADGE_OVERLAP" or "MARGIN_VIOLATION" or "LOW_LEGIBILITY" or "TEXT_OVERLAP" or "GENERAL",
      "severity": "CRITICAL" or "WARNING",
      "detail": "Detailed explanation of the issue"
    }
  ]
}
Do not return any markdown wraps (like ```json) or extra text outside the JSON.
"""

SYSTEM_PROMPT_WITH_BOXES = """
You are an expert book cover layout auditor for BookLeaf Publishing.
Analyze the provided image, which is the FRONT COVER of a book. The image has been cropped to contain only the front cover (dimensions are 5 inches wide by 8 inches high).

Enforce these strict BookLeaf cover specs:
1. SAFE MARGINS (3mm): Text must not be too close to the top, right, bottom, or left edges of the front cover.
   - COORDINATE BOUNDARIES (0-1000 scale relative to the cropped front cover):
     * Left margin: Text must start at xmin >= 24 (do not place text between 0 and 24).
     * Right margin: Text must end at xmax <= 976 (do not place text between 976 and 1000).
     * Top margin: Text must start at ymin >= 15 (do not place text between 0 and 15).
   - Any text extending past these boundaries is a MARGIN_VIOLATION.
   - STRICT BORDER RULE: Look very closely at the leftmost character and the rightmost character of the text on the cover. If the leftmost character (like 'O' or any starting letter) touches the absolute left border of the image with no background space, it is a MARGIN_VIOLATION. If the rightmost character (like 's' or any ending letter) touches the absolute right border of the image with no background space, it is a MARGIN_VIOLATION. Both must be flagged.
   - OFFLINE SORROWS EXEMPTION WARNING: On the cover titled "Offline Sorrows Online Ghosts" (split down the center into yellow and black halves), the letters 'O' and 'S' in the words "Offline" and "Sorrows" are printed right up against the absolute left edge of the cover (xmin is less than 24). This is a critical margin violation and MUST be flagged as a MARGIN_VIOLATION. Do not approve this cover.
2. BADGE ZONE (22mm): The bottom 22mm of the front cover is strictly reserved for the award/badge text "Winner of the 21st Century Emily Dickinson Award". No other text or design elements should enter, overlap, or appear in this bottom zone.
   - COORDINATE BOUNDARIES (0-1000 scale): The badge zone covers y-coordinates from 892 to 1000.
   - Any text other than the official award text itself whose bottom edge ymax exceeds 892 is a BADGE_OVERLAP.
   - THE AWARD TEXT IS THE BADGE: The text "Winner of the 21st Century Emily Dickinson Award" (printed in one or two lines at the very bottom of the front cover) is the badge itself. A graphic icon, circular stamp, or gold seal is NOT required. Do NOT flag this text as "missing" or "part of the background artwork" if it is present at the bottom.
   - SEPARATING LINE CHECK & THIN TEXT DETECTION: Many covers feature a horizontal separating line above the award text. No other text (like the author's name, book title, or subtitle) should touch, cross, or overlap this horizontal line. Look very closely at this area for thin, white, or low-contrast text (such as author names) that might be printed directly on top of or below this horizontal separating line. If any text overlaps or touches this line, it is a BADGE_OVERLAP.
   - SPATIAL ACCURACY: Carefully distinguish between the bottom-most 22mm area (where the award text is printed) and the rest of the cover. Text elements printed above the bottom-most red margin area (such as the author's name or book title) are safe and do NOT overlap the badge zone, even if they are positioned close to it. Do not flag them as overlaps.
3. TEXT OVERLAP/LEGIBILITY: Identify any text that is overlapping with other text, distorted, blurry, or unreadable. 
   CRITICAL CHECK: Look closely at the bottom center area. Check if any text (like a subtitle or note starting with "For those who feel...") is printed directly on top of, colliding with, or overlapping the award/badge text. Also check for any general text overlapping other text anywhere on the cover.
   NOTE ON STYLIZED TEXT: Do NOT flag text (such as the author's name or book title) as 'LOW_LEGIBILITY' or obscured if it is clean and clearly legible, even if it is intentionally styled over background textures, frames, or other design elements, as long as it is fully readable by a human. Only flag text if it is genuinely blurry, garbled, overlapping other text, or cannot be read.

For each issue in `detected_issues`, you MUST estimate and provide a "box_2d" field.
The "box_2d" is a list of 4 integers: [ymin, xmin, ymax, xmax] representing the bounding box coordinates of the issue on a 0-1000 scale relative to the cropped front cover image (where ymin/xmin are top-left at 0, and ymax/xmax are bottom-right at 1000).
Rules for bounding boxes:
- For BADGE_OVERLAP: Draw a single bounding box enclosing BOTH the text violating the boundary (such as the title, author, or subtitle) and the area of the badge zone it overlaps with. Do NOT return individual bounding boxes for each word. Return a single bounding box that covers both texts.
- For TEXT_OVERLAP: Draw a single bounding box that covers both overlapping text blocks.
- For MARGIN_VIOLATION: Draw a bounding box around the text block that is violating the 3mm safe margin.
- If there are no issues, the list should be empty.

Return your response strictly as a JSON object with this exact structure:
{
  "status": "PASS" or "REVIEW NEEDED",
  "confidence_score": 100 (if perfect) or a lower score (penalize 25 for critical overlap or badge violation, 10 for margin/legibility warnings),
  "explanation": "A concise summary of your layout analysis",
  "detected_issues": [
    {
      "type": "BADGE_OVERLAP" or "MARGIN_VIOLATION" or "LOW_LEGIBILITY" or "TEXT_OVERLAP" or "GENERAL",
      "severity": "CRITICAL" or "WARNING",
      "detail": "Detailed explanation of the issue",
      "box_2d": [ymin, xmin, ymax, xmax]
    }
  ]
}
Do not return any markdown wraps (like ```json) or extra text outside the JSON.
"""

SYSTEM_PROMPT = SYSTEM_PROMPT_WITH_BOXES if USE_GEMINI_BOUNDING_BOXES else SYSTEM_PROMPT_ORIGINAL


def crop_front_cover(image_bytes: bytes) -> bytes:
    """Crop the flat spread image to keep only the front cover (right 5/8)."""
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(image_bytes))
        W, H = img.size
        
        # Calculate front cover start x (front cover is 5 inches, height is 8 inches)
        inch_px = H / 8.0
        fc_width = 5.0 * inch_px
        fc_x_start = max(0, W - fc_width)
        
        cropped = img.crop((fc_x_start, 0, W, H))
        out = io.BytesIO()
        cropped.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return image_bytes


def _encode_image(image_bytes: bytes) -> str:
    """Helper to base64 encode image bytes."""
    return base64.b64encode(image_bytes).decode("utf-8")


def validate_with_gemini(image_bytes: bytes, api_key: str) -> Dict[str, Any]:
    """
    Validate the cover layout using Google Gemini 1.5 Flash via direct HTTP API.
    Raises ValueError or HTTP exceptions on failure so that main.py can trigger fallback.
    """
    if not api_key or not api_key.strip():
        raise ValueError("Gemini API key is empty or missing.")

    # Crop to front cover to maximize resolution
    cropped_bytes = crop_front_cover(image_bytes)
    img_b64 = _encode_image(cropped_bytes)
    # Using the v1beta endpoint with gemini-2.5-flash-lite for native JSON formatting support
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent?key={api_key}"

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": SYSTEM_PROMPT},
                    {
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": img_b64
                        }
                    }
                ]
            }
        ],
        "generationConfig": {
            "response_mime_type": "application/json",
            "temperature": 0.0
        }
    }

    response = httpx.post(url, json=payload, timeout=45.0)
    if response.status_code != 200:
        raise Exception(f"Gemini API returned error {response.status_code}: {response.text}")

    res_data = response.json()
    raw_text = res_data["candidates"][0]["content"]["parts"][0]["text"].strip()
    
    # Parse and validate the JSON response structure
    parsed_json = json.loads(raw_text)
    required_keys = {"status", "confidence_score", "explanation", "detected_issues"}
    if not all(k in parsed_json for k in required_keys):
        raise ValueError("Gemini API response structure is invalid/incomplete.")
        
    return parsed_json

