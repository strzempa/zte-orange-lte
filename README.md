🇬🇧 **English** | 🇵🇱 [Polski](README.pl.md)

# zte-orange-lte — ZTE LTE modem and Orange prepaid in Home Assistant

A Home Assistant add-on for a **backup LTE link on a prepaid SIM**: it reads the ZTE modem (signal, network, monthly transfer, SMS from the operator) and, optionally, the **Mój Orange** prepaid account (balance, how long you can make and receive calls, mobile data left). Everything goes to **MQTT with auto-discovery**.

The Orange login asks for a one-time SMS code. The add-on reads that code from the same modem, so the login runs unattended. The session is kept between runs, so a new code is needed only when Orange ends the session.

Tested on **ZTE MF286** with Orange Polska firmware. Other ZTE routers with the same `goform` web API (MF283, MF286R, MF289…) should work too.

## Installing

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fstrzempa%2Fzte-orange-lte)

1. **Settings → Add-ons → Add-on store → ⋮ → Repositories** → add `https://github.com/strzempa/zte-orange-lte`.
2. Install **ZTE LTE + Orange to MQTT**. The **Mosquitto broker** add-on is required (or set `mqtt_override`).
3. Set `modem_host` and `modem_password`. For the Orange part, also set `orange_login`, `orange_password` and, if the account has several numbers, `orange_number`. Start the add-on.

## Entities

**LTE modem:** Operator, Network type, Connection, Signal bars, RSRP, RSRQ, SNR, SMS unread, Monthly transfer (GB), Important SMS (count; the messages are in attributes), Status (`ok` / `attention` / `no password` / `login failed` / `error`).
Buttons: **Refresh**, **Reboot modem**, **Delete old SMS**.

**Orange prepaid** (only with Orange login set): Balance (PLN), Data left (GB), Data package valid until, Outgoing calls until, Incoming calls until, Status. Button: **Refresh Orange**.

"Important SMS" are operator messages from the last `sms_important_days` days that match `sms_important_pattern` (by default Polish words about validity, balance, top-up and blocking). Use them for an automation such as "the SIM is about to expire — top it up".

## Options

| Option | Default | |
|---|---|---|
| `modem_host` | 192.168.0.1 | ZTE web UI address |
| `modem_password` | — | web UI password; without it only basic status is read |
| `modem_interval` | 300 s | how often to read the modem |
| `sms_keep_days` | 60 | SMS older than this are deleted once a day and with the button. The inbox of these modems is small; a full inbox can block new SMS, including the Orange login code. |
| `sms_important_days`, `sms_important_pattern` | 35, see config | which SMS count as important |
| `orange_login`, `orange_password` | — | Mój Orange; empty = the Orange part is off |
| `orange_number` | — | prepaid number, if the account has several |
| `orange_interval_h` | 24 h | how often to read Mój Orange |
| `base_topic` | zte_lte | MQTT topic |

## Security and limits

- Passwords live only in the add-on options and are never written to the log.
- Mój Orange is used **read-only**: one login attempt per run, and nothing is ever bought, activated or changed.
- Both the ZTE web API and the Mój Orange pages are unofficial. When the firmware or the website changes, the add-on reports an error in `Status` instead of guessing.

## Tests

`python3 zte_orange_lte/test_app.py` — uses a fake modem on localhost; no network, modem or broker needed.

## Support

zte-orange-lte is free and has no ads. If it saved your backup LTE from running out on you, you can buy me a coffee:

[![Buy me a coffee on Ko-fi](https://img.shields.io/badge/Ko--fi-Buy%20me%20a%20coffee-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/strzempa)
[![Sponsor on GitHub](https://img.shields.io/badge/GitHub%20Sponsors-%E2%9D%A4-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/strzempa)

## License

MIT — see [LICENSE](LICENSE). Not affiliated with ZTE or Orange Polska.
