from datetime import date
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
)

from database import get_connection
from nlp_utils import normalize_persian, TRAINING_DATA

texts = [normalize_persian(item[0]) for item in TRAINING_DATA]
labels = [item[1] for item in TRAINING_DATA]

X_train, X_test, y_train, y_test = train_test_split(
	texts, labels, test_size=0.2, random_state=42, stratify=labels
)

def build_pipeline():
	return Pipeline([
		# char_wb ngrams handle Persian morphology/spacing variants robustly on small data
		("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)),
		# alpha=0.5 is equivalent to legacy C=2.0 (alpha = 1/C). C is deprecated in sklearn 1.10.
		("classifier", LogisticRegression(max_iter=1000, alpha=0.5))
	])

eval_model = build_pipeline()
eval_model.fit(X_train, y_train)
y_pred = eval_model.predict(X_test)

MODEL_ACCURACY = accuracy_score(y_test, y_pred)
# Precision / Recall / F1 محاسبهشده روی همان تقسیم Train/Test (بدون نشت اطلاعات)
MODEL_PRECISION = precision_score(y_test, y_pred, average="weighted", zero_division=0)
MODEL_RECALL = recall_score(y_test, y_pred, average="weighted", zero_division=0)
MODEL_F1 = f1_score(y_test, y_pred, average="weighted", zero_division=0)
CLASS_REPORT = classification_report(y_test, y_pred, output_dict=True, zero_division=0)
CLASS_LABELS = sorted(set(labels))
CONF_MATRIX = confusion_matrix(y_test, y_pred, labels=CLASS_LABELS)
# نمونههای واقعی نگهداشتهشده از مجموعه تست برای نمایش در رابط و مستندات
EVAL_EXAMPLES = [
    {"question": q, "expected": y, "predicted": p, "correct": y == p}
    for q, y, p in zip(X_test, y_test, y_pred)
]

final_model = build_pipeline()
final_model.fit(texts, labels)

# واژگان حوزه طلافروشی: اگر سؤالی هیچیک از این نشانهها را نداشته باشد،
# خارج از حوزه تلقی میشود (جلوگیری از پاسخ ساختگی به سؤالات نامرتبط).
DOMAIN_KEYWORDS = (
    "طلا", "طلای", "موجودی", "انبار", "وزن", "گرم", "سود", "فروش", "فروشگاه",
    "مغازه", "بدهی", "بدهکار", "مشتری", "طلب", "مطالبات", "پرفروش", "محصول",
    "کالا", "فاکتور", "دستبند", "انگشتر", "گردنبند", "النگو", "گوشواره", "مدال",
    "جواهر", "قیمت", "مبلغ", "تومان", "حساب", "گزارش", "خلاصه",
    "وضعیت", "کسب", "عیار", "خرید", "معامله", "طلای", "انگشتر", "دستبند",
)


def is_in_domain(clean_question: str) -> bool:
    return any(kw in clean_question for kw in DOMAIN_KEYWORDS)


INTENT_PERSIAN_NAMES = {
	"inventory": "موجودی انبار طلا",
	"profit": "فروش و سود روزانه",
	"debts": "بدهی و حساب مشتریان",
	"top_products": "پرفروش‌ترین محصولات",
	"summary": "گزارش جامع مدیریتی",
	"unknown": "نامشخص (خارج از حوزه طلافروشی)"
}

def answer_question(question: str, confidence_threshold: float = 0.35, db_path=None):
	clean_q = normalize_persian(question)
	if not clean_q:
		return "لطفاً یک سؤال معتبر وارد کنید.", "unknown", 0.0

	if not is_in_domain(clean_q):
		return (
			"متأسفانه متوجه منظور شما نشدم. من دستیار هوشمند طلافروشی هستم و می‌توانم درباره **موجودی طلا**، **سود امروز**، **بدهی مشتریان**، **کالاهای پرفروش** و **خلاصه وضعیت فروشگاه** پاسخ دهم.",
			"unknown",
			0.0
		)

	probabilities = final_model.predict_proba([clean_q])[0]
	max_prob = float(max(probabilities))
	best_idx = probabilities.argmax()
	intent = final_model.classes_[best_idx]

	if max_prob < confidence_threshold:
		return (
			"متأسفانه متوجه منظور شما نشدم. من دستیار هوشمند طلافروشی هستم و می‌توانم درباره **موجودی طلا**، **سود امروز**، **بدهی مشتریان**، **کالاهای پرفروش** و **خلاصه وضعیت فروشگاه** پاسخ دهم.",
			"unknown",
			max_prob
		)

	conn = get_connection(db_path)
	cur = conn.cursor()

	if intent == "inventory":
		cur.execute("SELECT name, weight FROM products ORDER BY weight DESC")
		items = cur.fetchall()
		total_weight = sum(row[1] for row in items)
		details = "\n".join([f"- {name}: **{weight:.2f} گرم**" for name, weight in items])
		answer = f"**مجموع وزن طلای موجود در انبار: {total_weight:.2f} گرم**\n\nجزئیات کالاها:\n{details}"

	elif intent == "profit":
		today = date.today().isoformat()
		cur.execute("SELECT SUM(amount), SUM(cost), COUNT(*) FROM sales WHERE sale_date = ?", (today,))
		amount, cost, count = cur.fetchone()
		amount = amount or 0
		cost = cost or 0
		profit = amount - cost
		answer = (
			f"**گزارش مالی امروز ({today}):**\n"
			f"- تعداد فاکتورهای ثبت‌شده: **{count} فاکتور**\n"
			f"- مجموع مبلغ فروش: **{amount:,.0f} تومان**\n"
			f"- سود خالص امروز: **{profit:,.0f} تومان**"
		)

	elif intent == "debts":
		cur.execute("SELECT name, phone, debt FROM customers WHERE debt > 0 ORDER BY debt DESC")
		rows = cur.fetchall()
		if rows:
			total_debt = sum(r[2] for r in rows)
			lines = "\n".join([f"- **{name}** (تلفن: {phone}): **{debt:,.0f} تومان**" for name, phone, debt in rows])
			answer = f"**مجموع طلب از مشتریان: {total_debt:,.0f} تومان**\n\nلیست بدهکاران:\n{lines}"
		else:
			answer = "در حال حاضر هیچ مشتری بدهکاری در سیستم ثبت نشده است."

	elif intent == "top_products":
		cur.execute("SELECT name, category, sold_count FROM products ORDER BY sold_count DESC LIMIT 3")
		rows = cur.fetchall()
		lines = "\n".join([f"{idx+1}. **{name}** (دسته {cat}) — **{cnt} عدد فروش**" for idx, (name, cat, cnt) in enumerate(rows)])
		answer = f"**۳ محصول پرفروش فروشگاه:**\n\n{lines}"

	elif intent == "summary":
		cur.execute("SELECT SUM(weight) FROM products")
		total_w = cur.fetchone()[0] or 0
		today = date.today().isoformat()
		cur.execute("SELECT SUM(amount) - SUM(cost) FROM sales WHERE sale_date = ?", (today,))
		today_profit = cur.fetchone()[0] or 0
		cur.execute("SELECT SUM(debt) FROM customers")
		total_d = cur.fetchone()[0] or 0
		answer = (
			f"**خلاصه وضعیت کل فروشگاه در یک نگاه:**\n"
			f"- کل موجودی طلا: **{total_w:.2f} گرم**\n"
			f"- سود خالص امروز: **{today_profit:,.0f} تومان**\n"
			f"- کل مطالبات (بدهی مشتریان): **{total_d:,.0f} تومان**"
		)

	conn.close()
	return answer, intent, max_prob
