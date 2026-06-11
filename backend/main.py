"""
BookLeaf Cover Validation — FastAPI Backend
Main application entry point.
"""

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
import uvicorn
from datetime import datetime, timezone
from typing import Optional
import traceback
import numpy as np
import os

# Load dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # Manual fallback parser for .env if python-dotenv is not installed
    env_path = os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(env_path):
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    if "=" in line:
                        key, val = line.split("=", 1)
                        os.environ[key.strip()] = val.strip()

def _to_python(obj):

    """Recursively convert numpy types to native Python for JSON serialization."""
    if isinstance(obj, dict):
        return {k: _to_python(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_python(v) for v in obj]
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj

# ── Our pipeline modules ────────────────────────────────────────────────────
from pdf_converter import load_cover_image
from ocr_engine import detect_text, filter_front_cover_text
from validator import (
    compute_cover_geometry,
    check_violations,
    classify_status,
    compute_confidence_score,
)
from corrector import (
    generate_correction_instructions,
    generate_email_body,
    parse_isbn_from_filename,
)
from annotator import annotate_cover, save_annotated_image
from vlm_engine import validate_with_gemini

# ── In-memory results store (used by dashboard /samples endpoint) ────────────
# In production this would be a database; for demo, memory is fine.
results_store: list = []

# ── App setup ──────────────────────────────────────────────────────────────
app = FastAPI(
    title="BookLeaf Cover Validator",
    description="Automated book cover layout validation system for BookLeaf Publishing",
    version="1.0.0",
)

# ── CORS — allow React dashboard (localhost:5173) to talk to this backend ──
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve annotated images as static files ──────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")


# ── Health check ────────────────────────────────────────────────────────────
@app.get("/health")
def health_check():
    """Quick liveness check — n8n and dashboard will ping this."""
    return {
        "status": "ok",
        "service": "BookLeaf Cover Validator",
        "version": "1.0.0",
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "results_in_store": len(results_store),
    }


@app.get("/")
def root():
    return {"message": "BookLeaf Cover Validation API is running. Visit /docs for API reference."}


# ── Main validation endpoint ─────────────────────────────────────────────────
@app.post("/validate")
async def validate_cover(
    file: UploadFile = File(..., description="Cover image (PDF or PNG)"),
    author_name: Optional[str] = Form(default="Author", description="Author's full name for email"),
    author_email: Optional[str] = Form(default="", description="Author's email address"),
    validation_mode: Optional[str] = Form(default="gemini", description="Validation mode: standard, gemini"),
    gemini_api_key: Optional[str] = Form(default="", description="Gemini API key for VLM validation"),
):
    """
    Main endpoint: accepts a cover file upload, runs full validation pipeline,
    returns structured results including status, issues, corrections, and annotated image URL.

    Called by:
      - n8n workflow (after downloading file from Google Drive)
      - React dashboard manual upload
    """
    filename = file.filename or "unknown.png"

    try:
        # ── Step 1: Read file bytes ──────────────────────────────────────────
        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        # ── Step 2: Convert to image array ──────────────────────────────────
        img_array = load_cover_image(file_bytes, filename)
        H, W = img_array.shape[0], img_array.shape[1]

        # ── Step 3: Compute cover geometry ──────────────────────────────────
        geo = compute_cover_geometry(H, W)
        isbn = parse_isbn_from_filename(filename)

        # ── Step 4 & 5: Run validation depending on mode ─────────────────────
        fallback_occurred = False
        fallback_reason = None

        if validation_mode == "gemini":
            try:
                # Reload dotenv dynamically to capture any runtime changes to the .env file
                try:
                    from dotenv import load_dotenv
                    load_dotenv(override=True)
                except ImportError:
                    env_path = os.path.join(os.path.dirname(__file__), ".env")
                    if os.path.exists(env_path):
                        with open(env_path, "r") as f:
                            for line in f:
                                line = line.strip()
                                if line and not line.startswith("#"):
                                    if "=" in line:
                                        key, val = line.split("=", 1)
                                        os.environ[key.strip()] = val.strip()

                # Use environment variable as a fallback if not passed in the request
                key_to_use = gemini_api_key or os.environ.get("GEMINI_API_KEY", "")
                vlm_res = validate_with_gemini(file_bytes, key_to_use)
                status = vlm_res.get("status", "REVIEW NEEDED")
                score = float(vlm_res.get("confidence_score", 100.0))
                explanation = vlm_res.get("explanation", "")
                issues = vlm_res.get("detected_issues", [])
                
                # Convert normalized box_2d to absolute coordinates for drawing and filter out hallucinations
                filtered_issues = []
                for issue in issues:
                    box_2d = issue.get("box_2d")
                    is_valid = True
                    if box_2d and isinstance(box_2d, list) and len(box_2d) == 4:
                        try:
                            ymin, xmin, ymax, xmax = [float(val) for val in box_2d]
                            w_cropped = W - geo["fc_x_start"]
                            xmin_abs = geo["fc_x_start"] + (xmin / 1000.0) * w_cropped
                            xmax_abs = geo["fc_x_start"] + (xmax / 1000.0) * w_cropped
                            ymin_abs = (ymin / 1000.0) * H
                            ymax_abs = (ymax / 1000.0) * H
                            
                            # Geometrically verify badge zone overlap:
                            # If Gemini flags a BADGE_OVERLAP but the bounding box bottom edge (ymax_abs)
                            # is physically above the badge boundary line (with a small 5px tolerance for VLM rounding errors),
                            # it is mathematically impossible to overlap.
                            if issue.get("type") == "BADGE_OVERLAP" and ymax_abs <= geo["badge_y"] + 5.0:
                                print(f"[VLM Post-Process] Filtering out false-positive BADGE_OVERLAP. ymax={ymax_abs:.1f}px is above badge_y={geo['badge_y']:.1f}px (with 5px buffer)")
                                is_valid = False
                                
                            # Geometrically verify margin violation:
                            # If Gemini flags a MARGIN_VIOLATION but the bounding box is completely inside the safe boundaries,
                            # it is mathematically impossible to be a margin violation.
                            if issue.get("type") == "MARGIN_VIOLATION" and xmin >= 24 and xmax <= 976 and ymin >= 15 and ymax <= 892:
                                print(f"[VLM Post-Process] Filtering out false-positive MARGIN_VIOLATION. box_2d={box_2d} is within safe margins.")
                                is_valid = False
                                
                            if is_valid:
                                issue["bbox"] = [
                                    [xmin_abs, ymin_abs],
                                    [xmax_abs, ymin_abs],
                                    [xmax_abs, ymax_abs],
                                    [xmin_abs, ymax_abs]
                                ]
                        except (ValueError, TypeError):
                            pass
                    if is_valid:
                        filtered_issues.append(issue)
                issues = filtered_issues
                
                # Recalculate final status and score based on validated issues list
                if not issues:
                    status = "PASS"
                    score = 100.0
                else:
                    status = "REVIEW NEEDED"
                    score = 100.0
                    for issue in issues:
                        if issue.get("severity") == "CRITICAL":
                            score -= 25.0
                        else:
                            score -= 10.0
                    score = max(0.0, score)
                            
                corrections = explanation
                front_text_len = 0
                all_text_len = 0
            except Exception as e:
                # Log exception and fall back to standard OCR
                print(f"Gemini VLM validation failed: {str(e)}. Falling back to Standard OCR + Geometry validation.")
                traceback.print_exc()
                fallback_occurred = True
                fallback_reason = str(e)
                
                # Standard OCR + Geometry validation
                all_text   = detect_text(img_array)
                front_text = filter_front_cover_text(all_text, geo["fc_x_start"])
                issues = check_violations(front_text, geo)
                status = classify_status(issues)
                score  = compute_confidence_score(issues, len(front_text))
                corrections = generate_correction_instructions(issues, geo)
                front_text_len = len(front_text)
                all_text_len = len(all_text)
        else:
            # Standard OCR + Geometry validation
            all_text   = detect_text(img_array)
            front_text = filter_front_cover_text(all_text, geo["fc_x_start"])
            issues = check_violations(front_text, geo)
            status = classify_status(issues)
            score  = compute_confidence_score(issues, len(front_text))
            corrections = generate_correction_instructions(issues, geo)
            front_text_len = len(front_text)
            all_text_len = len(all_text)

        # ── Step 7: Generate corrections & email ─────────────────────────────
        ts = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        email_body  = generate_email_body(
            author_name=author_name,
            isbn=isbn,
            status=status,
            confidence_score=score,
            issues=issues,
            correction_instructions=corrections,
            detection_timestamp=ts,
        )

        # ── Step 8: Annotate image & save ─────────────────────────────────
        # Draw bounding boxes for any issues containing bbox coordinates
        draw_boxes = True
        annotated     = annotate_cover(img_array, issues, geo, isbn, draw_boxes=draw_boxes)
        annotated_url = save_annotated_image(annotated, f"{isbn}_{validation_mode}")
        full_url      = f"http://localhost:5001{annotated_url}"

        # ── Step 9: Build response ───────────────────────────────────────────
        result = {
            "isbn"                   : isbn,
            "filename"               : filename,
            "author_name"            : author_name,
            "author_email"           : author_email,
            "status"                 : status,
            "confidence_score"       : score,
            "detection_timestamp"    : ts,
            "total_text_blocks"      : all_text_len,
            "front_cover_blocks"     : front_text_len,
            "issues_count"           : len(issues),
            "issues"                 : issues,
            "correction_instructions": corrections,
            "email_body"             : email_body,
            "annotated_image_url"    : full_url,
            "image_dimensions"       : {"width": W, "height": H},
            "validation_mode"        : validation_mode,
            "fallback_occurred"      : fallback_occurred,
            "fallback_reason"        : fallback_reason,
            "cover_geometry"         : {
                "fc_x_start" : round(geo["fc_x_start"], 1),
                "badge_y"    : round(geo["badge_y"], 1),
                "safe_x_min" : round(geo["safe_x_min"], 1),
                "safe_x_max" : round(geo["safe_x_max"], 1),
                "safe_y_min" : round(geo["safe_y_min"], 1),
            },
        }

        sanitized_result = _to_python(result)
        # Store in memory for dashboard /samples endpoint
        results_store.insert(0, sanitized_result)
        if len(results_store) > 100:          # keep last 100 results
            results_store.pop()

        return JSONResponse(content=sanitized_result)

    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Processing error: {str(e)}\n{traceback.format_exc()}")


# ── Dashboard feed endpoint ───────────────────────────────────────────────────
@app.get("/samples")
def get_all_results():
    """Returns all processed results for the React dashboard live feed."""
    return {
        "total"  : len(results_store),
        "results": results_store,
    }


@app.get("/results/{isbn}")
def get_result_by_isbn(isbn: str):
    """Fetch the most recent result for a specific ISBN."""
    for r in results_store:
        if r["isbn"] == isbn:
            return r
    raise HTTPException(status_code=404, detail=f"No result found for ISBN: {isbn}")


# ── Run directly with: python main.py ──────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=5001, reload=True)
