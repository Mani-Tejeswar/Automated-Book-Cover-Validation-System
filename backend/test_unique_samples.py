import os
import sys
import requests
import json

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

def test_unique_samples():
    mode = "standard"
    if len(sys.argv) > 1 and sys.argv[1].lower() == "gemini":
        mode = "gemini"
        
    api_key = ""
    if mode == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", "")
        if not api_key:
            print("GEMINI_API_KEY environment variable not set.")
            api_key = input("Please enter your Gemini API key: ").strip()
            if not api_key:
                print("Error: Gemini API key is required for Gemini mode.")
                return

    url = "http://localhost:5001/validate"
    # Go up one level to find samples
    samples_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "samples"))
    
    if not os.path.exists(samples_dir):
        print(f"Error: samples directory not found at {samples_dir}")
        return

    # Filter only unique files starting with ISBN prefixes (978...)
    all_files = os.listdir(samples_dir)
    files = [f for f in all_files if f.startswith("978") or f.startswith("979")]
    
    if not files:
        print("No unique sample covers starting with 978/979 found in samples folder.")
        return

    print(f"Found {len(files)} unique ISBN covers. Running validation in '{mode}' mode...\n")
    print(f"{'Filename':<40} | {'Status':<13} | {'Confidence':<10} | {'Fallback?':<10} | {'Issues'}")
    print("-" * 110)

    for filename in sorted(files):
        filepath = os.path.join(samples_dir, filename)
        with open(filepath, "rb") as f:
            file_data = {"file": (filename, f, "image/png")}
            data = {
                "author_name": "Test Author",
                "author_email": "test@example.com",
                "validation_mode": mode,
                "gemini_api_key": api_key
            }
            try:
                res = requests.post(url, files=file_data, data=data)
                if res.status_code == 200:
                    res_json = res.json()
                    status = res_json.get("status")
                    confidence = f"{res_json.get('confidence_score')}%"
                    fallback = "Yes" if res_json.get("fallback_occurred") else "No"
                    issues = [f"{iss.get('type')}: {iss.get('detail')}" for iss in res_json.get("issues", [])]
                    issues_str = "; ".join(issues) if issues else "None"
                    
                    if len(issues_str) > 60:
                        issues_str = issues_str[:57] + "..."
                        
                    print(f"{filename:<40} | {status:<13} | {confidence:<10} | {fallback:<10} | {issues_str}")
                else:
                    print(f"{filename:<40} | Failed (HTTP {res.status_code})")
            except Exception as e:
                print(f"{filename:<40} | Error: {str(e)}")

if __name__ == "__main__":
    test_unique_samples()
