"""
BetVibe Backend Server
======================
Runs on Railway / Render (or locally).

Endpoints:
  GET  /matches.json        - returns latest matches
  POST /api/run-scraper     - triggers Match_details.py
  GET  /api/scraper-status  - returns scraper status

Admin endpoints are password-protected via ?key= param.

CORS is enabled so Netlify frontend can call this API.
"""

from flask import Flask, send_from_directory, jsonify, request, Response, abort
from flask_cors import CORS
from functools import wraps
import threading
import subprocess
import time
import os
from datetime import datetime, timezone, timedelta

# ── CHANGE THESE ──────────────────────────────
ADMIN_KEY = "betvibe@2025"   # secret key for admin API calls
# ─────────────────────────────────────────────

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", 5000))

scraper_status = {
    "running": False,
    "last_run": None,
    "last_result": "Never run",
    "error": None
}

app = Flask(__name__)

# Allow ALL origins so Netlify frontend can fetch matches.json and API
CORS(app, resources={r"/*": {"origins": "*"}})


# ── Auth helper ───────────────────────────────
def require_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        key = request.headers.get("X-Admin-Key") or request.args.get("key")
        if key != ADMIN_KEY:
            return jsonify({"ok": False, "msg": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


# ── Routes ────────────────────────────────────
@app.route("/")
def home():
    return jsonify({"status": "BetVibe backend running", "endpoints": ["/matches.json", "/api/run-scraper", "/api/scraper-status"]})

@app.route("/matches.json")
def matches():
    path = os.path.join(BASE_DIR, "matches.json")
    if not os.path.exists(path):
        return jsonify([])
    with open(path, encoding="utf-8") as f:
        import json
        data = json.load(f)
    return jsonify(data)

@app.route("/api/run-scraper", methods=["POST"])
@require_key
def trigger_scraper():
    if scraper_status["running"]:
        return jsonify({"ok": False, "msg": "Scraper already running, please wait..."}), 409
    threading.Thread(target=run_scraper_task, daemon=True).start()
    return jsonify({"ok": True, "msg": "Scraper started!"})

@app.route("/api/scraper-status")
@require_key
def scraper_status_api():
    return jsonify(scraper_status)


# ── Scraper ───────────────────────────────────
def run_scraper_task():
    scraper_status["running"] = True
    scraper_status["error"] = None
    print("[Scraper] Starting Match_details.py ...")
    try:
        result = subprocess.run(
            ["python", os.path.join(BASE_DIR, "Match_details.py")],
            capture_output=True, text=True, timeout=300,
            cwd=BASE_DIR
        )
        scraper_status["last_result"] = (result.stdout or "Done")[-600:]
        if result.returncode != 0:
            scraper_status["error"] = (result.stderr or "Unknown error")[-400:]
            print("[Scraper] Error:", scraper_status["error"])
        else:
            print("[Scraper] Done.")
    except subprocess.TimeoutExpired:
        scraper_status["error"] = "Timed out after 5 minutes."
    except Exception as e:
        scraper_status["error"] = str(e)
        scraper_status["last_result"] = "Failed"
    finally:
        scraper_status["running"] = False
        ist = timezone(timedelta(hours=5, minutes=30))
        scraper_status["last_run"] = datetime.now(ist).strftime("%d %b %Y %I:%M %p IST")

def auto_updater():
    time.sleep(15)
    while True:
        if not scraper_status["running"]:
            print("[Auto] Running scheduled scrape...")
            run_scraper_task()
        time.sleep(1800)


if __name__ == "__main__":
    print(f"Backend running on port {PORT}")
    print(f"Admin key: {ADMIN_KEY}")
    threading.Thread(target=auto_updater, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, debug=False)
