import streamlit as st
import re
from db.mongo_client import db

st.set_page_config(layout="wide")
st.header("🏁 Competitor Intelligence")

if "current_query" not in st.session_state:
    st.info("Run analysis from Home page first")
    st.stop()

q = st.session_state.current_query
doc = db["competitor_activity"].find_one({"query": q})

if not doc:
    st.warning("No competitor activity found")
    st.stop()

points = re.split(r"\n|\*|•|\d+\.|- ", doc.get("summary", ""))
points = [p.strip() for p in points if len(p.strip()) > 25]

for p in points:
    st.markdown(f"- {p}")

if "competitors" in doc:
    st.caption("Competitors: " + ", ".join(doc["competitors"]))
