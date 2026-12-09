"""ZTE LTE router/modem web API (goform) -- tested on ZTE MF286 (Orange Polska firmware).

Read-only status, SMS list, deleting SMS and reboot. The web UI password is sent
base64-encoded (that is what the ZTE web page does); the session is a cookie.
"""
import base64
import json
import re
import time
import urllib.parse
import urllib.request


def ucs2(h):
    """SMS content comes as UCS-2 hex (4 hex digits per character)."""
    try:
        return "".join(chr(int(h[i:i + 4], 16)) for i in range(0, len(h), 4))
    except Exception:
        return ""


def sms_time(date):
    """'26,12,09,13,05,22,+4' -> unix time (local)."""
    p = [int(x) for x in date.split(",")[:6]]
    while len(p) < 6:
        p.append(0)
    return time.mktime((2000 + p[0], p[1], p[2], p[3], p[4], p[5], 0, 0, -1))


class ZTE:
    def __init__(self, host, password, timeout=10):
        self.base = "http://" + host.replace("http://", "").strip("/")
        self.password = password
        self.timeout = timeout
        self.hdr = {"Referer": self.base + "/index.html", "X-Requested-With": "XMLHttpRequest"}

    def _set(self, data, t=None):
        body = urllib.parse.urlencode(dict({"isTest": "false"}, **data)).encode()
        r = urllib.request.urlopen(urllib.request.Request(self.base + "/goform/goform_set_cmd_process", data=body,
                                                          headers=self.hdr), timeout=t or self.timeout)
        return r

    def get(self, query, t=None):
        url = self.base + "/goform/goform_get_cmd_process?isTest=false&" + query + "&_=" + str(int(time.time() * 1000))
        s = urllib.request.urlopen(urllib.request.Request(url, headers=self.hdr), timeout=t or self.timeout).read()
        return json.loads(re.sub(r"[\x00-\x1f]", " ", s.decode("utf-8", "replace")))

    def login(self):
        if not self.password:
            return False
        r = self._set({"goformId": "LOGIN", "password": base64.b64encode(self.password.encode()).decode()})
        r.read()
        ck = r.headers.get_all("Set-Cookie") or []
        if ck:
            self.hdr["Cookie"] = "; ".join(c.split(";")[0] for c in ck)
        return self.logged_in()

    def logged_in(self):
        try:
            return self.get("cmd=loginfo").get("loginfo") == "ok"
        except Exception:
            return False

    def status(self):
        st = self.get("multi_data=1&cmd=loginfo,network_provider,network_type,ppp_status,signalbar,lte_rsrp,"
                      "lte_rsrq,lte_snr,rssi,sms_unread_num,monthly_rx_bytes,monthly_tx_bytes,wan_ipaddr")
        try:
            gb = round((int(st.get("monthly_rx_bytes") or 0) + int(st.get("monthly_tx_bytes") or 0)) / 1e9, 2)
        except ValueError:
            gb = None
        return {
            "logged_in": st.get("loginfo") == "ok",
            "operator": st.get("network_provider", ""),
            "network_type": st.get("network_type", ""),
            "connection": st.get("ppp_status", ""),
            "signal_bars": st.get("signalbar", ""),
            "rsrp": st.get("lte_rsrp", "") or st.get("rssi", ""),
            "rsrq": st.get("lte_rsrq", ""),
            "snr": st.get("lte_snr", ""),
            "sms_unread": st.get("sms_unread_num", ""),
            "monthly_transfer_gb": gb,
        }

    def sms(self, count=60):
        d = self.get("cmd=sms_data_total&page=0&data_per_page=%d&mem_store=1&tags=10&order_by=order+by+id+desc" % count, 30)
        out = []
        for m in d.get("messages", []):
            try:
                ts = sms_time(m.get("date", ""))
            except Exception:
                ts = None
            out.append({"id": str(m.get("id", "")), "ts": ts, "from": m.get("number", ""),
                        "text": ucs2(m.get("content", ""))})
        return out

    def delete_sms(self, ids):
        deleted = 0
        for i in range(0, len(ids), 20):
            pack = ids[i:i + 20]
            r = self._set({"goformId": "DELETE_SMS", "msg_id": ";".join(pack) + ";", "notCallback": "true"}, 15).read()
            if b"success" in r:
                deleted += len(pack)
            time.sleep(1)
        return deleted

    def reboot(self):
        return self._set({"goformId": "REBOOT_DEVICE"}, 15).read().decode("utf-8", "replace")[:60]

    def wait_for_code(self, since, budget_s=120, pattern=r"Kod:?\s*(\d{4,8})", must_contain="Orange"):
        """Poll the inbox for a one-time code SMS received after `since`."""
        end = time.time() + budget_s
        self.login()
        while time.time() < end:
            time.sleep(3)
            try:
                for m in self.sms(10):
                    if m["ts"] and m["ts"] < since - 20:
                        continue
                    k = re.search(pattern, m["text"])
                    if k and must_contain in m["text"]:
                        return k.group(1)
            except Exception:
                self.login()
        return None
