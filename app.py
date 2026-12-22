import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "classroom_temperature.db"
OPTIONS = {"寒い": -1, "適温": 0, "暑い": 1}

st.set_page_config(page_title="教室の温度感", page_icon="🌡️", layout="centered")


def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submitted_at TEXT NOT NULL,
            feeling INTEGER NOT NULL CHECK (feeling IN (-1, 0, 1))
        )"""
    )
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
st.caption("回答は匿名で保存されます。寒い = −1、適温 = 0、暑い = +1 として集計します。")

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
st.caption("5分ごとの平均と標準偏差（帯）です。回答がない時間帯は空欄になります。グラフはページ再読み込み時に更新されます。")
chart_data = summary[["平均", "標準偏差"]].copy()
chart_data["下限"] = chart_data["平均"] - chart_data["標準偏差"]
chart_data["上限"] = chart_data["平均"] + chart_data["標準偏差"]
st.line_chart(chart_data[["平均", "下限", "上限"]], y_label="寒い ← 温度感 → 暑い", x_label="時刻")
st.caption("「平均」は各5分間の回答の平均、「標準偏差」は回答のばらつきです。標準偏差の帯は平均 ± 標準偏差を示します。")

with st.expander("5分ごとの集計を見る"):
    display = summary.rename_axis("時間").copy()
    display.index = display.index.strftime("%H:%M")
    st.dataframe(display, use_container_width=True)
    st.write(f"直近90分の回答数: {len(responses)}")

