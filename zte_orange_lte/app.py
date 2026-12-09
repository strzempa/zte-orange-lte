"""zte-orange-lte: ZTE LTE modem + Mój Orange prepaid account -> MQTT (Home Assistant discovery).

- Modem (ZTE web API): signal, network, connection, monthly transfer, SMS from the operator.
- Buttons: refresh, reboot modem, delete old SMS, refresh Orange.
- Optional Mój Orange (prepaid): balance, account validity, mobile data left. The one-time SMS
  login code is read from the same modem, so the login runs unattended.

Options come from /data/options.json (Home Assistant add-on), MQTT broker from env (run.sh).
Passwords are never logged.
"""
import json
import logging
import os
import re
import signal
import threading
import time

import paho.mqtt.client as mqtt

from orange import Orange
from zte import ZTE

OPTIONS = os.environ.get("OPTIONS_FILE", "/data/options.json")
DEFAULTS = {
    "modem_host": "192.168.0.1",
    "modem_password": "",
    "modem_interval": 300,
    "sms_keep_days": 60,
    "sms_important_days": 35,
    "sms_important_pattern": r"wa[zż]no|stan konta|saldo|do[lł]aduj|wygas|zablok|ko[nń]cz",
    "orange_login": "",
    "orange_password": "",
    "orange_number": "",
    "orange_interval_h": 24,
    "base_topic": "zte_lte",
    "log_level": "info",
}

log = logging.getLogger("zte-orange-lte")


def load_options():
    o = dict(DEFAULTS)
    try:
        with open(OPTIONS, encoding="utf-8") as f:
            o.update({k: v for k, v in json.load(f).items() if v is not None})
    except FileNotFoundError:
        pass
    return o


# --- entity definitions: (key, name, unit, device_class, state_class, icon) ---
MODEM_SENSORS = [
    ("operator", "Operator", None, None, None, "mdi:sim"),
    ("network_type", "Network type", None, None, None, "mdi:signal-4g"),
    ("connection", "Connection", None, None, None, "mdi:lan-connect"),
    ("signal_bars", "Signal bars", None, None, "measurement", "mdi:signal-cellular-3"),
    ("rsrp", "RSRP", "dBm", "signal_strength", "measurement", None),
    ("rsrq", "RSRQ", "dB", None, "measurement", "mdi:signal"),
    ("snr", "SNR", "dB", None, "measurement", "mdi:signal"),
    ("sms_unread", "SMS unread", None, None, "measurement", "mdi:message-badge"),
    ("monthly_transfer_gb", "Monthly transfer", "GB", "data_size", "total", "mdi:swap-vertical"),
    ("sms_important", "Important SMS", None, None, None, "mdi:message-alert"),
    ("status", "Status", None, None, None, "mdi:router-wireless"),
]
ORANGE_SENSORS = [
    ("balance_pln", "Balance", "PLN", "monetary", None, "mdi:cash"),
    ("data_left_gb", "Data left", "GB", "data_size", "measurement", "mdi:web"),
    ("package_until", "Data package valid until", None, None, None, "mdi:calendar-clock"),
    ("outgoing_until", "Outgoing calls until", None, None, None, "mdi:phone-outgoing"),
    ("incoming_until", "Incoming calls until", None, None, None, "mdi:phone-incoming"),
    ("status", "Status", None, None, None, "mdi:account-check"),
]
BUTTONS = [
    ("refresh", "Refresh", "mdi:refresh", None),
    ("reboot", "Reboot modem", "mdi:restart", "restart"),
    ("clean_sms", "Delete old SMS", "mdi:delete-sweep", None),
    ("orange_refresh", "Refresh Orange", "mdi:refresh", None),
]


class App:
    def __init__(self, o):
        self.o = o
        self.base = o["base_topic"].strip("/")
        self.zte = ZTE(o["modem_host"], o["modem_password"])
        self.orange_on = bool(o["orange_login"] and o["orange_password"])
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.todo = set()
        self.stop = False
        cid = "zte-orange-lte-%d" % os.getpid()
        try:
            self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        except AttributeError:  # paho-mqtt < 2
            self.c = mqtt.Client(client_id=cid)
        if os.environ.get("MQTT_USER"):
            self.c.username_pw_set(os.environ["MQTT_USER"], os.environ.get("MQTT_PASSWORD") or None)
        self.c.will_set(self.base + "/availability", "offline", retain=True)
        self.c.on_connect = self.on_connect
        self.c.on_message = self.on_message

    # --- MQTT ---
    def on_connect(self, c, userdata, flags, rc, *args):
        log.info("MQTT connected")
        c.subscribe(self.base + "/button/+")
        self.discovery()
        c.publish(self.base + "/availability", "online", retain=True)

    def on_message(self, c, userdata, msg):
        key = msg.topic.rsplit("/", 1)[-1]
        log.info("button: %s", key)
        self.todo.add(key)
        self.wake.set()

    def pub(self, topic, payload, retain=True):
        if not isinstance(payload, str):
            payload = json.dumps(payload, ensure_ascii=False)
        self.c.publish(self.base + "/" + topic, payload, retain=retain)

    def discovery(self):
        avail = [{"topic": self.base + "/availability"}]
        dev_m = {"identifiers": [self.base + "_modem"], "name": "LTE modem", "manufacturer": "ZTE",
                 "configuration_url": "http://" + self.o["modem_host"]}
        dev_o = {"identifiers": [self.base + "_orange"], "name": "Orange prepaid", "manufacturer": "Orange Polska"}

        def sensor(dev, grp, key, name, unit, dc, sc, icon):
            cfg = {"name": name, "unique_id": "%s_%s_%s" % (self.base, grp, key), "device": dev,
                   "availability": avail, "state_topic": "%s/%s/state" % (self.base, grp),
                   "value_template": "{{ value_json.get('%s') }}" % key}
            if key == "status":
                cfg["json_attributes_topic"] = "%s/%s/state" % (self.base, grp)
            elif key == "sms_important":
                cfg["json_attributes_topic"] = "%s/%s/attr/%s" % (self.base, grp, key)
            for k, v in (("unit_of_measurement", unit), ("device_class", dc), ("state_class", sc), ("icon", icon)):
                if v:
                    cfg[k] = v
            self.c.publish("homeassistant/sensor/%s_%s_%s/config" % (self.base, grp, key), json.dumps(cfg), retain=True)

        for s in MODEM_SENSORS:
            sensor(dev_m, "modem", *s)
        for s in ORANGE_SENSORS:
            if self.orange_on:
                sensor(dev_o, "orange", *s)
            else:
                self.c.publish("homeassistant/sensor/%s_orange_%s/config" % (self.base, s[0]), "", retain=True)
        for key, name, icon, dc in BUTTONS:
            topic = "homeassistant/button/%s_%s/config" % (self.base, key)
            if key == "orange_refresh" and not self.orange_on:
                self.c.publish(topic, "", retain=True)
                continue
            cfg = {"name": name, "unique_id": "%s_btn_%s" % (self.base, key),
                   "device": dev_o if key.startswith("orange") else dev_m, "availability": avail,
                   "command_topic": "%s/button/%s" % (self.base, key), "payload_press": "PRESS", "icon": icon}
            if dc:
                cfg["device_class"] = dc
            self.c.publish(topic, json.dumps(cfg), retain=True)
        log.info("discovery published")

    # --- work ---
    def read_modem(self):
        out = {"status": "error", "error": ""}
        try:
            if not self.zte.logged_in():
                self.zte.login()
            out.update({k: (None if v == "" else v) for k, v in self.zte.status().items()})
            important = []
            if out.get("logged_in"):
                rx = re.compile(self.o["sms_important_pattern"], re.I)
                since = time.time() - int(self.o["sms_important_days"]) * 86400
                msgs = self.zte.sms(60)
                for m in msgs:
                    if m["ts"] and m["ts"] >= since and rx.search(m["text"]):
                        important.append({"date": time.strftime("%Y-%m-%d %H:%M", time.localtime(m["ts"])),
                                          "from": m["from"], "text": m["text"][:160]})
                out["sms_count"] = len(msgs)
                out["status"] = "attention" if important else "ok"
            else:
                out["status"] = "no password" if not self.o["modem_password"] else "login failed"
            out["sms_important"] = len(important)
            self.pub("modem/attr/sms_important", {"messages": important[:5]})
        except Exception as e:
            out["error"] = str(e)[:150]
            log.warning("modem: %s", out["error"])
        out["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.pub("modem/state", out)
        log.info("modem: %s, %s %s, bars %s, %s GB", out["status"], out.get("operator", ""),
                 out.get("network_type", ""), out.get("signal_bars", ""), out.get("monthly_transfer_gb", ""))
        return out

    def clean_sms(self):
        try:
            if not self.zte.logged_in() and not self.zte.login():
                log.warning("clean SMS: not logged in")
                return
            limit = time.time() - int(self.o["sms_keep_days"]) * 86400
            old = [m["id"] for m in self.zte.sms(500) if m["id"] and m["ts"] and m["ts"] < limit]
            n = self.zte.delete_sms(old) if old else 0
            log.info("clean SMS: %d older than %s days, deleted %d", len(old), self.o["sms_keep_days"], n)
            self.pub("modem/last_clean", {"old": len(old), "deleted": n, "when": time.strftime("%Y-%m-%d %H:%M")})
        except Exception as e:
            log.warning("clean SMS: %s", str(e)[:150])

    def reboot(self):
        try:
            if not self.zte.logged_in():
                self.zte.login()
            log.info("reboot: %s", self.zte.reboot())
        except Exception as e:
            log.warning("reboot: %s", str(e)[:150])

    def read_orange(self):
        """One login attempt per run. Never buys or changes anything."""
        o = Orange(self.o["orange_login"], self.o["orange_password"], self.o["orange_number"],
                   "/data/orange_cookies.txt", lambda since: self.zte.wait_for_code(since))
        info = o.read()
        info = {k: (None if v == "" and k != "error" else v) for k, v in info.items()}
        info["status"] = "ok" if info.get("ok") else "error"
        info["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.pub("orange/state", info)
        log.info("orange: %s, balance %s PLN, data %s GB%s", info["status"], info.get("balance_pln"),
                 info.get("data_left_gb"), (" -- " + info["error"]) if info.get("error") else "")

    def run(self):
        host = os.environ.get("MQTT_HOST", "core-mosquitto")
        port = int(os.environ.get("MQTT_PORT", "1883"))
        self.c.connect_async(host, port, 60)
        self.c.loop_start()
        next_modem = next_orange = 0.0
        next_clean = time.time() + 600
        while not self.stop:
            now = time.time()
            with self.lock:
                todo, self.todo = self.todo, set()
                if "reboot" in todo:
                    self.reboot()
                    next_modem = now + 120
                if "clean_sms" in todo or now >= next_clean:
                    self.clean_sms()
                    next_clean = now + 86400
                if "refresh" in todo or now >= next_modem:
                    self.read_modem()
                    next_modem = now + max(30, int(self.o["modem_interval"]))
                if self.orange_on and ("orange_refresh" in todo or now >= next_orange):
                    self.read_orange()
                    next_orange = now + max(1, float(self.o["orange_interval_h"])) * 3600
            self.wake.wait(min(30, max(1, next_modem - time.time())))
            self.wake.clear()
        self.c.publish(self.base + "/availability", "offline", retain=True)
        self.c.loop_stop()


def main():
    o = load_options()
    logging.basicConfig(level=getattr(logging, str(o["log_level"]).upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s")
    log.info("start: modem %s every %ss, Orange %s", o["modem_host"], o["modem_interval"],
             "on" if o["orange_login"] and o["orange_password"] else "off")
    app = App(o)

    def bye(*_):
        app.stop = True
        app.wake.set()
    signal.signal(signal.SIGTERM, bye)
    app.run()


if __name__ == "__main__":
    main()
