import unittest
from datetime import timedelta
from unittest.mock import patch
from webflight.api import flight_params, today, flights, products, Serp, ServiceError
from webflight.monitor import run_one

class TestFlights(unittest.TestCase):
    def test_oneway(self):
        p=flight_params("vcl","sgn",today()+timedelta(days=1))
        self.assertEqual(p["type"],2)
        self.assertNotIn("return_date",p)
    def test_round(self):
        p=flight_params("VCL","SGN",today(),today()+timedelta(days=2))
        self.assertEqual(p["type"],1)
        self.assertIn("return_date",p)
    def test_invalid(self):
        for args in [("VCL","VCL",today()),("XX","SGN",today()),("VCL","SGN",today()-timedelta(days=1)),("VCL","SGN",today(),today()-timedelta(days=1))]:
            with self.assertRaises(ServiceError): flight_params(*args)
    def test_sort(self):
        leg={"airline":"A","flight_number":"A1"}
        rows=flights({"best_flights":[{"price":300,"flights":[leg]}],"other_flights":[{"price":100,"flights":[leg,leg],"departure_token":"t"},{"flights":[leg]}]})
        self.assertEqual([r["price"] for r in rows],[100,300,None])
        self.assertEqual(rows[0]["stops"],1)
        self.assertEqual(rows[0]["token"],"t")
    def test_empty(self):
        self.assertEqual(flights({}),[])
    def test_products(self):
        rows=products({"shopping_results":[{"extracted_price":500,"link":"javascript:alert(1)"},{"extracted_price":100,"product_link":"https://example.com"}]})
        self.assertEqual(rows[0]["price"],100)
        self.assertEqual(rows[1]["link"],"")
    def test_quota(self):
        s=Serp("dummy")
        for acct in [{"plan_monthly_price":0,"plan_searches_left":0},{"plan_monthly_price":10,"plan_searches_left":10},{}]:
            with patch.object(s,"account",return_value=acct), patch.object(s,"_get") as get:
                with self.assertRaises(ServiceError): s.search({})
                get.assert_not_called()
    def test_free(self):
        s=Serp("dummy")
        with patch.object(s,"account",return_value={"plan_monthly_price":0,"plan_searches_left":1}), patch.object(s,"_get",return_value={"best_flights":[]}) as get:
            self.assertEqual(s.search({"engine":"google_flights"}),{"best_flights":[]})
            get.assert_called_once()
    def test_monitor(self):
        from unittest.mock import Mock
        db=Mock(); s=Mock()
        s.search.return_value={"other_flights":[{"price":42,"flights":[{}]}]}
        p=flight_params("VCL","SGN",today())
        self.assertEqual(run_one(db,s,{"id":"x","params":p}),42)
        db.record.assert_called_once_with("x",42,"ok")

if __name__=="__main__": unittest.main()
