import os, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, '.')
from pdf_converter import load_cover_image
from ocr_engine import detect_text, filter_front_cover_text
from validator import compute_cover_geometry, check_violations

fpath = os.path.join("..", "samples", "image (29) (2).png")
with open(fpath, "rb") as f:
    raw = f.read()
img = load_cover_image(raw, fpath)
H, W = img.shape[0], img.shape[1]
geo = compute_cover_geometry(H, W)
texts = detect_text(img)
front = filter_front_cover_text(texts, geo["fc_x_start"])
issues = check_violations(front, geo)

print(f"Cover Dimensions: {W}x{H}")
print(f"Badge Boundary (badge_y): {geo['badge_y']:.1f}px")
print("\n--- FRONT COVER OCR DETECTED BLOCKS ---")
for block in front:
    print(f"Text: '{block['text']}' (ymin={block['ymin']:.1f}, ymax={block['ymax']:.1f}, conf={block['confidence']:.2%})")

print("\n--- ISSUES DETECTED ---")
for iss in issues:
    print(f"[{iss['type']}] '{iss['text']}' ({iss['severity']}): {iss['detail']}")
