import html as html_lib
import sqlite3
from datetime import date, datetime, timedelta
from string import Template

import pandas as pd
import streamlit as st

from database import (
    setup_database,
    get_connection,
    get_products,
    add_new_product,
    update_product,
    delete_product,
    get_customers,
    add_customer,
    update_customer,
    delete_customer,
    add_sale,
)
from assistant import (
    answer_question,
    INTENT_PERSIAN_NAMES,
    MODEL_ACCURACY,
    MODEL_PRECISION,
    MODEL_RECALL,
    MODEL_F1,
    CLASS_REPORT,
    CONF_MATRIX,
    CLASS_LABELS,
    EVAL_EXAMPLES,
)
from ui.icons import icon

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="EasyJewelry Pro",
    page_icon="ui/favicon.png",
    layout="wide",
    initial_sidebar_state="auto",
)

PALETTE = {
    "bg": "#FAF8F5",
    "card": "#EAE3DA",
    "border": "#C7B6A3",
    "primary": "#8F6D4B",
    "primary_dark": "#5B4636",
    "text": "#3A3734",
    "white": "#FFFFFF",
    "muted": "#6B625B",
    "soft": "#F3EEE8",
}

NAV_ITEMS = [
    ("dashboard", ":material/dashboard:", "داشبورد"),
    ("assistant", ":material/forum:", "دستیار هوشمند"),
    ("products", ":material/diamond:", "محصولات"),
    ("inventory", ":material/scale:", "موجودی طلا"),
    ("sales", ":material/point_of_sale:", "ثبت فروش"),
    ("transactions", ":material/receipt_long:", "تراکنش‌ها"),
    ("customers", ":material/group:", "مشتریان"),
    ("reports", ":material/insights:", "گزارش‌های مالی"),
    ("notifications", ":material/notifications:", "اعلان‌ها"),
    ("settings", ":material/settings:", "تنظیمات"),
]

RANGE_OPTIONS = ["امروز", "۷ روز اخیر", "۳۰ روز اخیر", "همه"]
FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


# ---------------------------------------------------------------------------
# Small helpers: Persian digits, Jalali dates, formatting
# ---------------------------------------------------------------------------
def fa_digits(value) -> str:
    return str(value).translate(FA_DIGITS)


def fmt_num(value, suffix: str = "", decimals: int | None = None) -> str:
    """Format a number with Persian digits and Persian thousand separator."""
    try:
        number = float(value)
        if decimals is None:
            if abs(number - round(number)) < 0.005:
                text = f"{int(round(number)):,}"
            else:
                text = f"{number:,.2f}"
        else:
            text = f"{number:,.{decimals}f}"
    except (TypeError, ValueError):
        text = str(value)
    text = text.replace(",", "٬").replace(".", "٫")
    text = fa_digits(text)
    return f"{text} {suffix}".strip()


def gregorian_to_jalali(gy: int, gm: int, gd: int):
    """Convert a Gregorian date to the Jalali (Solar Hijri) calendar."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        - 80
        + gd
        + g_d_m[gm - 1]
    )
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def jalali_str(value) -> str:
    """Return a Jalali date string with Persian digits for an ISO date."""
    try:
        d = date.fromisoformat(str(value)[:10])
        jy, jm, jd = gregorian_to_jalali(d.year, d.month, d.day)
        return fa_digits(f"{jy:04d}/{jm:02d}/{jd:02d}")
    except Exception:
        return str(value)


def html_escape(value) -> str:
    return html_lib.escape(str(value))


def money(value, suffix: str = "تومان") -> str:
    return fmt_num(value, suffix, decimals=0)


def weight(value) -> str:
    return fmt_num(value, "گرم", decimals=2)


# ---------------------------------------------------------------------------
# Central theme / CSS
# ---------------------------------------------------------------------------
CSS_TEMPLATE = Template(
    """
<style>
@font-face {
  font-family: 'Vazirmatn';
  src: url('/app/static/fonts/Vazirmatn-Regular.woff2') format('woff2');
  font-weight: 400; font-style: normal; font-display: swap;
}
@font-face {
  font-family: 'Vazirmatn';
  src: url('/app/static/fonts/Vazirmatn-Medium.woff2') format('woff2');
  font-weight: 500; font-style: normal; font-display: swap;
}
@font-face {
  font-family: 'Vazirmatn';
  src: url('/app/static/fonts/Vazirmatn-SemiBold.woff2') format('woff2');
  font-weight: 600; font-style: normal; font-display: swap;
}
@font-face {
  font-family: 'Vazirmatn';
  src: url('/app/static/fonts/Vazirmatn-Bold.woff2') format('woff2');
  font-weight: 700 900; font-style: normal; font-display: swap;
}

:root {
  --bg: $bg;
  --card: $card;
  --card-soft: $soft;
  --border: $border;
  --primary: $primary;
  --primary-dark: $primary_dark;
  --text: $text;
  --muted: $muted;
  --white: $white;
  --radius: 16px;
  --radius-sm: 12px;
  --shadow: 0 10px 30px rgba(58, 55, 52, 0.07);
  --shadow-sm: 0 2px 10px rgba(58, 55, 52, 0.05);
}

html, body {
  direction: rtl;
  background: $bg;
}
html, body, [class*="css"], .stMarkdown, .stText, p, label, input, textarea, button,
h1, h2, h3, h4, h5, h6 {
  font-family: 'Vazirmatn', Tahoma, 'Segoe UI', sans-serif !important;
}

.stApp {
  direction: rtl;
  text-align: right;
  background: $bg;
  color: $text;
  background-image:
    radial-gradient(1100px 460px at 8% -10%, rgba(199,182,163,0.20), transparent 60%),
    radial-gradient(800px 420px at 92% 0%, rgba(143,109,75,0.08), transparent 60%);
}

#MainMenu, footer, [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"],
[data-testid="stDecoration"] {
  display: none !important;
}
header[data-testid="stHeader"] { background: transparent; }

.block-container {
  padding-top: 1.1rem;
  padding-bottom: 2.4rem;
  max-width: 1420px;
}

/* Sidebar (rendered on the right because the document is RTL) */
#stSidebar, section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #F7F3EE 0%, #EFE8E0 100%);
  border-left: 1px solid var(--border);
}
#stSidebar .block-container, section[data-testid="stSidebar"] .block-container {
  padding-top: 1.2rem;
  padding-left: 1rem;
  padding-right: 1rem;
}
#stSidebar .stButton > button, section[data-testid="stSidebar"] .stButton > button {
  width: 100%;
  justify-content: flex-start;
  text-align: right;
  background: transparent;
  color: var(--primary-dark);
  border: 1px solid transparent;
  border-radius: 12px;
  padding: 0.62rem 0.9rem;
  font-weight: 500;
  font-size: 0.94rem;
  box-shadow: none;
  transition: all 0.18s ease;
  min-height: 42px;
}
#stSidebar .stButton > button p, section[data-testid="stSidebar"] .stButton > button p {
  text-align: right;
  width: 100%;
}
#stSidebar .stButton > button:hover, section[data-testid="stSidebar"] .stButton > button:hover {
  background: rgba(143,109,75,0.08);
  border-color: rgba(199,182,163,0.7);
  color: var(--primary);
}
#stSidebar .stButton > button[kind="primary"], section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
  background: var(--primary);
  color: #fff !important;
  border-color: var(--primary);
  box-shadow: 0 6px 16px rgba(143,109,75,0.22);
  font-weight: 700;
}
#stSidebar .stButton > button[kind="primary"] p,
section[data-testid="stSidebar"] .stButton > button[kind="primary"] p { color: #fff !important; }

/* Typography */
h1, h2, h3, h4, h5, h6 { color: var(--primary-dark) !important; font-weight: 700 !important; }
h1 { font-size: 1.85rem !important; margin-bottom: 0.25rem !important; }
h2 { font-size: 1.35rem !important; }
h3 { font-size: 1.1rem !important; }
p, li, span, div { color: var(--text); }
.small-muted { color: var(--muted); font-size: 0.88rem; }

/* Real cards: applied to st.container(key="card-...") */
div[class*="st-key-card-"] {
  background: var(--white);
  border: 1px solid rgba(199,182,163,0.75);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
  padding: 1.1rem 1.15rem 1.2rem 1.15rem;
  margin-bottom: 0.85rem;
}
div[class*="st-key-card-"] div[data-testid="stForm"] {
  border: none;
  background: transparent;
  padding: 0;
}
.ej-section-title {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--primary-dark);
  font-size: 1.02rem;
  font-weight: 700;
  margin: 0 0 0.9rem 0;
}
.ej-section-title svg { color: var(--primary); flex-shrink: 0; }

/* Header */
.app-header {
  background: rgba(255,255,255,0.78);
  border: 1px solid rgba(199,182,163,0.7);
  border-radius: 18px;
  padding: 1rem 1.25rem;
  box-shadow: var(--shadow-sm);
  margin-bottom: 0.7rem;
  backdrop-filter: blur(8px);
}
.brand-row { display:flex; align-items:center; gap:14px; }
.brand-mark {
  width: 48px; height: 48px; border-radius: 14px;
  background: linear-gradient(135deg, #9A7756 0%, #7A5C41 100%);
  color: #fff; display:flex; align-items:center; justify-content:center;
  box-shadow: 0 8px 18px rgba(143,109,75,0.28); flex-shrink:0;
}
.brand-title { color: var(--primary-dark); font-size: 1.34rem; font-weight: 800; line-height: 1.25; margin:0; }
.brand-sub { color: var(--muted); font-size: 0.86rem; margin-top: 4px; }
.header-meta { display:flex; align-items:center; justify-content:flex-end; gap:10px; flex-wrap:wrap; }
.meta-pill {
  display:inline-flex; align-items:center; gap:8px;
  background:#F7F3EE; border:1px solid #E6DACE; color:var(--primary-dark);
  padding:0.5rem 0.8rem; border-radius:999px; font-size:0.82rem; font-weight:500; white-space:nowrap;
}
.meta-pill svg { color: var(--primary); }

/* Stat grid (pure HTML -> truly responsive, no column squeeze) */
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  margin: 0.2rem 0 0.9rem 0;
}
@media (max-width: 1200px) { .stat-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 620px) { .stat-grid { grid-template-columns: 1fr; } }
.stat-card {
  background: linear-gradient(180deg, #FFFFFF 0%, #FBF8F5 100%);
  border: 1px solid rgba(199,182,163,0.8);
  border-radius: 16px;
  padding: 1.05rem 1.1rem;
  box-shadow: var(--shadow-sm);
  min-height: 118px;
  position: relative;
  overflow: hidden;
}
.stat-card::after {
  content:''; position:absolute; top:-30px; left:-30px; width:90px; height:90px;
  background: radial-gradient(circle, rgba(143,109,75,0.10) 0%, transparent 70%);
  pointer-events:none;
}
.stat-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:0.7rem; }
.stat-label { color: var(--muted); font-size:0.88rem; font-weight:500; }
.stat-icon {
  width:38px; height:38px; border-radius:10px; display:inline-flex; align-items:center; justify-content:center;
  background:#F3EBE3; color:var(--primary); border:1px solid #E6DACE;
}
.stat-value {
  color: var(--primary-dark); font-size:1.5rem; font-weight:700; line-height:1.25; margin-bottom:0.25rem;
  text-align:right; font-variant-numeric: tabular-nums; unicode-bidi: plaintext;
}
.stat-note { color:#6F655D; font-size:0.78rem; }

/* Inputs */
div[data-baseweb="input"] > div,
div[data-baseweb="select"] > div,
div[data-baseweb="base-input"] > div,
div[data-baseweb="textarea"] > div {
  background: #FCFAF8 !important;
  border: 1px solid #D8CABB !important;
  border-radius: 12px !important;
  box-shadow: none !important;
}
div[data-baseweb="input"] > div:focus-within,
div[data-baseweb="select"] > div:focus-within,
div[data-baseweb="textarea"] > div:focus-within {
  border-color: var(--primary) !important;
  box-shadow: 0 0 0 3px rgba(143,109,75,0.10) !important;
}
.stTextInput input, .stTextArea textarea, div[data-baseweb="select"] {
  direction: rtl;
  text-align: right;
}
div[data-testid="stNumberInput"] input, div[data-testid="stDateInput"] input {
  direction: ltr;
  text-align: left;
}
.stTextInput input, .stNumberInput input { color: var(--text) !important; }
label[data-testid="stWidgetLabel"] p {
  color: var(--primary-dark) !important;
  font-weight: 600 !important;
  font-size: 0.9rem !important;
}
div[data-baseweb="popover"], div[data-baseweb="menu"] { direction: rtl; text-align: right; }

/* Buttons: cover plain, form-submit and download buttons */
.stButton > button,
[data-testid="stFormSubmitButton"] > button,
[data-testid="stDownloadButton"] > button {
  background: var(--primary);
  color: #fff;
  border: 1px solid var(--primary);
  border-radius: 12px;
  padding: 0.58rem 1.05rem;
  font-weight: 600;
  font-family: 'Vazirmatn', Tahoma, sans-serif !important;
  box-shadow: 0 4px 12px rgba(143,109,75,0.18);
  transition: all 0.18s ease;
  min-height: 42px;
}
.stButton > button:hover,
[data-testid="stFormSubmitButton"] > button:hover,
[data-testid="stDownloadButton"] > button:hover {
  background: #7D5F42; border-color: #7D5F42; color: #fff;
}
.stButton > button[kind="secondary"],
[data-testid="stDownloadButton"] > button {
  background: transparent;
  color: var(--primary-dark);
  border: 1px solid var(--border);
  box-shadow: none;
}
.stButton > button[kind="secondary"]:hover,
[data-testid="stDownloadButton"] > button:hover {
  background: rgba(143,109,75,0.08); color: var(--primary-dark);
}
.stButton > button p, .stButton > button span,
[data-testid="stFormSubmitButton"] > button p,
[data-testid="stDownloadButton"] > button p { color: inherit !important; }

/* Visible keyboard focus */
button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible,
[role="tab"]:focus-visible {
  outline: 2px solid var(--primary) !important;
  outline-offset: 2px !important;
}

/* Tabs */
button[data-baseweb="tab"] { font-weight: 600 !important; color: var(--primary-dark) !important; }
div[data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid rgba(199,182,163,0.6); }
div[data-baseweb="tab-highlight"] { background-color: var(--primary) !important; }

/* Form */
div[data-testid="stForm"] {
  background: #FCFAF8;
  border: 1px solid #DDD0C2;
  border-radius: 14px;
  padding: 1rem;
}

/* RTL horizontal bars (pure HTML, no clipped Persian labels) */
.ej-bars { display: flex; flex-direction: column; gap: 13px; padding: 0.35rem 0 0.15rem 0; }
.ej-bar-row {
  display: grid;
  grid-template-columns: 42% minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
}
.ej-bar-label {
  color: var(--text); font-size: 0.86rem; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap;
}
.ej-bar-track {
  height: 12px; background: #EFE8DF; border-radius: 999px; overflow: hidden;
}
.ej-bar-fill {
  display: block; height: 100%; border-radius: 999px;
  background: linear-gradient(90deg, #C7B6A3 0%, #8F6D4B 100%);
}
.ej-bar-value {
  color: var(--primary-dark); font-size: 0.8rem; font-weight: 700;
  white-space: nowrap; font-variant-numeric: tabular-nums;
}
@media (max-width: 640px) {
  .ej-bar-row { grid-template-columns: 38% minmax(0, 1fr) auto; gap: 8px; }
  .ej-bar-label, .ej-bar-value { font-size: 0.76rem; }
}

/* Dataframe */
div[data-testid="stDataFrame"] {
  border: 1px solid #DDD0C2;
  border-radius: 14px;
  overflow: hidden;
  box-shadow: var(--shadow-sm);
}

/* Metric */
div[data-testid="stMetric"] {
  background: #FCFAF8;
  border: 1px solid #DDD0C2;
  border-radius: 14px;
  padding: 0.85rem 1rem;
}
div[data-testid="stMetricValue"] { color: var(--primary-dark) !important; }
div[data-testid="stMetricLabel"] p { color: var(--muted) !important; }

/* Alerts */
div[data-testid="stAlert"] { border-radius: 12px; border: 1px solid #DDD0C2; }

hr { border: none; border-top: 1px solid #DDD0C2; margin: 1.1rem 0; }

/* Sidebar brand */
.sidebar-brand {
  padding: 0.3rem 0.15rem 0.95rem 0.15rem;
  margin-bottom: 0.55rem;
  border-bottom: 1px solid #DDD0C2;
}
.sidebar-brand-title {
  display:flex; align-items:center; gap:10px; color:var(--primary-dark);
  font-size:1.06rem; font-weight:800; margin-bottom:4px;
}
.sidebar-brand-sub { color:var(--muted); font-size:0.78rem; padding-right:34px; }
.nav-section-label { color:#6F6257; font-size:0.74rem; font-weight:700; margin:0.8rem 0.4rem 0.45rem 0; }

/* Empty state */
.empty-state {
  text-align:center; padding: 1.6rem 1rem; border: 1px dashed #DCCFBE;
  border-radius: 14px; background: #FCFAF8;
}
.empty-icon {
  width: 44px; height: 44px; margin: 0 auto 0.6rem auto; border-radius: 12px;
  display:flex; align-items:center; justify-content:center;
  background:#F3EBE3; border:1px solid #E6DACE;
}
.empty-title { font-weight: 700; color: var(--primary-dark); margin-bottom: 0.2rem; }
.empty-desc { color: var(--muted); font-size: 0.86rem; line-height: 1.8; }

/* Chat */
.chat-bubble-user {
  background: #F1EAE3; border: 1px solid #E3D7CA; color: var(--text);
  padding: 0.85rem 1rem; border-radius: 14px 14px 4px 14px; margin: 0.5rem 0;
  line-height: 1.85;
}
.chat-bubble-ai {
  background: #FFFFFF; border: 1px solid #DDD0C2; color: var(--text);
  padding: 0.95rem 1rem; border-radius: 14px 14px 14px 4px; margin: 0.5rem 0;
  box-shadow: var(--shadow-sm); line-height: 1.9;
}
.chat-meta { display:flex; gap:8px; flex-wrap:wrap; margin-top:0.75rem; }
.chat-chip {
  display:inline-flex; align-items:center; gap:6px; background:#F7F3EE; border:1px solid #E6DACE;
  color:var(--primary-dark); padding:0.32rem 0.65rem; border-radius:999px; font-size:0.76rem; font-weight:600;
}

/* Login */
.login-hero {
  background: linear-gradient(160deg, #F6F1EC 0%, #ECE3DA 100%);
  border: 1px solid #DDD0C2; border-radius: 20px; padding: 2rem; min-height: 100%;
}
.login-panel {
  background: #FFFFFF; border: 1px solid #DDD0C2; border-radius: 20px;
  padding: 1.5rem; box-shadow: var(--shadow);
}
.login-feature {
  display:flex; align-items:flex-start; gap:10px; margin:0.8rem 0;
  color:var(--text); font-size:0.9rem; line-height:1.8;
}
.login-feature svg { color: var(--primary); margin-top: 3px; flex-shrink:0; }
.demo-note {
  margin-top:0.9rem; padding:0.75rem 0.85rem; border-radius:12px;
  background:#F7F3EE; border:1px solid #E6DACE; color:var(--muted);
  font-size:0.8rem; line-height:1.8;
}

/* Footer */
.app-footer {
  text-align:center; color:var(--muted); font-size:0.78rem;
  padding: 1.2rem 0 0.4rem 0; border-top: 1px solid rgba(199,182,163,0.4); margin-top: 1rem;
}

/* Responsive: stack columns on small screens (sidebar excluded) */
@media (max-width: 900px) {
  div[data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: 0.55rem !important; }
  div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
    flex: 1 1 100% !important; min-width: 100% !important;
  }
  #stSidebar div[data-testid="stHorizontalBlock"],
  section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
  #stSidebar div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"],
  section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
    flex: unset !important; min-width: unset !important; width: auto !important;
  }
  .block-container { padding-left: 0.9rem; padding-right: 0.9rem; }
  .header-meta { justify-content: flex-start; margin-top: 0.7rem; }
  .brand-title { font-size: 1.15rem; }
  .app-header { padding: 0.9rem; }
}
@media (max-width: 640px) {
  .stat-value { font-size: 1.3rem; }
  .meta-pill { font-size: 0.74rem; }
  .login-hero { padding: 1.2rem; }
}

/* Print */
@media print {
  #stSidebar, section[data-testid="stSidebar"], header[data-testid="stHeader"],
  .stButton, [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"] { display:none !important; }
  .stApp { background: #fff !important; }
  div[class*="st-key-card-"] { box-shadow:none !important; border:1px solid #ccc !important; break-inside: avoid; }
  .stat-grid { grid-template-columns: repeat(2, 1fr) !important; }
}
</style>
"""
)


def html_block(markup: str, unsafe_allow_html: bool = True, **kwargs):
    """Render custom HTML. Streamlit's markdown parser splits multi-line HTML into
    separate blocks (indented lines become code blocks), so collapse to one line."""
    text = str(markup)
    rendered = text if "<style" in text else "".join(line.strip() for line in text.splitlines())
    st.markdown(rendered, unsafe_allow_html=unsafe_allow_html)


def inject_css():
    css = CSS_TEMPLATE.substitute(
        bg=PALETTE["bg"],
        card=PALETTE["card"],
        soft=PALETTE["soft"],
        border=PALETTE["border"],
        primary=PALETTE["primary"],
        primary_dark=PALETTE["primary_dark"],
        text=PALETTE["text"],
        muted=PALETTE["muted"],
        white=PALETTE["white"],
    )
    html_block(css, unsafe_allow_html=True)


def set_document_rtl():
    """Set dir/lang on the real document, not only on .stApp (menus are portaled)."""
    try:
        st.html(
            "<script>document.documentElement.setAttribute('dir','rtl');"
            "document.documentElement.setAttribute('lang','fa');</script>",
            unsafe_allow_javascript=True,
        )
    except Exception:
        pass


# ---------------------------------------------------------------------------
# UI components
# ---------------------------------------------------------------------------
def card(key: str):
    """A real card container (st.container key -> st-key-card-* CSS)."""
    return st.container(key=f"card-{key}")


def section_title(icon_name: str, title: str):
    html_block(
        f'<div class="ej-section-title">{icon(icon_name, 20, PALETTE["primary"])}'
        f"<span>{html_escape(title)}</span></div>",
        unsafe_allow_html=True,
    )


def stat_card(label, value, note, icon_name):
    return f"""
    <div class="stat-card">
      <div class="stat-top">
        <span class="stat-label">{html_escape(label)}</span>
        <span class="stat-icon">{icon(icon_name, 18, PALETTE["primary"])}</span>
      </div>
      <div class="stat-value">{value}</div>
      <div class="stat-note">{html_escape(note)}</div>
    </div>
    """


def stat_grid(cards):
    html_block(f'<div class="stat-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def empty_state(icon_name, title, desc):
    html_block(
        f"""
        <div class="empty-state">
          <div class="empty-icon">{icon(icon_name, 20, PALETTE["primary"])}</div>
          <div class="empty-title">{html_escape(title)}</div>
          <div class="empty-desc">{html_escape(desc)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def rtl_table(df: pd.DataFrame, *, money_cols=(), weight_cols=(), count_cols=(),
              date_cols=(), height=None, key=None):
    """Render a dataframe in RTL order with right-aligned, Persian-formatted cells."""
    if df.empty:
        return
    disp = df.copy()
    for col in date_cols:
        if col in disp.columns:
            disp[col] = disp[col].map(jalali_str)
    for col in money_cols:
        if col in disp.columns:
            disp[col] = disp[col].map(lambda v: fmt_num(v, decimals=0))
    for col in weight_cols:
        if col in disp.columns:
            disp[col] = disp[col].map(lambda v: fmt_num(v, decimals=2))
    for col in count_cols:
        if col in disp.columns:
            disp[col] = disp[col].map(lambda v: fmt_num(v, decimals=0))

    disp = disp[list(disp.columns)[::-1]]
    computed_height = height or min(430, max(110, 38 * len(disp) + 42))
    config = {c: st.column_config.Column(alignment="right") for c in disp.columns}
    st.dataframe(
        disp,
        hide_index=True,
        width="stretch",
        height=computed_height,
        column_config=config,
        key=key,
    )


def bar_list(df: pd.DataFrame, label_col: str, value_col: str, unit: str = "",
             decimals: int = 0, max_items: int = 8):
    """Render an RTL horizontal bar list from real data (no clipped labels)."""
    if df is None or len(df) == 0:
        return
    data = df.head(max_items).copy()
    values = pd.to_numeric(data[value_col], errors="coerce").fillna(0)
    peak = max(float(values.max()), 1.0)
    rows = []
    for name, val in zip(data[label_col], values):
        pct = max(2.0, float(val) / peak * 100)
        rows.append(
            '<div class="ej-bar-row">'
            f'<span class="ej-bar-label" title="{html_escape(name)}">{html_escape(name)}</span>'
            f'<span class="ej-bar-track"><span class="ej-bar-fill" style="width:{pct:.1f}%"></span></span>'
            f'<span class="ej-bar-value">{fmt_num(val, unit, decimals=decimals)}</span>'
            "</div>"
        )
    html_block(f'<div class="ej-bars">{"".join(rows)}</div>')


def csv_button(df: pd.DataFrame, filename: str, key: str, label: str = "دریافت خروجی CSV"):
    st.download_button(
        label,
        data=df.to_csv(index=False).encode("utf-8-sig"),
        file_name=filename,
        mime="text/csv",
        key=key,
    )


def filter_text(df: pd.DataFrame, columns, query: str) -> pd.DataFrame:
    if not query or not query.strip():
        return df
    mask = pd.Series(False, index=df.index)
    for col in columns:
        if col in df.columns:
            mask = mask | df[col].astype(str).str.contains(query.strip(), case=False, na=False)
    return df[mask]


def filter_range(df: pd.DataFrame, date_col: str, choice: str) -> pd.DataFrame:
    if df.empty or choice == "همه":
        return df
    today = date.today()
    if choice == "امروز":
        start = today
    elif choice == "۷ روز اخیر":
        start = today - timedelta(days=6)
    else:
        start = today - timedelta(days=29)
    return df[df[date_col].astype(str) >= start.isoformat()]


# ---------------------------------------------------------------------------
# State + data
# ---------------------------------------------------------------------------
def ensure_state():
    defaults = {
        "authenticated": False,
        "page": "dashboard",
        "user_name": "مدیر فروشگاه",
        "shop_name": "EasyJewelry Pro",
        "show_debt_alerts": True,
        "rows_per_page": 20,
        "read_notifications": [],
        "assistant_q": "",
        "last_answer": None,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def get_dashboard_data():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*), COALESCE(SUM(weight),0), COALESCE(SUM(sold_count),0) FROM products")
        p_count, total_weight, total_sold = cur.fetchone()
        cur.execute("SELECT COUNT(*), COALESCE(SUM(debt),0) FROM customers WHERE debt > 0")
        debtors_count, total_debt = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM customers")
        (cust_count,) = cur.fetchone()
        today = date.today().isoformat()
        cur.execute(
            "SELECT COALESCE(SUM(amount),0), COALESCE(SUM(cost),0), COUNT(*) "
            "FROM sales WHERE sale_date = ?",
            (today,),
        )
        today_amount, today_cost, today_count = cur.fetchone()
        today_profit = (today_amount or 0) - (today_cost or 0)

        df_products = pd.read_sql_query(
            "SELECT id AS 'شناسه', name AS 'نام کالا', category AS 'دسته‌بندی', "
            "weight AS 'وزن (گرم)', sold_count AS 'تعداد فروش', "
            "COALESCE(sold_weight,0) AS 'وزن فروخته‌شده (گرم)' "
            "FROM products ORDER BY sold_count DESC, id DESC",
            conn,
        )
        df_customers = pd.read_sql_query(
            "SELECT id AS 'شناسه', name AS 'نام مشتری', phone AS 'تلفن', debt AS 'بدهی (تومان)' "
            "FROM customers ORDER BY debt DESC, id DESC",
            conn,
        )
        df_debtors = df_customers[df_customers["بدهی (تومان)"] > 0].copy()
        df_sales = pd.read_sql_query(
            "SELECT id AS 'شناسه', sale_date AS 'تاریخ', item_name AS 'نام کالا', "
            "amount AS 'مبلغ فروش (تومان)', cost AS 'هزینه (تومان)', "
            "(amount-cost) AS 'سود (تومان)', "
            "COALESCE(sold_weight,0) AS 'وزن فروخته‌شده (گرم)' "
            "FROM sales ORDER BY sale_date DESC, id DESC",
            conn,
        )
    finally:
        conn.close()

    return {
        "p_count": p_count or 0,
        "total_weight": total_weight or 0,
        "total_sold": total_sold or 0,
        "debtors_count": debtors_count or 0,
        "total_debt": total_debt or 0,
        "cust_count": cust_count or 0,
        "today_profit": today_profit or 0,
        "today_count": today_count or 0,
        "today_amount": today_amount or 0,
        "df_products": df_products,
        "df_customers": df_customers,
        "df_debtors": df_debtors,
        "df_sales": df_sales,
    }


def build_notifications(data):
    items = []
    if data["debtors_count"] > 0:
        items.append({
            "id": "debts",
            "title": "مطالبات معوق",
            "desc": f"{fa_digits(data['debtors_count'])} مشتری بدهکار نیاز به پیگیری دارند.",
            "icon": "wallet",
            "page": "customers",
        })
    items.append({
        "id": "daily",
        "title": "گزارش فروش روز",
        "desc": f"امروز {fa_digits(data['today_count'])} فاکتور با سود {money(data['today_profit'])} ثبت شده است.",
        "icon": "reports",
        "page": "reports",
    })
    items.append({
        "id": "inventory",
        "title": "موجودی انبار",
        "desc": f"موجودی فعلی {weight(data['total_weight'])} در {fa_digits(data['p_count'])} قلم کالا.",
        "icon": "scale",
        "page": "inventory",
    })
    items.append({
        "id": "assistant",
        "title": "دستیار هوشمند",
        "desc": "برای تحلیل سریع فروش و موجودی از دستیار هوشمند استفاده کنید.",
        "icon": "message",
        "page": "assistant",
    })
    return items


def unread_count(data):
    items = build_notifications(data)
    read = set(st.session_state.get("read_notifications", []))
    return sum(1 for item in items if item["id"] not in read)


# ---------------------------------------------------------------------------
# Sidebar + header
# ---------------------------------------------------------------------------
def render_sidebar(data):
    with st.sidebar:
        shop = html_escape(st.session_state.get("shop_name", "EasyJewelry Pro"))
        html_block(
            f"""
        <div class="sidebar-brand">
          <div class="sidebar-brand-title">{icon('gem', 24, PALETTE['primary'])}<span>{shop}</span></div>
          <div class="sidebar-brand-sub">پنل مدیریتی هوشمند طلافروشی</div>
        </div>
        """,
            unsafe_allow_html=True,
        )

        html_block('<div class="nav-section-label">منوی اصلی</div>', unsafe_allow_html=True)
        badges = {"notifications": unread_count(data)}
        for key, nav_icon, label in NAV_ITEMS:
            is_active = st.session_state.page == key
            text = label
            if badges.get(key):
                text = f"{label} ({fa_digits(badges[key])})"
            if st.button(
                text,
                key=f"nav_{key}",
                icon=nav_icon,
                icon_position="right",
                width="stretch",
                type="primary" if is_active else "secondary",
            ):
                st.session_state.page = key
                st.rerun()

        html_block('<div class="nav-section-label">حساب کاربری</div>', unsafe_allow_html=True)
        manager = html_escape(st.session_state.get("user_name", "مدیر فروشگاه"))
        html_block(
            f"""
        <div class="ej-card soft" style="padding:0.8rem 0.85rem; margin-top:0.2rem;
             background:#F6F1EA; border:1px solid #E1D2C2; border-radius:14px;">
          <div style="display:flex;align-items:center;gap:10px;">
            <div style="width:38px;height:38px;border-radius:10px;background:#EFE6DC;
                 border:1px solid #E1D2C2;display:flex;align-items:center;justify-content:center;">
              {icon('user', 18, PALETTE['primary'])}
            </div>
            <div>
              <div style="font-weight:700;color:{PALETTE['primary_dark']};font-size:0.9rem;">{manager}</div>
              <div style="font-size:0.75rem;color:{PALETTE['muted']};">نشست نمایشی مدیریت</div>
            </div>
          </div>
        </div>
        """,
            unsafe_allow_html=True,
        )
        html_block("<div style='height:0.4rem'></div>", unsafe_allow_html=True)
        if st.button(
            "خروج از حساب",
            key="logout_btn",
            icon=":material/logout:",
            icon_position="right",
            width="stretch",
        ):
            st.session_state.authenticated = False
            st.session_state.page = "dashboard"
            st.rerun()


def render_header(data):
    shop = html_escape(st.session_state.get("shop_name", "EasyJewelry Pro"))
    today = jalali_str(date.today().isoformat())
    html_block(
        f"""
    <div class="app-header">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:16px;flex-wrap:wrap;">
        <div class="brand-row">
          <div class="brand-mark">{icon('gem', 24, '#FFFFFF')}</div>
          <div>
            <div class="brand-title">{shop}</div>
            <div class="brand-sub">مدیریت هوشمند موجودی، فروش و ارتباط با مشتریان طلافروشی</div>
          </div>
        </div>
        <div class="header-meta">
          <span class="meta-pill">{icon('bell', 15, PALETTE['primary'])}<span>{fa_digits(unread_count(data))} اعلان خوانده‌نشده</span></span>
          <span class="meta-pill">{icon('dashboard', 15, PALETTE['primary'])}<span>امروز: {today}</span></span>
          <span class="meta-pill">{icon('check', 15, PALETTE['primary'])}<span>اتصال به دیتابیس برقرار است</span></span>
        </div>
      </div>
    </div>
    """,
        unsafe_allow_html=True,
    )
    a1, a2, a3, _spacer = st.columns([1, 1, 1, 3])
    with a1:
        if st.button("اعلان‌ها", key="header_notifications", width="stretch"):
            st.session_state.page = "notifications"
            st.rerun()
    with a2:
        if st.button("دستیار هوشمند", key="header_assistant", width="stretch"):
            st.session_state.page = "assistant"
            st.rerun()
    with a3:
        if st.button("بازخوانی داده", key="header_refresh", width="stretch"):
            st.rerun()


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_dashboard(data):
    section_title("dashboard", "نمای کلی داشبورد")
    stat_grid([
        stat_card("موجودی کل طلا", weight(data["total_weight"]),
                  f"{fa_digits(data['p_count'])} قلم کالا در انبار", "scale"),
        stat_card("سود امروز", money(data["today_profit"]),
                  f"{fa_digits(data['today_count'])} فاکتور ثبت‌شده امروز", "trend"),
        stat_card("مطالبات معوق", money(data["total_debt"]),
                  f"{fa_digits(data['debtors_count'])} مشتری بدهکار", "wallet"),
        stat_card("مشتریان", fmt_num(data["cust_count"], "نفر"),
                  f"{fa_digits(data['total_sold'])} فروش ثبت‌شده تاکنون", "users"),
    ])

    left, right = st.columns([1.15, 1])
    with left:
        with card("dash-sales"):
            section_title("reports", "پرفروش‌ترین محصولات")
            df = data["df_products"].head(6).copy()
            if df.empty:
                empty_state("gem", "هنوز محصولی ثبت نشده", "از بخش محصولات، اولین کالا را اضافه کنید.")
            else:
                bar_list(df, "نام کالا", "تعداد فروش", decimals=0, max_items=6)
    with right:
        with card("dash-weight"):
            section_title("scale", "موجودی وزنی کالاها")
            df = data["df_products"].sort_values("وزن (گرم)", ascending=False).head(6).copy()
            if df.empty:
                empty_state("scale", "موجودی خالی است", "پس از ثبت محصول، موجودی وزنی نمایش داده می‌شود.")
            else:
                bar_list(df, "نام کالا", "وزن (گرم)", unit="گرم", decimals=2, max_items=6)

    bottom_left, bottom_right = st.columns([1.15, 1])
    with bottom_left:
        with card("dash-recent"):
            section_title("transactions", "آخرین تراکنش‌های فروش")
            if data["df_sales"].empty:
                empty_state("transactions", "تراکنشی ثبت نشده", "از بخش ثبت فروش، اولین فاکتور را ایجاد کنید.")
            else:
                recent = data["df_sales"].head(6).drop(columns=["شناسه", "وزن فروخته‌شده (گرم)"])
                rtl_table(
                    recent,
                    money_cols=["مبلغ فروش (تومان)", "هزینه (تومان)", "سود (تومان)"],
                    date_cols=["تاریخ"],
                    height=280,
                    key="recent_sales_table",
                )
    with bottom_right:
        with card("dash-alerts"):
            section_title("bell", "اعلان‌ها و یادآورها")
            alerts = []
            if st.session_state.get("show_debt_alerts", True) and data["debtors_count"] > 0:
                alerts.append(("پیگیری مطالبات",
                               f"{fa_digits(data['debtors_count'])} مشتری دارای بدهی فعال هستند.",
                               "wallet"))
            alerts.append(("موجودی انبار",
                           f"موجودی فعلی {weight(data['total_weight'])} است.", "scale"))
            alerts.append(("دستیار هوشمند",
                           "برای تحلیل سریع فروش و موجودی از دستیار هوشمند استفاده کنید.", "message"))
            for title, desc, ic in alerts:
                html_block(
                    f"""
                <div style="display:flex;gap:12px;padding:0.7rem 0;border-bottom:1px solid #EBE2D8;">
                  <div style="width:34px;height:34px;border-radius:10px;background:#F5EFEB;
                       border:1px solid #E6DACE;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
                    {icon(ic, 16, PALETTE['primary'])}
                  </div>
                  <div>
                    <div style="font-weight:700;color:{PALETTE['primary_dark']};font-size:0.86rem;margin-bottom:2px;">
                      {html_escape(title)}</div>
                    <div style="color:{PALETTE['muted']};font-size:0.8rem;line-height:1.75;">{html_escape(desc)}</div>
                  </div>
                </div>
                """,
                    unsafe_allow_html=True,
                )


def page_assistant():
    with card("assistant"):
        section_title("message", "دستیار هوشمند EasyJewelry")
        html_block(
            '<p class="small-muted">سؤال خود را به زبان فارسی بپرسید؛ سیستم منظور را تشخیص می‌دهد و '
            "پاسخ را از دیتابیس استخراج می‌کند.</p>",
            unsafe_allow_html=True,
        )

        samples = [
            ("موجودی طلا چقدر است؟", "inventory"),
            ("سود امروز چقدر بوده؟", "profit"),
            ("چه کسانی بدهکارند؟", "debts"),
            ("پرفروش‌ترین کالا چیست؟", "top"),
            ("خلاصه وضعیت فروشگاه", "summary"),
        ]
        cols = st.columns(len(samples))
        for i, (text, key) in enumerate(samples):
            with cols[i]:
                if st.button(text, key=f"sample_{key}", width="stretch"):
                    st.session_state.assistant_q = text

        q = st.text_input(
            "متن سؤال",
            key="assistant_q",
            placeholder="مثلاً: وزن کل طلاهای مغازه چقدر است؟",
            label_visibility="collapsed",
        )

        run = st.button("ارسال و تحلیل سؤال", type="primary")
        if run and q.strip():
            with st.spinner("در حال تشخیص منظور و خواندن اطلاعات…"):
                try:
                    answer, intent, confidence = answer_question(q.strip())
                    st.session_state.last_answer = (q.strip(), answer, intent, confidence)
                except Exception as exc:
                    st.error(f"پردازش سؤال با خطا مواجه شد: {exc}")
        elif run:
            st.error("لطفاً ابتدا سؤال خود را وارد کنید.")

        if st.session_state.get("last_answer"):
            uq, answer, intent, confidence = st.session_state.last_answer
            html_block(
                f'<div class="chat-bubble-user"><strong>شما:</strong> {html_escape(uq)}</div>',
                unsafe_allow_html=True,
            )
            safe_answer = html_escape(answer).replace("\n", "<br>")
            html_block(
                f'<div class="chat-bubble-ai"><strong>دستیار:</strong><br>{safe_answer}</div>',
                unsafe_allow_html=True,
            )
            intent_fa = INTENT_PERSIAN_NAMES.get(intent, intent)
            conf_pct = fa_digits(f"{confidence * 100:.1f}") + "٪"
            html_block(
                f"""<div class="chat-meta">
                    <span class="chat-chip">{icon('sparkle',14,PALETTE['primary'])}
                    <span>منظور: {html_escape(intent_fa)} ({html_escape(intent)})</span></span>
                    <span class="chat-chip">{icon('reports',14,PALETTE['primary'])}
                    <span>اطمینان: {conf_pct}</span></span>
                </div>""",
                unsafe_allow_html=True,
            )


def page_products(data):
    tabs = st.tabs(["فهرست و جستجو", "افزودن محصول", "ویرایش و حذف"])

    with tabs[0]:
        with card("products-list"):
            section_title("gem", "فهرست محصولات و موجودی")
            query = st.text_input("جستجو در نام یا دسته‌بندی", key="products_search",
                                  placeholder="نام کالا یا دسته‌بندی…")
            df = filter_text(data["df_products"], ["نام کالا", "دسته‌بندی"], query)
            if df.empty:
                empty_state("gem", "محصولی یافت نشد", "عبارت جستجو را تغییر دهید یا محصول جدید ثبت کنید.")
            else:
                view = df.drop(columns=["شناسه"]).head(int(st.session_state["rows_per_page"]))
                rtl_table(
                    view,
                    weight_cols=["وزن (گرم)", "وزن فروخته‌شده (گرم)"],
                    count_cols=["تعداد فروش"],
                    key="products_table",
                )
                st.caption(f"نمایش {fa_digits(len(view))} از {fa_digits(len(df))} محصول")
            csv_button(df, "products.csv", key="csv_products")

    with tabs[1]:
        with card("products-add"):
            section_title("plus", "افزودن محصول جدید")
            html_block('<p class="small-muted">وزن باید عددی بزرگ‌تر از صفر باشد.</p>',
                        unsafe_allow_html=True)
            with st.form("add_product_form", clear_on_submit=True):
                p_name = st.text_input("نام کالا", placeholder="مثلاً: مدال طلای ۱۸ عیار")
                p_cat = st.selectbox("دسته‌بندی", ["انگشتر", "دستبند", "گردنبند", "النگو", "گوشواره", "مدال"])
                p_weight = st.number_input("وزن (گرم)", min_value=0.1, max_value=500.0, value=5.0, step=0.1)
                submitted = st.form_submit_button("ثبت کالا در انبار", type="primary", width="stretch")
                if submitted:
                    try:
                        add_new_product(p_name.strip(), p_cat, p_weight)
                        st.success(f"کالای «{p_name.strip()}» با وزن {weight(p_weight)} ثبت شد.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tabs[2]:
        products = get_products()
        if not products:
            with card("products-edit"):
                section_title("edit", "ویرایش و حذف محصول")
                empty_state("gem", "محصولی برای ویرایش نیست", "ابتدا از تب «افزودن محصول» یک کالا ثبت کنید.")
            return

        labels = [f"{p[1]} (شناسه {p[0]})" for p in products]
        by_label = {label: p for label, p in zip(labels, products)}

        with card("products-edit"):
            section_title("edit", "ویرایش محصول")
            selected = st.selectbox("محصول", labels, key="edit_product_select")
            row = by_label[selected]
            with st.form("edit_product_form"):
                new_name = st.text_input("نام کالا", value=row[1])
                new_cat = st.text_input("دسته‌بندی", value=row[2] or "")
                new_weight = st.number_input(
                    "وزن (گرم)", min_value=0.1, max_value=500.0,
                    value=float(row[3]), step=0.1,
                )
                if st.form_submit_button("ذخیره تغییرات", type="primary", width="stretch"):
                    try:
                        update_product(row[0], name=new_name.strip(), category=new_cat.strip(), weight=new_weight)
                        st.success("محصول به‌روزرسانی شد.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with card("products-delete"):
            section_title("trash", "حذف محصول")
            selected_del = st.selectbox("محصول برای حذف", labels, key="delete_product_select")
            confirm = st.checkbox("حذف این محصول را تأیید می‌کنم", key="confirm_delete_product")
            if st.button("حذف محصول", type="primary", disabled=not confirm):
                try:
                    delete_product(by_label[selected_del][0])
                    st.success("محصول حذف شد.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))


def page_inventory(data):
    with card("inventory-summary"):
        section_title("scale", "نمای موجودی طلا")
        stat_grid([
            stat_card("وزن کل موجودی", weight(data["total_weight"]), "مجموع وزن همه کالاها", "scale"),
            stat_card("تعداد کالا", fmt_num(data["p_count"], "قلم"), "کالاهای ثبت‌شده در انبار", "gem"),
            stat_card("وزن فروخته‌شده", weight(data["df_products"]["وزن فروخته‌شده (گرم)"].sum()),
                      "جمع وزن ثبت‌شده در فروش‌ها", "transactions"),
            stat_card("تعداد فروش", fmt_num(data["total_sold"], "فروش"), "مجموع تعداد فروش کالاها", "sales"),
        ])

    with card("inventory-chart"):
        section_title("scale", "توزیع وزن موجودی")
        df = data["df_products"].sort_values("وزن (گرم)", ascending=False).head(8).copy()
        if df.empty:
            empty_state("scale", "انبار خالی است", "پس از ثبت محصول، نمودار موجودی نمایش داده می‌شود.")
        else:
            bar_list(df, "نام کالا", "وزن (گرم)", unit="گرم", decimals=2, max_items=8)

    with card("inventory-table"):
        section_title("gem", "موجودی هر محصول")
        view = data["df_products"].drop(columns=["شناسه"]).head(int(st.session_state["rows_per_page"]))
        rtl_table(view, weight_cols=["وزن (گرم)", "وزن فروخته‌شده (گرم)"],
                  count_cols=["تعداد فروش"], key="inventory_table")
        csv_button(data["df_products"], "inventory.csv", key="csv_inventory")
        low = data["df_products"][data["df_products"]["وزن (گرم)"] < 3]
        if not low.empty:
            only_products = "، ".join(low["نام کالا"].astype(str).tolist())
            st.warning(f"موجودی کم (زیر ۳ گرم): {only_products}")


def page_sales(data):
    with card("sales-form"):
        section_title("sales", "ثبت فروش جدید")
        products = get_products()
        if not products:
            empty_state("gem", "محصولی برای فروش نیست", "ابتدا از بخش محصولات یک کالا ثبت کنید.")
            return
        names = [p[1] for p in products]
        with st.form("add_sale_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                item = st.selectbox("محصول", names)
                amount = st.number_input("مبلغ فروش (تومان)", min_value=0.0, max_value=1e12,
                                         value=0.0, step=100000.0)
            with c2:
                cost = st.number_input("هزینه (تومان)", min_value=0.0, max_value=1e12,
                                       value=0.0, step=100000.0)
                sold_weight = st.number_input("وزن فروخته‌شده (گرم)", min_value=0.0,
                                              max_value=500.0, value=0.0, step=0.1)
            if st.form_submit_button("ثبت فروش", type="primary", width="stretch"):
                if amount <= 0:
                    st.error("مبلغ فروش باید بزرگ‌تر از صفر باشد.")
                else:
                    try:
                        add_sale(item, amount, cost, sold_weight=sold_weight)
                        st.success("فروش ثبت شد؛ موجودی و تعداد فروش به‌روزرسانی شدند.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with card("sales-recent"):
        section_title("transactions", "آخرین فروش‌ها")
        df = data["df_sales"].head(8)
        if df.empty:
            empty_state("sales", "فروشی ثبت نشده", "اولین فروش را از فرم بالا ثبت کنید.")
        else:
            view = df.drop(columns=["شناسه", "وزن فروخته‌شده (گرم)"])
            rtl_table(view, money_cols=["مبلغ فروش (تومان)", "هزینه (تومان)", "سود (تومان)"],
                      date_cols=["تاریخ"], key="sales_recent_table")


def page_transactions(data):
    with card("transactions-filters"):
        section_title("transactions", "تراکنش‌ها")
        c1, c2 = st.columns([1, 1.4])
        with c1:
            rng = st.selectbox("بازه زمانی", RANGE_OPTIONS, index=3, key="tx_range")
        with c2:
            query = st.text_input("جستجوی نام کالا", key="tx_search", placeholder="نام کالا…")
        df = filter_range(data["df_sales"], "تاریخ", rng)
        df = filter_text(df, ["نام کالا"], query)
        if df.empty:
            empty_state("transactions", "تراکنشی یافت نشد", "بازه یا عبارت جستجو را تغییر دهید.")
        else:
            view = df.drop(columns=["شناسه", "وزن فروخته‌شده (گرم)"])
            rtl_table(view, money_cols=["مبلغ فروش (تومان)", "هزینه (تومان)", "سود (تومان)"],
                      date_cols=["تاریخ"], key="transactions_table")
            total = df["سود (تومان)"].sum()
            st.caption(f"تعداد: {fa_digits(len(df))} — مجموع سود: {money(total)}")
        csv_button(df, "transactions.csv", key="csv_transactions")


def page_customers(data):
    tabs = st.tabs(["فهرست و بدهکاران", "افزودن مشتری", "ویرایش و حذف"])

    with tabs[0]:
        with card("customers-list"):
            section_title("users", "مشتریان")
            query = st.text_input("جستجو در نام یا تلفن", key="customers_search", placeholder="نام یا تلفن…")
            df = filter_text(data["df_customers"], ["نام مشتری", "تلفن"], query)
            if df.empty:
                empty_state("users", "مشتری یافت نشد", "عبارت جستجو را تغییر دهید یا مشتری جدید ثبت کنید.")
            else:
                rtl_table(df.drop(columns=["شناسه"]).head(int(st.session_state["rows_per_page"])),
                          money_cols=["بدهی (تومان)"], key="customers_table")
            csv_button(df, "customers.csv", key="csv_customers")

        with card("customers-debtors"):
            section_title("wallet", "مشتریان بدهکار")
            debtors = data["df_debtors"]
            if debtors.empty:
                empty_state("wallet", "بدهی فعالی ثبت نشده", "همه حساب‌ها تسویه هستند.")
            else:
                rtl_table(debtors.drop(columns=["شناسه"]), money_cols=["بدهی (تومان)"],
                          height=240, key="debtors_table")
                bar_list(debtors, "نام مشتری", "بدهی (تومان)", unit="تومان", decimals=0,
                         max_items=8)

    with tabs[1]:
        with card("customers-add"):
            section_title("plus", "ثبت مشتری جدید")
            with st.form("add_customer_form", clear_on_submit=True):
                cu_name = st.text_input("نام مشتری", placeholder="مثلاً: آقای احمدی")
                cu_phone = st.text_input("تلفن", placeholder="0912…", key="customer_phone_input")
                cu_debt = st.number_input("بدهی اولیه (تومان)", min_value=0.0, max_value=1e12,
                                          value=0.0, step=10000.0)
                if st.form_submit_button("ثبت مشتری", type="primary", width="stretch"):
                    try:
                        add_customer(cu_name, cu_phone, cu_debt)
                        st.success("مشتری ثبت شد.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tabs[2]:
        customers = get_customers()
        if not customers:
            with card("customers-edit"):
                section_title("edit", "ویرایش و حذف مشتری")
                empty_state("users", "مشتری برای ویرایش نیست", "ابتدا از تب «افزودن مشتری» یک مشتری ثبت کنید.")
            return

        labels = [f"{c[1]} (شناسه {c[0]})" for c in customers]
        by_label = {label: c for label, c in zip(labels, customers)}

        with card("customers-edit"):
            section_title("edit", "ویرایش اطلاعات مشتری")
            selected = st.selectbox("مشتری", labels, key="edit_customer_select")
            row = by_label[selected]
            with st.form("edit_customer_form"):
                new_name = st.text_input("نام مشتری", value=row[1])
                new_phone = st.text_input("تلفن", value=row[2] or "", key="customer_phone_edit")
                new_debt = st.number_input("بدهی (تومان)", min_value=0.0, max_value=1e12,
                                           value=float(row[3]), step=10000.0)
                if st.form_submit_button("ذخیره تغییرات", type="primary", width="stretch"):
                    try:
                        update_customer(row[0], name=new_name.strip(), phone=new_phone.strip(), debt=new_debt)
                        st.success("اطلاعات مشتری به‌روزرسانی شد.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with card("customers-delete"):
            section_title("trash", "حذف مشتری")
            selected_del = st.selectbox("مشتری برای حذف", labels, key="delete_customer_select")
            confirm = st.checkbox("حذف این مشتری را تأیید می‌کنم", key="confirm_delete_customer")
            if st.button("حذف مشتری", type="primary", disabled=not confirm):
                try:
                    delete_customer(by_label[selected_del][0])
                    st.success("مشتری حذف شد.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))


def page_reports(data):
    with card("reports-summary"):
        section_title("reports", "گزارش‌های مالی")
        rng = st.selectbox("بازه گزارش", RANGE_OPTIONS, key="report_range")
        sales = filter_range(data["df_sales"], "تاریخ", rng)
        amount = sales["مبلغ فروش (تومان)"].sum() if not sales.empty else 0
        cost = sales["هزینه (تومان)"].sum() if not sales.empty else 0
        profit = sales["سود (تومان)"].sum() if not sales.empty else 0
        stat_grid([
            stat_card("مبلغ فروش", money(amount), f"{fa_digits(len(sales))} فاکتور در بازه", "sales"),
            stat_card("هزینه کل", money(cost), "جمع بهای تمام‌شده فروش‌ها", "wallet"),
            stat_card("سود خالص", money(profit), "فروش منهای هزینه", "trend"),
            stat_card("جمع مطالبات", money(data["total_debt"]),
                      f"{fa_digits(data['debtors_count'])} مشتری بدهکار", "users"),
        ])

    with card("reports-daily"):
        section_title("reports", "گزارش فروش روزانه")
        if sales.empty:
            empty_state("reports", "داده‌ای در این بازه نیست", "بازه گزارش را تغییر دهید.")
        else:
            daily = (
                sales.groupby("تاریخ", as_index=False)
                .agg(**{
                    "تعداد فاکتور": ("شناسه", "count"),
                    "مبلغ فروش (تومان)": ("مبلغ فروش (تومان)", "sum"),
                    "هزینه (تومان)": ("هزینه (تومان)", "sum"),
                    "سود (تومان)": ("سود (تومان)", "sum"),
                })
                .sort_values("تاریخ", ascending=False)
            )
            rtl_table(daily, money_cols=["مبلغ فروش (تومان)", "هزینه (تومان)", "سود (تومان)"],
                      count_cols=["تعداد فاکتور"], date_cols=["تاریخ"], key="daily_report_table")

    with card("reports-top"):
        section_title("gem", "پرفروش‌ترین محصولات (کل دوره)")
        top = data["df_products"].sort_values("تعداد فروش", ascending=False).head(5)
        if top.empty:
            empty_state("gem", "محصولی ثبت نشده", "پس از ثبت فروش، گزارش پرفروش‌ها نمایش داده می‌شود.")
        else:
            bar_list(top, "نام کالا", "تعداد فروش", decimals=0, max_items=5)

    with card("reports-export"):
        section_title("download", "خروجی گزارش")
        csv_button(data["df_sales"], "sales_report.csv", key="csv_reports_sales")
        st.caption("خروجی CSV با کدگذاری UTF-8 (سازگار با Excel فارسی) تولید می‌شود.")


def page_model_eval():
    with card("model-eval"):
        section_title("sparkle", "ارزیابی علمی مدل NLP")
        html_block(
            '<p class="small-muted">معیارها روی تقسیم واقعی Train/Test (بدون نشت اطلاعات) محاسبه شده‌اند.</p>',
            unsafe_allow_html=True,
        )
        c1, c2, c3, c4 = st.columns(4)
        for col, label, value in [
            (c1, "Accuracy", MODEL_ACCURACY),
            (c2, "Precision", MODEL_PRECISION),
            (c3, "Recall", MODEL_RECALL),
            (c4, "F1-Score", MODEL_F1),
        ]:
            with col:
                st.metric(label, fa_digits(f"{value * 100:.1f}") + "٪")

        html_block("**نمونه‌های واقعی مجموعه تست**")
        if EVAL_EXAMPLES:
            examples = pd.DataFrame(EVAL_EXAMPLES).rename(columns={
                "question": "سؤال", "expected": "برچسب واقعی",
                "predicted": "پیش‌بینی", "correct": "درست",
            })
            examples["درست"] = examples["درست"].map(lambda v: "بله" if v else "خیر")
            rtl_table(examples, height=240, key="eval_examples")

        html_block("**گزارش طبقه‌بندی**")
        st.dataframe(
            pd.DataFrame(CLASS_REPORT).transpose().style.format("{:.2f}"),
            width="stretch",
        )
        html_block("**ماتریس درهم‌ریختگی**")
        st.dataframe(
            pd.DataFrame(CONF_MATRIX, index=CLASS_LABELS, columns=CLASS_LABELS),
            width="stretch",
        )


def page_notifications(data):
    with card("notifications"):
        section_title("bell", "مرکز اعلان‌ها")
        items = build_notifications(data)
        read = set(st.session_state.get("read_notifications", []))
        unread = len([i for i in items if i["id"] not in read])
        html_block(
            f'<div class="small-muted" style="text-align:right;margin-bottom:0.5rem;">'
            f"اعلان‌های خوانده‌نشده: <strong>{fa_digits(unread)}</strong></div>",
            unsafe_allow_html=True,
        )

        for item in items:
            checked = item["id"] in read
            html_block(
                f"""
                <div style="display:flex;gap:12px;padding:0.35rem 0 0.5rem 0;">
                  <div style="width:36px;height:36px;border-radius:10px;background:#F5EFEB;
                       border:1px solid #E6DACE;display:flex;align-items:center;justify-content:center;flex-shrink:0;">
                    {icon(item['icon'], 16, PALETTE['primary'])}
                  </div>
                  <div>
                    <div style="font-weight:700;color:{PALETTE['primary_dark']};font-size:0.88rem;
                         margin-bottom:2px;">{html_escape(item['title'])}</div>
                    <div style="color:{PALETTE['muted']};font-size:0.82rem;line-height:1.75;">
                      {html_escape(item['desc'])}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            c1, c2 = st.columns([1, 1])
            with c1:
                st.checkbox(
                    "خوانده شد",
                    value=checked,
                    key=f"notif_{item['id']}",
                    on_change=toggle_notification,
                    args=(item["id"],),
                )
            with c2:
                if st.button(f"رفتن به {item['title']}", key=f"goto_{item['id']}", width="stretch"):
                    st.session_state.page = item["page"]
                    st.rerun()
            html_block('<div style="border-bottom:1px solid #EBE2D8;margin:0.2rem 0 0.8rem 0;"></div>')

        if st.button("همه را خوانده‌شده کن", key="mark_all_read"):
            st.session_state.read_notifications = [i["id"] for i in items]
            st.rerun()


def toggle_notification(item_id: str):
    current = set(st.session_state.get("read_notifications", []))
    if st.session_state.get(f"notif_{item_id}"):
        current.add(item_id)
    else:
        current.discard(item_id)
    st.session_state.read_notifications = sorted(current)


def page_settings():
    tabs = st.tabs(["تنظیمات عمومی", "ارزیابی مدل"])
    with tabs[0]:
        with card("settings-general"):
            section_title("settings", "تنظیمات")
            html_block(
                '<p class="small-muted">این تنظیمات برای نشست فعلی مرورگر ذخیره می‌شوند و روی منطق داده اثر مخرب ندارند.</p>',
                unsafe_allow_html=True,
            )
            with st.form("settings_form"):
                shop = st.text_input("نام فروشگاه", value=st.session_state["shop_name"])
                manager = st.text_input("نام مدیر", value=st.session_state["user_name"])
                show_alerts = st.toggle("نمایش اعلان مطالبات در داشبورد",
                                        value=bool(st.session_state["show_debt_alerts"]))
                rows = st.selectbox(
                    "تعداد سطر در جدول‌ها",
                    [10, 20, 50, 100],
                    index=[10, 20, 50, 100].index(int(st.session_state["rows_per_page"]))
                    if int(st.session_state["rows_per_page"]) in [10, 20, 50, 100] else 1,
                )
                if st.form_submit_button("ذخیره تنظیمات", type="primary", width="stretch"):
                    st.session_state.shop_name = shop.strip() or "EasyJewelry Pro"
                    st.session_state.user_name = manager.strip() or "مدیر فروشگاه"
                    st.session_state.show_debt_alerts = show_alerts
                    st.session_state.rows_per_page = rows
                    st.success("تنظیمات ذخیره شد.")
                    st.rerun()

            html_block(
                f'<div class="demo-note">واحد پول: <strong>تومان</strong> (ثابت در این نسخه) — '
                f'دیتابیس: <strong>SQLite</strong> — ورود و ثبت‌نام همچنان نمایشی است.</div>',
                unsafe_allow_html=True,
            )
    with tabs[1]:
        page_model_eval()


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
def render_login():
    html_block("<div style='height:1rem'></div>", unsafe_allow_html=True)
    left, right = st.columns([1.05, 0.95])
    with left:
        html_block(
            f"""
            <div class="login-hero">
              <div style="display:flex;align-items:center;gap:12px;margin-bottom:1rem;">
                <div class="brand-mark">{icon('gem', 24, '#FFFFFF')}</div>
                <div>
                  <div style="font-size:1.5rem;font-weight:800;color:{PALETTE['primary_dark']};">EasyJewelry Pro</div>
                  <div style="color:{PALETTE['muted']};font-size:0.9rem;">دستیار مدیریتی لوکس برای طلافروشی</div>
                </div>
              </div>
              <div style="color:{PALETTE['text']};line-height:2;font-size:0.95rem;margin-bottom:1rem;">
                داشبورد مدرن برای مدیریت موجودی، فروش، مشتریان و تصمیم‌گیری سریع‌تر با کمک دستیار هوشمند فارسی.
              </div>
              <div class="login-feature">{icon('dashboard',18,PALETTE['primary'])}<span>داشبورد مدیریتی یکپارچه با نمای کلی کسب‌وکار</span></div>
              <div class="login-feature">{icon('message',18,PALETTE['primary'])}<span>پرسش و پاسخ هوشمند فارسی برای موجودی، سود، بدهی و گزارش‌ها</span></div>
              <div class="login-feature">{icon('scale',18,PALETTE['primary'])}<span>مدیریت موجودی طلا با رابط ساده و حرفه‌ای</span></div>
              <div class="login-feature">{icon('reports',18,PALETTE['primary'])}<span>گزارش‌های مالی شفاف برای تصمیم‌گیری دقیق‌تر</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with right:
        with card("login-panel"):
            section_title("login", "ورود / ثبت‌نام")
            html_block(
                '<p class="small-muted">برای ورود به محیط نمایشی، اطلاعات را وارد کنید.</p>',
                unsafe_allow_html=True,
            )
            mode = st.radio("حالت", ["ورود", "ثبت‌نام"], horizontal=True, label_visibility="collapsed")
            if mode == "ورود":
                with st.form("login_form"):
                    username = st.text_input("نام کاربری", value="admin")
                    password = st.text_input("رمز عبور", value="1234", type="password")
                    st.checkbox("مرا به خاطر بسپار", value=True)
                    submitted = st.form_submit_button("ورود به داشبورد", type="primary",
                                                     width="stretch")
                    if submitted:
                        if username.strip() and password.strip():
                            st.session_state.authenticated = True
                            st.session_state.user_name = username.strip()
                            st.session_state.page = "dashboard"
                            st.rerun()
                        else:
                            st.error("نام کاربری و رمز عبور را وارد کنید.")
            else:
                with st.form("register_form"):
                    shop_name = st.text_input("نام فروشگاه", placeholder="مثلاً: گالری طلا نگین")
                    username = st.text_input("نام کاربری", placeholder="انتخاب نام کاربری")
                    password = st.text_input("رمز عبور", type="password", placeholder="انتخاب رمز عبور")
                    submitted = st.form_submit_button("ایجاد حساب نمایشی", type="primary",
                                                     width="stretch")
                    if submitted:
                        if username.strip() and password.strip():
                            st.session_state.authenticated = True
                            st.session_state.user_name = username.strip()
                            if shop_name.strip():
                                st.session_state.shop_name = shop_name.strip()
                            st.session_state.page = "dashboard"
                            st.rerun()
                        else:
                            st.error("لطفاً نام کاربری و رمز عبور را وارد کنید.")

            if st.button("ورود سریع دمو (بدون احراز هویت واقعی)", key="demo_login",
                         width="stretch"):
                st.session_state.authenticated = True
                st.session_state.page = "dashboard"
                st.rerun()

            html_block(
                '<div class="demo-note">ورود/ثبت‌نام این نسخه صرفاً نمایشی (UI Demo) است و '
                "احراز هویت واقعی محسوب نمی‌شود؛ منطق داده و هوش مصنوعی بدون تغییر است.</div>",
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# Error boundary + main
# ---------------------------------------------------------------------------
def render_fatal_error(exc: Exception):
    html_block(
        f"""
        <div class="ej-card" style="border-color:#E2B8B0;background:#FFF9F8;">
          <div style="display:flex;gap:12px;align-items:flex-start;">
            <div style="width:40px;height:40px;border-radius:12px;background:#F8E6E1;border:1px solid #EBC9C1;
                 display:flex;align-items:center;justify-content:center;flex-shrink:0;">
              {icon('trash', 18, '#A34A3A')}
            </div>
            <div>
              <div style="font-weight:800;color:#7A3A2E;margin-bottom:4px;">خطا در دسترسی به داده‌ها</div>
              <div style="color:#6B5A55;font-size:0.9rem;line-height:1.9;">
                اتصال به دیتابیس یا خواندن اطلاعات با مشکل مواجه شد. لطفاً از صحت فایل دیتابیس مطمئن شوید و دوباره تلاش کنید.
              </div>
              <code style="display:block;margin-top:8px;background:#F8EFEC;padding:6px 8px;border-radius:8px;
                    direction:ltr;text-align:left;font-size:0.75rem;">{html_escape(exc)}</code>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("تلاش مجدد", type="primary", key="retry_after_error"):
        st.rerun()


def render_footer():
    html_block(
        "<div class='app-footer'>EasyJewelry Pro — نسخه دانشگاهی درس هوش مصنوعی · "
        "TF-IDF + Logistic Regression</div>",
        unsafe_allow_html=True,
    )


def main():
    inject_css()
    set_document_rtl()
    ensure_state()

    try:
        setup_database()
    except Exception as exc:
        render_fatal_error(exc)
        return

    if not st.session_state.authenticated:
        render_login()
        return

    try:
        data = get_dashboard_data()
        render_sidebar(data)
        render_header(data)

        page = st.session_state.page
        if page == "dashboard":
            page_dashboard(data)
        elif page == "assistant":
            page_assistant()
        elif page == "products":
            page_products(data)
        elif page == "inventory":
            page_inventory(data)
        elif page == "sales":
            page_sales(data)
        elif page == "transactions":
            page_transactions(data)
        elif page == "customers":
            page_customers(data)
        elif page == "reports":
            page_reports(data)
        elif page == "notifications":
            page_notifications(data)
        elif page == "settings":
            page_settings()
        else:
            page_dashboard(data)

        render_footer()
    except Exception as exc:
        render_fatal_error(exc)


if __name__ == "__main__":
    main()
