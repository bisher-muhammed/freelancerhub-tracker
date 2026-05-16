import time
import random
from datetime import datetime
from pathlib import Path
from mss import mss
import json
from core.active_window import get_active_window_info

SCREENSHOTS_DIR = Path("screenshots")
SCREENSHOTS_DIR.mkdir(exist_ok=True)

TICK_INTERVAL = 15          
SCREENSHOT_PROBABILITY = 0.08  
MIN_GAP_SECONDS = 60        

_last_screenshot_ts = 0


def take_screenshot():
    global _last_screenshot_ts

    now = time.time()

    # Enforce minimum gap
    if now - _last_screenshot_ts < MIN_GAP_SECONDS:
        return

    # Random chance
    if random.random() > SCREENSHOT_PROBABILITY:
        return

    timestamp = datetime.now()
    window_info = get_active_window_info() or {}

    filename = SCREENSHOTS_DIR / f"screenshot_{timestamp:%Y%m%d_%H%M%S}.png"

    with mss() as sct:
        sct.shot(output=str(filename))

    metadata = {
        "timestamp": timestamp.isoformat(),
        "screenshot_path": str(filename),
        "window_title": window_info.get("title"),
        "process_name": window_info.get("process") or "Unknown",
        "pid": window_info.get("pid"),
    }

    with open(filename.with_suffix(".json"), "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    _last_screenshot_ts = now
    print(f"[SCREENSHOT TAKEN] {filename}")


def run_screenshot_loop():
    print("[SCREENSHOT LOOP STARTED] probabilistic mode")
    while True:
        take_screenshot()
        time.sleep(TICK_INTERVAL)
