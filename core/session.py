import time
import threading
import random
from datetime import datetime
from pathlib import Path

from mss import mss
from .idle_detction import get_idle_seconds

SCREENSHOT_DIR = Path("screenshots")
SCREENSHOT_DIR.mkdir(exist_ok=True)


class SessionManager:
    # ---------------- CONFIG ----------------
    WINDOW_DURATION = 15 * 60          # 15 min screenshot window
    MAX_PER_WINDOW = 2

    IDLE_POLL_INTERVAL = 1             # seconds
    IDLE_THRESHOLD = 60                # seconds before idle starts

    MAX_IDLE_FLUSH = 60                # flush idle in 60s chunks
    IDLE_FLUSH_INTERVAL = 60           # safety flush during long idle

    SLEEP_GAP_THRESHOLD = 120           # detect sleep / suspend

    # ---------------- INIT ----------------
    def __init__(self, contract_id, device_id, device_name, api_client):
        self.api = api_client
        self.contract_id = contract_id
        self.device_id = device_id
        self.device_name = device_name

        self.session_id = None
        self.is_active = False
        self._paused = False

        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()

        self._thread = None

        # Screenshot window
        self._window_start_ts = None
        self._accepted_in_window = 0
        self._next_screenshot_ts = None

        # -------- IDLE STATE (CRITICAL) --------
        self._is_idle = False
        self._idle_accumulator = 0.0
        self._last_idle_poll = None
        self._last_idle_flush = time.time()

    # =====================================================
    # SESSION CONTROL
    # =====================================================
    def start_session(self):
        if self.is_active:
            return

        resp = self.api.post(
            "tracker/session/start/",
            {"contract_id": self.contract_id, "device_id": self.device_id},
        )

        self.session_id = resp.get("session_id")
        if not self.session_id:
            raise RuntimeError("Failed to start session")

        self.is_active = True
        self._paused = False
        self._stop_event.clear()
        self._pause_event.set()

        self._reset_window()
        self._reset_idle()
        self._next_screenshot_ts = time.time()

        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

        print(f"[SESSION STARTED] id={self.session_id}")

    def pause(self):
        if not self.is_active or self._paused:
            return

        self._flush_idle(force=True)
        self.api.post(f"tracker/session/{self.session_id}/pause/")

        self._paused = True
        self._pause_event.clear()
        print("[SESSION PAUSED BY USER]")

    def resume(self):
        if not self.is_active or not self._paused:
            return

        self.api.post(f"tracker/session/{self.session_id}/resume/")

        self._paused = False
        self._pause_event.set()
        self._reset_window()
        self._reset_idle()
        self._next_screenshot_ts = time.time()

        print("[SESSION RESUMED BY USER]")

    def stop_session(self):
        if not self.is_active:
            return

        self._flush_idle(force=True)
        self.api.post(f"tracker/session/{self.session_id}/stop/")

        self._stop_event.set()
        self._pause_event.set()

        self.is_active = False
        self._paused = False
        self.session_id = None

        print("[SESSION STOPPED]")

    # =====================================================
    # MAIN LOOP
    # =====================================================
    def _run(self):
        screenshot_interval = self.WINDOW_DURATION / self.MAX_PER_WINDOW

        while not self._stop_event.is_set():
            self._pause_event.wait()
            now = time.time()

            self._poll_idle(now)
            self._auto_idle_flush(now)

            if self._window_expired():
                self._reset_window()
                self._next_screenshot_ts = now

            self._dynamic_screenshot(now, screenshot_interval)

            time.sleep(0.2)

    # =====================================================
    # IDLE HANDLING (FIXED)
    # =====================================================
    def _poll_idle(self, now):
        if self._paused:
            return

        if self._last_idle_poll is None:
            self._last_idle_poll = now
            return

        elapsed = now - self._last_idle_poll
        self._last_idle_poll = now

        # -------- Sleep detection --------
        if elapsed > self.SLEEP_GAP_THRESHOLD:
            idle_seconds = get_idle_seconds()
            if idle_seconds >= elapsed - 5:
                print(f"[AUTO PAUSE] sleep detected ({int(elapsed)}s)")
                self._auto_pause()
                return

        idle_seconds = get_idle_seconds()
        currently_idle = idle_seconds >= self.IDLE_THRESHOLD

        # -------- Idle START --------
        if currently_idle and not self._is_idle:
            self._is_idle = True
            self._idle_accumulator = 0
            print("[IDLE START]")

        # -------- Idle CONTINUE --------
        if currently_idle:
            self._idle_accumulator += elapsed
            return

        # -------- Idle END --------
        if not currently_idle and self._is_idle:
            print(f"[IDLE END] flushing {int(self._idle_accumulator)}s")
            self._flush_idle(force=True)
            self._is_idle = False
            self._idle_accumulator = 0

    def _auto_idle_flush(self, now):
        if not self._is_idle or self._paused or not self.session_id:
            return

        if (
            self._idle_accumulator >= self.MAX_IDLE_FLUSH
            and (now - self._last_idle_flush) >= self.IDLE_FLUSH_INTERVAL
        ):
            self._flush_idle(force=True)

    def _flush_idle(self, force=False):
        if not self.session_id or self._paused:
            return

        idle_to_send = int(self._idle_accumulator)
        if idle_to_send <= 0:
            return

        # send in safe chunks
        while idle_to_send > 0:
            chunk = min(idle_to_send, self.MAX_IDLE_FLUSH)

            attempt = 0
            backoff = 1
            while attempt < 5:
                try:
                    self.api.post(
                        f"tracker/session/{self.session_id}/idle-flush/",
                        json={"idle_seconds": chunk},
                    )
                    self._idle_accumulator -= chunk
                    self._last_idle_flush = time.time()
                    print(f"[IDLE FLUSH] {chunk}s committed")
                    break
                except Exception as e:
                    attempt += 1
                    delay = backoff + random.uniform(0, 0.5)
                    print(f"[IDLE FLUSH RETRY] {e} ({attempt})")
                    time.sleep(delay)
                    backoff *= 2

            idle_to_send -= chunk

    def _reset_idle(self):
        self._is_idle = False
        self._idle_accumulator = 0.0
        self._last_idle_poll = None
        self._last_idle_flush = time.time()

    def _auto_pause(self):
        if self._paused or not self.session_id:
            return

        self._flush_idle(force=True)

        try:
            self.api.post(
                f"tracker/session/{self.session_id}/pause/",
                json={"reason": "SYSTEM_SLEEP"},
            )
        except Exception:
            return

        self._paused = True
        self._pause_event.clear()
        print("[SESSION AUTO-PAUSED]")

    # =====================================================
    # SCREENSHOTS
    # =====================================================
    def _dynamic_screenshot(self, now, interval):
        if self._paused or not self.session_id:
            return

        if self._accepted_in_window >= self.MAX_PER_WINDOW:
            return

        if self._next_screenshot_ts is None:
            self._next_screenshot_ts = now

        if now >= self._next_screenshot_ts:
            if self._capture_and_upload():
                self._accepted_in_window += 1
            self._next_screenshot_ts = now + interval

    def _reset_window(self):
        self._window_start_ts = time.time()
        self._accepted_in_window = 0

    def _window_expired(self):
        return (
            self._window_start_ts is None
            or time.time() - self._window_start_ts >= self.WINDOW_DURATION
        )

    def _capture_and_upload(self):
        if self._paused or not self.session_id:
            return False

        timestamp = datetime.utcnow()
        filename = SCREENSHOT_DIR / f"screenshot_{timestamp:%Y%m%d_%H%M%S}.png"

        try:
            with mss() as sct:
                sct.shot(output=str(filename))
        except Exception:
            return False

        try:
            with open(filename, "rb") as f:
                self.api.post(
                    "tracker/screenshot/",
                    files={"image": (filename.name, f, "image/png")},
                    data={
                        "session_id": self.session_id,
                        "taken_at_client": timestamp.isoformat(),
                        "resolution": "full",
                    },
                )
            print(f"[SCREENSHOT] {filename.name}")
            return True
        except Exception:
            return False
        finally:
            filename.unlink(missing_ok=True)
