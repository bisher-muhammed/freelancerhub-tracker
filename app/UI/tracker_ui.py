import ttkbootstrap as tb
from ttkbootstrap.constants import *
from app.UI.login import LoginWindow
from services.api_client import APIClient
from core.session import SessionManager
import platform

DEVICE_ID = "desktop-01"
DEVICE_NAME = f"{platform.system()}-{platform.node()}"
UI_TICK_INTERVAL = 1000

class TrackerUI:
    def __init__(self, api_base_url):
        self.api_client = APIClient(api_base_url)
        self.session = None
        self.contract_id = None

        self._login_in_progress = False   

        self.elapsed_seconds = 0
        self.timer_running = False
        self._ui_tick_job = None

        self.app = tb.Window(themename="flatly")
        self.app.title("Freelancer Tracker")
        self.app.geometry("480x540")
        self.app.protocol("WM_DELETE_WINDOW", self.on_close)

        self.show_login()

    def show_login(self):
        LoginWindow(self.app, self.handle_login)
        self.app.mainloop()

    def handle_login(self, email, password):
        if self._login_in_progress:
            return

        self._login_in_progress = True

        try:
            self.api_client.login(email, password)
            self.fetch_contract()
            self.load_dashboard()
        except Exception:
            self._login_in_progress = False
            raise

    # 🔒 SINGLE-FLIGHT CONTRACT FETCH
    def fetch_contract(self):
        if self.contract_id:
            return

        response = self.api_client.get("freelancer/contracts/")
        contracts = response.get("results", [])

        if not contracts:
            raise RuntimeError("No active contracts")

        self.contract_id = contracts[0]["id"]

    def load_dashboard(self):
        for w in self.app.winfo_children():
            w.destroy()

        tb.Label(self.app, text=f"Contract #{self.contract_id}",
                 font=("Helvetica", 13, "bold")).pack(pady=8)

        self.status_label = tb.Label(self.app, text="STOPPED", bootstyle=DANGER)
        self.status_label.pack(pady=5)

        self.timer_label = tb.Label(self.app, text="00:00:00",
                                    font=("Helvetica", 32, "bold"))
        self.timer_label.pack(pady=20)

        self.start_btn = tb.Button(self.app, text="Start", bootstyle=SUCCESS, command=self.start_session)
        self.pause_btn = tb.Button(self.app, text="Pause", bootstyle=WARNING, command=self.pause_session)
        self.resume_btn = tb.Button(self.app, text="Resume", bootstyle=INFO, command=self.resume_session)
        self.stop_btn = tb.Button(self.app, text="Stop", bootstyle=DANGER, command=self.stop_session)

        for b in (self.start_btn, self.pause_btn, self.resume_btn, self.stop_btn):
            b.pack(fill=X, padx=60, pady=4)

        self._update_buttons()

    def _ui_tick(self):
        self._ui_tick_job = None
        if self.timer_running:
            self.elapsed_seconds += 1
            h, r = divmod(self.elapsed_seconds, 3600)
            m, s = divmod(r, 60)
            self.timer_label.config(text=f"{h:02}:{m:02}:{s:02}")
            self._ui_tick_job = self.app.after(UI_TICK_INTERVAL, self._ui_tick)

    def start_session(self):
        if self.session:
            return

        self.session = SessionManager(
            contract_id=self.contract_id,
            device_id=DEVICE_ID,
            device_name=DEVICE_NAME,
            api_client=self.api_client,
        )
        self.session.start_session()

        self.elapsed_seconds = 0
        self.timer_running = True
        self.status_label.config(text="RUNNING", bootstyle=SUCCESS)
        self._update_buttons()
        self._ui_tick()

    def pause_session(self):
        if not self.session:
            return
        self.session.pause()
        self.timer_running = False
        self.status_label.config(text="PAUSED", bootstyle=WARNING)
        self._update_buttons()

    def resume_session(self):
        if not self.session:
            return
        self.session.resume()
        self.timer_running = True
        self.status_label.config(text="RUNNING", bootstyle=SUCCESS)
        self._update_buttons()
        self._ui_tick()

    def stop_session(self):
        if not self.session:
            return
        self.session.stop_session()
        self.session = None
        self.timer_running = False
        self.elapsed_seconds = 0
        self.timer_label.config(text="00:00:00")
        self.status_label.config(text="STOPPED", bootstyle=DANGER)
        self._update_buttons()

    def _update_buttons(self):
        has = self.session is not None
        self.start_btn.config(state=DISABLED if has else NORMAL)
        self.pause_btn.config(state=NORMAL if has and self.timer_running else DISABLED)
        self.resume_btn.config(state=NORMAL if has and not self.timer_running else DISABLED)
        self.stop_btn.config(state=NORMAL if has else DISABLED)

    def on_close(self):
        if self.session:
            self.session.stop_session()
        self.app.destroy()
