from flask import Flask, render_template, request, redirect, session
from datetime import datetime
import sqlite3
import joblib
import pandas as pd

app = Flask(__name__)

# مفتاح الجلسة
app.secret_key = "مفتاح_سري_للمشروع"

# تحميل نموذج الذكاء الاصطناعي
model = joblib.load("النموذج/نموذج_التنبؤ_بالأرباح.pkl")


# إنشاء قاعدة البيانات والجداول تلقائيًا
def init_database():

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            sales REAL,
            quantity INTEGER,
            discount REAL,
            shipping_cost REAL,
            year INTEGER,
            weeknum INTEGER,
            profit REAL,
            created_at TEXT
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]

    if count == 0:
        cursor.execute(
            "INSERT INTO users (username, password) VALUES (?, ?)",
            ("admin", "1234")
        )

    conn.commit()
    conn.close()


init_database()


# الصفحة الرئيسية
@app.route("/")
def home():

    if "username" not in session:
        return redirect("/login")

    return render_template("index.html")


# تسجيل الدخول
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        conn = sqlite3.connect("المستخدمون.db")
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE username = ? AND password = ?",
            (username, password)
        )

        user = cursor.fetchone()

        conn.close()

        if user:

            session["username"] = username

            return redirect("/")

        return render_template(
            "login.html",
            error="اسم المستخدم أو كلمة المرور غير صحيحة"
        )

    return render_template("login.html")


# التنبؤ بالأرباح
@app.route("/predict", methods=["POST"])
def predict():

    if "username" not in session:
        return redirect("/login")

    sales = float(request.form["sales"])
    quantity = int(request.form["quantity"])
    discount = float(request.form["discount"])
    shipping_cost = float(request.form["shipping_cost"])
    year = int(request.form["year"])
    weeknum = int(request.form["weeknum"])

    data = pd.DataFrame([{
        "Sales": sales,
        "Quantity": quantity,
        "Discount": discount,
        "Shipping.Cost": shipping_cost,
        "Year": year,
        "weeknum": weeknum
    }])

    for column in model.feature_names_in_:

        if column not in data.columns:
            data[column] = 0

    data = data[model.feature_names_in_]

    prediction = model.predict(data)

    profit = round(float(prediction[0]), 2)

    # حفظ التنبؤ في السجل
    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO predictions
        (username, sales, quantity, discount, shipping_cost,
         year, weeknum, profit, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["username"], sales, quantity, discount,
            shipping_cost, year, weeknum, profit,
            datetime.now().strftime("%Y-%m-%d %H:%M")
        )
    )

    conn.commit()
    conn.close()

    return render_template(
        "result.html",
        profit=profit,
        sales=sales,
        quantity=quantity,
        discount=discount,
        shipping_cost=shipping_cost,
        year=year,
        weeknum=weeknum
    )


# سجل التنبؤات
@app.route("/history")
def history():

    if "username" not in session:
        return redirect("/login")

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT id, created_at, sales, quantity, discount,
               shipping_cost, year, weeknum, profit
        FROM predictions
        ORDER BY id DESC
        """
    )

    rows = cursor.fetchall()

    conn.close()

    return render_template("history.html", rows=rows)


# لوحة التحكم
@app.route("/dashboard")
def dashboard():

    if "username" not in session:
        return redirect("/login")

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT COUNT(*), AVG(profit),
               SUM(CASE WHEN profit > 0 THEN 1 ELSE 0 END),
               SUM(CASE WHEN profit < 0 THEN 1 ELSE 0 END)
        FROM predictions
        """
    )

    total, avg, gains, losses = cursor.fetchone()

    cursor.execute(
        "SELECT created_at, profit FROM predictions ORDER BY id DESC LIMIT 10"
    )

    last = cursor.fetchall()[::-1]

    conn.close()

    return render_template(
        "dashboard.html",
        total=total or 0,
        avg=round(avg or 0, 2),
        gains=gains or 0,
        losses=losses or 0,
        labels=[r[0] for r in last],
        values=[r[1] for r in last]
    )


# عن النظام
@app.route("/about")
def about():

    if "username" not in session:
        return redirect("/login")

    return render_template("about.html")


# دليل الاستخدام
@app.route("/guide")
def guide():

    if "username" not in session:
        return redirect("/login")

    return render_template("guide.html")


# تسجيل الخروج
@app.route("/logout")
def logout():

    session.pop("username", None)

    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)