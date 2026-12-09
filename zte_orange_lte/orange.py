"""Mój Orange (orange.pl) for a prepaid ("na kartę") number: balance, validity, data left.

Login flow (2026): /twojekonto/login/init -> /login/action (password) -> /login/action (SMS code)
-> /login/completed (ADD_DEVICE). The SMS code is read from the LTE modem by a callback, so the
whole flow runs unattended. Session cookies are kept between runs, so a code is needed only when
Orange ends the session. One login attempt per run; nothing is ever bought or changed.
"""
import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

OR = "https://www.orange.pl"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def text(h):
    h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def number(s):
    return float(s.replace(" ", "").replace(",", ".")) if s else None


class Orange:
    def __init__(self, login, password, msisdn, cookie_file, code_provider):
        self.login, self.password = login, password
        self.msisdn = re.sub(r"\D", "", msisdn or "")[-9:]
        self.code_provider = code_provider
        self.jar = http.cookiejar.LWPCookieJar(cookie_file)
        try:
            self.jar.load(ignore_discard=True, ignore_expires=True)
        except Exception:
            pass
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def req(self, url, data=None, js=False, hdr=None, t=20):
        h = {"User-Agent": UA, "Accept-Language": "pl-PL,pl;q=0.9"}
        if js:
            h.update({"Content-Type": "application/json", "Accept": "application/json, text/plain, */*",
                      "Origin": OR, "Referer": OR + "/twojekonto/"})
            data = json.dumps(data).encode()
        if hdr:
            h.update(hdr)
        r = self.op.open(urllib.request.Request(url, data=data, headers=h), timeout=t)
        return r.read().decode("utf-8", "replace"), r.geturl()

    def logged_in(self):
        try:
            return "Dostępna kwota" in text(self.req(OR + "/moj-orange/ajax/waspDashStatus/init")[0])
        except Exception:
            return False

    def _login(self, info):
        if not self.login or not self.password:
            raise RuntimeError("orange_login / orange_password not set")
        base = OR + "/twojekonto"
        r = json.loads(self.req(base + "/login/init", {"login": self.login}, js=True)[0])
        steps, state = [], None
        for _ in range(6):
            if r.get("state"):
                state = r.get("state")
            action = r.get("requireAction") or r.get("requiredAction")
            if not action:
                raise RuntimeError("no login step, status=%s" % r.get("status"))
            steps.append(action)
            if action == "LOGIN_2FA_PASSWORD":
                r = json.loads(self.req(base + "/login/action", {"action": action, "executionId": r.get("executionId"),
                                                                  "state": r.get("state"), "login": self.login,
                                                                  "password": self.password}, js=True)[0])
            elif action in ("LOGIN_2FA_SMS", "SMS_CODE"):
                code = self.code_provider(time.time())
                if not code:
                    raise RuntimeError("SMS code did not arrive in time")
                r = json.loads(self.req(base + "/login/action", {"action": action, "executionId": r.get("executionId"),
                                                                  "state": r.get("state"), "otp": code}, js=True)[0])
            elif action == "COMPLETED":
                url = r.get("redirectUrl")
                if r.get("deviceToken"):
                    variants = [
                        {"action": "ADD_DEVICE", "state": state, "authenticationId": r.get("authenticationId"),
                         "deviceToken": r.get("deviceToken")},
                        {"action": "SESSION", "state": state, "authenticationId": r.get("authenticationId")},
                        {"action": "ADD_DEVICE", "authenticationId": r.get("authenticationId"),
                         "deviceToken": r.get("deviceToken")},
                        {"action": "SESSION", "authenticationId": r.get("authenticationId")},
                    ]
                    for d in variants:
                        try:
                            url = json.loads(self.req(base + "/login/completed", d, js=True)[0]).get("redirectUrl") or url
                            break
                        except urllib.error.HTTPError:
                            continue
                if url:
                    self.req(urllib.parse.urljoin(base + "/", url))
                    self.req(OR + "/moj-orange/uslugi-na-karte")
                break
            else:
                raise RuntimeError("unsupported login step: %s" % action)
        info["login_steps"] = steps

    def _select_account(self, info):
        """Accounts with several numbers: switch Mój Orange to the configured one."""
        if not self.msisdn:
            return
        h, _ = self.req(OR + "/moj-orange/ajax/waspDashTariff/init")
        if self.msisdn in re.sub(r"\D", "", text(h)):
            return
        page, _ = self.req(OR + "/moj-orange/uslugi-na-karte")
        csrf = (re.search(r'id="CSRFToken"[^>]*value="([^"]+)"', page)
                or re.search(r'value="([^"]+)"[^>]*id="CSRFToken"', page))
        modal, _ = self.req(OR + "/moj-orange/changeSelectedAccountModal")
        ms = list(re.finditer(r"data-account-json\s*=\s*(\"[^\"]*\"|'[^']*')", modal))
        js = None
        for i, mm in enumerate(ms):
            end = ms[i + 1].start() if i + 1 < len(ms) else len(modal)
            if self.msisdn in re.sub(r"\D", "", text(modal[mm.end():end])):
                js = html.unescape(mm.group(1)[1:-1])
                break
        if not js:
            for i, mm in enumerate(ms):
                start = ms[i - 1].end() if i > 0 else 0
                if self.msisdn in re.sub(r"\D", "", text(modal[start:mm.start()])):
                    js = html.unescape(mm.group(1)[1:-1])
                    break
        if not js or not csrf:
            info["warning"] = "could not switch account"
            return
        self.req(OR + "/moj-orange/changeSelectedAccount", js.encode(),
                 hdr={"Content-Type": "application/json", "CSRFToken": csrf.group(1),
                      "X-Requested-With": "XMLHttpRequest", "Referer": OR + "/moj-orange/uslugi-na-karte"})

    def read(self):
        info = {"ok": False, "error": ""}
        try:
            if self.logged_in():
                info["session"] = "reused"
            else:
                info["session"] = "new login"
                self._login(info)
                for _ in range(4):
                    if self.logged_in():
                        break
                    time.sleep(2)
                    try:
                        self.req(OR + "/moj-orange/uslugi-na-karte")
                    except Exception:
                        pass
                if not self.logged_in():
                    raise RuntimeError("login did not create a session")
            self._select_account(info)
            a = text(self.req(OR + "/moj-orange/ajax/waspDashStatus/init")[0])
            b = text(self.req(OR + "/moj-orange/ajax/waspDashTariff/init")[0])
            info["number_ok"] = (not self.msisdn) or self.msisdn in re.sub(r"\D", "", b)
            m = re.search(r"Dostępna kwota\s*([\d ,]+)\s*zł", a)
            info["balance_pln"] = number(m.group(1)) if m else None
            m = re.search(r"dzwonić przez:\s*(\d+)\s*dni\s*\(([\d.]+)\)", a)
            info["outgoing_until"], info["outgoing_days"] = (m.group(2), int(m.group(1))) if m else (None, None)
            m = re.search(r"odbierać przez:\s*(\d+)\s*dni\s*\(([\d.]+)\)", a)
            info["incoming_until"], info["incoming_days"] = (m.group(2), int(m.group(1))) if m else (None, None)
            m = re.search(r"Internet:\s*(.*?)\s*([\d ,]+)\s*(GB|MB)\s+W tym", b)
            if m:
                v = number(m.group(2))
                info["data_left_gb"] = round(v / 1024, 2) if m.group(3) == "MB" else v
                info["package"] = m.group(1)[:60]
            else:
                info["data_left_gb"], info["package"] = None, None
            m = re.search(r"Ważność pakietu\s*(\d+)\s*dni\s*\(([\d.]+)\)", b)
            info["package_until"], info["package_days"] = (m.group(2), int(m.group(1))) if m else (None, None)
            info["ok"] = info["balance_pln"] is not None and info["number_ok"]
            if not info["number_ok"]:
                info["error"] = "the account shown is not the configured number"
        except urllib.error.HTTPError as e:
            info["error"] = "HTTP %s" % e.code
        except Exception as e:
            info["error"] = str(e)[:150]
        finally:
            try:
                self.jar.save(ignore_discard=True, ignore_expires=True)
            except Exception:
                pass
        return info
