🇬🇧 [English](README.md) | 🇵🇱 **Polski**

# zte-orange-lte — modem LTE ZTE i Orange na kartę w Home Assistant

Dodatek Home Assistant do **zapasowego łącza LTE na karcie prepaid**. Odczytuje modem ZTE (zasięg, sieć, transfer w miesiącu, SMS-y od operatora) i opcjonalnie konto **Mój Orange** na kartę (saldo, do kiedy możesz dzwonić i odbierać, ile internetu zostało). Wszystko trafia do **MQTT z auto-discovery**.

Logowanie do Orange wymaga jednorazowego kodu SMS. Dodatek czyta ten kod z tego samego modemu, więc logowanie działa bez Twojego udziału. Sesja jest zapamiętywana między odczytami, więc nowy kod jest potrzebny dopiero wtedy, gdy Orange zakończy sesję.

Testowane na **ZTE MF286** z oprogramowaniem Orange Polska. Inne routery ZTE z tym samym API `goform` (MF283, MF286R, MF289…) też powinny działać.

## Instalacja

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fstrzempa%2Fzte-orange-lte)

1. **Ustawienia → Dodatki → Sklep z dodatkami → ⋮ → Repozytoria** → dodaj `https://github.com/strzempa/zte-orange-lte`.
2. Zainstaluj **ZTE LTE + Orange to MQTT**. Potrzebny jest dodatek **Mosquitto broker** (albo ustaw `mqtt_override`).
3. Ustaw `modem_host` i `modem_password`. Dla części Orange ustaw też `orange_login`, `orange_password` oraz `orange_number`, jeśli na koncie jest kilka numerów. Uruchom dodatek.

## Encje

**Modem LTE:** Operator, Typ sieci, Połączenie, Kreski zasięgu, RSRP, RSRQ, SNR, Nieprzeczytane SMS-y, Transfer w miesiącu (GB), Ważne SMS-y (liczba; treść w atrybutach), Status (`ok` / `attention` / `no password` / `login failed` / `error`).
Przyciski: **Odśwież**, **Restart modemu**, **Usuń stare SMS-y**.

**Orange na kartę** (tylko z ustawionym loginem Orange): Saldo (zł), Pozostały internet (GB), Ważność pakietu, Dzwonienie do, Odbieranie do, Status. Przycisk: **Odśwież Orange**.

„Ważne SMS-y” to wiadomości od operatora z ostatnich `sms_important_days` dni pasujące do `sms_important_pattern` (domyślnie słowa o ważności, saldzie, doładowaniu i blokadzie). Przydają się do automatyzacji typu „karta zaraz wygaśnie — doładuj”.

## Opcje

| Opcja | Domyślnie | |
|---|---|---|
| `modem_host` | 192.168.0.1 | adres panelu WWW modemu ZTE |
| `modem_password` | — | hasło do panelu; bez niego tylko podstawowy stan |
| `modem_interval` | 300 s | jak często czytać modem |
| `sms_keep_days` | 60 | starsze SMS-y są usuwane raz dziennie i przyciskiem. Skrzynka tych modemów jest mała; pełna może blokować nowe SMS-y, w tym kod logowania do Orange. |
| `sms_important_days`, `sms_important_pattern` | 35, zob. config | które SMS-y są ważne |
| `orange_login`, `orange_password` | — | Mój Orange; puste = część Orange wyłączona |
| `orange_number` | — | numer na kartę, jeśli na koncie jest kilka numerów |
| `orange_interval_h` | 24 h | jak często czytać Mój Orange |
| `base_topic` | zte_lte | temat MQTT |

## Bezpieczeństwo i ograniczenia

- Hasła są tylko w opcjach dodatku i nigdy nie trafiają do logu.
- Mój Orange jest używany **tylko do odczytu**: jedna próba logowania na odczyt, nic nie jest kupowane, włączane ani zmieniane.
- API modemu ZTE i strony Mój Orange są nieoficjalne. Gdy zmieni się oprogramowanie modemu albo strona, dodatek pokaże błąd w encji `Status` zamiast zgadywać.

## Testy

`python3 zte_orange_lte/test_app.py` — z udawanym modemem na localhost, bez sieci, modemu i brokera.

## Support

zte-orange-lte jest darmowy i bez reklam. Jeśli uratował Twoje zapasowe LTE przed wygaśnięciem, możesz postawić mi kawę:

[![Buy me a coffee on Ko-fi](https://img.shields.io/badge/Ko--fi-Buy%20me%20a%20coffee-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/strzempa)
[![Sponsor on GitHub](https://img.shields.io/badge/GitHub%20Sponsors-%E2%9D%A4-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/strzempa)

## Licencja

MIT — zobacz [LICENSE](LICENSE). Projekt niezwiązany z ZTE ani Orange Polska.
