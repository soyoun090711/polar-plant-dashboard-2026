import io
import re
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats
import streamlit as st

# 1. 페이지 기본 설정 (가장 먼저 호출)
st.set_page_config(
    page_title="극지식물 개체별 생육 차이 분석",
    page_icon="🌱",
    layout="wide"
)

# 2. 한글 폰트 깨짐 방지를 위한 기본 CSS 적용
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap');
    html, body, [class*="css"] {
        font-family: 'Noto Sans KR', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif;
    }
    </style>
    """,
    unsafe_allow_html=True
)

PLOTLY_FONT = dict(
    family="Malgun Gothic, Apple SD Gothic Neo, NanumGothic, Noto Sans CJK KR, sans-serif",
    size=13
)


# 3. CSV 파일 읽기 함수 (한글 인코딩 utf-8-sig -> cp949 자동 대응)
def load_csv_safe(uploaded_file):
    if uploaded_file is None:
        return None
    raw_bytes = uploaded_file.getvalue()
    for encoding in ["utf-8-sig", "cp949", "euc-kr", "utf-8"]:
        try:
            return pd.read_csv(io.BytesIO(raw_bytes), encoding=encoding)
        except Exception:
            continue
    st.warning(f"'{uploaded_file.name}' 파일의 인코딩을 읽을 수 없습니다. UTF-8 또는 CSV(쉼표로 분리) 형식으로 다시 저장해 주세요.")
    return None


# 4. 파일명에서 학교명 자동 추출
def extract_school_name(env_file, growth_file):
    for f in [growth_file, env_file]:
        if f is not None:
            name = f.name
            # 예: '송도고등학교_환경데이터.csv' -> '송도고등학교'
            parts = re.split(r"[_\-\s\.]", name)
            if parts and parts[0]:
                return parts[0]
    return "우리 학교"


# 5. 사이드바 UI 구성
st.sidebar.header("📁 데이터 업로드")
st.sidebar.caption("학교 환경 데이터와 생육 결과 CSV 파일을 각각 올려 주세요.")

env_file = st.sidebar.file_uploader("🌡️ 환경 데이터 CSV", type=["csv"])
growth_file = st.sidebar.file_uploader("🌱 생육 결과 데이터 CSV", type=["csv"])

env_df = load_csv_safe(env_file)
growth_df = load_csv_safe(growth_file)
school_name = extract_school_name(env_file, growth_file)

# 가설 설정 입력창
st.sidebar.divider()
st.sidebar.header("⚙️ 실험 가설 설정")
hypothesis_text = st.sidebar.text_area(
    "우리 팀의 가설 (1회차 보고서 내용)",
    value="같은 에코스마트팜에서 재배해도 개체마다 생중량 차이가 클 것이며, 잎 수가 많고 지상부 길이가 긴 개체일수록 생중량이 클 것이다.",
    height=100
)

# 생육 데이터 숫자형 컬럼 자동 인식 (개체번호/ID 계열 제외)
numeric_growth_cols = []
weight_col = None
leaf_col = None
shoot_len_col = None

if growth_df is not None:
    exclude_keywords = ["번호", "no", "id", "index", "순번", "코드"]
    for col in growth_df.columns:
        if pd.api.types.is_numeric_dtype(growth_df[col]):
            if not any(kw in str(col).lower() for kw in exclude_keywords):
                numeric_growth_cols.append(col)

    # 주요 변수 자동 매핑
    for col in numeric_growth_cols:
        if "생중량" in col or "무게" in col or "질량" in col:
            if weight_col is None:
                weight_col = col
        if "잎" in col:
            if leaf_col is None:
                leaf_col = col
        if "지상" in col and ("길이" in col or "높이" in col):
            if shoot_len_col is None:
                shoot_len_col = col

    if weight_col is None and numeric_growth_cols:
        weight_col = numeric_growth_cols[0]

selected
