import streamlit as st
import re
from db.mongo_client import db

st.set_page_config(layout="wide")
st.header("📈 AI Strategy Insights")

if "current_query" not in st.session_state:
    st.info("Run analysis from Home page first")
    st.stop()

q = st.session_state.current_query
strategy = db["strategies"].find_one({"query": q}, sort=[("date", -1)])

if not strategy:
    st.warning("No strategy available yet")
    st.stop()

text = strategy.get("strategy_summary", "")
points = re.split(r"\n|\d+\.\s+", text)
points = [p.strip() for p in points if len(p.strip()) > 30]

for i, p in enumerate(points, start=1):
    st.markdown(f"**{i}.** {p}")
