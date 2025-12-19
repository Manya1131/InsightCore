import streamlit as st
import pandas as pd
from db.mongo_client import db

st.set_page_config(layout="wide")
st.header("📄 Data Collected")

# Safety check
if "current_query" not in st.session_state:
    st.info("Run analysis from Home page first")
    st.stop()

q = st.session_state.current_query

docs = list(db["articles"].find({"query": q}).limit(500))
df = pd.DataFrame(docs)

if df.empty:
    st.warning("No data collected yet")
    st.stop()

# Prepare columns
df["sentiment_label"] = df["sentiment"].apply(
    lambda s: s.get("label") if isinstance(s, dict) else None
)
df["sentiment_score"] = df["sentiment"].apply(
    lambda s: s.get("compound") if isinstance(s, dict) else None
)

# Sidebar filters
st.sidebar.subheader("🔎 Filters")

source_filter = st.sidebar.multiselect(
    "Source Type",
    options=df["source_type"].dropna().unique()
)

sentiment_filter = st.sidebar.multiselect(
    "Sentiment",
    options=df["sentiment_label"].dropna().unique()
)

filtered_df = df.copy()

if source_filter:
    filtered_df = filtered_df[filtered_df["source_type"].isin(source_filter)]

if sentiment_filter:
    filtered_df = filtered_df[filtered_df["sentiment_label"].isin(sentiment_filter)]

# Sorting
sort_option = st.sidebar.selectbox(
    "Sort by Sentiment Score",
    ["Highest → Lowest", "Lowest → Highest"]
)

filtered_df = filtered_df.sort_values(
    "sentiment_score",
    ascending=(sort_option == "Lowest → Highest")
)

st.caption(f"Showing **{len(filtered_df)}** records")

display_cols = [
    "title",
    "source",
    "source_type",
    "sentiment_label",
    "sentiment_score",
    "url"
]

st.dataframe(
    filtered_df[display_cols],
    use_container_width=True,
    hide_index=True
)

# Optional CSV export
st.download_button(
    "⬇️ Download CSV",
    filtered_df[display_cols].to_csv(index=False),
    file_name=f"{q}_raw_data.csv",
    mime="text/csv"
)
