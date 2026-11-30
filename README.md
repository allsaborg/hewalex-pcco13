# hewalex-pcco13
# Integracja pompy ciepła Hewalex PCCO (10 / 13 kW) z Home Assistant (RS485-1 -> MQTT)

Ten projekt pozwala na **bezpieczny podgląd na żywo** wszystkich parametrów pompy ciepła Hewalex PCCO (sterownik G426 + jednostka zewnętrzna) w **Home Assistant** bez korzystania z chmury eKontrol.

Skrypt działa jako **pasywny podsłuch (sniffer)** na magistrali **RS485-1** – niczego nie wysyła i nie zakłóca pracy sterownika. Po prostu „podsłuchuje” rozmowę między sterownikiem w domu a jednostką zewnętrzną i wysyła odczytane temperatury, ciśnienia, obroty sprężarki i zużycie prądu do Home Assistanta.

---

## Co jest potrzebne?

1. **Konwerter USB -> RS485** (np. najtańszy adapter na układzie CH340 lub FT232 podłączany do portu USB serwera z Home Assistantem).
2. **Kabel dwużyłowy** (np. skrętka komputerowa) do podłączenia konwertera ze sterownikiem pompy ciepła.
3. Zainstalowane w Home Assistant dwa darmowe dodatki (Add-ons):
   * **Mosquitto broker** (serwer MQTT)
   * **AppDaemon** (uruchamia nasz skrypt w Pythonie)

---

## Krok 1: Podłączenie kabelków (Hardware)

> **WAŻNE:** Przed podłączaniem przewodów wyłącz zasilanie sterownika pompy ciepła dla bezpieczeństwa!

1. W sterowniku pompy ciepła (moduł PG-426) znajdź złącze komunikacyjne **RS485-1** (to jest to samo złącze, którym sterownik komunikuje się z jednostką zewnętrzną – wpinamy się równolegle pod te same zaciski).
2. Połącz konwerter USB-RS485 ze sterownikiem dwoma przewodami:
   * Zacisk **A** w konwerterze ---> zacisk **A** w złączu **RS485-1**
   * Zacisk **B** w konwerterze ---> zacisk **B** w złączu **RS485-1**
   *(Jeśli po uruchomieniu nie będzie odczytów, zamień miejscami przewody A i B – nic się nie uszkodzi).*
3. Wepnij konwerter do portu USB w swoim komputerze / terminalu z Home Assistantem.

---

## Krok 2: Konfiguracja dodatku AppDaemon

1. W Home Assistant wejdź w **Ustawienia -> Dodatki -> Sklep z dodatkami** i zainstaluj **AppDaemon** (oraz **Mosquitto broker**, jeśli jeszcze go nie masz).
2. Wejdź w ustawienia dodatku **AppDaemon**, przejdź do zakładki **Konfiguracja** i w polu `python_packages` dopisz biblioteki potrzebne do obsługi portu USB i MQTT:
   ```yaml
   python_packages:
     - pyserial
     - paho-mqtt
   ```
3. Zapisz konfigurację i **uruchom dodatek AppDaemon**.
4. Sprawdź w **Ustawienia -> System -> Sprzęt -> Cały sprzęt**, pod jaką nazwą system wykrył Twój konwerter USB (zazwyczaj jest to `/dev/ttyUSB0` lub `/dev/ttyUSB1`).

---

## Krok 3: Wgranie plików projektu

Za pomocą dodatku **File Editor** lub **Studio Code Server** wejdź do folderu `/config/apps/` w Home Assistant i wgraj tam **3 pliki** z tego repozytorium:

1. **`hewalex2mqtt.py`** – główny program odczytujący dane z pompy.
2. **`hewalex2mqttconfig.ini`** – plik z ustawieniami.
3. **`apps.yaml`** – plik informujący AppDaemon, że ma uruchomić nasz skrypt.

### Edycja pliku `hewalex2mqttconfig.ini`
Otwórz plik `/config/apps/hewalex2mqttconfig.ini` i wpisz swoje dane dostępowe do brokera MQTT oraz port USB:

```ini
[MQTT]
MQTT_ip = 127.0.0.1
MQTT_port = 1883
MQTT_authentication = True
MQTT_user = TWOJ_UZYTKOWNIK_MQTT
MQTT_pass = TWOJE_HASLO_MQTT

[Pcwu]
Device_Pcwu_Port = /dev/ttyUSB0
Device_Pcwu_MqttTopic = Heatpump
```
*(Prędkość transmisji jest ustawiona w skrypcie na sztywno na **38400 bps**, ponieważ z taką prędkością pracuje magistrala RS485-1 w pompach Hewalex PCCO).*

---

## Krok 4: Sprawdzenie czy działa

1. Po zapisaniu plików wejdź w **Dodatki -> AppDaemon -> Logi**.
2. Jeśli wszystko jest dobrze podłączone, w ciągu kilku sekund zobaczysz wpisy:
   ```text
   INFO hewalex2mqtt: Full 80W Sniffer listening on /dev/ttyUSB0 @ 38400 bps
   INFO hewalex2mqtt: MQTT -> Heatpump/Temp_Wylot_Skraplacza_T6 = 32.5
   INFO hewalex2mqtt: MQTT -> Heatpump/Czestotliwosc_Sprezarki_Hz = 85
   ```
3. Od tego momentu dane są wysyłane do Home Assistanta pod tematem `Heatpump/...`.

---

## Lista odczytywanych parametrów (tematy MQTT)

| Temat MQTT | Opis parametru | Jednostka |
| :--- | :--- | :--- |
| `Heatpump/Temp_Wlot_Skraplacza_T3` | Temperatura wody na wlocie do skraplacza (powrót) | `°C` |
| `Heatpump/Temp_Wylot_Skraplacza_T6` | Temperatura wody na wylocie ze skraplacza (zasilanie) | `°C` |
| `Heatpump/Temp_Za_Skraplaczem_T4` | Temperatura czynnika za skraplaczem | `°C` |
| `Heatpump/Temp_Pokojowa_CO1_T12` | Temperatura pokojowa obieg CO1 | `°C` |
| `Heatpump/Temp_Pokojowa_CO2_T13` | Temperatura pokojowa obieg CO2 | `°C` |
| `Heatpump/Temp_Zewnetrzna_T14` | Temperatura zewnętrzna (czujnik sterownika) | `°C` |
| `Heatpump/Bieg_Pompy_Skraplacza` | Bieg / wysterowanie pompy obiegowej | `%` |
| `Heatpump/Temp_Powietrza_Ta` | Temperatura powietrza na wlocie do jednostki zewn. | `°C` |
| `Heatpump/Temp_Parownika_Tp` | Temperatura parownika | `°C` |
| `Heatpump/Temp_Za_Sprezarka_Td` | Temperatura gorącego gazu za sprężarką | `°C` |
| `Heatpump/Temp_Przed_Sprezarka_Ts` | Temperatura gazu przed sprężarką | `°C` |
| `Heatpump/Natezenie_Pradu` | Aktualny pobór prądu przez pompę | `A` |
| `Heatpump/Napiecie_Zasilania` | Napięcie sieci zasilającej | `V` |
| `Heatpump/Czestotliwosc_Sprezarki_Hz` | Częstotliwość pracy sprężarki (0 = postój) | `Hz` |
| `Heatpump/Cisnienie_Parownik_LP` | Ciśnienie niskie (parownik) | `bar` |
| `Heatpump/Cisnienie_Skraplacz_HP` | Ciśnienie wysokie (skraplacz) | `bar` |
| `Heatpump/Status_Defrost` | Status odszraniania parownika (`0` = praca, `1` = defrost) | `0/1` |

---

## Najczęstsze problemy i rozwiązania

* **Brak wpisów `MQTT -> ...` w logach AppDaemon:**
  * Zamień miejscami przewody **A** i **B** w konwerterze USB-RS485.
  * Upewnij się, że wpiąłeś się pod złącze **RS485-1** (a nie RS485-2, które ma inną prędkość).
  * Sprawdź w ustawieniach sprzętu HA, czy konwerter nie zmienił nazwy z `/dev/ttyUSB0` na `/dev/ttyUSB1`.
* **Błąd `No module named 'serial'` lub `'paho'` w logach:**
  * Upewnij się, że w konfiguracji dodatku AppDaemon dopisałeś `pyserial` oraz `paho-mqtt` i zrestartowałeś dodatek.
