import pandas as pd
import random

data = []

for i in range(1000):
    amount = random.randint(100, 50000)
    hour = random.randint(0, 23)
    device = random.randint(0, 1)  # 0=known, 1=new

    # Fraud logic (real-world inspired)
    fraud = 1 if (amount > 20000 and hour < 6 and device == 1) else 0

    data.append([amount, hour, device, fraud])

df = pd.DataFrame(data, columns=["amount", "hour", "device", "is_fraud"])
df.to_csv("data.csv", index=False)

print("Dataset created!")