import time
import network
from machine import Pin, PWM, SPI

try:
    import urequests as requests
except ImportError:
    import requests

# =====================================================================
# CONFIG - edit before uploading
# =====================================================================
WIFI_SSID = "YOUR_WIFI_NAME"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

# Laptop's IP on the same network (run `hostname -I` on the laptop)
SERVER_URL = "http://192.168.1.8:8000"
DEVICE_NAME = "door1"

# Pins
RFID_SCK = 18
RFID_MOSI = 23
RFID_MISO = 19
RFID_SS = 5
RFID_RST = 22
BUZZER_PIN = 25
LED_OK_PIN = None    # e.g. 26 if you add a green LED
LED_ERR_PIN = None   # e.g. 27 if you add a red LED

DEBOUNCE_MS = 3000   # ignore the same card for this long after a scan
HTTP_TIMEOUT = 15    # seconds; face verification takes a few seconds


# =====================================================================
# RC522 RFID DRIVER (trimmed from wendlers/micropython-mfrc522)
# =====================================================================
class MFRC522:
    OK = 0
    NOTAGERR = 1
    ERR = 2
    REQIDL = 0x26
    REQALL = 0x52

    def __init__(self, sck, mosi, miso, rst, cs, spi_id=2, baudrate=1000000):
        self.cs = Pin(cs, Pin.OUT)
        self.rst = Pin(rst, Pin.OUT)
        self.cs.value(1)
        self.spi = SPI(spi_id, baudrate=baudrate, polarity=0, phase=0,
                       sck=Pin(sck), mosi=Pin(mosi), miso=Pin(miso))
        self.rst.value(0)
        self.rst.value(1)
        self.init()

    def _wreg(self, reg, val):
        self.cs.value(0)
        self.spi.write(bytes([(reg << 1) & 0x7E, val & 0xFF]))
        self.cs.value(1)

    def _rreg(self, reg):
        self.cs.value(0)
        self.spi.write(bytes([((reg << 1) & 0x7E) | 0x80]))
        val = self.spi.read(1)
        self.cs.value(1)
        return val[0]

    def _sflags(self, reg, mask):
        self._wreg(reg, self._rreg(reg) | mask)

    def _cflags(self, reg, mask):
        self._wreg(reg, self._rreg(reg) & (~mask & 0xFF))

    def _tocard(self, cmd, send):
        recv = []
        bits = 0
        irq_en = wait_irq = 0
        stat = self.ERR
        if cmd == 0x0E:      # MFAuthent
            irq_en, wait_irq = 0x12, 0x10
        elif cmd == 0x0C:    # Transceive
            irq_en, wait_irq = 0x77, 0x30

        self._wreg(0x02, irq_en | 0x80)
        self._cflags(0x04, 0x80)
        self._sflags(0x0A, 0x80)   # flush FIFO
        self._wreg(0x01, 0x00)     # idle
        for c in send:
            self._wreg(0x09, c)
        self._wreg(0x01, cmd)
        if cmd == 0x0C:
            self._sflags(0x0D, 0x80)   # StartSend

        i = 2000
        while True:
            n = self._rreg(0x04)
            i -= 1
            if i == 0 or (n & 0x01) or (n & wait_irq):
                break
        self._cflags(0x0D, 0x80)

        if i:
            if (self._rreg(0x06) & 0x1B) == 0x00:
                stat = self.OK
                if n & irq_en & 0x01:
                    stat = self.NOTAGERR
                elif cmd == 0x0C:
                    n = self._rreg(0x0A)
                    lbits = self._rreg(0x0C) & 0x07
                    bits = (n - 1) * 8 + lbits if lbits else n * 8
                    n = max(1, min(n, 16))
                    for _ in range(n):
                        recv.append(self._rreg(0x09))
        return stat, recv, bits

    def init(self):
        self._wreg(0x01, 0x0F)   # soft reset
        self._wreg(0x2A, 0x8D)
        self._wreg(0x2B, 0x3E)
        self._wreg(0x2D, 30)
        self._wreg(0x2C, 0)
        self._wreg(0x15, 0x40)
        self._wreg(0x11, 0x3D)
        self._sflags(0x14, 0x03)  # antenna on

    def request(self, mode=REQIDL):
        self._wreg(0x0D, 0x07)
        stat, recv, bits = self._tocard(0x0C, [mode])
        if stat != self.OK or bits != 0x10:
            stat = self.ERR
        return stat, bits

    def anticoll(self):
        self._wreg(0x0D, 0x00)
        stat, recv, bits = self._tocard(0x0C, [0x93, 0x20])
        if stat == self.OK:
            if len(recv) == 5:
                chk = 0
                for b in recv[:4]:
                    chk ^= b
                if chk != recv[4]:
                    stat = self.ERR
            else:
                stat = self.ERR
        return stat, recv

    def read_uid(self):
        """Return the card UID as an uppercase hex string, or None if no card."""
        stat, _ = self.request(self.REQIDL)
        if stat != self.OK:
            return None
        stat, raw = self.anticoll()
        if stat != self.OK:
            return None
        return "".join("%02X" % b for b in raw[:4])


# =====================================================================
# WI-FI
# =====================================================================
wlan = network.WLAN(network.STA_IF)


def wifi_ensure(timeout_s=20):
    """Connect (or reconnect) to Wi-Fi. Returns True when connected."""
    wlan.active(True)
    if wlan.isconnected():
        return True
    print("Connecting to Wi-Fi", WIFI_SSID)
    try:
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
    except OSError as e:
        print("connect error:", e)
    for _ in range(timeout_s * 2):
        if wlan.isconnected():
            print("Wi-Fi OK, ESP32 IP:", wlan.ifconfig()[0])
            return True
        time.sleep(0.5)
    print("Wi-Fi FAILED")
    return False


# =====================================================================
# BUZZER (passive => needs PWM tone) + optional LEDs
# =====================================================================
buzzer = PWM(Pin(BUZZER_PIN))
buzzer.duty_u16(0)

led_ok = Pin(LED_OK_PIN, Pin.OUT) if LED_OK_PIN is not None else None
led_err = Pin(LED_ERR_PIN, Pin.OUT) if LED_ERR_PIN is not None else None


def tone(freq, ms, gap=40):
    buzzer.freq(freq)
    buzzer.duty_u16(32768)
    time.sleep_ms(ms)
    buzzer.duty_u16(0)
    time.sleep_ms(gap)


def beep(kind):
    if kind == "granted":        # happy rising chirp
        tone(1500, 100); tone(2500, 150)
    elif kind == "denied":       # three low beeps (face did not match)
        for _ in range(3):
            tone(400, 150, 100)
    elif kind == "unknown":      # one long low beep (card not enrolled)
        tone(300, 800)
    elif kind == "read":         # short tick: card detected
        tone(2000, 40)
    elif kind == "boot":
        tone(1000, 80); tone(1500, 80); tone(2000, 80)
    else:                        # error / busy / no network
        tone(1000, 100); tone(500, 100); tone(1000, 100)


def led(kind):
    if led_ok:
        led_ok.value(1 if kind == "granted" else 0)
    if led_err:
        led_err.value(0 if kind == "granted" else 1)


def led_off():
    if led_ok:
        led_ok.value(0)
    if led_err:
        led_err.value(0)


# =====================================================================
# SERVER
# =====================================================================
def send_scan(uid):
    r = requests.post(SERVER_URL + "/scan",
                      json={"uid": uid, "device": DEVICE_NAME},
                      timeout=HTTP_TIMEOUT)
    try:
        return r.json().get("result", "error")
    finally:
        r.close()


# =====================================================================
# MAIN LOOP
# =====================================================================
reader = MFRC522(sck=RFID_SCK, mosi=RFID_MOSI, miso=RFID_MISO, rst=RFID_RST, cs=RFID_SS)
wifi_ensure()
beep("boot")
print("Ready. Tap a card.")

last_uid, last_time = None, 0
while True:
    uid = reader.read_uid()
    now = time.ticks_ms()
    if uid and not (uid == last_uid and time.ticks_diff(now, last_time) < DEBOUNCE_MS):
        print("Card:", uid)
        beep("read")
        if not wifi_ensure(timeout_s=5):
            result = "error"
        else:
            try:
                result = send_scan(uid)
            except Exception as e:
                print("HTTP error:", e)
                result = "error"
        print("Result:", result)
        led(result)
        beep(result)
        time.sleep_ms(1000)
        led_off()
        last_uid, last_time = uid, time.ticks_ms()   # debounce counted from end of scan
    time.sleep_ms(100)
