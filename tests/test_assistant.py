import assistant
import database
from nlp_utils import TRAINING_DATA


def test_training_data_covers_all_intents():
    labels = {label for _, label in TRAINING_DATA}
    assert labels == {"inventory", "profit", "debts", "top_products", "summary"}
    # ensure we have a reasonable amount of samples per intent
    counts = {}
    for _, label in TRAINING_DATA:
        counts[label] = counts.get(label, 0) + 1
    assert all(v >= 5 for v in counts.values())


def test_model_reports_reasonable_accuracy():
    # With stratified split on this small curated set we expect decent performance
    assert assistant.MODEL_ACCURACY >= 0.6
    assert set(assistant.CLASS_LABELS) == {"inventory", "profit", "debts", "top_products", "summary"}


def _setup_db(tmp_path):
    db = tmp_path / "app.db"
    database.setup_database(str(db))
    return str(db)


def test_answer_inventory(tmp_path):
    db = _setup_db(tmp_path)
    answer, intent, conf = assistant.answer_question("موجودی طلا چقدر است؟", db_path=db)
    assert intent == "inventory"
    assert conf > 0.35
    assert "گرم" in answer
    assert "انگشتر" in answer or "دستبند" in answer


def test_answer_profit_uses_today(tmp_path):
    db = _setup_db(tmp_path)
    answer, intent, conf = assistant.answer_question("سود امروز چقدر بوده؟", db_path=db)
    assert intent == "profit"
    assert "سود خالص" in answer
    assert "تومان" in answer


def test_answer_debts_lists_debtors(tmp_path):
    db = _setup_db(tmp_path)
    answer, intent, conf = assistant.answer_question("چه کسانی بدهکارند؟", db_path=db)
    assert intent == "debts"
    assert "رضایی" in answer
    assert "تومان" in answer


def test_answer_top_products(tmp_path):
    db = _setup_db(tmp_path)
    answer, intent, conf = assistant.answer_question("پرفروش‌ترین کالا چیست؟", db_path=db)
    assert intent == "top_products"
    assert "1." in answer
    assert "النگو" in answer  # highest sold_count in seed data


def test_answer_summary(tmp_path):
    db = _setup_db(tmp_path)
    answer, intent, conf = assistant.answer_question("خلاصه وضعیت کل فروشگاه را بده", db_path=db)
    assert intent == "summary"
    assert "کل موجودی طلا" in answer
    assert "سود خالص امروز" in answer


def test_answer_unknown_low_confidence():
    # gibberish / out of domain should be rejected
    answer, intent, conf = assistant.answer_question("asdfghjkl qwerty ???")
    assert intent == "unknown"
    assert "متوجه منظور شما نشدم" in answer


def test_answer_empty_input():
    answer, intent, conf = assistant.answer_question("   ")
    assert intent == "unknown"
    assert conf == 0.0
