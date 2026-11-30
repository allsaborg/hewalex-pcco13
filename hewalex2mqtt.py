import appdaemon.plugins.hass.hassapi as hass
import configparser
import serial
import struct
import itertools
import paho.mqtt.client as mqtt
import time
import threading

VERSION = "2026-11-30-pcco13-full-80w-v38"

# Kompletna, zweryfikowana 1:1 mapa 80 słów (160 bajtów) po sygnaturze 50 80 01 1a 78 00
FULL_80W_MAP = {
    16: ("Temp_Wlot_Skraplacza_T3", 10.0),      # 21.1 °C
    17: ("Temp_Za_Skraplaczem_T4", 10.0),       # 13.0 °C
    19: ("Temp_Wylot_Skraplacza_T6", 10.0),     # 31.9 °C
    25: ("Temp_Pokojowa_CO1_T12", 10.0),        # 10.6 °C
    26: ("Temp_Pokojowa_CO2_T13", 10.0),        # 18.1 °C
    27: ("Temp_Zewnetrzna_T14", 10.0),          # -6.5 °C
    55: ("Bieg_Pompy_Skraplacza", 1.0),         # 20
    58: ("Temp_Powietrza_Ta", 10.0),            # -8.2 °C
    59: ("Temp_Parownika_Tp", 10.0),            # -10.2 °C
    60: ("Temp_Za_Sprezarka_Td", 10.0),         # 36.7 °C
    61: ("Temp_Przed_Sprezarka_Ts", 10.0),      # -9.2 °C
    67: ("Natezenie_Pradu", 10.0),              # 5.8 A
    68: ("Napiecie_Zasilania", 1.0),            # 219 V
    69: ("Czestotliwosc_Sprezarki_Hz", 1.0),    # 85 Hz
    71: ("Cisnienie_Parownik_LP", 10.0),        # 1.9 bar
    73: ("Cisnienie_Skraplacz_HP", 10.0),       # 10.9 bar
    74: ("Status_Defrost", 1.0),                # 0 / 1
}


def item_at(seq, idx: int) -> int:
    return next(itertools.islice(seq, idx, idx + 1))


class Hewalex2MQTT(hass.Hass):
    """Production 80-word Geco sniffer for Hewalex PCCO 13kW on RS485-1."""

    def initialize(self):
        self.log(f"Starting Hewalex RS485-1 Full Sniffer - version {VERSION}")
        self.MessageCache = {}
        self.stop_event = threading.Event()
        self.last_success = time.time()
        self.offline_reported = False
        self.dumped_tail = False

        self.initConfiguration()
        self.start_mqtt()

        self.sniffer_thread = threading.Thread(target=self.sniff_worker, daemon=True)
        self.sniffer_thread.start()

        self.watchdog_handle = self.run_every(self.watchdog_cb, self.datetime(), 60)

    def terminate(self):
        self.stop_event.set()
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass

    def initConfiguration(self):
        cfg = configparser.ConfigParser()
        cfg.read("/config/apps/hewalex2mqttconfig.ini")

        self._MQTT_ip = cfg["MQTT"]["MQTT_ip"]
        self._MQTT_port = cfg.getint("MQTT", "MQTT_port")
        self._MQTT_auth = cfg.getboolean("MQTT", "MQTT_authentication")
        self._MQTT_user = cfg["MQTT"]["MQTT_user"]
        self._MQTT_pass = cfg["MQTT"]["MQTT_pass"]

        raw_port = cfg.get("Pcwu", "Device_Pcwu_Port", fallback="/dev/ttyUSB0")
        self._port = raw_port if raw_port.startswith("/dev/") else "/dev/ttyUSB0"
        self._topic = cfg.get("Pcwu", "Device_Pcwu_MqttTopic", fallback="Heatpump")
        self._baudrate = 38400

    def start_mqtt(self):
        self.client = mqtt.Client(clean_session=True)
        if self._MQTT_auth:
            self.client.username_pw_set(self._MQTT_user, self._MQTT_pass)
        self.client.connect_async(self._MQTT_ip, self._MQTT_port, keepalive=60)
        self.client.loop_start()

    def publish_val(self, topic_name: str, raw_val: int, divisor: float):
        val_str = str(raw_val) if divisor == 1.0 else str(round(raw_val / divisor, 1))
        key = f"{self._topic}/{topic_name}"
        if self.MessageCache.get(key) != val_str:
            self.MessageCache[key] = val_str
            self.client.publish(key, val_str, retain=True)
            self.log(f"MQTT -> {key} = {val_str}")

    def parse_stream(self, rx_buf: bytearray):
        sig_120 = b"\x50\x80\x01\x1a\x78\x00"
        while True:
            pos = rx_buf.find(sig_120)
            if pos == -1:
                if len(rx_buf) > 16:
                    del rx_buf[:-16]
                break

            data_start = pos + 6
            data_end = data_start + 160  # 80 słów (160 bajtów)
            if len(rx_buf) < data_end:
                if pos > 0:
                    del rx_buf[:pos]
                break

            payload = bytes(rx_buf[data_start:data_end])
            del rx_buf[:data_end]

            words = struct.unpack("<80h", payload)
            if item_at(words, 0) == 2842:
                if not self.dumped_tail:
                    self.dumped_tail = True
                    self.log("TAIL WORDS (58..79): " + ", ".join(f"{i}:{item_at(words, i)}" for i in range(58, 80)))

                for w_idx, (topic_name, divisor) in FULL_80W_MAP.items():
                    raw_val = item_at(words, w_idx)
                    if w_idx == 74:
                        raw_val = 1 if (raw_val & 1) else 0
                    self.publish_val(topic_name, raw_val, divisor)

                self.last_success = time.time()
                self.offline_reported = False

    def sniff_worker(self):
        rx_buf = bytearray()
        while not self.stop_event.is_set():
            try:
                with serial.Serial(
                    self._port,
                    baudrate=self._baudrate,
                    bytesize=serial.EIGHTBITS,
                    parity=serial.PARITY_NONE,
                    stopbits=serial.STOPBITS_ONE,
                    timeout=0.1,
                ) as ser:
                    self.log(f"Full 80W Sniffer listening on {self._port} @ {self._baudrate} bps")
                    while not self.stop_event.is_set():
                        data = ser.read(512)
                        if data:
                            rx_buf.extend(data)
                            self.parse_stream(rx_buf)
                            if len(rx_buf) > 4096:
                                rx_buf.clear()
            except Exception as e:
                self.log(f"Serial sniffer error: {e}", level="WARNING")
                time.sleep(5.0)

    def watchdog_cb(self, kwargs):
        if (time.time() - self.last_success) > 60 and not self.offline_reported:
            self.offline_reported = True
            self.log("Brak ramki 50 80 01 1a 78 00 przez >1 min.", level="WARNING")
