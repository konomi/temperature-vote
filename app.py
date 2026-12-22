import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "classroom_temperature.db"
OPTIONS = {"Very cold": -2, "Cold": -1, "Comfortable": 0, "Warm": 1, "Very warm": 2}
GRID = range(1, 5)

st.set_page_config(page_title="Classroom Temperature", page_icon="🌡️", layout="centered")


def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submitted_at TEXT NOT NULL,
            feeling INTEGER NOT NULL CHECK (feeling IN (-2, -1, 0, 1, 2)),
            seat_row INTEGER,
            seat_col INTEGER
        )"""
    )
    # Upgrade databases created with the former three-choice constraint.
    schema = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'responses'"
    ).fetchone()[0]
    columns = {row[1] for row in conn.execute("PRAGMA table_info(responses)")}
    if "-2" not in schema:
        conn.execute(
            """CREATE TABLE responses_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                submitted_at TEXT NOT NULL,
                feeling INTEGER NOT NULL CHECK (feeling IN (-2, -1, 0, 1, 2)),
                seat_row INTEGER,
                seat_col INTEGER
            )"""
        )
        conn.execute("INSERT INTO responses_new (id, submitted_at, feeling) SELECT id, submitted_at, feeling FROM responses")
        conn.execute("DROP TABLE responses")
        conn.execute("ALTER TABLE responses_new RENAME TO responses")
    else:
        if "seat_row" not in columns:
            conn.execute("ALTER TABLE responses ADD COLUMN seat_row INTEGER")
        if "seat_col" not in columns:
            conn.execute("ALTER TABLE responses ADD COLUMN seat_col INTEGER")
    return conn


def add_response(feeling: int, seat_row: int, seat_col: int) -> None:
    with connect_db() as conn:
        conn.execute(
            "INSERT INTO responses (submitted_at, feeling, seat_row, seat_col) VALUES (?, ?, ?, ?)",
            (datetime.now().astimezone().isoformat(timespec="seconds"), feeling, seat_row, seat_col),
        )


def submit_response() -> None:
    choice = st.session_state.get("temperature_choice")
    seat_row = st.session_state.get("seat_row")
    seat_col = st.session_state.get("seat_col")
    if choice is None or seat_row is None or seat_col is None:
        return
    add_response(OPTIONS[choice], seat_row, seat_col)
    st.session_state["temperature_choice"] = None
    st.session_state["seat_row"] = None
    st.session_state["seat_col"] = None
    st.session_state["response_saved"] = True


def load_recent(window_start: datetime) -> pd.DataFrame:
    with connect_db() as conn:
        rows = conn.execute(
            "SELECT submitted_at, feeling FROM responses WHERE submitted_at >= ? ORDER BY submitted_at",
            (window_start.isoformat(timespec="seconds"),),
        ).fetchall()
    frame = pd.DataFrame(rows, columns=["submitted_at", "feeling"])
    if not frame.empty:
        frame["submitted_at"] = pd.to_datetime(frame["submitted_at"], utc=True).dt.tz_convert(datetime.now().astimezone().tzinfo)
    return frame


def make_summary(frame: pd.DataFrame, now: datetime) -> pd.DataFrame:
    # Bins are aligned to the local clock (e.g. 10:00–10:05) and include the current partial bin.
    end = now.replace(second=0, microsecond=0)
    remainder = end.minute % 5
    if remainder or now.second or now.microsecond:
        end += timedelta(minutes=(5 - remainder) % 5 or 5)
    start = end - timedelta(minutes=90)
    bins = pd.date_range(start=start, end=end, freq="5min")
    summary = pd.DataFrame(index=bins[:-1])
    if frame.empty:
        summary["回答数"] = 0
        summary["平均"] = float("nan")
        summary["標準偏差"] = float("nan")
        return summary
    local = frame.set_index("submitted_at").sort_index()
    grouped = local["feeling"].resample("5min", origin="start_day", closed="left", label="left")
    summary["回答数"] = grouped.count().reindex(summary.index, fill_value=0)
    summary["平均"] = grouped.mean().reindex(summary.index)
    # Population standard deviation describes all responses collected in that time bin.
    summary["標準偏差"] = grouped.std(ddof=0).reindex(summary.index)
    return summary


st.title("🌡️ Classroom Temperature")
st.write("How does the classroom feel to you right now? Share your response whenever you notice a change.")
st.caption("Responses are anonymous. Ratings are recorded from Very cold = −2 to Very warm = +2.")
if st.session_state.pop("response_saved", False):
    st.success("Response recorded. Thank you!")

choice = st.radio("How does the classroom feel?", list(OPTIONS), horizontal=True, index=None, key="temperature_choice")
st.markdown("**Your seat** (Row 1, Column 1 is the front-left corner.)")
seat_row = st.radio("Front to back", GRID, horizontal=True, format_func=lambda n: f"Row {n}", key="seat_row", index=None)
seat_col = st.radio("Left to right", GRID, horizontal=True, format_func=lambda n: f"Column {n}", key="seat_col", index=None)
seat_cells = "".join(
    f'<div style="border:1px solid #8aa0b5;border-radius:6px;padding:10px 4px;text-align:center;'
    f'background:{"#1769aa" if row == seat_row and col == seat_col else "#f2f6fa"};'
    f'color:{"white" if row == seat_row and col == seat_col else "#222"};font-weight:{"700" if row == seat_row and col == seat_col else "400"}">'
    f'R{row} · C{col}{" ✓" if row == seat_row and col == seat_col else ""}</div>'
    for row in GRID for col in GRID
)
st.markdown(
    '<div style="max-width:520px;margin:0 auto 8px">'
    '<div style="text-align:center;font-weight:700;background:#d9e2ec;border:1px solid #9aaaba;'
    'border-radius:6px;padding:7px;margin:0 18% 8px">LECTERN · FRONT</div>'
    f'<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;'
    f'border:2px solid #687b8b;border-radius:8px;padding:8px">{seat_cells}</div>'
    '<div style="text-align:center;color:#52616b;font-size:0.85em;margin-top:5px">'
    'Front of classroom ↑</div></div>',
    unsafe_allow_html=True,
)
if seat_row is not None and seat_col is not None:
    st.caption(f"Selected seat: Row {seat_row}, Column {seat_col}")
else:
    st.caption("Select a row and column to highlight your seat in the classroom diagram.")
can_submit = choice is not None and seat_row is not None and seat_col is not None
st.button("Submit response", type="primary", disabled=not can_submit, on_click=submit_response)

now = datetime.now().astimezone()
window_start = now - timedelta(minutes=90)
responses = load_recent(window_start)
summary = make_summary(responses, now)

st.subheader("Temperature trend over the last 90 minutes")
st.caption("Shows the 5-minute average and response variability. The line has gaps when there are no responses.")
chart_data = summary.reset_index(names="時刻")
chart_data["下限"] = (chart_data["平均"] - chart_data["標準偏差"]).clip(-2, 2)
chart_data["上限"] = (chart_data["平均"] + chart_data["標準偏差"]).clip(-2, 2)
chart_spec = {
    "height": 340,
    "width": "container",
    "encoding": {
        "x": {"field": "時刻", "type": "temporal", "title": "Time",
              "axis": {"format": "%H:%M", "tickCount": 10, "labelAngle": 0}},
    },
    "layer": [
        {"mark": {"type": "area", "color": "#6baed6", "opacity": 0.25},
         "encoding": {"y": {"field": "下限", "type": "quantitative", "title": "Temperature feeling",
                             "scale": {"domain": [-2, 2]},
                             "axis": {"values": [-2, -1, 0, 1, 2], "labelExpr": "datum.value === -2 ? 'Very cold' : datum.value === -1 ? 'Cold' : datum.value === 0 ? 'Comfortable' : datum.value === 1 ? 'Warm' : 'Very warm'"}},
                      "y2": {"field": "上限"}}},
        {"mark": {"type": "rule", "color": "#777", "strokeDash": [4, 4], "opacity": 0.65},
         "encoding": {"y": {"datum": 0}}},
        {"mark": {"type": "line", "color": "#1769aa", "strokeWidth": 3, "point": {"filled": True, "size": 55}},
         "encoding": {"y": {"field": "平均", "type": "quantitative", "scale": {"domain": [-2, 2]}},
                      "tooltip": [{"field": "時刻", "type": "temporal", "title": "Time", "format": "%H:%M"},
                                  {"field": "平均", "type": "quantitative", "title": "Average", "format": ".2f"},
                                  {"field": "標準偏差", "type": "quantitative", "title": "Standard deviation", "format": ".2f"},
                                  {"field": "回答数", "type": "quantitative", "title": "Responses", "format": ".0f"}]}}
    ],
}
st.vega_lite_chart(chart_data, chart_spec, use_container_width=True)
st.caption("The blue line shows the average for each 5-minute interval. The shaded band shows average ± standard deviation. Hover over a point to see the response count.")

with st.expander("View 5-minute summary"):
    display = summary.rename(columns={"回答数": "Responses", "平均": "Average", "標準偏差": "Standard deviation"}).rename_axis("Time").copy()
    display.index = display.index.strftime("%H:%M")
    st.dataframe(display, use_container_width=True)
    st.write(f"Responses in the last 90 minutes: {len(responses)}")

st.subheader("Seat temperature map (last 30 minutes)")
st.caption("Each cell shows the average rating for that seat. The front of the classroom is at the top; the left side is on the left.")
heatmap_start = now - timedelta(minutes=30)
with connect_db() as conn:
    seat_rows = conn.execute(
        """SELECT seat_row, seat_col, AVG(feeling), COUNT(*)
           FROM responses
           WHERE submitted_at >= ? AND seat_row BETWEEN 1 AND 4 AND seat_col BETWEEN 1 AND 4
           GROUP BY seat_row, seat_col""",
        (heatmap_start.isoformat(timespec="seconds"),),
    ).fetchall()
seat_summary = {(row, col): (average, count) for row, col, average, count in seat_rows}
heatmap = pd.DataFrame([
    {"Row": row, "Column": col,
     "Average": seat_summary.get((row, col), (None, 0))[0],
     "Responses": seat_summary.get((row, col), (None, 0))[1],
     "Display": f"{seat_summary[(row, col)][0]:.1f}" if (row, col) in seat_summary else "No responses"}
    for row in GRID for col in GRID
])
heatmap = pd.concat([
    heatmap,
    pd.DataFrame([
        {"Row": "LECTERN", "Column": col, "Average": None, "Responses": 0,
         "Display": "LECTERN · FRONT" if col == 2 else ""}
        for col in GRID
    ]),
], ignore_index=True)
heatmap_spec = {
    "height": 360,
    "width": "container",
    "encoding": {
        "x": {"field": "Column", "type": "ordinal", "sort": [1, 2, 3, 4], "title": "Left to right",
              "axis": {"labelExpr": "'Column ' + datum.label", "labelAngle": 0}},
        "y": {"field": "Row", "type": "ordinal", "sort": [4, 3, 2, 1, "LECTERN"], "title": "Front to back",
              "axis": {"labelExpr": "datum.label === 'LECTERN' ? '' : 'Row ' + datum.label"}},
    },
    "layer": [
        {"mark": {"type": "rect", "stroke": "white", "strokeWidth": 3, "cornerRadius": 5},
         "encoding": {"color": {"condition": {"test": "datum.Row === 'LECTERN'", "value": "#d9e2ec"},
                                 "field": "Average", "type": "quantitative",
                                 "scale": {"domain": [-2, 2], "scheme": "redblue", "reverse": True},
                                 "legend": {"title": "Colder ← Average → Warmer", "orient": "bottom"}},
                      "tooltip": [{"field": "Row", "title": "Row", "type": "ordinal"},
                                  {"field": "Column", "title": "Column", "type": "ordinal"},
                                  {"field": "Average", "title": "Average", "type": "quantitative", "format": ".2f"},
                                  {"field": "Responses", "title": "Responses", "type": "quantitative"}]}},
        {"mark": {"type": "text", "fontSize": 15, "fontWeight": "bold", "color": "#222"},
         "encoding": {"text": {"field": "Display", "type": "nominal"}}},
    ],
}
st.vega_lite_chart(heatmap, heatmap_spec, use_container_width=True)

