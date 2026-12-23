import json, sqlite3, joblib
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.metrics import classification_report, confusion_matrix

FEATURES = ["acc_mean", "acc_std", "acc_maxdev", "gyro_mean", "gyro_std", "gyro_maxdev",
            "vib_count", "pir", "door", "rfid", "tamper", "imu_fault"]
rows = [json.loads(r[0]) for r in sqlite3.connect("sentinel.db").execute("SELECT data FROM events")]
rows = [r for r in rows if r.get("label")]
if not rows:
    raise SystemExit("No labelled data yet. Record from the dashboard first.")
X = [[r["features"][k] for k in FEATURES] for r in rows]
y = [r["label"] for r in rows]
groups = [r["session"] for r in rows]

sessions = {c: len({g for g, l in zip(groups, y) if l == c}) for c in set(y)}
print("Sessions per class:", sessions)
if len(sessions) < 2 or min(sessions.values()) < 3:
    raise SystemExit("Record at least 2 classes, 3 separate sessions each.")

tree = DecisionTreeClassifier(max_depth=6, min_samples_leaf=3, random_state=42)
# whole sessions are held out, so neighbouring windows cannot leak into the test
pred = cross_val_predict(tree, X, y, groups=groups, cv=StratifiedGroupKFold(3))
print(classification_report(y, pred, digits=4))
labels = sorted(set(y))
print(labels)
print(confusion_matrix(y, pred, labels=labels))
tree.fit(X, y)
print(export_text(tree, feature_names=FEATURES))
joblib.dump({"tree": tree, "features": FEATURES}, "model.joblib")
print("Saved model.joblib. Restart server.py.")
