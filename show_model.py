import joblib
import matplotlib.pyplot as plt
from sklearn.tree import plot_tree

m = joblib.load("model.joblib")
plt.figure(figsize=(18, 10))
plot_tree(m["tree"], feature_names=m["features"],
          class_names=list(m["tree"].classes_),
          filled=True, rounded=True, fontsize=8)
plt.savefig("decision_tree.png", dpi=200, bbox_inches="tight")
plt.show()
