# main.py
import io
import os

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots


# ─────────────────────────────────────────────
# 한글 폰트 CSS
# ─────────────────────────────────────────────
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR&display=swap');
html, body, [class*="css"] {
   font-family: 'Noto Sans KR', 'Malgun Gothic', sans-serif;
}
</style>
""",
    unsafe_allow_html=True,
)


# ─────────────────────────────────────────────
# CSV 읽기 (utf-8-sig → cp949 이중 시도)
# ─────────────────────────────────────────────
@st.cache_data
def read_csv(file):
    data = file.getvalue()
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(io.BytesIO(data), encoding=enc)
        except Exception:
            pass
    return pd.DataFrame()


# ─────────────────────────────────────────────
# 열 이름 표준화
# ─────────────────────────────────────────────
def std_cols(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    rename = {}
    for c in df.columns:
        k = c.lower().replace(" ", "")
        if k in ("time", "categories", "시간", "날짜", "datetime", "date"):
            rename[c] = "time"
        elif k in ("temperature", "온도"):
            rename[c] = "temperature"
        elif k in ("humidity", "습도"):
            rename[c] = "humidity"
        elif k == "ph":
            rename[c] = "ph"
        elif k == "ec":
            rename[c] = "ec"
        elif "생중량" in k:
            rename[c] = "생중량"
        elif "잎" in k:
            rename[c] = "잎 수"
        elif "지상부" in k and "길이" in k:
            rename[c] = "지상부 길이"
        elif "지하부" in k and "길이" in k:
            rename[c] = "지하부 길이"
        elif "지상부" in k and ("질량" in k or "무게" in k):
            rename[c] = "지상부 질량"
        elif "지하부" in k and ("질량" in k or "무게" in k):
            rename[c] = "지하부 질량"
        elif "개체" in k:
            rename[c] = "개체번호"

    df = df.rename(columns=rename)

    # 숫자 변환
    for c in df.columns:
        if c in ("time", "개체번호"):
            continue
        if not pd.api.types.is_numeric_dtype(df[c]):
            num = pd.to_numeric(
                df[c]
                .astype(str)
                .str.replace(",", "")
                .str.extract(r"(-?\d+\.?\d*)")[0],
                errors="coerce",
            )
            if num.notna().mean() >= 0.5:
                df[c] = num

    # 생중량 열이 없고 지상부+지하부 질량이 있으면 계산
    if "생중량" not in df.columns and {"지상부 질량", "지하부 질량"} <= set(df.columns):
        df["생중량"] = df["지상부 질량"] + df["지하부 질량"]

    # 시간 파싱
    if "time" in df.columns:
        t = df["time"].astype(str).str.strip()
        parsed = pd.to_datetime(t, errors="coerce", format="mixed")
        bad = parsed.isna() & t.str.match(r"^\d{8}_\d{1,2}$")
        if bad.any():
            parts = t[bad].str.split("_", expand=True)
            parsed[bad] = (
                pd.to_datetime(parts[0], format="%Y%m%d")
                + pd.to_timedelta(parts[1].astype(int), unit="h")
            )
        df["time"] = parsed

    return df


# ─────────────────────────────────────────────
# 추세선 추가
# ─────────────────────────────────────────────
def add_trendline(fig, x, y, color="red"):
    mask = x.notna() & y.notna()
    x_clean = x[mask]
    y_clean = y[mask]
    if len(x_clean) < 2:
        return
    slope, intercept = np.polyfit(x_clean, y_clean, 1)
    x_line = np.array([x_clean.min(), x_clean.max()])
    y_line = slope * x_line + intercept
    fig.add_trace(
        go.Scatter(
            x=x_line,
            y=y_line,
            mode="lines",
            line=dict(color=color, width=2, dash="dash"),
            name="추세선",
            showlegend=True,
        )
    )


# ─────────────────────────────────────────────
# 학교명 추출 (파일명에서)
# ─────────────────────────────────────────────
def extract_school_name(filename):
    if filename is None:
        return "우리 학교"
    name = os.path.basename(filename)
    name = name.replace(".csv", "")
    if "_" in name:
        parts = name.split("_")
        # 학교명은 앞 두 단어까지
        return " ".join(parts[:2]) if len(parts[0]) <= 8 else parts[0]
    return name


# ─────────────────────────────────────────────
# 환경+생육을 묶어 하나의 '실험 조건'으로 만드는 헬퍼
# ─────────────────────────────────────────────
def build_condition(env_df, growth_df, label):
    """환경 DataFrame + 생육 DataFrame을 받아 탭에서 쓸 요약 정보를 반환."""
    cond = {"label": label, "env": env_df, "growth": growth_df}
    if not env_df.empty and "time" in env_df.columns:
        cond["period"] = f"{env_df['time'].min().strftime('%Y-%m-%d')} ~ {env_df['time'].max().strftime('%Y-%m-%d')}"
    else:
        cond["period"] = "기간 정보 없음"
    if not growth_df.empty and "개체번호" in growth_df.columns:
        cond["n_ind"] = growth_df["개체번호"].nunique()
    elif not growth_df.empty:
        cond["n_ind"] = len(growth_df)
    else:
        cond["n_ind"] = 0
    return cond


# ─────────────────────────────────────────────
# 사이드바
# ─────────────────────────────────────────────
st.set_page_config(page_title="극지식물 생육 대시보드", layout="wide")

st.sidebar.title("📁 미생물 처리 전후 데이터 업로드")

st.sidebar.markdown("#### 🔬 처리 전")
env_before = st.sidebar.file_uploader("환경 CSV (처리 전)", type="csv", key="env_before")
growth_before = st.sidebar.file_uploader("생육 CSV (처리 전)", type="csv", key="growth_before")

st.sidebar.markdown("#### 🧫 처리 후")
env_after = st.sidebar.file_uploader("환경 CSV (처리 후)", type="csv", key="env_after")
growth_after = st.sidebar.file_uploader("생육 CSV (처리 후)", type="csv", key="growth_after")

st.sidebar.markdown("---")
st.sidebar.subheader("📏 생육 측정 항목 선택")
growth_metrics = st.sidebar.multiselect(
    "비교할 측정 항목",
    ["잎 수", "지상부 길이", "지하부 길이", "생중량"],
    default=["생중량"],
)

# ─────────────────────────────────────────────
# 데이터 로딩 (한 번만 읽음)
# ─────────────────────────────────────────────
env_before_df = pd.DataFrame()
growth_before_df = pd.DataFrame()
env_after_df = pd.DataFrame()
growth_after_df = pd.DataFrame()

if env_before is not None:
    with st.spinner("처리 전 환경 데이터를 읽는 중..."):
        try:
            env_before_df = read_csv(env_before)
            env_before_df = std_cols(env_before_df)
        except Exception as e:
            st.warning(f"⚠️ 처리 전 환경 데이터 읽기 오류: {e}")

if growth_before is not None:
    with st.spinner("처리 전 생육 데이터를 읽는 중..."):
        try:
            growth_before_df = read_csv(growth_before)
            growth_before_df = std_cols(growth_before_df)
        except Exception as e:
            st.warning(f"⚠️ 처리 전 생육 데이터 읽기 오류: {e}")

if env_after is not None:
    with st.spinner("처리 후 환경 데이터를 읽는 중..."):
        try:
            env_after_df = read_csv(env_after)
            env_after_df = std_cols(env_after_df)
        except Exception as e:
            st.warning(f"⚠️ 처리 후 환경 데이터 읽기 오류: {e}")

if growth_after is not None:
    with st.spinner("처리 후 생육 데이터를 읽는 중..."):
        try:
            growth_after_df = read_csv(growth_after)
            growth_after_df = std_cols(growth_after_df)
        except Exception as e:
            st.warning(f"⚠️ 처리 후 생육 데이터 읽기 오류: {e}")

# 학교명 (업로드된 파일 중 가장 앞에 있는 것에서 추출)
school_name = "우리 학교"
for f in [env_before, growth_before, env_after, growth_after]:
    if f is not None:
        school_name = extract_school_name(f.name)
        break


# ─────────────────────────────────────────────
# 조건 객체 생성
# ─────────────────────────────────────────────
cond_before = build_condition(env_before_df, growth_before_df, "처리 전")
cond_after = build_condition(env_after_df, growth_after_df, "처리 후")


# ─────────────────────────────────────────────
# 탭 구성 (4개)
# ─────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(
    ["📖 실험 개요", "🌡️ 환경 데이터", "📊 생육 결과", "⚖️ 처리 전후 비교"]
)


# =========================================================
# Tab 1: 실험 개요
# =========================================================
def render_tab1(cond):
    """하나의 조건(전 또는 후)에 대한 개요 탭 내용."""
    st.header(f"🌱 {school_name} — {cond['label']} 극지식물 생육 분석")

    st.subheader("연구 배경 및 목적")
    st.markdown(
        """
- **극지식물**은 건조한 환경에서 자라는 식물로, 같은 환경이라도 개체마다 생육 차이가 나타날 수 있습니다.
- 이 대시보드에서는 미생물 처리 **전/후**의 **환경 데이터**(온도, 습도, pH, EC 등)와 **개체별 생육 결과 데이터**(잎 수, 길이, 생중량 등)를 분석하여 생육 차이를 비교합니다.
- **개체별 생중량 차이**의 분포를 확인하고, 잎 수·지상부 길이와 생중량 사이의 관계를 상관분석으로 살펴봅니다.
- **상위 25%** 와 **하위 25%** 개체를 비교해
