"""Streamlit port of Project 2's Data 1 tab."""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DATA = Path(__file__).resolve().parent / "data" / "인허가데이터.csv.gz"
YEARS = ("2021", "2022", "2023", "2024")
ALL_YEARS = "All years"
ALL_DISTRICTS = "All districts"
DISTRICTS = dict(zip(
    "강남구 강동구 강북구 강서구 관악구 광진구 구로구 금천구 노원구 도봉구 동대문구 동작구 마포구 서대문구 서초구 성동구 성북구 송파구 양천구 영등포구 용산구 은평구 종로구 중구 중랑구".split(),
    "Gangnam Gangdong Gangbuk Gangseo Gwanak Gwangjin Guro Geumcheon Nowon Dobong Dongdaemun Dongjak Mapo Seodaemun Seocho Seongdong Seongbuk Songpa Yangcheon Yeongdeungpo Yongsan Eunpyeong Jongno Jung Jungnang".split(),
    strict=True,
))
PREVIEW = {
    "관리번호": "Registration ID",
    "인허가일자": "License Date",
    "영업상태명": "Business Status",
    "폐업일자": "Closure Date",
}
METRICS = {
    "opened_cafes": "Unique Cafes",
    "closed_within_365": "Closed Within 365 Days",
    "closure_share_pct": "Closure Share (%)",
    "median_days": "Median Days to Early Closure",
}
STATUS = {"폐업": "Closed", "영업/정상": "Operating", "영업": "Operating"}


@st.cache_data(show_spinner=False)
def load_cohort(path: str, modified_ns: int) -> pd.DataFrame:
    cohort = pd.read_csv(
        path, dtype="string", keep_default_na=False, na_values=["NA"], encoding="utf-8"
    )
    opened = pd.to_datetime(cohort["인허가일자"].str.strip(), format="%Y-%m-%d", errors="coerce")
    cohort = cohort.loc[
        cohort["업태구분명"].eq("커피숍") & opened.between("2021-01-01", "2024-12-31")
    ].copy()
    cohort["opening_year"] = cohort["인허가일자"].str.strip().str[:4]
    cohort["district"] = cohort["지번주소"].str.replace(r"^서울특별시 ([^ ]+) .*", r"\1", regex=True)
    days = pd.to_numeric(cohort["생존기간"], errors="coerce")
    closed = pd.to_datetime(cohort["폐업일자"].str.strip(), format="%Y-%m-%d", errors="coerce")
    cohort["survival_days"] = days
    cohort["early_closed"] = (
        cohort["영업상태명"].eq("폐업")
        & days.between(0, 365)
        & closed.le(pd.Timestamp("2026-09-30"))
    ).fillna(False)
    return cohort


@st.cache_data(show_spinner=False, max_entries=160)
def analyze(cohort: pd.DataFrame, year: str, district: str):
    selected = cohort
    if year != ALL_YEARS:
        selected = selected.loc[selected["opening_year"].eq(year)]
    if district != ALL_DISTRICTS:
        selected = selected.loc[selected["district"].eq(district)]
    selected = selected.drop_duplicates("관리번호", keep="first")
    count = len(selected)
    early = selected.loc[selected["early_closed"], "survival_days"]
    summary = {
        "opened_cafes": count,
        "closed_within_365": len(early),
        "closure_share_pct": round(100 * len(early) / count, 2) if count else None,
        "median_days": float(early.median()) if len(early) else None,
    }
    yearly = selected.groupby("opening_year", sort=True, as_index=False).agg(
        opened_cafes=("관리번호", "size"),
        closed_within_365=("early_closed", "sum"),
    )
    yearly["closed_within_365"] = yearly["closed_within_365"].astype(int)
    yearly["closure_share_pct"] = (
        100 * yearly["closed_within_365"] / yearly["opened_cafes"]
    ).round(2)
    return summary, yearly, selected[list(PREVIEW)].head(10)


def district_label(district: str) -> str:
    return f"{DISTRICTS[district]}-gu" if district in DISTRICTS else district


def closure_chart(yearly: pd.DataFrame):
    labels = {"opening_year": "Opening Year", **METRICS}
    labels["closure_share_pct"] = "Closed Within 365 Days (%)"
    figure = px.bar(
        yearly, x="opening_year", y="closure_share_pct",
        labels=labels, title="One-Year Closure Share by Opening Year",
        text=yearly["closure_share_pct"].map(lambda value: f"{value:.2f}%"),
        hover_data={"opened_cafes": True, "closed_within_365": True, "closure_share_pct": ":.2f"},
    )
    figure.update_traces(marker_color="#357889", width=0.6, textposition="outside", cliponaxis=False)
    figure.update_xaxes(type="category", categoryorder="array", categoryarray=list(YEARS),
                       range=[-0.5, 3.5], tickmode="array", tickvals=list(YEARS))
    # Invisible points reserve every cohort year when only one bar is present.
    figure.add_scatter(x=list(YEARS), y=[0] * len(YEARS), mode="markers",
                       marker_opacity=0, hoverinfo="skip", showlegend=False)
    figure.update_yaxes(range=[0, max(1, yearly["closure_share_pct"].max() * 1.25)])
    figure.update_layout(height=365, margin=dict(l=16, r=20, t=55, b=16), showlegend=False)
    return figure


def main() -> None:
    st.set_page_config(page_title="Seoul Cafe Early Closures", layout="wide")
    st.title("Seoul Cafe Early Closure Analysis")
    st.caption("How does the share of cafes closing within 365 days vary by opening year and district?")
    try:
        cohort = load_cohort(str(DATA), DATA.stat().st_mtime_ns)
    except (OSError, ValueError, KeyError) as error:
        st.error("The cafe dataset could not be loaded. Check the data folder and input schema.")
        with st.expander("Error details"):
            st.code(str(error))
        st.stop()

    with st.sidebar:
        st.header("Filters")
        year = st.selectbox("Opening Year", (ALL_YEARS, *YEARS))
        districts = cohort["district"].dropna().unique().tolist()
        district = st.selectbox("District", [ALL_DISTRICTS, *sorted(districts, key=district_label)],
                                format_func=district_label)
        st.caption("Opening cohorts from 2021 to 2024. Closure records through September 30, 2026.")

    st.caption(f"Opening year · {year}  |  District · {district_label(district)}")
    summary, yearly, preview = analyze(cohort, year, district)
    rate = summary["closure_share_pct"]
    median = summary["median_days"]
    values = [
        f"{summary['opened_cafes']:,}",
        f"{summary['closed_within_365']:,}",
        "Unavailable" if rate is None else f"{rate:.2f}%",
        "Unavailable" if median is None else f"{median:g} days",
    ]
    for column, label, value in zip(st.columns(4), METRICS.values(), values, strict=True):
        column.metric(label, value, border=True)

    if yearly.empty:
        st.info("No cafes match the selected filters. Choose another year or district.")
    else:
        st.plotly_chart(closure_chart(yearly), width="stretch", config={"displaylogo": False})
        st.subheader("Yearly Summary")
        st.dataframe(
            yearly, hide_index=True, width="stretch",
            column_config={
                "opening_year": "Opening Year",
                "opened_cafes": METRICS["opened_cafes"],
                "closed_within_365": METRICS["closed_within_365"],
                "closure_share_pct": st.column_config.NumberColumn(
                    METRICS["closure_share_pct"], format="%.2f"
                ),
            },
        )
        st.subheader("Cafe Data")
        st.caption("First 10 records in source order")
        preview = preview.assign(**{"영업상태명": preview["영업상태명"].replace(STATUS)})
        st.dataframe(preview, hide_index=True, width="stretch", column_config=PREVIEW)

    with st.expander("How the closure share is calculated"):
        st.write(
            "The denominator is the number of unique cafes licensed in the selected opening cohort. "
            "The numerator counts cafes marked closed with a recorded survival period of 0 to 365 days "
            "and a closure date on or before September 30, 2026. The median uses the same early closures."
        )
    with st.expander("Why district trends matter"):
        st.write(
            "The original analysis found that districts followed different paths even when their closure "
            "shares were similar. Patterns included steady increases, declines after 2021, peaks in 2022 "
            "or 2023, sharp increases in 2024, and irregular fluctuations. Future comparisons could "
            "examine changes in cafe density and estimated sales alongside these trends."
        )


if __name__ == "__main__":
    main()

