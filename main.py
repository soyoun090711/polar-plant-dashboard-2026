import io
import re
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats
import streamlit as st

# 1. 페이지 기본 설정
st.set_page_config(
    page_title="극지식물 개체별 생육 차이 분석",
    page_icon="🌱",
    layout="wide"
)

# 2. 한글 폰트 설정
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

PLOTLY_EXPORT_FONT = dict(
    family="Malgun Gothic, Apple SD Gothic Neo, NanumGothic, Noto Sans CJK KR, sans-serif",
    size=13
)

# 3. 안전한 CSV 로드 함수
def load_csv_safe(uploaded_file):
    if uploaded_file is None:
        return None
    raw_bytes = uploaded_file.getvalue()
    for encoding in ["utf-8-sig", "cp949", "euc-kr", "utf-8"]:
        try:
            return pd.read_csv(io.BytesIO(raw_bytes), encoding=encoding)
        except Exception:
            continue
    st.warning(f"'{uploaded_file.name}' 파일의 인코딩을 읽을 수 없습니다. UTF-8 또는 CSV 형식으로 다시 저장해 주세요.")
    return None

# 4. 학교명 추출 함수
def extract_school_name(env_file, growth_file):
    for f in [growth_file, env_file]:
        if f is not None:
            name = f.name
            parts = re.split(r"[_\-\s\.]", name)
            if parts and parts[0]:
                return parts[0]
    return "우리 학교"

# 5. 사이드바 UI
st.sidebar.header("📁 데이터 업로드")
st.sidebar.caption("학교 환경 데이터와 생육 결과 CSV 파일을 각각 올려 주세요.")

env_file = st.sidebar.file_uploader("🌡️ 환경 데이터 CSV", type=["csv"])
growth_file = st.sidebar.file_uploader("🌱 생육 결과
