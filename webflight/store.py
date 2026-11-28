"""Server-only PostgREST access; public roles have no grants."""
import httpx
from .api import ServiceError

class Store:
    def __init__(self, url, key):
        if not url or not key or not url.startswith("https://"):
            raise ServiceError("Chưa cấu hình Supabase.")
        self.url = url.rstrip("/") + "/rest/v1/"
        self.headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=representation"}
        if not key.startswith("sb_secret_"):
            self.headers["Authorization"] = "Bearer " + key

    def call(self, method, table, params=None, data=None):
        try:
            r = httpx.request(method, self.url + table, headers=self.headers,
                              params=params, json=data, timeout=20)
            r.raise_for_status()
            return r.json() if r.content else []
        except httpx.HTTPStatusError as e:
            raise ServiceError(f"Supabase HTTP {e.response.status_code}; kiểm tra SQL, key và trạng thái project.") from None
        except (httpx.HTTPError, ValueError):
            raise ServiceError("Không kết nối được Supabase.") from None

    def watches(self):
        return self.call("GET", "tara_watches", {"select":"*", "order":"created_at.desc", "limit":100})

    def add_watch(self, p, target):
        return self.call("POST", "tara_watches", data={"params":p,"target":target})

    def enable(self, ident, enabled):
        return self.call("PATCH", "tara_watches", {"id":"eq."+str(ident)}, {"enabled":enabled})

    def record(self, ident, price, status):
        return self.call("POST","tara_prices",data={"watch_id":ident,"price":price,"status":status})

    def history(self, ident):
        return self.call("GET","tara_prices",{"watch_id":"eq."+str(ident),"select":"observed_at,price,status","order":"observed_at.desc","limit":1000})

    def public_snapshot(self,kind):
        if kind not in ("flights","products"):
            raise ServiceError("Loại bản công bố không hợp lệ.")
        rows=self.call("GET","tara_public_snapshots",{"kind":"eq."+kind,"select":"payload","limit":1})
        return rows[0]["payload"] if rows else None

    def publish_snapshot(self,kind,snapshot):
        if kind not in ("flights","products"):
            raise ServiceError("Loại bản công bố không hợp lệ.")
        # Single owner; replace existing row atomically via PostgREST upsert.
        headers={**self.headers,"Prefer":"resolution=merge-duplicates,return=minimal"}
        try:
            r=httpx.post(self.url+"tara_public_snapshots",headers=headers,
                         params={"on_conflict":"kind"},json={"kind":kind,"payload":snapshot},timeout=20)
            r.raise_for_status()
        except httpx.HTTPError:
            raise ServiceError("Không lưu được bản công bố. Kiểm tra migration Supabase.") from None

    def remove_snapshot(self,kind):
        if kind not in ("flights","products"):
            raise ServiceError("Loại bản công bố không hợp lệ.")
        self.call("DELETE","tara_public_snapshots",{"kind":"eq."+kind})
