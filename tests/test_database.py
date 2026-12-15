import os
import sqlite3

import pytest

import database


def test_setup_creates_tables_and_seeds(tmp_path):
    db = tmp_path / "test.db"
    database.setup_database(str(db))

    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {row[0] for row in cur.fetchall()}
    conn.close()

    assert {"products", "customers", "sales"}.issubset(tables)

    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM products")
    products = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM customers")
    customers = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM sales")
    sales = cur.fetchone()[0]
    conn.close()

    assert products == 5
    assert customers == 5
    assert sales == 4


def test_setup_is_idempotent(tmp_path):
    db = tmp_path / "test.db"
    database.setup_database(str(db))
    database.setup_database(str(db))  # should not duplicate seed rows

    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM products")
    products = cur.fetchone()[0]
    conn.close()

    assert products == 5


def test_add_new_product_inserts_row(tmp_path):
    db = tmp_path / "test.db"
    database.setup_database(str(db))

    database.add_new_product("مدال تست", "مدال", 2.75, db_path=str(db))

    conn = sqlite3.connect(db)
    cur = conn.cursor()
    cur.execute("SELECT name, category, weight, sold_count FROM products WHERE name=?", ("مدال تست",))
    row = cur.fetchone()
    conn.close()

    assert row == ("مدال تست", "مدال", 2.75, 0)


def test_add_new_product_rejects_invalid_input(tmp_path):
    db = tmp_path / "test.db"
    database.setup_database(str(db))

    with pytest.raises(ValueError):
        database.add_new_product("", "مدال", 2.0, db_path=str(db))
    with pytest.raises(ValueError):
        database.add_new_product("مدال", "مدال", 0, db_path=str(db))
    with pytest.raises(ValueError):
        database.add_new_product("مدال", "مدال", -1, db_path=str(db))
    with pytest.raises(ValueError):
        database.add_new_product("مدال", "مدال", "abc", db_path=str(db))


def test_default_db_name_is_not_mutated_by_db_path(tmp_path):
    # regression: using a custom db_path must not break the module default
    original = database.DB_NAME
    db = tmp_path / "isolated.db"
    database.setup_database(str(db))
    assert database.DB_NAME == original
