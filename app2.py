import json
import os
import tempfile
import uuid
from datetime import date, datetime
from pathlib import Path

import streamlit as st

DATA_FILE = Path(__file__).parent / "transactions.json"

CATEGORIES = {
    "수입": ["월급", "용돈", "기타"],
    "지출": ["식비", "교통", "문화", "기타"],
}

CATEGORY_ICONS = {
    "월급": "💼", "용돈": "👛",
    "식비": "🍚", "교통": "🚌", "문화": "🎬",
    "기타": "🧾",
}

TYPE_COLOR = {"수입": "#1c64f2", "지출": "#dc2626"}

KEYWORD_RULES: list[tuple[str, str, str]] = [
    ("스타벅스", "지출", "식비"), ("카페", "지출", "식비"), ("커피", "지출", "식비"),
    ("편의점", "지출", "식비"), ("식당", "지출", "식비"), ("배달", "지출", "식비"),
    ("치킨", "지출", "식비"), ("피자", "지출", "식비"), ("마트", "지출", "식비"),
    ("점심", "지출", "식비"), ("저녁", "지출", "식비"), ("술", "지출", "식비"),
    ("버스", "지출", "교통"), ("지하철", "지출", "교통"), ("택시", "지출", "교통"),
    ("주유", "지출", "교통"), ("기름", "지출", "교통"), ("주차", "지출", "교통"),
    ("톨게이트", "지출", "교통"), ("ktx", "지출", "교통"),
    ("영화", "지출", "문화"), ("공연", "지출", "문화"), ("전시", "지출", "문화"),
    ("콘서트", "지출", "문화"), ("게임", "지출", "문화"), ("넷플릭스", "지출", "문화"),
    ("도서", "지출", "문화"), ("책", "지출", "문화"),
    ("월급", "수입", "월급"), ("급여", "수입", "월급"), ("연봉", "수입", "월급"),
    ("용돈", "수입", "용돈"), ("세뱃돈", "수입", "용돈"), ("보너스", "수입", "용돈"),
    ("상여금", "수입", "용돈"),
]


def classify_memo(memo: str) -> tuple[str, str] | None:
    lowered = memo.lower()
    for keyword, tx_type, category in KEYWORD_RULES:
        if keyword.lower() in lowered:
            return tx_type, category
    return None


def load_data() -> list[dict]:
    if not DATA_FILE.exists():
        return []
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_data(transactions: list[dict]) -> None:
    fd, tmp_path = tempfile.mkstemp(dir=DATA_FILE.parent, prefix=".transactions_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(transactions, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, DATA_FILE)
    except Exception:
        os.remove(tmp_path)
        raise


def persist() -> None:
    save_data(st.session_state.transactions)


def shift_month(d: date, delta_months: int) -> date:
    month_index = d.month - 1 + delta_months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)


st.set_page_config(page_title="나만의 가계부", page_icon="💰", layout="centered")

if "transactions" not in st.session_state:
    st.session_state.transactions = load_data()
if "selected_month" not in st.session_state:
    today = date.today()
    st.session_state.selected_month = date(today.year, today.month, 1)
if "editing_id" not in st.session_state:
    st.session_state.editing_id = None
if "confirm_delete_id" not in st.session_state:
    st.session_state.confirm_delete_id = None

st.title("💰 나만의 가계부")

# ---------- 1. 월별 통계 대시보드 ----------
st.header("📊 월별 통계")

def go_to_month(delta_months: int) -> None:
    st.session_state.selected_month = shift_month(st.session_state.selected_month, delta_months)
    st.session_state.editing_id = None
    st.session_state.confirm_delete_id = None
    st.session_state.filter_date = None
    st.rerun()


col_prev, col_label, col_next = st.columns([1, 3, 1])
with col_prev:
    if st.button("◀ 이전 달", use_container_width=True):
        go_to_month(-1)
with col_next:
    if st.button("다음 달 ▶", use_container_width=True):
        go_to_month(1)

sel = st.session_state.selected_month
with col_label:
    st.markdown(f"<h4 style='text-align:center; margin-top:0.4rem;'>{sel.year}년 {sel.month}월</h4>", unsafe_allow_html=True)

month_prefix = f"{sel.year:04d}-{sel.month:02d}"
month_transactions = [t for t in st.session_state.transactions if t["date"].startswith(month_prefix)]

total_income = sum(t["amount"] for t in month_transactions if t["type"] == "수입")
total_expense = sum(t["amount"] for t in month_transactions if t["type"] == "지출")
balance = total_income - total_expense

m1, m2, m3 = st.columns(3)
m1.metric("💙 총 수입", f"{total_income:,.0f}원")
m2.metric("❤️ 총 지출", f"{total_expense:,.0f}원")
m3.metric("🏦 잔액", f"{balance:,.0f}원")

st.subheader("지출 카테고리별 비중")
expense_by_category: dict[str, int] = {}
for t in month_transactions:
    if t["type"] == "지출":
        expense_by_category[t["category"]] = expense_by_category.get(t["category"], 0) + t["amount"]

if total_expense > 0:
    for cat in CATEGORIES["지출"]:
        amt = expense_by_category.get(cat, 0)
        if amt <= 0:
            continue
        ratio = amt / total_expense
        icon = CATEGORY_ICONS.get(cat, "")
        st.progress(ratio, text=f"{icon} {cat} — {amt:,.0f}원 ({ratio * 100:.1f}%)")
else:
    st.caption("이번 달 지출 내역이 없습니다.")

st.divider()

# ---------- 2. 내역 추가 ----------
st.header("✍️ 내역 추가")

if st.session_state.get("_clear_memo"):
    st.session_state["add_memo"] = ""
    st.session_state["_last_classified_memo"] = ""
    st.session_state["_clear_memo"] = False

add_memo = st.text_input(
    "메모 (예: 스타벅스, 택시, 월급 — 키워드가 있으면 유형·카테고리를 자동으로 분류해요)",
    key="add_memo",
)

auto_match = classify_memo(add_memo)
if add_memo != st.session_state.get("_last_classified_memo", ""):
    st.session_state["_last_classified_memo"] = add_memo
    if auto_match:
        st.session_state["add_type"] = auto_match[0]
        st.session_state["add_category"] = auto_match[1]
if auto_match:
    st.caption(f"🔎 자동 분류: {auto_match[0]} · {auto_match[1]} (아래에서 직접 바꿀 수 있어요)")

add_type = st.selectbox("유형", ["수입", "지출"], key="add_type")

if st.session_state.get("add_category") not in CATEGORIES[add_type]:
    st.session_state["add_category"] = CATEGORIES[add_type][0]

with st.form("add_form", clear_on_submit=True, border=True):
    add_category = st.selectbox("카테고리", CATEGORIES[add_type], key="add_category")
    add_date = st.date_input("날짜", value=date.today(), key="add_date")
    add_amount = st.number_input("금액", min_value=0, step=1000, key="add_amount")
    submitted = st.form_submit_button("➕ 추가", use_container_width=True)

    if submitted:
        if add_amount <= 0:
            st.error("금액은 0보다 커야 합니다.")
        else:
            new_tx = {
                "id": str(uuid.uuid4()),
                "date": add_date.isoformat(),
                "type": add_type,
                "category": add_category,
                "amount": int(add_amount),
                "memo": add_memo,
                "created_at": datetime.now().isoformat(),
            }
            st.session_state.transactions.append(new_tx)
            persist()
            st.session_state["_clear_memo"] = True
            st.success("내역이 추가되었습니다.")
            st.rerun()

st.divider()

# ---------- 3. 내역 목록 ----------
st.header("📋 내역 목록")

filter_date = st.date_input("날짜별 조회 (선택)", value=None, key="filter_date")

displayed = month_transactions
if filter_date:
    displayed = [t for t in displayed if t["date"] == filter_date.isoformat()]

displayed = sorted(displayed, key=lambda t: (t["date"], t["created_at"]), reverse=True)

if not displayed:
    if filter_date:
        st.caption("해당 날짜의 내역이 없습니다.")
    else:
        st.caption("이번 달 내역이 없습니다.")

for t in displayed:
    tx_id = t["id"]

    with st.container(border=True):
        if st.session_state.editing_id == tx_id:
            st.markdown("**✏️ 내역 수정**")
            e_type = st.selectbox(
                "유형", ["수입", "지출"], index=["수입", "지출"].index(t["type"]), key=f"edit_type_{tx_id}"
            )

            if st.session_state.get(f"edit_category_{tx_id}") not in CATEGORIES[e_type]:
                default_cat = t["category"] if t["category"] in CATEGORIES[e_type] else CATEGORIES[e_type][0]
                st.session_state[f"edit_category_{tx_id}"] = default_cat
            e_category = st.selectbox("카테고리", CATEGORIES[e_type], key=f"edit_category_{tx_id}")

            e_date = st.date_input("날짜", value=date.fromisoformat(t["date"]), key=f"edit_date_{tx_id}")
            e_amount = st.number_input(
                "금액", min_value=0, step=1000, value=int(t["amount"]), key=f"edit_amount_{tx_id}"
            )
            e_memo = st.text_input("메모", value=t.get("memo", ""), key=f"edit_memo_{tx_id}")

            col_save, col_cancel = st.columns(2)
            if col_save.button("💾 저장", key=f"save_{tx_id}", use_container_width=True):
                if e_amount <= 0:
                    st.error("금액은 0보다 커야 합니다.")
                else:
                    t["type"] = e_type
                    t["category"] = e_category
                    t["date"] = e_date.isoformat()
                    t["amount"] = int(e_amount)
                    t["memo"] = e_memo
                    persist()
                    st.session_state.editing_id = None
                    st.rerun()
            if col_cancel.button("취소", key=f"cancel_{tx_id}", use_container_width=True):
                st.session_state.editing_id = None
                st.rerun()

        else:
            icon = CATEGORY_ICONS.get(t["category"], "")
            color = TYPE_COLOR[t["type"]]
            sign = "+" if t["type"] == "수입" else "-"

            col_info, col_amt = st.columns([3, 2])
            with col_info:
                st.markdown(
                    f"{t['date']}  ·  <span style='color:{color}; font-weight:600;'>{t['type']}</span>"
                    f"  ·  {icon} {t['category']}",
                    unsafe_allow_html=True,
                )
                if t.get("memo"):
                    st.caption(t["memo"])
            with col_amt:
                st.markdown(
                    f"<div style='text-align:right; font-weight:600; color:{color};'>"
                    f"{sign}{t['amount']:,.0f}원</div>",
                    unsafe_allow_html=True,
                )

            col_edit, col_del, col_spacer = st.columns([1, 1, 3])
            if col_edit.button("수정", key=f"edit_{tx_id}", use_container_width=True):
                st.session_state.editing_id = tx_id
                st.session_state.confirm_delete_id = None
                st.rerun()
            if col_del.button("삭제", key=f"del_{tx_id}", use_container_width=True):
                st.session_state.confirm_delete_id = tx_id
                st.rerun()

            if st.session_state.confirm_delete_id == tx_id:
                st.warning(f"{t['date']} / {t['category']} / {t['amount']:,.0f}원 내역을 삭제하시겠습니까?")
                cc1, cc2 = st.columns(2)
                if cc1.button("삭제 확인", key=f"confirm_del_{tx_id}", use_container_width=True):
                    st.session_state.transactions = [
                        x for x in st.session_state.transactions if x["id"] != tx_id
                    ]
                    persist()
                    st.session_state.confirm_delete_id = None
                    st.rerun()
                if cc2.button("취소", key=f"cancel_del_{tx_id}", use_container_width=True):
                    st.session_state.confirm_delete_id = None
                    st.rerun()
