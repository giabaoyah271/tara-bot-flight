"""Public snapshots are opt-in, sanitized and independent of private sessions."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import threading
import time
from .api import ServiceError

FIELDS = {
    "flights": ("airline","flight","departure","arrival","stops","duration","price"),
    "products": ("title","seller","price","display","rating"),
}

def make_snapshot(kind,title,rows,scope):
    if kind not in FIELDS:
        raise ServiceError("Loại dữ liệu công bố không hợp lệ.")
    safe=[]
    for row in rows[:100]:
        r={k:row.get(k) for k in FIELDS[kind]}
        if kind=="products":
            r["link"]=""  # no vendor tracking URLs in the public snapshot
        safe.append(r)
    return {"title":str(title)[:200],"scope":str(scope)[:200],
            "published_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),"rows":safe}

class MemoryBoard:
    def __init__(self):
        self._data={}
        self._lock=threading.Lock()
    def get(self,kind):
        with self._lock: return deepcopy(self._data.get(kind))
    def put(self,kind,snapshot):
        with self._lock: self._data[kind]=deepcopy(snapshot)
    def remove(self,kind):
        with self._lock: self._data.pop(kind,None)

class SessionSearchCache:
    """Private, per-owner-session cache; never shared with guests."""
    def __init__(self,ttl=900,max_entries=20):
        self.ttl=ttl
        self.max_entries=max_entries
        self._data={}
    def search(self,params,fetch):
        key=json.dumps(params,sort_keys=True)
        now=time.monotonic()
        self._data={k:v for k,v in self._data.items() if now-v[0]<self.ttl}
        if key in self._data: return deepcopy(self._data[key][1])
        data=fetch(params)
        if len(self._data)>=self.max_entries: self._data.pop(next(iter(self._data)))
        self._data[key]=(time.monotonic(),deepcopy(data))
        return data
