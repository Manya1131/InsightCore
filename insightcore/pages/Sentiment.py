import streamlit as st
import pandas as pd
import plotly.express as px
from db.mongo_client import db

st.set_page_config(layout="wide")
st.header("📊 Sentiment Analysis")

if "current_query" not in st.session_state:
    st.info("Run analysis from Home page first")
    st.stop()

q = st.session_state.current_query

docs = list(db["articles"].find({"query": q}).limit(200))
df = pd.DataFrame(docs)

if df.empty:
    st.warning("No sentiment data available")
    st.stop()

df["sentiment_label"] = df["sentiment"].apply(lambda s: s.get("label"))
df["sentiment_score"] = df["sentiment"].apply(lambda s: s.get("compound"))

left, right = st.columns([1, 2])

with left:
    st.plotly_chart(px.pie(df, names="sentiment_label", hole=0.45), use_container_width=True)

with right:
    df["publishedAt"] = pd.to_datetime(df["publishedAt"], errors="coerce")
    trend_df = (
        df.dropna(subset=["publishedAt"])
        .groupby(df["publishedAt"].dt.date)["sentiment_score"]
        .mean()
        .reset_index()
    )

    if len(trend_df) >= 2:
        st.plotly_chart(
            px.line(trend_df, x="publishedAt", y="sentiment_score", markers=True),
            use_container_width=True
        )
    else:
        st.plotly_chart(
            px.histogram(df, x="sentiment_score", color="sentiment_label", nbins=20),
            use_container_width=True
        )

# st.subheader("📄 Data Collected")
# st.dataframe(
#     df[["title", "source", "sentiment_label", "sentiment_score", "url"]],
#     use_container_width=True
# )
