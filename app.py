import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "classroom_temperature.db"
OPTIONS = {"とても寒い": -2, "寒い": -1, "適温": 0, "暑い": 1, "とても暑い": 2}

st.set_page_config(page_title="教室の温度感", page_icon="🌡️", layout="centered")


def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submitted_at TEXT NOT NULL,
            feeling INTEGER NOT NULL CHECK (feeling IN (-2, -1, 0, 1, 2))
        )"""
    )
    # Upgrade databases created with the former three-choice constraint.
    schema = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'responses'"
    ).fetchone()[0]
    if "-2" not in schema:
        conn.execute(
            """CREATE TABLE responses_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                submitted_at TEXT NOT NULL,
                feeling INTEGER NOT NULL CHECK (feeling IN (-2, -1, 0, 1, 2))
            )"""
        )
        conn.execute("INSERT INTO responses_new (id, submitted_at, feeling) SELECT id, submitted_at, feeling FROM responses")
        conn.execute("DROP TABLE responses")
        conn.execute("ALTER TABLE responses_new RENAME TO responses")
    return conn


def add_response(feeling: int) -> None:
    with connect_db() as conn:
        conn.execute(
            "INSERT INTO responses (submitted_at, feeling) VALUES (?, ?)",
            (datetime.now().astimezone().isoformat(timespec="seconds"), feeling),
        )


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


st.title("🌡️ 教室の温度感")
st.write("いまの教室は、あなたにとってどんな温度ですか？気づいたときに回答してください。")
st.caption("回答は匿名で保存されます。とても寒い = −2、寒い = −1、適温 = 0、暑い = +1、とても暑い = +2 として集計します。")

with st.form("temperature_response", clear_on_submit=True):
    choice = st.radio("教室の温度感", list(OPTIONS), horizontal=True)
    submitted = st.form_submit_button("回答する", type="primary")

if submitted:
    add_response(OPTIONS[choice])
    st.success("回答を記録しました。ありがとうございます！")

now = datetime.now().astimezone()
window_start = now - timedelta(minutes=90)
responses = load_recent(window_start)
summary = make_summary(responses, now)

st.subheader("直近90分の推移")
st.caption("5分ごとの平均と回答のばらつきを表示します。回答がない時間帯は線が途切れます。")
chart_data = summary.reset_index(names="時刻")
chart_data["下限"] = (chart_data["平均"] - chart_data["標準偏差"]).clip(-2, 2)
chart_data["上限"] = (chart_data["平均"] + chart_data["標準偏差"]).clip(-2, 2)
chart_spec = {
    "height": 340,
    "width": "container",
    "encoding": {
        "x": {"field": "時刻", "type": "temporal", "title": "時刻",
              "axis": {"format": "%H:%M", "tickCount": 10, "labelAngle": 0}},
    },
    "layer": [
        {"mark": {"type": "area", "color": "#6baed6", "opacity": 0.25},
         "encoding": {"y": {"field": "下限", "type": "quantitative", "title": "温度感",
                             "scale": {"domain": [-2, 2]},
                             "axis": {"values": [-2, -1, 0, 1, 2], "labelExpr": "datum.value === -2 ? 'とても寒い' : datum.value === -1 ? '寒い' : datum.value === 0 ? '適温' : datum.value === 1 ? '暑い' : 'とても暑い'"}},
                      "y2": {"field": "上限"}}},
        {"mark": {"type": "rule", "color": "#777", "strokeDash": [4, 4], "opacity": 0.65},
         "encoding": {"y": {"datum": 0}}},
        {"mark": {"type": "line", "color": "#1769aa", "strokeWidth": 3, "point": {"filled": True, "size": 55}},
         "encoding": {"y": {"field": "平均", "type": "quantitative", "scale": {"domain": [-2, 2]}},
                      "tooltip": [{"field": "時刻", "type": "temporal", "title": "時刻", "format": "%H:%M"},
                                  {"field": "平均", "type": "quantitative", "title": "平均", "format": ".2f"},
                                  {"field": "標準偏差", "type": "quantitative", "title": "標準偏差", "format": ".2f"},
                                  {"field": "回答数", "type": "quantitative", "title": "回答数", "format": ".0f"}]}}
    ],
}
st.vega_lite_chart(chart_data, chart_spec, use_container_width=True)
st.caption("青い線は各5分間の平均、薄い帯は平均 ± 標準偏差です。点にカーソルを合わせると回答数も確認できます。")

with st.expander("5分ごとの集計を見る"):
    display = summary.rename_axis("時間").copy()
    display.index = display.index.strftime("%H:%M")
    st.dataframe(display, use_container_width=True)
    st.write(f"直近90分の回答数: {len(responses)}")

