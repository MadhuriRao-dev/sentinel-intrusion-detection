import json, os, sqlite3, time
from flask import Flask, request, jsonify, send_from_directory
import joblib

app = Flask(__name__)
db = sqlite3.connect("sentinel.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, ts REAL, data TEXT)")
model = joblib.load("model.joblib") if os.path.exists("model.joblib") else None
collect = {"label": "", "session": ""}
LEVEL = {"normal": 0, "authorized": 0, "accidental": 1, "suspicious": 2,
         "forced_entry": 3, "equipment_tamper": 3, "sensor_tamper": 3}

@app.post("/api/sensor-data")
def sensor():
    d = request.get_json()
    d["prediction"], level = None, d["local_level"]
    if model:
        x = [[d["features"][k] for k in model["features"]]]
        d["prediction"] = str(model["tree"].predict(x)[0])
        level = max(level, LEVEL[d["prediction"]])   # model never lowers a local alarm
    d["level"] = level
    d.update(collect)
    with db:
        db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?)", (d["id"], time.time(), json.dumps(d)))
    return jsonify(ok=True)

@app.post("/api/label")
def label():
    name = request.get_json()["label"]
    collect.update(label=name, session=str(int(time.time())) if name else "")
    return jsonify(collect)

@app.get("/api/event-history")
def history():
    rows = db.execute("SELECT ts,data FROM events ORDER BY ts DESC LIMIT 60").fetchall()
    return jsonify(events=[dict(json.loads(d), ts=t) for t, d in rows][::-1],
                   collect=collect, model=bool(model), now=time.time())

@app.get("/")
def home():
    return send_from_directory(".", "dashboard.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
