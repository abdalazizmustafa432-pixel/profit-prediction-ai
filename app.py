from flask import Flask, render_template, request, redirect, session, flash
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
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'accountant'
        )
    """)

    # إضافة عمود الدور لو القاعدة قديمة
    cursor.execute("PRAGMA table_info(users)")
    columns = [c[1] for c in cursor.fetchall()]

    if "role" not in columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'accountant'"
        )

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

    # المستخدمون الافتراضيون
    cursor.execute(
        "INSERT OR IGNORE INTO users (username, password, role) VALUES (?, ?, ?)",
        ("admin", "1234", "admin")
    )
    cursor.execute(
        "INSERT OR IGNORE INTO users (username, password, role) VALUES (?, ?, ?)",
        ("accountant", "1234", "accountant")
    )
    cursor.execute("UPDATE users SET role = 'admin' WHERE username = 'admin'")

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
            "SELECT username, role FROM users WHERE username = ? AND password = ?",
            (username, password)
        )

        user = cursor.fetchone()

        conn.close()

        if user:

            session["username"] = user[0]
            session["role"] = user[1]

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


# سجل التنبؤات (المدير يشوف الكل، المحاسب يشوف سجله فقط)
@app.route("/history")
def history():

    if "username" not in session:
        return redirect("/login")

    is_admin = session.get("role") == "admin"

    where = "" if is_admin else "WHERE username = ?"
    params = () if is_admin else (session["username"],)

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute(
        f"""
        SELECT id, created_at, sales, quantity, discount,
               shipping_cost, year, weeknum, profit
        FROM predictions
        {where}
        ORDER BY id DESC
        """,
        params
    )

    rows = cursor.fetchall()

    conn.close()

    return render_template("history.html", rows=rows)


# لوحة التحكم (المدير يشوف الكل، المحاسب يشوف إحصائياته فقط)
@app.route("/dashboard")
def dashboard():

    if "username" not in session:
        return redirect("/login")

    is_admin = session.get("role") == "admin"

    where = "" if is_admin else "WHERE username = ?"
    params = () if is_admin else (session["username"],)

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute(
        f"""
        SELECT COUNT(*), AVG(profit),
               SUM(CASE WHEN profit > 0 THEN 1 ELSE 0 END),
               SUM(CASE WHEN profit < 0 THEN 1 ELSE 0 END)
        FROM predictions
        {where}
        """,
        params
    )

    total, avg, gains, losses = cursor.fetchone()

    cursor.execute(
        f"""
        SELECT created_at, profit FROM predictions
        {where}
        ORDER BY id DESC LIMIT 10
        """,
        params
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


# إدارة المستخدمين (للمدير فقط)
@app.route("/users")
def users():

    if "username" not in session:
        return redirect("/login")

    if session.get("role") != "admin":
        return redirect("/")

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute("SELECT id, username, role FROM users ORDER BY id")

    rows = cursor.fetchall()

    conn.close()

    return render_template("users.html", rows=rows)


# إضافة مستخدم (للمدير فقط)
@app.route("/users/add", methods=["POST"])
def add_user():

    if session.get("role") != "admin":
        return redirect("/")

    username = request.form["username"].strip()
    password = request.form["password"].strip()
    role = request.form["role"]

    if role not in ("admin", "accountant") or not username or not password:
        flash("البيانات غير صحيحة")
        return redirect("/users")

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    try:
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
            (username, password, role)
        )
        conn.commit()
        flash("تمت إضافة المستخدم بنجاح")

    except sqlite3.IntegrityError:
        flash("اسم المستخدم موجود مسبقًا")

    conn.close()

    return redirect("/users")


# حذف مستخدم (للمدير فقط)
@app.route("/users/delete/<int:user_id>", methods=["POST"])
def delete_user(user_id):

    if session.get("role") != "admin":
        return redirect("/")

    conn = sqlite3.connect("المستخدمون.db")
    cursor = conn.cursor()

    cursor.execute("SELECT username FROM users WHERE id = ?", (user_id,))
    target = cursor.fetchone()

    if target and target[0] == session["username"]:
        flash("لا يمكنك حذف حسابك الحالي")
    elif target:
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        flash("تم حذف المستخدم")

    conn.close()

    return redirect("/users")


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

    session.clear()

    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)