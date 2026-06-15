
import requests
from datetime import timedelta
import frappe
from frappe.utils import now_datetime, get_datetime


class FreeAgentClient:
    def __init__(self, settings):
        self.settings = settings
        self.base_url = (settings.freeagent_base_url or "https://api.freeagent.com").rstrip("/")

    def _token_expired(self):
        expires_at = self.settings.token_expires_at
        if not expires_at:
            return True
        return get_datetime(expires_at) <= now_datetime() + timedelta(minutes=2)

    def _refresh_access_token(self):
        refresh_token = self.settings.get_password("refresh_token")
        client_secret = self.settings.get_password("client_secret")
        payload = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": self.settings.client_id,
            "client_secret": client_secret,
        }
        r = requests.post(f"{self.base_url}/v2/token_endpoint", data=payload, timeout=30)
        r.raise_for_status()
        data = r.json()
        self.settings.db_set("access_token", data.get("access_token"))
        if data.get("refresh_token"):
            self.settings.db_set("refresh_token", data.get("refresh_token"), update_modified=False)
        expires_in = int(data.get("expires_in", 3600))
        self.settings.db_set("token_expires_at", now_datetime() + timedelta(seconds=expires_in - 60), update_modified=False)
        return data["access_token"]

    def get_access_token(self):
        token = self.settings.get_password("access_token")
        if not token or self._token_expired():
            token = self._refresh_access_token()
        return token

    def _headers(self):
        return {
            "Authorization": f"Bearer {self.get_access_token()}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            # Optional but recommended by many APIs
            "User-Agent": "ERPNext-FreeAgent-Sync/0.1"
        }

    def get(self, path, params=None):
        r = requests.get(f"{self.base_url}{path}", headers=self._headers(), params=params or {}, timeout=60)
        r.raise_for_status()
        return r.json()

    def iter_collection(self, resource, updated_since=None):
        page = 1
        per_page = 100
        key = resource.strip("/").split("/")[-1]
        while True:
            params = {"page": page, "per_page": per_page}
            if updated_since:
                params["updated_since"] = updated_since
            data = self.get(resource, params=params)
            items = data.get(key, [])
            if not items:
                break
            for item in items:
                yield item
            if len(items) < per_page:
                break
            page += 1
