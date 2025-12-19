import streamlit as st
from db.mongo_client import db

st.set_page_config(layout="wide")
st.header("🔥 Trending Topics")

if "current_query" not in st.session_state:
    st.info("Run analysis from Home page first")
    st.stop()

q = st.session_state.current_query
trend_docs = list(db["trends"].find({"query": q}))

if not trend_docs:
    st.warning("No trend data available")
    st.stop()

for doc in trend_docs:
    st.markdown(f"### 📌 Trend Insight")
    st.markdown(doc.get("summary"))
    st.divider()
