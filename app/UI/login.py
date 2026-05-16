import ttkbootstrap as tb
from ttkbootstrap.constants import *
from tkinter import messagebox

class LoginWindow:
    def __init__(self, root, on_login):
        self.on_login = on_login

        frame = tb.Frame(root, padding=30)
        frame.pack(expand=True, fill=BOTH)

        tb.Label(frame, text="Login", font=("Segoe UI", 18, "bold")).pack(pady=10)

        self.email = tb.Entry(frame)
        self.email.pack(fill=X, pady=5)

        self.password = tb.Entry(frame, show="*")
        self.password.pack(fill=X, pady=5)

        self.login_btn = tb.Button(
            frame,
            text="Login",
            bootstyle=SUCCESS,
            command=self._submit,
        )
        self.login_btn.pack(fill=X, pady=15)

    def _submit(self):
        email = self.email.get().strip()
        password = self.password.get().strip()

        if not email or not password:
            messagebox.showerror("Error", "Email and password required")
            return

        self.login_btn.config(state=DISABLED)

        try:
            self.on_login(email, password)
        except Exception as e:
            self.login_btn.config(state=NORMAL)
            messagebox.showerror("Login Failed", str(e))
