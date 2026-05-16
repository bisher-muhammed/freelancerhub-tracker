import requests
import threading

class APIClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.access_token = None
        self.refresh_token = None
        self._refresh_lock = threading.Lock()
        self.refreshing = False


    # -------------------------
    # Authentication
    # -------------------------
    def login(self, email: str, password: str):
        url = f"{self.base_url}/token/"
        resp = requests.post(url, json={"email": email, "password": password})
        resp.raise_for_status()

        data = resp.json()
        self.access_token = data.get("access")
        self.refresh_token = data.get("refresh")

        if not self.access_token:
            raise RuntimeError("Login failed: access token missing")

        print("[API CLIENT] JWT login successful")

    def refresh_access_token(self):
        with self._refresh_lock:
            if self.refreshing:
                return  # someone else already refreshed

            self.refreshing = True
            try:
                if not self.refresh_token:
                    raise RuntimeError("No refresh token")

                url = f"{self.base_url}/token/refresh/"
                resp = requests.post(url, json={"refresh": self.refresh_token})
                resp.raise_for_status()

                self.access_token = resp.json().get("access")
                print("[API CLIENT] Access token refreshed")
            finally:
                self.refreshing = False


    # -------------------------
    # Internal helpers
    # -------------------------
    def _auth_headers(self):
        """
        IMPORTANT:
        - DO NOT set Content-Type manually.
        - requests will set it correctly (JSON or multipart).
        """
        headers = {}
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        return headers

    def _handle_401_and_retry(self, method, url, **kwargs):
        kwargs.setdefault("headers", {})
        kwargs["headers"].update(self._auth_headers())

        resp = method(url, **kwargs)

        if resp.status_code == 401 and self.refresh_token:
            self.refresh_access_token()
            kwargs["headers"].update(self._auth_headers())
            resp = method(url, **kwargs)

        resp.raise_for_status()

        return resp.json() if resp.content else {}


    # -------------------------
    # HTTP METHODS
    # -------------------------
    def get(self, path: str, params: dict | None = None):
        url = f"{self.base_url}/{path.lstrip('/')}"
        return self._handle_401_and_retry(
            requests.get,
            url,
            params=params
        )

    def post(
        self,
        path: str,
        json: dict | None = None,
        files: dict | None = None,
        data: dict | None = None,
    ):
        url = f"{self.base_url}/{path.lstrip('/')}"
        if files:
            # multipart/form-data (files + form fields)
            return self._handle_401_and_retry(
                requests.post,
                url,
                files=files,
                data=data
            )
        else:
            # application/json
            return self._handle_401_and_retry(
                requests.post,
                url,
                json=json
            )
