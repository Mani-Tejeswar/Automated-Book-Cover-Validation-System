"""Regenerate all 8 annotated images using the FIXED validator code"""
import sys, io, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, '.')

from pdf_converter import load_cover_image
from ocr_engine import detect_text, filter_front_cover_text
from validator import compute_cover_geometry, check_violations, classify_status, compute_confidence_score
from annotator import annotate_cover, save_annotated_image

SAMPLES = [
    ("image (28) (2).png", "9780000000028"),
    ("image (29) (2).png", "9780000000029"),
    ("image (31) (2).png", "9780000000031"),
    ("image (32) (2).png", "9780000000032"),
    ("image (33) (2).png", "9789898652364"),
    ("image (34) (2).png", "9780000000034"),
    ("image (35) (2).png", "9780000000035"),
    ("image (36) (2).png", "9789373145068"),
]

EXPECTED = {
    "image (28) (2).png": "REVIEW NEEDED",
    "image (29) (2).png": "REVIEW NEEDED",
    "image (31) (2).png": "REVIEW NEEDED",
    "image (32) (2).png": "REVIEW NEEDED",
    "image (33) (2).png": "PASS",
    "image (34) (2).png": "PASS",
    "image (35) (2).png": "REVIEW NEEDED",
    "image (36) (2).png": "REVIEW NEEDED",
}

print("Regenerating all annotated images with FIXED code...\n")

for fname, isbn in SAMPLES:
    fpath = os.path.join(r"..\samples", fname)
    with open(fpath, "rb") as f:
        raw = f.read()

    img    = load_cover_image(raw, fname)
    H, W   = img.shape[0], img.shape[1]
    geo    = compute_cover_geometry(H, W)
    texts  = detect_text(img)
    front  = filter_front_cover_text(texts, geo["fc_x_start"])
    issues = check_violations(front, geo)
    status = classify_status(issues)
    score  = compute_confidence_score(issues, len(front))

    annotated = annotate_cover(img, issues, geo, isbn)
    url = save_annotated_image(annotated, isbn)

    expected = EXPECTED[fname]
    match = "✅" if status == expected else "❌"
    print(f"{match}  {fname}")
    print(f"   Status: {status} (score={score}%)  |  Saved: {url}")
    for iss in issues:
        icon = "🔴" if iss["severity"] == "CRITICAL" else "🟡"
        print(f"   {icon} [{iss['type']}] \"{iss['text'][:40]}\"")
    print()

print("Done! All annotated images regenerated.")
