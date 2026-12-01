"""Extended Seoul cafe dashboard using the verified Data 1 calculations."""
from math import ceil

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import (
    ALL_DISTRICTS, ALL_YEARS, DATA, METRICS, PREVIEW, STATUS, YEARS,
    analyze, closure_chart, district_label, load_cohort,
)

@st.cache_data(show_spinner=False, max_entries=5)
def district_comparison(cohort: pd.DataFrame, year: str) -> tuple[pd.DataFrame, float]:
    period = cohort if year == ALL_YEARS else cohort.loc[cohort["opening_year"].eq(year)]
    city = period.drop_duplicates("관리번호", keep="first")
    city_rate = 100 * city["early_closed"].mean()

    # Match the baseline district filter, which runs before ID deduplication.
    by_district = period.drop_duplicates(["district", "관리번호"], keep="first")
    ranking = by_district.groupby("district", as_index=False).agg(
        cafes=("관리번호", "size"), closures=("early_closed", "sum"),
    )
    ranking["rate"] = 100 * ranking["closures"] / ranking["cafes"]
    ranking["gap"] = ranking["rate"] - city_rate
    ranking["district_label"] = ranking["district"].map(district_label)
    return ranking.sort_values(["rate", "district_label"]), city_rate


@st.cache_data(show_spinner=False, max_entries=160)
def closure_timing(cohort: pd.DataFrame, year: str, district: str) -> pd.DataFrame:
    selected = cohort
    if year != ALL_YEARS:
        selected = selected.loc[selected["opening_year"].eq(year)]
    if district != ALL_DISTRICTS:
        selected = selected.loc[selected["district"].eq(district)]
    selected = selected.drop_duplicates("관리번호", keep="first")
    days = pd.Index(range(366), name="days")
    event_days = selected.loc[selected["early_closed"], "survival_days"].map(ceil)
    cumulative = event_days.value_counts().reindex(days, fill_value=0).cumsum().astype(int)
    return pd.DataFrame({
        "days": days,
        "closures": cumulative.to_numpy(),
        "share": 100 * cumulative.to_numpy() / len(selected) if len(selected) else float("nan"),
    })


def show_district_comparison(cohort: pd.DataFrame, year: str, district: str) -> None:
    ranking, city_rate = district_comparison(cohort, year)
    if ranking.empty:
        st.info("No district data are available for the selected opening year.")
        return

    st.caption(
        "Compares all districts for the selected opening year or years. "
        "The sidebar district is highlighted. The dashed line shows the citywide share."
    )
    min_cafes = st.number_input(
        "Minimum cafes per district", min_value=1, step=1, key="comparison_min_cafes",
    )
    ranking = ranking.loc[ranking["cafes"].ge(min_cafes)]
    if ranking.empty:
        st.info("No districts meet the minimum cafe count.")
        return

    figure = go.Figure(go.Bar(
        x=ranking["rate"],
        y=ranking["district_label"],
        orientation="h",
        marker_color=[
            "#C7673B" if key == district else "#357889" for key in ranking["district"]
        ],
        customdata=ranking[["cafes", "closures", "gap"]].to_numpy(),
        hovertemplate=(
            "%{y}<br>Closure share: %{x:.2f}%<br>Cafes: %{customdata[0]:,.0f}"
            "<br>Early closures: %{customdata[1]:,.0f}"
            "<br>Gap from citywide: %{customdata[2]:+.2f} pp<extra></extra>"
        ),
    ))
    figure.add_vline(
        x=city_rate, line_dash="dash", line_color="#607782",
        annotation_text=f"Citywide {city_rate:.2f}%", annotation_position="top right",
    )
    figure.update_layout(
        title="District Closure Shares vs. Citywide",
        xaxis_title="Closed Within 365 Days (%)", yaxis_title="District",
        height=max(365, 30 * len(ranking) + 100),
        margin=dict(l=16, r=25, t=65, b=16),
    )
    figure.update_xaxes(rangemode="tozero")
    st.plotly_chart(figure, width="stretch", config={"displaylogo": False})


def show_closure_timing(cohort: pd.DataFrame, year: str, district: str) -> None:
    st.caption(
        "The denominator is all unique cafes in the selected cohort. "
        "The curve accumulates the recorded early closures as days since opening increase."
    )
    timing = closure_timing(cohort, year, district)
    if timing["share"].isna().all():
        st.info("No cafes match the selected filters.")
        return

    day = st.slider("Days since opening", min_value=0, max_value=365, value=180)
    point = timing.iloc[day]
    st.metric(f"Closed by Day {day}", f"{point['share']:.2f}%", border=True)
    st.caption(f"{int(point['closures']):,} recorded closures by day {day}.")

    figure = go.Figure(go.Scatter(
        x=timing["days"], y=timing["share"], customdata=timing["closures"],
        mode="lines", line=dict(color="#357889", shape="hv"), fill="tozeroy",
        hovertemplate=(
            "Day %{x}<br>Cumulative share: %{y:.2f}%"
            "<br>Recorded closures: %{customdata:,}<extra></extra>"
        ),
    ))
    figure.add_scatter(
        x=[day], y=[point["share"]], mode="markers",
        marker=dict(color="#C7673B", size=10), hoverinfo="skip",
    )
    figure.update_layout(
        title="Cumulative Closure Share by Days Since Opening",
        xaxis_title="Days Since Opening", yaxis_title="Cumulative Closure Share (%)",
        height=365, showlegend=False, margin=dict(l=16, r=20, t=55, b=16),
    )
    figure.update_xaxes(range=[0, 365])
    figure.update_yaxes(range=[0, max(1, timing["share"].max() * 1.15)])
    st.plotly_chart(figure, width="stretch", config={"displaylogo": False})


def main() -> None:
    st.set_page_config(page_title="Seoul Cafe Early Closures — Extended", layout="wide")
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

    comparison_tab, timing_tab = st.tabs(["District Comparison", "Closure Timing"])
    with comparison_tab:
        show_district_comparison(cohort, year, district)
    with timing_tab:
        show_closure_timing(cohort, year, district)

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


