import unittest
import hashlib
from pathlib import Path

APP = str(Path(__file__).resolve().parents[1] / 'app.py')
from unittest.mock import Mock,patch
from streamlit.testing.v1 import AppTest
from webflight.public import make_snapshot,MemoryBoard,SessionSearchCache

class PublicTests(unittest.TestCase):
    def test_snapshot_allowlist(self):
        s=make_snapshot("flights","test",[{"price":123,"token":"secret","api_key":"private"}],"scope")
        self.assertEqual(s["rows"][0]["price"],123)
        self.assertNotIn("token",s["rows"][0])
        self.assertNotIn("api_key",s["rows"][0])
        p=make_snapshot("products","test",[{"title":"x","link":"https://example.com?secret=x"}],"scope")
        self.assertEqual(p["rows"][0]["link"],"")
    def test_memory_isolation(self):
        b=MemoryBoard(); s={"rows":[{"price":1}]}
        b.put("flights",s); s["rows"][0]["price"]=2
        retrieved=b.get("flights"); retrieved["rows"][0]["price"]=3
        self.assertEqual(b.get("flights")["rows"][0]["price"],1)
        b.remove("flights"); self.assertIsNone(b.get("flights"))
    def test_cache(self):
        c=SessionSearchCache(); f=Mock(return_value={"rows":[]})
        c.search({"a":1},f); c.search({"a":1},f)
        self.assertEqual(f.call_count,1)
        c.search({"a":2},f); self.assertEqual(f.call_count,2)
        other=SessionSearchCache(); other.search({"a":1},f)
        self.assertEqual(f.call_count,3)
    def test_guest_navigation(self):
        with patch("webflight.api.Serp") as serp, patch("webflight.store.Store") as db:
            at=AppTest.from_file(APP,default_timeout=20)
            at.secrets["OWNER_PASSWORD_SHA256"]=""
            at.secrets["SUPABASE_URL"]=""
            at.secrets["SUPABASE_KEY"]=""
            at.run()
            self.assertFalse(at.exception)
            self.assertEqual(at.sidebar.radio[0].options,["Tổng quan","Tìm vé máy bay","So sánh sản phẩm"])
            for name in ["Tìm vé máy bay","So sánh sản phẩm"]:
                at.sidebar.radio[0].set_value(name).run()
                self.assertFalse(at.exception)
                self.assertFalse(any(x.label in ("Tìm chuyến bay","Tìm giá","Kiểm tra giá ngay") for x in at.button))
            serp.assert_not_called(); db.assert_not_called()
    def test_owner_login_logout(self):
        at=AppTest.from_file(APP,default_timeout=20)
        at.secrets["OWNER_PASSWORD_SHA256"]=hashlib.sha256(b"test-password").hexdigest()
        at.run()
        at.text_input[0].set_value("test-password")
        next(b for b in at.button if b.label=="Đăng nhập").click().run()
        self.assertFalse(at.exception)
        self.assertIn("Theo dõi giá",at.sidebar.radio[0].options)
        next(b for b in at.button if b.label=="Đăng xuất").click().run()
        self.assertFalse(at.exception)
        self.assertNotIn("Theo dõi giá",at.sidebar.radio[0].options)

if __name__=="__main__": unittest.main()
