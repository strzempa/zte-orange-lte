# ZTE LTE + Orange to MQTT

Full description (EN/PL): https://github.com/strzempa/zte-orange-lte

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

