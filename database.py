import os
import sqlite3
from datetime import date, timedelta

DB_NAME = os.getenv("EASYJEWELRY_DB", "jewelry_pro.db")


def get_connection(db_path=None):
    """Return a SQLite connection. Uses db_path when provided, else DB_NAME."""
    return sqlite3.connect(db_path or DB_NAME)


def _table_columns(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cur.fetchall()}


def _migrate(cur):
    """Migration س兼容: ستونهای جدید را بدون حذف دادههای قبلی اضافه میکند."""
    # products: وزن فروختهشده (برای کاهش موجودی)
    cols = _table_columns(cur, "products")
    if "sold_weight" not in cols:
        cur.execute("ALTER TABLE products ADD COLUMN sold_weight REAL NOT NULL DEFAULT 0")
    if "updated_at" not in cols:
        cur.execute("ALTER TABLE products ADD COLUMN updated_at TEXT")

    # customers: زمان آخرین بروزرسانی
    cols = _table_columns(cur, "customers")
    if "updated_at" not in cols:
        cur.execute("ALTER TABLE customers ADD COLUMN updated_at TEXT")

    # sales: وزن فروختهشده و مشتری مرتبط (اختیاری)
    cols = _table_columns(cur, "sales")
    if "sold_weight" not in cols:
        cur.execute("ALTER TABLE sales ADD COLUMN sold_weight REAL")
    if "customer_id" not in cols:
        cur.execute("ALTER TABLE sales ADD COLUMN customer_id INTEGER")


def setup_database(db_path=None):
    """Create tables, apply compatible migrations, and seed initial data if empty."""
    conn = get_connection(db_path)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT,
            weight REAL NOT NULL,
            sold_count INTEGER DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            debt REAL NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_date TEXT NOT NULL,
            item_name TEXT,
            amount REAL NOT NULL,
            cost REAL NOT NULL
        )
    """)

    # Migration قبل از هر دادهنویسی تا جداول قدیمی هم ارتقا یابند
    _migrate(cur)

    cur.execute("SELECT COUNT(*) FROM products")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO products (name, category, weight, sold_count) VALUES (?, ?, ?, ?)",
            [
                ("انگشتر جواهر برلیان", "انگشتر", 4.5, 12),
                ("دستبند کارتیه ۱۸ عیار", "دستبند", 12.8, 19),
                ("گردنبند ونیزی ظریف", "گردنبند", 8.2, 7),
                ("النگو آینه‌ای تراش", "النگو", 18.4, 25),
                ("گوشواره میخی مروارید", "گوشواره", 3.1, 15),
            ],
        )

    cur.execute("SELECT COUNT(*) FROM customers")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO customers (name, phone, debt) VALUES (?, ?, ?)",
            [
                ("آقای رضایی", "09121112233", 4500000),
                ("خانم محمدی", "09123334455", 0),
                ("آقای کریمی", "09125556677", 8200000),
                ("خانم حسینی", "09127778899", 1900000),
                ("آقای نادری", "09129990011", 0),
            ],
        )

    cur.execute("SELECT COUNT(*) FROM sales")
    if cur.fetchone()[0] == 0:
        today = date.today().isoformat()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        cur.executemany(
            "INSERT INTO sales (sale_date, item_name, amount, cost) VALUES (?, ?, ?, ?)",
            [
                (today, "دستبند کارتیه ۱۸ عیار", 48000000, 41500000),
                (today, "النگو آینه‌ای تراش", 65000000, 57000000),
                (today, "انگشتر جواهر برلیان", 19000000, 16200000),
                (yesterday, "گردنبند ونیزی ظریف", 32000000, 28000000),
            ],
        )

    conn.commit()
    conn.close()


def _validate_name(name):
    if name is None or not str(name).strip():
        raise ValueError("نام نمی‌تواند خالی باشد.")
    return str(name).strip()


def _validate_nonnegative_number(value, field_name):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} باید یک عدد معتبر باشد.")
    if number < 0:
        raise ValueError(f"{field_name} نمیتواند منفی باشد.")
    return number


def get_products(db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name, category, weight, sold_count, COALESCE(sold_weight,0), updated_at "
            "FROM products ORDER BY id DESC"
        )
        return cur.fetchall()
    finally:
        conn.close()


def add_new_product(name, category, weight, db_path=None):
    name = _validate_name(name)
    weight = _validate_nonnegative_number(weight, "وزن")
    if weight <= 0:
        raise ValueError("وزن باید بزرگتر از صفر باشد.")
    now = date.today().isoformat()
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO products (name, category, weight, sold_count, sold_weight, updated_at) "
            "VALUES (?, ?, ?, 0, 0, ?)",
            (name, category or "", weight, now),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_product(product_id, name=None, category=None, weight=None, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, category, weight FROM products WHERE id=?", (product_id,))
        row = cur.fetchone()
        if row is None:
            raise ValueError("محصول یافت نشد.")
        new_name = _validate_name(name) if name is not None else row[0]
        new_cat = (str(category).strip() if category is not None else (row[1] or ""))
        new_weight = _validate_nonnegative_number(weight, "وزن") if weight is not None else float(row[2])
        if new_weight <= 0:
            raise ValueError("وزن باید بزرگتر از صفر باشد.")
        cur.execute(
            "UPDATE products SET name=?, category=?, weight=?, updated_at=? WHERE id=?",
            (new_name, new_cat, new_weight, date.today().isoformat(), product_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_product(product_id, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM products WHERE id=?", (product_id,))
        if cur.fetchone() is None:
            raise ValueError("محصول یافت نشد.")
        cur.execute("DELETE FROM products WHERE id=?", (product_id,))
        conn.commit()
    finally:
        conn.close()


def get_customers(db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, name, phone, debt, updated_at FROM customers ORDER BY id DESC"
        )
        return cur.fetchall()
    finally:
        conn.close()


def add_customer(name, phone="", debt=0, db_path=None):
    name = _validate_name(name)
    debt = _validate_nonnegative_number(debt, "بدهی")
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO customers (name, phone, debt, updated_at) VALUES (?, ?, ?, ?)",
            (name, phone or "", debt, date.today().isoformat()),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_customer(customer_id, name=None, phone=None, debt=None, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, phone, debt FROM customers WHERE id=?", (customer_id,))
        row = cur.fetchone()
        if row is None:
            raise ValueError("مشتری یافت نشد.")
        new_name = _validate_name(name) if name is not None else row[0]
        new_phone = str(phone).strip() if phone is not None else (row[1] or "")
        new_debt = _validate_nonnegative_number(debt, "بدهی") if debt is not None else float(row[2])
        cur.execute(
            "UPDATE customers SET name=?, phone=?, debt=?, updated_at=? WHERE id=?",
            (new_name, new_phone, new_debt, date.today().isoformat(), customer_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_customer(customer_id, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM customers WHERE id=?", (customer_id,))
        if cur.fetchone() is None:
            raise ValueError("مشتری یافت نشد.")
        cur.execute("DELETE FROM customers WHERE id=?", (customer_id,))
        conn.commit()
    finally:
        conn.close()


def add_sale(item_name, amount, cost, sale_date=None, sold_weight=0, customer_id=None, db_path=None):
    """ثبت فروش واقعی، بهروزرسانی تعداد فروش و کاهش وزن موجودی در صورت تعیین وزن فروختهشده."""
    item_name = _validate_name(item_name)
    amount = _validate_nonnegative_number(amount, "مبلغ فروش")
    cost = _validate_nonnegative_number(cost, "هزینه")
    sold_weight = _validate_nonnegative_number(sold_weight, "وزن فروختهشده")
    sdate = str(sale_date) if sale_date else date.today().isoformat()

    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, weight FROM products WHERE name=? ORDER BY id LIMIT 1", (item_name,))
        product = cur.fetchone()
        if product is not None and sold_weight > 0:
            if sold_weight > float(product[1]):
                raise ValueError("وزن فروختهشده نمیتواند بیشتر از موجودی محصول باشد.")
            cur.execute(
                "UPDATE products SET weight=weight-?, sold_count=sold_count+1, "
                "sold_weight=sold_weight+?, updated_at=? WHERE id=?",
                (sold_weight, sold_weight, sdate, product[0]),
            )
        elif product is not None:
            cur.execute(
                "UPDATE products SET sold_count=sold_count+1, updated_at=? WHERE id=?",
                (sdate, product[0]),
            )

        cur.execute(
            "INSERT INTO sales (sale_date, item_name, amount, cost, sold_weight, customer_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (sdate, item_name, amount, cost, sold_weight if sold_weight else None, customer_id),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_total_gold_weight(db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(SUM(weight), 0) FROM products")
        return float(cur.fetchone()[0] or 0)
    finally:
        conn.close()


def get_sales_report(report_date=None, db_path=None):
    """گزارش فروش/سود روزانه یا کلی بهصورت واقعی از جدول sales."""
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        params = ()
        where = ""
        if report_date:
            where = " WHERE sale_date=?"
            params = (str(report_date),)
        cur.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount),0), COALESCE(SUM(cost),0), "
            "COALESCE(SUM(amount-cost),0) FROM sales" + where,
            params,
        )
        count, amount, cost, profit = cur.fetchone()
        return {
            "date": str(report_date) if report_date else "all",
            "count": int(count or 0),
            "amount": float(amount or 0),
            "cost": float(cost or 0),
            "profit": float(profit or 0),
        }
    finally:
        conn.close()


def get_top_products(limit=3, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT name, category, sold_count, weight, COALESCE(sold_weight,0) "
            "FROM products ORDER BY sold_count DESC, id LIMIT ?",
            (limit,),
        )
        return cur.fetchall()
    finally:
        conn.close()


def get_total_debt(db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(SUM(debt),0) FROM customers")
        return float(cur.fetchone()[0] or 0)
    finally:
        conn.close()


def get_debtors(db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, phone, debt FROM customers WHERE debt>0 ORDER BY debt DESC")
        return cur.fetchall()
    finally:
        conn.close()


def get_summary_report(db_path=None):
    """خلاصه جامع و واقعی از دیتابیس (بدون هیچ عدد ساختگی)."""
    today = date.today().isoformat()
    return {
        "total_gold_weight": get_total_gold_weight(db_path),
        "today_sales": get_sales_report(today, db_path),
        "all_sales": get_sales_report(None, db_path),
        "total_debt": get_total_debt(db_path),
        "debtors_count": len(get_debtors(db_path)),
        "top_products": get_top_products(3, db_path),
    }


if __name__ == "__main__":
    setup_database()
    print("Database jewelry_pro.db created successfully!")
