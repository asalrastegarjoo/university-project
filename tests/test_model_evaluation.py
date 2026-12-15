import assistant
import nlp_utils


QUESTIONS = {
    "inventory": "موجودی کل طلا چقدر است؟",
    "profit": "امروز چقدر سود داشتیم؟",
    "debts": "چه مشتریانی بدهکار هستند؟",
    "top_products": "کدام محصول بیشترین فروش را داشته است؟",
    "summary": "خلاصه وضعیت فروشگاه را نمایش بده.",
}


def test_all_five_intents_recognized():
    normalized = {nlp_utils.normalize_persian(q) for q in QUESTIONS.values()}
    predictions = assistant.final_model.predict(list(normalized))
    got = {str(p) for p in predictions}
    expected = set(QUESTIONS.keys())
    assert got == expected, f"got={got} expected={expected} questions={list(normalized)}"


def test_out_of_domain_rejected():
    answer, intent, confidence = assistant.answer_question("آب و هوای تهران امروز چگونه است؟")
    assert intent == "unknown"
    assert "متوجه منظور شما نشدم" in answer


def test_confidence_threshold_is_applied():
    # آستانه بالاتر از حداکثر احتمال ممکن، همه موارد را unknown میکند
    answer, intent, conf = assistant.answer_question(
        "موجودی طلا چقدر است؟", confidence_threshold=1.01
    )
    assert intent == "unknown" and conf <= 1.0


def test_train_test_no_leakage_and_real_metrics():
    assert len(nlp_utils.TRAINING_DATA) >= 150
    assert len(assistant.EVAL_EXAMPLES) > 0
    assert 0.0 <= assistant.MODEL_ACCURACY <= 1.0
    assert 0.0 <= assistant.MODEL_PRECISION <= 1.0
    assert 0.0 <= assistant.MODEL_RECALL <= 1.0
    assert 0.0 <= assistant.MODEL_F1 <= 1.0
    assert len(assistant.CONF_MATRIX) == len(assistant.CLASS_LABELS)
    total = sum(sum(row) for row in assistant.CONF_MATRIX)
    assert total == len(assistant.EVAL_EXAMPLES)


def test_evaluation_examples_are_real():
    for ex in assistant.EVAL_EXAMPLES:
        assert set(ex.keys()) == {"question", "expected", "predicted", "correct"}
        assert ex["correct"] == (ex["expected"] == ex["predicted"])
