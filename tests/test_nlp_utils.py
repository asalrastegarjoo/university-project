from nlp_utils import normalize_persian


def test_normalize_empty_and_none_like():
    assert normalize_persian("") == ""
    assert normalize_persian(None) == ""


def test_normalize_arabic_to_persian_and_punctuation():
    # Arabic yeh/keheh and punctuation/extra spaces should be normalized
    text = "موجودي   طلا،،، چقدر است؟"
    assert normalize_persian(text) == "موجودی طلا چقدر است"


def test_normalize_removes_tatweel_like_noise_and_collapses_spaces():
    text = "  سلام    دنیا  !  "
    assert normalize_persian(text) == "سلام دنیا"


def test_normalize_preserves_persian_letters_and_numbers_context():
    # numbers are word chars in \w; function keeps them (acceptable) — just confirm stability
    out = normalize_persian("وزن 18 عیار")
    assert "وزن" in out and "18" in out and "عیار" in out
