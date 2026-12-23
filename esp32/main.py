import network, time, math, ujson, os, machine, urequests
from machine import Pin, SPI, I2C
from esp32.mfrc522 import MFRC522

SSID, PASSWORD = "YOUR_WIFI", "YOUR_PASSWORD"
SERVER = "http://192.168.1.100:5000"
AUTHORISED = ["AB:12:CD:34"]
# set False for any sensor that is not wired yet
USE = {"pir": False, "vib": False, "reed": False, "tamper": False, "sd": False}
K = 4                      # adaptive threshold multiplier

spi = SPI(2, baudrate=1000000, sck=Pin(18), mosi=Pin(23), miso=Pin(19))
Pin(13, Pin.OUT, value=1)  # keep SD deselected
Pin(22, Pin.OUT, value=1)  # RC522 RST
rfid = MFRC522(spi, Pin(5, Pin.OUT, value=1))
i2c = I2C(0, sda=Pin(4), scl=Pin(21), freq=400000)
i2c.writeto_mem(0x68, 0x6B, b'\x00')
buzzer = Pin(14, Pin.OUT, value=0)
pir = Pin(32, Pin.IN, Pin.PULL_DOWN)
vib = Pin(25, Pin.IN)
reed = Pin(33, Pin.IN, Pin.PULL_UP)    # 1 = door open
tamper = Pin(26, Pin.IN, Pin.PULL_UP)  # 1 = lid open

QUEUE = "queue.jsonl"
if USE["sd"]:
    try:
        import sdcard
        os.mount(sdcard.SDCard(spi, Pin(13)), "/sd")
        QUEUE = "/sd/queue.jsonl"
    except Exception as e:
        print("SD not available, using flash:", e)
    spi.init(baudrate=1000000)

wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect(SSID, PASSWORD)

def imu():
    d = i2c.readfrom_mem(0x68, 0x3B, 14)
    v = []
    for i in range(0, 14, 2):
        x = d[i] << 8 | d[i+1]
        v.append(x - 65536 if x > 32767 else x)
    a = math.sqrt(v[0]**2 + v[1]**2 + v[2]**2) / 16384
    g = math.sqrt(v[4]**2 + v[5]**2 + v[6]**2) / 131
    return a, g

def stats(x):
    m = sum(x) / len(x)
    return m, math.sqrt(sum((i-m)**2 for i in x) / len(x)), max(abs(i-m) for i in x)

def median(x):
    s = sorted(x)
    n = len(s)
    return (s[n//2] + s[(n-1)//2]) / 2

def read_card():
    if rfid.MFRC522_Request(rfid.PICC_REQIDL)[0] == rfid.MI_OK:
        st, uid = rfid.MFRC522_Anticoll()
        if st == rfid.MI_OK:
            return ":".join("{:02X}".format(b) for b in uid[:4])

def post(rec):
    try:
        r = urequests.post(SERVER + "/api/sensor-data", data=ujson.dumps(rec),
                           headers={"Content-Type": "application/json"}, timeout=2)
        ok = r.status_code == 200
        r.close()
        return ok
    except Exception:
        return False

def flush():
    try:
        with open(QUEUE) as f:
            lines = f.readlines()
    except OSError:
        return
    sent = 0
    for line in lines[:5]:
        if not post(ujson.loads(line)):
            break
        sent += 1
    if sent == len(lines):
        os.remove(QUEUE)
    elif sent:
        with open(QUEUE, "w") as f:
            f.write("".join(lines[sent:]))

history, uid, card_time, seq = [], None, 0, 0
boot = "".join("{:02x}".format(b) for b in os.urandom(4))
print("SENTINEL running")

while True:
    acc, gyr, vcount, motion, last_vib = [], [], 0, 0, 0
    for n in range(50):                      # about 1 s at 50 Hz
        t = time.ticks_ms()
        try:
            a, g = imu()
            acc.append(a); gyr.append(g)
        except OSError:
            pass
        v = vib.value() if USE["vib"] else 0
        vcount += v and not last_vib
        last_vib = v
        motion |= pir.value() if USE["pir"] else 0
        if n % 10 == 0:
            card = read_card()
            if card:
                uid, card_time = card, time.time()
                print("Card", uid, "OK" if uid in AUTHORISED else "DENIED")
        time.sleep_ms(max(0, 20 - time.ticks_diff(time.ticks_ms(), t)))

    if uid and time.time() - card_time > 10:
        uid = None
    auth = 0 if not uid else (1 if uid in AUTHORISED else 2)
    door = reed.value() if USE["reed"] else 0
    lid = tamper.value() if USE["tamper"] else 0
    fault = 0 if len(acc) > 40 else 1
    am, astd, adev = stats(acc) if acc else (0, 0, 0)
    gm, gstd, gdev = stats(gyr) if gyr else (0, 0, 0)

    limit = 0.05
    if len(history) >= 20:
        m = median(history)
        mad = median([abs(x-m) for x in history])
        limit = max(0.02, m + K * 1.4826 * mad)
    moved = adev > 0.3 or astd > limit

    # local rules: work without Wi-Fi or the model
    if lid or fault or (auth != 1 and adev > 1.0) or (door and auth != 1 and (moved or vcount)):
        level = 3
    elif (auth == 2 and (door or motion or moved)) or (auth == 0 and (moved or door)):
        level = 2
    elif auth == 2 or (auth == 0 and (motion or vcount)):
        level = 1
    else:
        level = 0
    buzzer.value(level >= 2)

    if level == 0 and not moved:
        history = (history + [astd])[-60:]

    seq += 1
    rec = {"id": "{}-{}".format(boot, seq), "uid": uid, "local_level": level,
           "features": {"acc_mean": am, "acc_std": astd, "acc_maxdev": adev,
                        "gyro_mean": gm, "gyro_std": gstd, "gyro_maxdev": gdev,
                        "vib_count": int(vcount), "pir": motion, "door": door,
                        "rfid": auth, "tamper": lid, "imu_fault": fault}}
    if not wlan.isconnected() or not post(rec):
        if level or auth:                    # buffer events only
            with open(QUEUE, "a") as f:
                f.write(ujson.dumps(rec) + "\n")
    else:
        flush()
