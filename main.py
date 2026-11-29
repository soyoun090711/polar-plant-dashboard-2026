# main.py
import io
import os

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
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
# CSV 읽기 (인코딩 이중 시도)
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

    if "생중량" not in df.columns and {"지상부 질량", "지하부 질량"} <= set(df.columns):
        df["생중량"] = df["지상부 질량"] + df["지하부 질량"]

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
# 학교명 추출
# ─────────────────────────────────────────────
def extract_school_name(filename):
    if filename is None:
        return ""
    name = os.path.basename(filename)
    parts = name.replace(".csv", "").split("_")
    if len(parts) >= 2:
        return parts[0] + " " + parts[1] if len(parts[0]) <= 6 else parts[0]
    return name.replace(".csv", "")


# ─────────────────────────────────────────────
# 추세선 추가 함수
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
# 사이드바
# ─────────────────────────────────────────────
st.set_page_config(page_title="극지식물 생육 대시보드", layout="wide")

st.sidebar.title("📁 데이터 업로드")

env_file = st.sidebar.file_uploader("환경 CSV", type="csv")
growth_file = st.sidebar.file_uploader("생육 결과 CSV", type="csv")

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
env_df = pd.DataFrame()
growth_df = pd.DataFrame()

if env_file is not None:
    with st.spinner("환경 데이터를 읽는 중..."):
        try:
            env_df = read_csv(env_file)
            env_df = std_cols(env_df)
        except Exception as e:
            st.warning(f"⚠️ 환경 데이터 읽기 중 오류: {e}")

if growth_file is not None:
    with st.spinner("생육 결과 데이터를 읽는 중..."):
        try:
            growth_df = read_csv(growth_file)
            growth_df = std_cols(growth_df)
        except Exception as e:
            st.warning(f"⚠️ 생육 데이터 읽기 중 오류: {e}")

school_name = extract_school_name(
    env_file.name if env_file else (growth_file.name if growth_file else None)
)


# ─────────────────────────────────────────────
# 탭 구성
# ─────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["📖 실험 개요", "🌡️ 환경 데이터", "📊 생육 결과"])


# =========================================================
# Tab 1: 실험 개요
# =========================================================
with tab1:
    try:
        st.header(f"🌱 {school_name} 극지식물 개체별 생육 차이 분석")

        st.subheader("연구 배경 및 목적")
        st.markdown(
            """
- **극지식물**은 건조한 환경에서 자라는 식물로, 같은 환경이라도 개체마다 생육 차이가 나타날 수 있습니다.
- 이 대시보드에서는 우리 학교에서 측정한 **환경 데이터**(온도, 습도, pH, EC 등)와 **개체별 생육 결과 데이터**(잎 수, 길이, 생중량 등)를 연결하여 분석합니다.
- **개체별 생중량 차이**의 분포를 확인하고, 잎 수·지상부 길이와 생중량 사이의 관계를 상관분석으로 살펴봅니다.
- **상위 25%** 와 **하위 25%** 개체를 비교해 어떤 개체가 특히 잘 자랐는지(또는 덜 자랐는지) 확인합니다.
            """
        )

        # 데이터 요약 표
        st.subheader("데이터 요약")
        summary_rows = []

        if not env_df.empty:
            env_cols = [c for c in ["temperature", "humidity", "ph", "ec"] if c in env_df.columns]
            env_cols_str = ", ".join(env_cols) if env_cols else "없음"
            if "time" in env_df.columns:
                t_min = env_df["time"].min()
                t_max = env_df["time"].max()
                period_str = f"{t_min.strftime('%Y-%m-%d')} ~ {t_max.strftime('%Y-%m-%d')}"
            else:
                period_str = "기간 정보 없음"
            summary_rows.append(
                {
                    "구분": "환경 데이터",
                    "내용": f"측정 기간: {period_str}\n측정 항목: {env_cols_str}",
                }
            )

        if not growth_df.empty:
            if "개체번호" in growth_df.columns:
                n_individuals = growth_df["개체번호"].nunique()
            else:
                n_individuals = len(growth_df)
            growth_cols = [c for c in ["잎 수", "지상부 길이", "지하부 길이", "생중량"] if c in growth_df.columns]
            growth_cols_str = ", ".join(growth_cols) if growth_cols else "없음"
            summary_rows.append(
                {
                    "구분": "생육 결과 데이터",
                    "내용": f"총 개체 수: {n_individuals}개체\n측정 항목: {growth_cols_str}",
                }
            )

        if summary_rows:
            summary_df = pd.DataFrame(summary_rows)
            st.dataframe(summary_df, width="stretch", use_container_width=True)
        else:
            st.info("데이터가 아직 업로드되지 않았습니다. 사이드바에서 CSV 파일을 올려주세요.")

        # 주요 지표 카드 4개
        st.subheader("주요 지표")

        col1, col2, col3, col4 = st.columns(4)

        if not growth_df.empty and "개체번호" in growth_df.columns:
            n_ind = growth_df["개체번호"].nunique()
        elif not growth_df.empty:
            n_ind = len(growth_df)
        else:
            n_ind = None
        col1.metric("총 개체 수", f"{n_ind}개체" if n_ind is not None else "—")

        if not env_df.empty and "temperature" in env_df.columns:
            temp_mean = env_df["temperature"].dropna().mean()
            col2.metric("평균 온도", f"{temp_mean:.1f}°C")
        else:
            col2.metric("평균 온도", "—")

        if not env_df.empty and "humidity" in env_df.columns:
            hum_mean = env_df["humidity"].dropna().mean()
            col3.metric("평균 습도", f"{hum_mean:.1f}%")
        else:
            col3.metric("평균 습도", "—")

        if not growth_df.empty and "생중량" in growth_df.columns:
            gw_mean = growth_df["생중량"].dropna().mean()
            col4.metric("평균 생중량", f"{gw_mean:.2f}g")
        else:
            col4.metric("평균 생중량", "—")

    except Exception as e:
        st.warning(f"⚠️ 이 부분은 데이터 형식 때문에 표시하지 못했어요: {e}")


# =========================================================
# Tab 2: 환경 데이터
# =========================================================
with tab2:
    try:
        if env_df.empty:
            st.info("환경 CSV 파일을 업로드해주세요. 사이드바에서 파일을 선택하면 이 탭의 내용이 표시됩니다.")
        else:
            st.header(f"🌡️ {school_name} 환경 데이터")

            # 환경 요약 표
            st.subheader("환경 요약 (평균 · 최소 · 최대)")
            env_num_cols = [
                c for c in ["temperature", "humidity", "ph", "ec", "water_temp", "co2"]
                if c in env_df.columns
            ]
            if env_num_cols:
                env_clean = env_df[env_num_cols].dropna()
                if len(env_clean) > 0:
                    env_summary = pd.DataFrame(
                        {
                            "평균": env_clean.mean(),
                            "최소": env_clean.min(),
                            "최대": env_clean.max(),
                        }
                    ).round(2)
                    st.dataframe(env_summary, width="stretch", use_container_width=True)
                else:
                    st.info("환경 데이터에 숫자 값이 없어 요약을 표시할 수 없습니다.")
            else:
                st.info("환경 데이터에 온도, 습도, pH, EC 등의 숫자 열이 없습니다.")

            # 일별 시계열
            st.subheader("날짜별 시계열 (일별 평균)")
            if "time" in env_df.columns:
                env_df["date"] = env_df["time"].dt.date
                daily_cols = [c for c in ["temperature", "humidity", "ph", "ec"] if c in env_df.columns]
                if daily_cols:
                    daily = env_df.groupby("date")[daily_cols].mean().reset_index()
                    daily["date"] = pd.to_datetime(daily["date"])

                    n_daily_plots = len(daily_cols)
                    fig_daily = make_subplots(
                        rows=n_daily_plots,
                        cols=1,
                        shared_xaxes=True,
                        vertical_spacing=0.08,
                        subplot_titles=[
                            "온도(°C)",
                            "습도(%)",
                            "pH",
                            "EC(mS/cm)",
                        ]
                        [:n_daily_plots],
                    )

                    colors = ["#e74c3c", "#3498db", "#2ecc71", "#f39c12"]
                    for i, col_name in enumerate(daily_cols):
                        fig_daily.add_trace(
                            go.Scatter(
                                x=daily["date"],
                                y=daily[col_name],
                                mode="lines+markers",
                                name=col_name,
                                line=dict(color=colors[i % len(colors)], width=2),
                                marker=dict(size=4),
                                hovertemplate="%{x|%Y-%m-%d}<br>%{y:.2f}<extra></extra>",
                            ),
                            row=i + 1,
                            col=1,
                        )

                    fig_daily.update_layout(
                        height=200 * n_daily_plots + 50,
                        font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=40, b=40),
                    )
                    fig_daily.update_xaxes(tickformat="%m-%d", row=n_daily_plots, col=1)
                    st.plotly_chart(fig_daily, width="stretch")
                else:
                    st.info("일별 시계열을 그릴 숫자 열이 없습니다.")
            else:
                st.info("환경 데이터에 시간(time) 열이 없어 일별 시계열을 그릴 수 없습니다.")

            # 원본 테이블 + 다운로드
            with st.expander("📄 환경 데이터 원본 테이블 + CSV 다운로드"):
                st.dataframe(env_df, width="stretch", use_container_width=True)

                csv_bytes = env_df.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    label="📥 환경 데이터 CSV 다운로드",
                    data=csv_bytes,
                    file_name=f"{school_name.replace(' ', '_')}_환경데이터.csv",
                    mime="text/csv",
                )

    except Exception as e:
        st.warning(f"⚠️ 이 부분은 데이터 형식 때문에 표시하지 못했어요: {e}")


# =========================================================
# Tab 3: 생육 결과
# =========================================================
with tab3:
    try:
        if growth_df.empty:
            st.info("생육 결과 CSV 파일을 업로드해주세요. 사이드바에서 파일을 선택하면 이 탭의 내용이 표시됩니다.")
        else:
            st.header(f"📊 {school_name} 생육 결과 분석")

            with st.expander("📌 통계 용어 간단 설명"):
                st.markdown(
                    """
- **평균(Mean)**: 모든 값을 더해 개수로 나눈 값. 대표값을 파악할 때 사용.
- **표준편차(Standard Deviation)**: 값들이 평균에서 얼마나 퍼져 있는지 나타내는 값. 클수록 개체 간 차이가 큼.
- **CV(변동계수, Coefficient of Variation)**: 표준편차를 평균으로 나눈 값. 단위가 다른 데이터끼리 비교하기 좋음.
- **상관계수(Correlation Coefficient, r)**: 두 변수가 함께 움직이는 정도. -1 ~ +1 사이 값이며, 1에 가까울수록 함께 증가(또는 감소)하는 관계.
                    """
                )

            # ── 핵심 결과 카드 ──
            st.subheader("🥇 핵심 결과")

            if "생중량" in growth_df.columns:
                gw_data = growth_df["생중량"].dropna()
                if len(gw_data) >= 1:
                    gw_mean = gw_data.mean()
                    gw_max_idx = gw_data.idxmax()
                    gw_min_idx = gw_data.idxmin()

                    max_id = growth_df.loc[gw_max_idx, "개체번호"] if "개체번호" in growth_df.columns else "?"
                    min_id = growth_df.loc[gw_min_idx, "개체번호"] if "개체번호" in growth_df.columns else "?"

                    col_a, col_b, col_c = st.columns(3)
                    col_a.metric("평균 생중량", f"{gw_mean:.2f}g")
                    col_b.metric("최대 생중량 개체", f"개체 {max_id} ({gw_data.max():.2f}g)")
                    col_c.metric("최소 생중량 개체", f"개체 {min_id} ({gw_data.min():.2f}g)")
                else:
                    st.info("생중량 데이터가 비어 있어 핵심 결과를 표시할 수 없습니다.")
            else:
                st.info("생중량 열이 없어 핵심 결과를 표시할 수 없습니다.")

            # ── 개체별 생육 비교 (막대 그래프) ──
            st.subheader("개체별 생육 비교 (막대 그래프)")

            metric_map = {
                "생중량": "생중량",
                "잎 수": "잎 수",
                "지상부 길이": "지상부 길이",
                "지하부 길이": "지하부 길이",
            }
            selected_metrics = [metric_map[m] for m in growth_metrics if m in metric_map]

            if selected_metrics and "개체번호" in growth_df.columns:
                ind_ids = growth_df["개체번호"].tolist()

                for metric_label in selected_metrics:
                    if metric_label not in growth_df.columns:
                        st.info(f"{metric_label} 열이 없어 이 그래프를 표시할 수 없습니다.")
                        continue

                    vals = growth_df[metric_label].dropna()
                    if len(vals) < 1:
                        st.info(f"{metric_label} 데이터가 비어 있어 그래프를 표시할 수 없습니다.")
                        continue

                    fig_bar = go.Figure()
                    fig_bar.add_trace(
                        go.Bar(
                            x=ind_ids,
                            y=vals.values,
                            name=metric_label,
                            marker=dict(color="#2ecc71"),
                            hovertemplate="개체 %{x}<br>%{y:.2f}<extra></extra>",
                        )
                    )
                    fig_bar.update_layout(
                        title=f"개체별 {metric_label} 비교",
                        xaxis_title="개체번호",
                        yaxis_title=metric_label,
                        font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=40, b=40),
                    )
                    fig_bar.update_xaxes(tickangle=45)
                    st.plotly_chart(fig_bar, width="stretch")

            # ── 생중량 분포 (박스플롯) ──
            st.subheader("생중량 분포 (박스플롯)")
            if "생중량" in growth_df.columns:
                gw_for_box = growth_df["생중량"].dropna()
                if len(gw_for_box) >= 2:
                    fig_box = go.Figure()
                    fig_box.add_trace(
                        go.Box(
                            y=gw_for_box.values,
                            name="생중량",
                            fillcolor="#3498db",
                            line=dict(color="#2980b9"),
                            hovertemplate="생중량: %{y:.2f}g<extra></extra>",
                        )
                    )
                    fig_box.update_layout(
                        title="개체별 생중량 분포",
                        yaxis_title="생중량(g)",
                        font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=40, b=40),
                    )
                    st.plotly_chart(fig_box, width="stretch")

                    # 기본 통계
                    gw_vals = growth_df["생중량"].dropna()
                    if len(gw_vals) >= 2:
                        gw_mean = gw_vals.mean()
                        gw_std = gw_vals.std()
                        gw_cv = (gw_std / gw_mean) * 100 if gw_mean > 0 else 0

                        st.markdown(
                            f"""
**📊 생중량 기초 통계**
- 평균: **{gw_mean:.2f}g**
- 표준편차: **{gw_std:.2f}g**
  - *(표준편차: 값들이 평균에서 얼마나 퍼져 있는지 나타내는 값)*
- 변동계수(CV): **{gw_cv:.1f}%**
  - *(CV: 표준편차를 평균으로 나눈 값, 단위가 다른 데이터끼리 비교할 때 사용)*
                            """
                        )
                else:
                    st.info("생중량 데이터가 2개 미만이라 분포 그래프를 표시할 수 없습니다.")
            else:
                st.info("생중량 열이 없어 분포 그래프를 표시할 수 없습니다.")

            # ── 상관관계 분석 (산점도 + 추세선) ──
            st.subheader("상관관계 분석 (산점도 + 추세선)")

            corr_pairs = [
                ("잎 수", "생중량"),
                ("지상부 길이", "생중량"),
            ]

            for x_label, y_label in corr_pairs:
                if x_label not in growth_df.columns or y_label not in growth_df.columns:
                    st.info(f"{x_label} 또는 {y_label} 열이 없어 이 분석을 표시할 수 없습니다.")
                    continue

                subset = growth_df[[x_label, y_label]].dropna()
                if len(subset) < 2:
                    st.info(f"{x_label}과 {y_label} 데이터가 2개 미만이라 분석을 표시할 수 없습니다.")
                    continue

                x_vals = subset[x_label]
                y_vals = subset[y_label]

                fig_scatter = go.Figure()
                fig_scatter.add_trace(
                    go.Scatter(
                        x=x_vals,
                        y=y_vals,
                        mode="markers",
                        marker=dict(size=8, color="#2ecc71", opacity=0.7),
                        name="데이터",
                        hovertemplate=f"{x_label}: %{{x:.1f}}<br>{y_label}: %{{y:.2f}}<extra></extra>",
                    )
                )
                add_trendline(fig_scatter, x_vals, y_vals, color="#e74c3c")

                # 상관계수 계산
                r = np.corrcoef(x_vals, y_vals)[0, 1]

                fig_scatter.update_layout(
                    title=f"{x_label} vs {y_label}<br><sup>상관계수 r = {r:.3f}</sup>",
                    xaxis_title=x_label,
                    yaxis_title=y_label,
                    font=dict(family="Malgun Gothic, Apple SD Gothic Neo, sans-serif"),
                    margin=dict(l=40, r=20, t=60, b=40),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_scatter, width="stretch")

                direction = "강한 양의 상관" if r > 0.7 else ("약한 양의 상관" if r > 0.3 else ("강한 음의 상관" if r < -0.7 else ("약한 음의 상관" if r < -0.3 else "상관 거의 없음")))
                st.markdown(
                    f"""
**📌 {x_label} vs {y_label} 상관계수**
- 상관계수 r = **{r:.3f}**
  - *(상관계수: 두 변수가 함께 움직이는 정도, -1 ~ +1)*
- 해석: **{direction}**
  - *(r이 1에 가까우면 함께 증가, -1에 가까우면 하나는 증가하나는 감소)*
                    """
                )

            # ── 상위 25% vs 하위 25% 비교 ──
            st.subheader("생중량 상위 25% vs 하위 25% 개체 비교")
            if "생중량" in growth_df.columns:
                gw_sorted = growth_df[["개체번호", "생중량"]].dropna().sort_values("생중량", ascending=False).reset_index(drop=True)
                n = len(gw_sorted)
                if n >= 4:
                    q1_idx = int(n * 0.25)
                    q3_idx = int(n * 0.75)

                    top25 = gw_sorted.iloc[:q3_idx]
                    bottom25 = gw_sorted.iloc[-q3_idx:]

                    top_mean = top25["생중량"].mean()
                    bottom_mean = bottom25["생중량"].mean()

                    col_t1, col_t2 = st.columns(2)

                    with col_t1:
                        st.markdown("### 🔝 상위 25%")
                        st.metric("평균 생중량", f"{top_mean:.2f}g")
                        st.dataframe(
                            top25[["개체번호", "생중량"]].reset_index(drop=True)
                            .rename(columns={"index": "순위", "개체번호": "개체번호", "생중량": "생중량(g)"}),
                            width="stretch",
                            use_container_width=True,
                        )

                    with col_t2:
                        st.markdown("### 🔻 하위 25%")
                        st.metric("평균 생중량", f"{bottom_mean:.2f}g")
                        st.dataframe(
                            bottom25[["개체번호", "생중량"]].reset_index(drop=True)
                            .rename(columns={"개체번호": "개체번호", "생중량": "생중량(g)"}),
                            width="stretch",
                            use_container_width=True,
                        )

                    diff = top_mean - bottom_mean
                    st.markdown(
                        f"""
**📊 비교 요약**
- 상위 25% 평균 생중량: **{top_mean:.2f}g**
- 하위 25% 평균 생중량: **{bottom_mean:.2f}g**
- 차이: **{diff:.2f}g**
                        """
                    )
                else:
                    st.info("개체 수가 4개 미만이라 상위/하위 25% 비교를 표시할 수 없습니다.")
            else:
                st.info("생중량 열이 없어 상위/하위 25% 비교를 표시할 수 없습니다.")

            # ── 원본 테이블 + 다운로드 ──
            with st.expander("📄 생육 데이터 원본 + CSV 다운로드"):
                st.dataframe(growth_df, width="stretch", use_container_width=True)

                csv_bytes = growth_df.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    label="📥 생육 데이터 CSV 다운로드",
                    data=csv_bytes,
                    file_name=f"{school_name.replace(' ', '_')}_생육결과데이터.csv",
                    mime="text/csv",
                )

    except Exception as e:
        st.warning(f"⚠️ 이 부분은 데이터 형식 때문에 표시하지 못했어요: {e}")
