"""Run once per invocation. No LLM, no Telegram."""
import os
from .api import Serp, flights, flight_params, ServiceError, today
from .store import Store

def run_one(store, client, w):
    p = w["params"]
    validated = flight_params(p["departure_id"], p["arrival_id"], p["outbound_date"], p.get("return_date"), p.get("adults",1))
    rows = flights(client.search(validated))
    prices = [r["price"] for r in rows if r["price"] is not None]
    price = min(prices) if prices else None
    store.record(w["id"], price, "ok" if price is not None else "empty")
    return price

def main():
    store = Store(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
    client = Serp(os.getenv("SERPAPI_KEY"))
    count = 0
    failed = False
    for w in reversed(store.watches()):
        if not w["enabled"] or w["params"]["outbound_date"] < today().isoformat():
            continue
        if count >= 4:
            break
        count += 1
        try:
            run_one(store, client, w)
            print("Watch checked.")
        except ServiceError as e:
            failed = True
            print(str(e))
            store.record(w["id"], None, "error")
    if failed:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
