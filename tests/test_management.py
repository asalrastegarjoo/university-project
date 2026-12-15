import sqlite3

import pytest

import database


def _setup(tmp_path):
    db = str(tmp_path / "manage.db")
    database.setup_database(db)
    return db


def test_product_crud_and_weight_validation(tmp_path):
    db = _setup(tmp_path)
    pid = database.add_new_product("مدال تست", "مدال", 3.5, db_path=db)
    assert pid > 0
    rows = database.get_products(db)
    assert any(r[0] == pid and r[3] == 3.5 for r in rows)

    database.update_product(pid, name="مدال ویرایش", category="مدال", weight=4.0, db_path=db)
    rows = database.get_products(db)
    updated = [r for r in rows if r[0] == pid][0]
    assert updated[1] == "مدال ویرایش" and updated[3] == 4.0

    database.delete_product(pid, db_path=db)
    assert all(r[0] != pid for r in database.get_products(db))

    with pytest.raises(ValueError):
        database.add_new_product("x", "y", -1, db_path=db)
    with pytest.raises(ValueError):
        database.add_new_product("x", "y", "abc", db_path=db)
    with pytest.raises(ValueError):
        database.update_product(999999, name="x", db_path=db)


def test_customer_debt_crud(tmp_path):
    db = _setup(tmp_path)
    cid = database.add_customer("مشتری تست", "09120000000", 1000, db_path=db)
    assert cid > 0
    database.update_customer(cid, name="مشتری ویرایش", debt=2500, db_path=db)
    rows = database.get_customers(db)
    row = [r for r in rows if r[0] == cid][0]
    assert row[1] == "مشتری ویرایش" and row[3] == 2500
    assert database.get_total_debt(db) >= 2500
    assert any("مشتری ویرایش" in r[0] for r in database.get_debtors(db))

    database.delete_customer(cid, db_path=db)
    assert all(r[0] != cid for r in database.get_customers(db))
    with pytest.raises(ValueError):
        database.add_customer("", "0912", 0, db_path=db)
    with pytest.raises(ValueError):
        database.add_customer("x", "0912", -5, db_path=db)


def test_sale_updates_profit_stock_and_reports(tmp_path):
    db = _setup(tmp_path)
    before = database.get_total_gold_weight(db)
    prod = [r for r in database.get_products(db) if r[1] == "دستبند کارتیه ۱۸ عیار"][0]
    before_weight = float(prod[3])
    before_sold = int(prod[4])

    sid = database.add_sale(
        "دستبند کارتیه ۱۸ عیار", 100000, 70000, sold_weight=1.0, db_path=db
    )
    assert sid > 0

    prod_after = [r for r in database.get_products(db) if r[0] == prod[0]][0]
    assert float(prod_after[3]) == before_weight - 1.0
    assert int(prod_after[4]) == before_sold + 1
    assert database.get_total_gold_weight(db) == before - 1.0

    today = database.get_sales_report(database.date.today().isoformat(), db)
    assert today["count"] >= 1 and today["amount"] >= 100000 and today["profit"] >= 30000
    summary = database.get_summary_report(db)
    assert summary["total_gold_weight"] == database.get_total_gold_weight(db)
    assert summary["total_debt"] == database.get_total_debt(db)
    assert len(summary["top_products"]) <= 3


def test_sale_rejects_negative_stock(tmp_path):
    db = _setup(tmp_path)
    with pytest.raises(ValueError):
        database.add_sale("دستبند کارتیه ۱۸ عیار", 1000, 500, sold_weight=9999, db_path=db)


def test_migration_preserves_old_data(tmp_path):
    db = str(tmp_path / "legacy.db")
    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute(
        "CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
        "category TEXT, weight REAL NOT NULL, sold_count INTEGER DEFAULT 0)"
    )
    cur.execute(
        "CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
        "phone TEXT, debt REAL NOT NULL)"
    )
    cur.execute(
        "CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, sale_date TEXT NOT NULL, "
        "item_name TEXT, amount REAL NOT NULL, cost REAL NOT NULL)"
    )
    cur.execute(
        "INSERT INTO products (name, category, weight, sold_count) VALUES (?,?,?,?)",
        ("کالای قدیمی", "مدال", 5.0, 2),
    )
    cur.execute(
        "INSERT INTO customers (name, phone, debt) VALUES (?,?,?)",
        ("مشتری قدیمی", "0912", 100),
    )
    conn.commit()
    conn.close()

    database.setup_database(db)
    assert any(r[1] == "کالای قدیمی" for r in database.get_products(db))
    assert any(r[1] == "مشتری قدیمی" for r in database.get_customers(db))
    conn = sqlite3.connect(db)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(products)").fetchall()}
    conn.close()
    assert {"sold_weight", "updated_at"}.issubset(cols)


def test_database_error_handling_missing_table(tmp_path):
    db = str(tmp_path / "empty.db")
    with pytest.raises(sqlite3.Error):
        database.get_products(db)


def test_empty_database_answers_gracefully(tmp_path):
    import assistant

    empty_db = str(tmp_path / "empty.db")
    conn = sqlite3.connect(empty_db)
    conn.execute(
        "CREATE TABLE products (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, category TEXT, "
        "weight REAL, sold_count INTEGER, sold_weight REAL DEFAULT 0, updated_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE customers (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, phone TEXT, "
        "debt REAL, updated_at TEXT)"
    )
    conn.execute(
        "CREATE TABLE sales (id INTEGER PRIMARY KEY AUTOINCREMENT, sale_date TEXT, item_name TEXT, "
        "amount REAL, cost REAL, sold_weight REAL, customer_id INTEGER)"
    )
    conn.commit()
    conn.close()

    answer, intent, conf = assistant.answer_question("موجودی طلا چقدر است؟", db_path=empty_db)
    assert intent == "inventory" and "0.00 گرم" in answer
