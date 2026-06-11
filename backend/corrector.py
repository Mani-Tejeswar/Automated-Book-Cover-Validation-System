"""
corrector.py — Generate human-readable correction instructions from detected issues.

The output of this module goes into:
  1. The Airtable record  (Correction Instructions field)
  2. The email body       (Step-by-step fix guide for the author)

Design goal: Instructions must be specific enough that a non-technical author
can understand exactly what to fix and where, without needing to look at code.
"""

from typing import List, Dict, Any


def generate_correction_instructions(
    issues: List[Dict[str, Any]],
    geo: Dict[str, float],
) -> str:
    """
    Convert a list of violation dicts into numbered, plain-English instructions.

    Args:
        issues : output of validator.check_violations()
        geo    : output of validator.compute_cover_geometry()
                 (used to give precise mm measurements in the instructions)

    Returns:
        Multi-line string with numbered correction steps.
        Returns empty string if no issues (PASS case).
    """
    if not issues:
        return ""

    steps = []
    step_num = 1

    # Group by type so CRITICAL issues always come first
    criticals = [i for i in issues if i["severity"] == "CRITICAL"]
    warnings  = [i for i in issues if i["severity"] == "WARNING"]

    # ── CRITICAL: Badge Overlap & Text Overlap ────────────────────────────────
    for issue in criticals:
        if issue["type"] == "BADGE_OVERLAP":
            overlap_px  = issue["ymax"] - geo["badge_y"]
            overlap_mm  = overlap_px / geo["mm_px"]
            steps.append(
                f"Step {step_num} [CRITICAL — Badge Zone Overlap]: "
                f"The text \"{issue['text']}\" is overlapping with the "
                f"\"Winner of the 21st Century Emily Dickinson Award\" badge area "
                f"at the bottom of the front cover. "
                f"It extends {overlap_mm:.1f}mm too far down. "
                f"Please move this text upward by at least {overlap_mm:.1f}mm "
                f"(or {overlap_px:.0f} pixels) to clear the bottom 22mm badge zone. "
                f"The award badge must have the bottom 22mm of the front cover "
                f"completely free of any other text or design elements."
            )
            step_num += 1
        elif issue["type"] == "TEXT_OVERLAP":
            parts = issue['text'].split(' / ')
            text1 = parts[0] if len(parts) > 0 else ""
            text2 = parts[1] if len(parts) > 1 else ""
            steps.append(
                f"Step {step_num} [CRITICAL — Text Overlap]: "
                f"The text \"{text1}\" is overlapping with \"{text2}\" on the front cover. "
                f"Please adjust the positioning, font size, or line spacing of these text elements "
                f"so they do not collide, overlap, or become unreadable."
            )
            step_num += 1

    # ── WARNING: Margin Violations ────────────────────────────────────────────
    margin_issues = [i for i in warnings if i["type"] == "MARGIN_VIOLATION"]
    for issue in margin_issues:
        # Work out which margins are violated for the specific message
        violations = []
        if issue["xmin"] < geo["safe_x_min"]:
            excess_px = geo["safe_x_min"] - issue["xmin"]
            violations.append(f"left margin by {excess_px / geo['mm_px']:.1f}mm")
        if issue["xmax"] > geo["safe_x_max"]:
            excess_px = issue["xmax"] - geo["safe_x_max"]
            violations.append(f"right margin by {excess_px / geo['mm_px']:.1f}mm")
        if issue["ymin"] < geo["safe_y_min"]:
            excess_px = geo["safe_y_min"] - issue["ymin"]
            violations.append(f"top margin by {excess_px / geo['mm_px']:.1f}mm")

        steps.append(
            f"Step {step_num} [WARNING — Margin Violation]: "
            f"The text \"{issue['text']}\" is outside the required 3mm safe margins. "
            f"It exceeds the {' and '.join(violations)}. "
            f"Please move this text inward so that all text stays at least 3mm "
            f"away from the edges of the front cover on all sides."
        )
        step_num += 1

    # ── WARNING: Low OCR Confidence ───────────────────────────────────────────
    conf_issues = [i for i in warnings if i["type"] == "LOW_CONFIDENCE"]
    if conf_issues:
        texts = ", ".join(f'"{i["text"]}"' for i in conf_issues)
        steps.append(
            f"Step {step_num} [WARNING — Legibility Check]: "
            f"Our system had difficulty reading the following text clearly: {texts}. "
            f"This may indicate the text is too small, uses a very decorative font, "
            f"has low contrast against the background, or contains non-Latin characters. "
            f"Please ensure all text on the front cover is clearly legible. "
            f"If the text is intentional artistic styling, a human reviewer will "
            f"verify it manually."
        )
        step_num += 1

    # ── General reminder ──────────────────────────────────────────────────────
    steps.append(
        f"Step {step_num} [RESUBMISSION]: "
        f"After making the above corrections, please re-upload your cover file "
        f"to the same Google Drive folder using the same filename format "
        f"(ISBN_title.pdf or ISBN_title.png). "
        f"The system will automatically re-validate your submission."
    )

    return "\n\n".join(steps)


def generate_email_body(
    author_name: str,
    isbn: str,
    status: str,
    confidence_score: float,
    issues: List[Dict[str, Any]],
    correction_instructions: str,
    detection_timestamp: str,
) -> str:
    """
    Build the complete email body for author notification.

    Args:
        author_name            : e.g. "Benny James SDB"
        isbn                   : e.g. "9789898652364"
        status                 : "PASS" or "REVIEW NEEDED"
        confidence_score       : 0–100 float
        issues                 : list of violation dicts
        correction_instructions: output of generate_correction_instructions()
        detection_timestamp    : ISO format string

    Returns:
        Complete email body as a plain-text string.
    """

    if status == "PASS":
        return f"""Dear {author_name},

Great news! We have completed our automated review of your book cover submission (ISBN: {isbn}), and it has PASSED all validation checks.

✅ Badge placement zone: Clear
✅ Safe margin compliance: Verified
✅ Text legibility: Confirmed
✅ Overall confidence score: {confidence_score:.0f}%

Your cover has been approved and is now queued for the next stage of the production process. You will receive a separate notification when your book goes to print.

Review completed: {detection_timestamp}

If you have any questions about the production timeline, please contact us at:
📧 support@bookleaf.com

Thank you for publishing with BookLeaf!

Warm regards,
BookLeaf Publishing Team
India | USA | UK
"""

    # Build issue summary lines for REVIEW NEEDED email
    issue_lines = []
    for iss in issues:
        severity = iss.get("severity", "WARNING")
        if severity == "CRITICAL":
            icon = "❌"
            label = "CRITICAL"
        else:
            icon = "⚠️"
            label = "WARNING"
        
        itype = iss.get("type", "GENERAL").replace('_', ' ').title()
        text_val = iss.get("text") or iss.get("detail") or "Layout violation"
        issue_lines.append(f"  {icon} [{label}] {itype}: {text_val}")

    issue_summary = "\n".join(issue_lines) if issue_lines else "  (See correction instructions below)"

    return f"""Dear {author_name},

Thank you for submitting your book cover for ISBN: {isbn}.

After our automated review, your cover requires the following corrections before it can proceed to production:

ISSUES DETECTED:
{issue_summary}

Confidence Score: {confidence_score:.0f}%
Review completed: {detection_timestamp}

─────────────────────────────────────────
CORRECTION INSTRUCTIONS
─────────────────────────────────────────

{correction_instructions}

─────────────────────────────────────────

RESUBMISSION DEADLINE:
Please make the required corrections and resubmit within 48 hours to avoid delays in your production schedule.

NEED HELP?
If you are unsure how to make these corrections, or if you believe this assessment is incorrect, please contact us:

📧 Email  : support@bookleaf.com
📞 Phone  : +1-800-BOOKLEAF (Mon–Fri, 9am–6pm IST)
🌐 Portal : https://portal.bookleaf.com

We are here to help you get your book to print as quickly as possible.

Warm regards,
BookLeaf Publishing Team
India | USA | UK
"""


def parse_isbn_from_filename(filename: str) -> str:
    """
    Extract ISBN from filename following the convention: ISBN_title.ext
    e.g. "9789898652364_EchoesAlongTheWay.pdf" → "9789898652364"

    Falls back to "UNKNOWN" if parsing fails.
    """
    try:
        base = filename.rsplit(".", 1)[0]   # remove extension
        isbn = base.split("_")[0]           # take part before first underscore
        # Basic validation: ISBN-13 is 13 digits, ISBN-10 is 10 digits
        if isbn.isdigit() and len(isbn) in (10, 13):
            return isbn
        return isbn  # return anyway even if not standard length
    except Exception:
        return "UNKNOWN"
