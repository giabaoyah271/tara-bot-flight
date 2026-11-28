"""Direct SerpAPI client. Never log request URLs or credentials."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import re
from urllib.parse import urlencode, urlparse
import httpx

class ServiceError(Exception):
    pass

def today():
    return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()

def numeric(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None

def safe_url(v):
    if isinstance(v, str):
        try:
            u = urlparse(v)
            if u.scheme == "https" and u.hostname and not u.username and not u.password:
                return v
        except ValueError:
            pass
    return ""

def flight_params(dep, arr, out, ret=None, adults=1):
    dep, arr = dep.strip().upper(), arr.strip().upper()
    if not all(re.fullmatch("[A-Z]{3}", x) for x in (dep, arr)) or dep == arr:
        raise ServiceError("Chọn hai mã IATA khác nhau (3 chữ cái).")
    if not 1 <= adults <= 9:
        raise ServiceError("Số người lớn phải từ 1 đến 9.")
    try:
        outbound = date.fromisoformat(str(out))
        returning = date.fromisoformat(str(ret)) if ret else None
    except ValueError:
        raise ServiceError("Ngày bay không hợp lệ.") from None
    if outbound < today() or (returning and returning < outbound):
        raise ServiceError("Ngày đi không được trong quá khứ; ngày về không trước ngày đi.")
    p = dict(engine="google_flights", departure_id=dep, arrival_id=arr,
             outbound_date=outbound.isoformat(), adults=adults, currency="VND",
             hl="vi", gl="vn", type=1 if returning else 2)
    if returning:
        p["return_date"] = returning.isoformat()
    return p

def flight_link(p):
    q = f"Flights from {p['departure_id']} to {p['arrival_id']} on {p['outbound_date']}"
    if p.get("return_date"):
        q += " return " + p["return_date"]
    return "https://www.google.com/travel/flights?" + urlencode({"q": q, "curr": "VND"})

class Serp:
    def __init__(self, key):
        if not key:
            raise ServiceError("Thiếu SERPAPI_KEY.")
        self.key = key

    def _get(self, path, params):
        try:
            r = httpx.get("https://serpapi.com/" + path,
                          params={**params, "api_key": self.key}, timeout=35)
            r.raise_for_status()
            data = r.json()
        except httpx.HTTPStatusError as e:
            raise ServiceError(f"SerpAPI HTTP {e.response.status_code}. Kiểm tra key, tham số hoặc hạn mức.") from None
        except (httpx.HTTPError, ValueError):
            raise ServiceError("Không thể kết nối hoặc đọc phản hồi SerpAPI.") from None
        if not isinstance(data, dict) or data.get("error") or data.get("search_metadata", {}).get("status") == "Error":
            raise ServiceError("SerpAPI báo lỗi. Kiểm tra tài khoản, tuyến hoặc ngày bay.") 
        return data

    def account(self):
        a = self._get("account.json", {})
        return {k: a.get(k) for k in ("plan_name", "plan_monthly_price", "searches_per_month", "plan_searches_left", "total_searches_left", "this_month_usage")}

    def search(self, params):
        a = self.account()
        # Fail closed: no paid plans, no purchases, no searches after monthly allowance.
        left = a.get("plan_searches_left")
        if left is None:
            left = a.get("total_searches_left")
        if a.get("plan_monthly_price") != 0 or not isinstance(left, int) or left <= 0:
            raise ServiceError("Chỉ cho phép gói SerpAPI miễn phí còn hạn mức; kiểm tra mục Cài đặt.")
        return self._get("search.json", params)

def flights(data):
    rows = []
    for item in (data.get("best_flights") or []) + (data.get("other_flights") or []):
        legs = item.get("flights") or []
        if not legs:
            continue
        airlines = list(dict.fromkeys(str(x.get("airline") or "?") for x in legs))
        rows.append(dict(airline=", ".join(airlines),
                         flight=" / ".join(str(x.get("flight_number") or "?") for x in legs),
                         departure=legs[0].get("departure_airport", {}).get("time", ""),
                         arrival=legs[-1].get("arrival_airport", {}).get("time", ""),
                         stops=max(0, len(legs)-1), duration=numeric(item.get("total_duration")),
                         price=numeric(item.get("price")), token=item.get("departure_token")))
    return sorted(rows, key=lambda x: (x["price"] is None, x["price"] or 0))

def products(data):
    rows = [dict(title=str(x.get("title") or "?"), seller=str(x.get("source") or "?"),
                 price=numeric(x.get("extracted_price")), display=str(x.get("price") or ""),
                 rating=x.get("rating"), link=safe_url(x.get("product_link") or x.get("link")))
            for x in (data.get("shopping_results") or [])]
    return sorted(rows, key=lambda x: (x["price"] is None, x["price"] or 0))
