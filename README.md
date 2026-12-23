# sentinel-intrusion-detection
Physical intrusion detection for labs using ESP32, MPU6050 and RC522 RFID, with a live web dashboard and a decision tree classifier. Built with MicroPython and Flask.
# SENTINEL: RFID and IMU Intrusion Detection

Hardware: ESP32-WROOM-32, MPU6050, RC522

## Pins
RC522: SS 5, SCK 18, MOSI 23, MISO 19, RST 22
MPU6050: SDA 4, SCL 21

## Run
1. Copy mfrc522.py and main.py to the ESP32 (set Wi-Fi, server IP, card UID)
2. On the PC: pip install flask scikit-learn joblib
3. python server.py, then open http://localhost:5000
4. Record labelled data, run python train_model.py, restart the server
