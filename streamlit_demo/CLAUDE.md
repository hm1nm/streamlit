# Development guidelines

- Keep this demo scoped to Project 2 Data 1. Treat the original R Shiny files and data as read-only.
- Preserve source column names, record order, and data values. Use presentation labels for English text.
- Preserve the coffee-shop filter and 2021–2024 licensing cohort. Apply the opening-year and district filters before retaining the first row per registration ID.
- Count early closures only when business status is closed, recorded survival is between 0 and 365 days inclusive, and the recorded closure date is on or before 2026-09-30. Divide by all unique cafes in the filtered cohort.
- Retain the existing metrics, chart, annual table, and first-ten-record preview. Keep the bundled input compact and resolve its path from app.py.
- Recheck the default view and district/year combinations against the source calculation after changing loading or aggregation. Cover empty results and median behavior when there are no early closures.
- Add new models or AI explanations only in separately requested work. Document their inputs and validation and preserve the baseline calculations. Potential extensions include district trend summaries, links to commercial-area indicators, and a separately evaluated decision tree.

