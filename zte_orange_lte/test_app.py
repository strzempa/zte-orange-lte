"""Offline tests: a fake ZTE web API on localhost and a fake MQTT client. Run: python3 test_app.py"""
import json
import os
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app  # noqa: E402
from zte import sms_time, ucs2  # noqa: E402


def enc(s):
    return "".join("%04X" % ord(c) for c in s)


def zdate(ts):
    t = time.localtime(ts)
    return "%02d,%02d,%02d,%02d,%02d,%02d,+4" % (t.tm_year % 100, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)


NOW = time.time()
STATE = {"logged": False, "deleted": [], "rebooted": 0,
         "sms": [{"id": "1", "number": "Orange", "date": zdate(NOW - 3600),
                  "content": enc("Ważność konta kończy się 20.12. Doładuj.")},
                 {"id": "2", "number": "123", "date": zdate(NOW - 2 * 86400), "content": enc("Hello")},
                 {"id": "3", "number": "Orange", "date": zdate(NOW - 90 * 86400), "content": enc("Stare saldo")}]}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, d):
        b = json.dumps(d).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "zwsd=abc; path=/")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        cmd = q.get("cmd", [""])[0]
        if cmd == "loginfo":
            return self._json({"loginfo": "ok" if STATE["logged"] else ""})
        if cmd.startswith("sms_data_total"):
            return self._json({"messages": STATE["sms"]})
        return self._json({"loginfo": "ok" if STATE["logged"] else "", "network_provider": "Orange", "network_type": "LTE",
                           "ppp_status": "ppp_connected", "signalbar": "4", "lte_rsrp": "-95", "lte_rsrq": "",
                           "lte_snr": "7", "sms_unread_num": "1", "monthly_rx_bytes": "1500000000",
                           "monthly_tx_bytes": "500000000"})

    def do_POST(self):
        d = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        g = d.get("goformId", [""])[0]
        if g == "LOGIN":
            STATE["logged"] = True
        elif g == "DELETE_SMS":
            ids = [x for x in d["msg_id"][0].split(";") if x]
            STATE["deleted"] += ids
            STATE["sms"] = [m for m in STATE["sms"] if m["id"] not in ids]
        elif g == "REBOOT_DEVICE":
            STATE["rebooted"] += 1
        return self._json({"result": "success"})


class FakeMQTT:
    def __init__(self):
        self.msgs = {}

    def publish(self, topic, payload, retain=False):
        self.msgs[topic] = payload


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    def make(self, **kw):
        o = dict(app.DEFAULTS, modem_host="127.0.0.1:%d" % self.srv.server_port, modem_password="x", **kw)
        a = app.App(o)
        a.c = FakeMQTT()
        return a

    def test_helpers(self):
        self.assertEqual(ucs2(enc("Zażółć")), "Zażółć")
        self.assertAlmostEqual(sms_time(zdate(NOW)), NOW, delta=2)

    def test_modem_and_discovery(self):
        a = self.make()
        a.discovery()
        self.assertIn("homeassistant/sensor/zte_lte_modem_rsrp/config", a.c.msgs)
        self.assertEqual(a.c.msgs["homeassistant/sensor/zte_lte_orange_balance_pln/config"], "")  # Orange off
        out = a.read_modem()
        self.assertEqual(out["status"], "attention")
        self.assertEqual(out["monthly_transfer_gb"], 2.0)
        self.assertIsNone(out["rsrq"])
        self.assertEqual(out["sms_important"], 1)  # the 90-day-old one is outside the window
        attr = json.loads(a.c.msgs["zte_lte/modem/attr/sms_important"])
        self.assertIn("Ważność", attr["messages"][0]["text"])

    def test_clean_and_reboot(self):
        a = self.make()
        a.clean_sms()
        self.assertEqual(STATE["deleted"], ["3"])
        a.reboot()
        self.assertEqual(STATE["rebooted"], 1)

    def test_orange_enabled_discovery(self):
        a = self.make(orange_login="u", orange_password="p")
        a.discovery()
        cfg = json.loads(a.c.msgs["homeassistant/sensor/zte_lte_orange_balance_pln/config"])
        self.assertEqual(cfg["unit_of_measurement"], "PLN")
        self.assertIn("homeassistant/button/zte_lte_orange_refresh/config", a.c.msgs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
