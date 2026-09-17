import pandas as pd
from sklearn.ensemble import RandomForestClassifier
import joblib

# Sample training data
data = {
    "amount": [500, 20000, 30000, 1000, 40000],
    "hour": [14, 2, 3, 10, 1],
    "device": [0, 1, 1, 0, 1],
    "is_fraud": [0, 1, 1, 0, 1]
}

df = pd.DataFrame(data)

X = df[["amount", "hour", "device"]]
y = df["is_fraud"]

model = RandomForestClassifier()
model.fit(X, y)

joblib.dump(model, "model.pkl")

print("Model saved successfully!")