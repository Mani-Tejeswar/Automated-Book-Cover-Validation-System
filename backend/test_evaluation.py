import os
import sys
import time
import io
import requests

# Set stdout encoding to prevent Unicode errors on Windows console
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, '.')

# Load dotenv fallback
try:
    from dotenv import load_dotenv
    load_dotenv()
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

from pdf_converter import load_cover_image
from ocr_engine import detect_text, filter_front_cover_text
from validator import compute_cover_geometry, check_violations, classify_status, compute_confidence_score
from vlm_engine import validate_with_gemini

# Manually labeled Ground Truth table
GROUND_TRUTH = {
    "image (28) (2).png": "REVIEW NEEDED",
    "image (29) (2).png": "PASS",
    "image (31) (2).png": "REVIEW NEEDED",
    "image (32) (2).png": "REVIEW NEEDED",
    "image (33) (2).png": "PASS",
    "image (34) (2).png": "PASS",
    "image (35) (2).png": "PASS",
    "image (36) (2).png": "REVIEW NEEDED",
}

def run_evaluation(mode="standard"):
    print(f"\n========================================================")
    print(f"RUNNING COMPARATIVE EVALUATION - MODE: {mode.upper()}")
    print(f"========================================================")
    
    samples_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "samples"))
    
    correct_count = 0
    false_positives = 0
    false_negatives = 0
    total_time = 0.0
    
    api_key = os.environ.get("GEMINI_API_KEY", "")
    
    results = []
    
    for filename, true_label in GROUND_TRUTH.items():
        filepath = os.path.join(samples_dir, filename)
        if not os.path.exists(filepath):
            print(f"Skipping {filename} (not found at {filepath})")
            continue
            
        with open(filepath, "rb") as f:
            file_bytes = f.read()
            
        start_time = time.time()
        
        # Run based on selected validation mode
        try:
            # Load the cover image array for geometry and drawing
            img_array = load_cover_image(file_bytes, filename)
            H, W = img_array.shape[0], img_array.shape[1]
            geo = compute_cover_geometry(H, W)
            
            if mode == "gemini":
                if not api_key:
                    raise ValueError("GEMINI_API_KEY environment variable is not set.")
                # Run Gemini mode
                res = validate_with_gemini(file_bytes, api_key)
                issues = res.get("detected_issues", [])
                
                # Convert normalized box_2d to absolute coordinates for drawing and filtering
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
                            if issue.get("type") == "BADGE_OVERLAP" and ymax_abs <= geo["badge_y"] + 5.0:
                                is_valid = False
                                
                            # Geometrically verify margin violation:
                            if issue.get("type") == "MARGIN_VIOLATION" and xmin >= 24 and xmax <= 976 and ymin >= 15 and ymax <= 892:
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
                
                # Recalculate status based on validated issues
                pred_label = "PASS" if not issues else "REVIEW NEEDED"
            else:
                # Run Standard OCR mode
                all_text = detect_text(img_array)
                front_text = filter_front_cover_text(all_text, geo["fc_x_start"])
                issues = check_violations(front_text, geo)
                pred_label = classify_status(issues)
                
            # Draw bounding boxes and save the image
            from annotator import annotate_cover, save_annotated_image
            base_name = os.path.splitext(filename)[0]
            annotated = annotate_cover(img_array, issues, geo, base_name, draw_boxes=True)
            saved_url = save_annotated_image(annotated, f"{base_name}_{mode}")
            saved_path = f"static/annotated/{base_name}_{mode}_annotated.png"
            
        except Exception as e:
            print(f"Error processing {filename}: {str(e)}")
            pred_label = "ERROR"
            saved_path = "N/A"
            
        elapsed = time.time() - start_time
        total_time += elapsed
        
        # Classification stats
        match = "✅ Match"
        if pred_label == true_label:
            correct_count += 1
        else:
            match = "❌ Mismatch"
            if true_label == "PASS" and pred_label == "REVIEW NEEDED":
                false_positives += 1
            elif true_label == "REVIEW NEEDED" and pred_label == "PASS":
                false_negatives += 1
                
        results.append({
            "file": filename,
            "true": true_label,
            "pred": pred_label,
            "match": match,
            "time": elapsed
        })
        print(f"File: {filename:<20} | True: {true_label:<13} | Pred: {pred_label:<13} | {match} | Time: {elapsed:.2f}s | Saved: {saved_path}")

    # Output Summary
    total_samples = len(results)
    accuracy = (correct_count / total_samples) * 100 if total_samples > 0 else 0
    avg_latency = total_time / total_samples if total_samples > 0 else 0
    
    print("\n--------------------------------------------------------")
    print(f"EVALUATION SUMMARY ({mode.upper()} MODE)")
    print("--------------------------------------------------------")
    print(f"Accuracy:        {accuracy:.1f}% ({correct_count}/{total_samples} correct)")
    print(f"False Positives: {false_positives} (clean covers flagged as review needed)")
    print(f"False Negatives: {false_negatives} (violating covers approved as PASS)")
    print(f"Average Latency: {avg_latency:.2f}s per cover")
    print(f"Total Time:      {total_time:.2f}s")
    print("========================================================\n")

    # Save results to markdown file in docs/ directory
    try:
        docs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs"))
        os.makedirs(docs_dir, exist_ok=True)
        report_path = os.path.join(docs_dir, f"testing_results_{mode}.md")
        
        with open(report_path, "w", encoding="utf-8") as rf:
            rf.write(f"# Accuracy & Testing Results — {mode.upper()} Mode\n\n")
            rf.write(f"This document registers the layout checking results obtained from executing the automated validation suite in **{mode.upper()}** mode.\n\n")
            rf.write("## 1. Test Summary\n\n")
            rf.write(f"* **Total Samples Processed**: {total_samples}\n")
            rf.write(f"* **Accuracy**: {accuracy:.1f}% ({correct_count}/{total_samples} correct)\n")
            rf.write(f"* **False Positives**: {false_positives}\n")
            rf.write(f"* **False Negatives**: {false_negatives}\n")
            rf.write(f"* **Average Latency**: {avg_latency:.2f}s per cover\n")
            rf.write(f"* **Total Time**: {total_time:.2f}s\n\n")
            
            rf.write("## 2. Validation Matrix\n\n")
            rf.write("| Cover Filename | Expected Status | Actual Status | Match | Latency |\n")
            rf.write("| :--- | :--- | :--- | :--- | :--- |\n")
            for r in results:
                rf.write(f"| `{r['file']}` | **{r['true']}** | **{r['pred']}** | {r['match']} | {r['time']:.2f}s |\n")
        print(f"Saved evaluation results to: {report_path}")
    except Exception as re:
        print(f"Error saving report to markdown: {str(re)}")


if __name__ == "__main__":
    mode = "standard"
    if len(sys.argv) > 1 and sys.argv[1].lower() in ["gemini", "standard"]:
        mode = sys.argv[1].lower()
    run_evaluation(mode)
