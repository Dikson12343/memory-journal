from flask import Flask, render_template, request, redirect, session, url_for, jsonify
import sqlite3
import joblib
import matplotlib.pyplot as plt
import os
import hashlib
from datetime import datetime
import numpy as np
from sklearn.ensemble import IsolationForest
from PIL import Image
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "secret123"

# -------------------------
# UPLOAD FOLDER
# -------------------------
UPLOAD_FOLDER = "static/uploads"

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# -------------------------
# LOAD ML MODEL
# -------------------------
model = joblib.load("model.pkl")

# -------------------------
# DATABASE CONNECTION
# -------------------------
def connect_db():
    conn = sqlite3.connect("database.db", timeout=20, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


# -------------------------
# CREATE TABLES
# -------------------------
def create_tables():

    conn = connect_db()
    cursor = conn.cursor()

    # Transactions Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        amount REAL,
        hour INTEGER,
        device INTEGER,
        location TEXT,
        tx_count INTEGER,
        result TEXT
    )
    """)

    # Users Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        role TEXT DEFAULT 'user'
    )
    """)

    # Add role column for old database if missing
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
    except sqlite3.OperationalError:
        pass

    # Add new transaction fields for updated user page
    for column_sql in [
        "ALTER TABLE transactions ADD COLUMN vendor TEXT",
        "ALTER TABLE transactions ADD COLUMN account_number TEXT",
        "ALTER TABLE transactions ADD COLUMN txn_datetime TEXT"
    ]:
        try:
            cursor.execute(column_sql)
        except sqlite3.OperationalError:
            pass

    # Default admin account. Admin creation page is not needed for normal flow.
    cursor.execute("SELECT id FROM users WHERE username=? AND role=?", ("admin", "admin"))
    if cursor.fetchone() is None:
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            ("admin", "admin123", "admin")
        )

    conn.commit()
    conn.close()


create_tables()

# -------------------------
# ML FRAUD ANALYZER
# -------------------------
# This is an unsupervised ML model used for risk scoring.
# It learns normal transaction behaviour and marks unusual transactions as anomalies.
training_data = np.array([
    [250, 10, 0, 0.10, 1],
    [600, 12, 0, 0.20, 1],
    [1200, 14, 0, 0.30, 2],
    [2200, 18, 0, 0.40, 2],
    [4500, 20, 0, 0.50, 2],
    [800, 9, 0, 0.10, 1],
    [1500, 16, 0, 0.30, 2],
    [3000, 19, 0, 0.20, 2],
    [7000, 21, 0, 0.55, 3],
    [10000, 22, 1, 0.60, 3]
])

ml_anomaly_model = IsolationForest(
    n_estimators=120,
    contamination=0.20,
    random_state=42
)
ml_anomaly_model.fit(training_data)

known_locations = {
    "mysore": 0.10,
    "bangalore": 0.20,
    "bengaluru": 0.20,
    "mangalore": 0.30,
    "kochi": 0.40,
    "chennai": 0.50,
    "hyderabad": 0.60
}

def encode_location(location):
    key = location.strip().lower()
    if key in known_locations:
        return known_locations[key]
    return (sum(ord(ch) for ch in key) % 100) / 100

def ml_fraud_analysis(amount, hour, device, location, tx_count):
    location_code = encode_location(location)
    sample = np.array([[amount, hour, device, location_code, tx_count]])

    anomaly_prediction = ml_anomaly_model.predict(sample)[0]
    anomaly_score = ml_anomaly_model.decision_function(sample)[0]

    supervised_prediction = model.predict([[amount, hour, device]])[0]

    if hasattr(model, "predict_proba"):
        supervised_probability = float(model.predict_proba([[amount, hour, device]])[0][1])
    else:
        supervised_probability = 0.80 if supervised_prediction == 1 else 0.20

    anomaly_probability = float(np.clip((0.12 - anomaly_score) / 0.24, 0, 1))
    final_probability = round(((supervised_probability * 0.55) + (anomaly_probability * 0.45)) * 100, 2)

    risk_label = "Fraud 🚨" if final_probability >= 60 else "Safe ✅"

    baselines = {
        "Amount": 1500,
        "Time / Hour": 14,
        "Device": 0,
        "Location": 0.20,
        "Transaction Frequency": 1
    }

    current_values = {
        "Amount": amount,
        "Time / Hour": hour,
        "Device": device,
        "Location": location_code,
        "Transaction Frequency": tx_count
    }

    suspicious_area = max(
        current_values,
        key=lambda key: abs(float(current_values[key]) - float(baselines[key]))
    )

    chatbot_message = (
        f"AI Assistant: I analysed the transaction using the trained ML model. "
        f"The risk probability is {final_probability}%. "
        f"The main suspicious/error location is: {suspicious_area}. "
        f"Please verify this field before approving the transaction."
    )

    return {
        "result": f"{risk_label} (ML Risk: {final_probability}%)",
        "score": final_probability,
        "location": suspicious_area,
        "chatbot": chatbot_message,
        "anomaly": "Anomaly detected by ML model" if anomaly_prediction == -1 else "Normal pattern detected by ML model"
    }


# -------------------------
# ABOUT PAGE FIRST
# -------------------------
@app.route("/")
def about_first():
    return render_template("about.html")


# -------------------------
# HOME PAGE
# -------------------------
@app.route("/home")
def home():
    return render_template("home.html")


# -------------------------
# USER LOGIN
# -------------------------
@app.route("/user_login", methods=["GET", "POST"])
def user_login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        conn = connect_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE username=? AND password=? AND role='user'",
            (username, password)
        )

        user = cursor.fetchone()
        conn.close()

        if user:
            session["user"] = username
            session["role"] = "user"
            return redirect("/detect")
        else:
            return "Invalid User Login ❌"

    return render_template("user_login.html")


# -------------------------
# ADMIN LOGIN
# -------------------------
@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        conn = connect_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE username=? AND password=? AND role='admin'",
            (username, password)
        )

        admin = cursor.fetchone()
        conn.close()

        if admin:
            session["user"] = username
            session["role"] = "admin"
            return redirect("/dashboard")
        else:
            return "Invalid Admin Login ❌"

    return render_template("admin_login.html")


# -------------------------
# ADMIN SIGNUP DISABLED
# -------------------------
@app.route("/admin_signup", methods=["GET", "POST"])
def admin_signup():
    return redirect("/admin_login")


# Login selection page
@app.route("/login")
def login():
    return render_template("login.html")


# -------------------------
# SIGNUP
# -------------------------
@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        conn = connect_db()
        cursor = conn.cursor()

        try:

            cursor.execute(
                "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                (username, password, "user")
            )

            conn.commit()
            conn.close()

            return redirect("/user_login")

        except:

            conn.close()

            return "Username already exists ❌"

    return render_template("signup.html")


# -------------------------
# DASHBOARD
# -------------------------
@app.route("/dashboard")
def dashboard():

    if "user" not in session or session.get("role") != "admin":
        return redirect("/admin_login")

    conn = connect_db()
    cursor = conn.cursor()

    # Total Transactions
    cursor.execute("SELECT COUNT(*) FROM transactions")
    total = cursor.fetchone()[0]

    # Fraud Transactions
    cursor.execute(
        "SELECT COUNT(*) FROM transactions WHERE result LIKE 'Fraud%'"
    )

    fraud = cursor.fetchone()[0]

    # Safe Transactions
    cursor.execute(
        "SELECT COUNT(*) FROM transactions WHERE result LIKE 'Safe%'"
    )

    safe = cursor.fetchone()[0]

    # -------------------------
    # CREATE CHART
    # -------------------------
    labels = ["Fraud", "Safe"]
    values = [fraud, safe]

    if not os.path.exists("static"):
        os.makedirs("static")

    plt.figure(figsize=(5,4))

    values_for_chart = values if sum(values) > 0 else [1, 1]
    plt.pie(values_for_chart, labels=labels, autopct='%1.1f%%', startangle=90)
    plt.title("Fraud vs Safe Transactions")
    plt.axis('equal')

    plt.savefig("static/chart.png", bbox_inches='tight')

    plt.close()

    conn.close()

    return render_template(
        "dashboard.html",
        total=total,
        fraud=fraud,
        safe=safe
    )


# -------------------------
# DETECT FRAUD
# -------------------------
@app.route("/detect", methods=["GET", "POST"])
def detect():

    if "user" not in session:
        return redirect("/user_login")

    if request.method == "POST":

        amount = float(request.form["amount"])

        vendor = request.form["vendor"]

        account_number = request.form["account_number"]

        location = request.form["location"]

        txn_datetime = request.form["txn_datetime"]

        try:
            parsed_datetime = datetime.fromisoformat(txn_datetime)
            hour = parsed_datetime.hour
        except ValueError:
            hour = datetime.now().hour

        vendor_code = int(hashlib.sha256(vendor.lower().encode()).hexdigest(), 16) % 2
        account_code = int(hashlib.sha256(account_number.encode()).hexdigest(), 16) % 3 + 1

        # ML Algorithm Analysis using user-entered transaction details
        analysis = ml_fraud_analysis(
            amount,
            hour,
            vendor_code,
            location,
            account_code
        )

        result = analysis["result"]
        error_location = analysis["location"]
        chatbot_message = analysis["chatbot"]
        anomaly_message = analysis["anomaly"]

        # Save to Database
        conn = connect_db()

        cursor = conn.cursor()

        cursor.execute("""
        INSERT INTO transactions
        (amount, hour, device, location, tx_count, result, vendor, account_number, txn_datetime)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            amount,
            hour,
            vendor_code,
            location,
            account_code,
            result,
            vendor,
            account_number,
            txn_datetime
        ))

        conn.commit()

        conn.close()

        return render_template(
            "result.html",
            result=result,
            error_location=error_location,
            chatbot_message=chatbot_message,
            anomaly_message=anomaly_message
        )

    return render_template("detect.html")


# -------------------------
# IMAGE FRAUD DETECTION
# -------------------------
@app.route("/image_detect", methods=["GET", "POST"])
def image_detect():

    if "user" not in session:
        return redirect("/user_login")

    result = None
    reason = None
    image_path = None

    if request.method == "POST":

        file = request.files['image']

        amount = float(request.form['amount'])

        if file:

            filename = secure_filename(file.filename)

            image_path = os.path.join(
                app.config['UPLOAD_FOLDER'],
                filename
            )

            # Save Image
            file.save(image_path)

            # Open Image and analyse screenshot with ML-style anomaly scoring
            img = Image.open(image_path).convert("RGB")

            width, height = img.size
            gray = img.convert("L")
            pixels = np.array(gray)

            brightness = float(np.mean(pixels))
            contrast = float(np.std(pixels))
            sharpness = float(np.mean(np.abs(np.diff(pixels.astype(float), axis=0))))

            screenshot_training = np.array([
                [720, 1280, 135, 45, 8, 1200],
                [1080, 1920, 145, 52, 10, 2500],
                [900, 1600, 140, 48, 9, 3500],
                [1440, 2560, 150, 55, 11, 5000],
                [800, 1400, 138, 46, 8, 1800],
                [300, 420, 90, 12, 2, 90000],
                [250, 300, 70, 10, 1, 75000]
            ])

            screenshot_model = IsolationForest(
                n_estimators=100,
                contamination=0.25,
                random_state=42
            )
            screenshot_model.fit(screenshot_training)

            features = np.array([[width, height, brightness, contrast, sharpness, amount]])
            prediction = screenshot_model.predict(features)[0]
            score = screenshot_model.decision_function(features)[0]

            result_map = {1: "REAL ✅", -1: "FAKE 🚨"}
            result = result_map.get(prediction, "FAKE 🚨")
            confidence = round(float(np.clip((0.15 - score) / 0.30, 0, 1)) * 100, 2)

            reason = f"""
Screenshot checked with ML anomaly detection.

The model analysed image size, brightness, contrast, sharpness, and transaction amount together.
AI risk score: {confidence}%.
No fixed if/else amount rule is used for screenshot result.
"""

    return render_template(
        "image_detect.html",
        result=result,
        reason=reason,
        image_path=image_path
    )


# -------------------------
# ML AI CHATBOT
# -------------------------
@app.route("/chatbot", methods=["GET", "POST"])
def chatbot():

    if "user" not in session:
        return redirect("/user_login")

    reply = None

    if request.method == "POST":
        question = request.form["question"].lower()

        reply = (
            "AI Fraud Assistant: I can help you understand fraud risk, "
            "ML prediction, suspicious transaction location, device mismatch, "
            "high transaction frequency, and fraud report meaning. "
            "Enter transaction data in Fraud Detection to get exact ML analysis."
        )

    return render_template("chatbot.html", reply=reply)


# -------------------------
# ABOUT US
# -------------------------
@app.route("/about")
def about():
    return redirect("/")


# -------------------------
# HISTORY
# -------------------------
@app.route("/history")
def history():

    if "user" not in session:
        return redirect("/user_login")

    tx_type = request.args.get("type")

    conn = connect_db()

    cursor = conn.cursor()

    # Fraud Only
    if tx_type == "fraud":

        cursor.execute("""
        SELECT * FROM transactions
        WHERE result LIKE 'Fraud%'
        ORDER BY id DESC
        """)

    # Safe Only
    elif tx_type == "safe":

        cursor.execute("""
        SELECT * FROM transactions
        WHERE result LIKE 'Safe%'
        ORDER BY id DESC
        """)

    # All Transactions
    else:

        cursor.execute("""
        SELECT * FROM transactions
        ORDER BY id DESC
        """)

    data = cursor.fetchall()

    conn.close()

    return render_template(
        "history.html",
        data=data
    )


# -------------------------
# LOGOUT
# -------------------------
@app.route("/logout")
def logout():

    session.pop("user", None)
    session.pop("role", None)

    return redirect("/login")


# -------------------------
# RUN APP
# -------------------------
if __name__ == "__main__":

    app.run(debug=True, use_reloader=False, port=5001)