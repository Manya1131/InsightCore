import streamlit as st
import pandas as pd
import plotly.express as px
import re
from agents.data_collector import DataCollectorAgent
from agents.sentiment_agent import SentimentAgent
from agents.trend_agent import TrendAgent
from agents.competitor_agent import CompetitorActivityAgent
from agents.strategy_agent import StrategyGeneratorAgent
from db.mongo_client import db
import importlib, traceback

# ---------------- CONFIG ---------------- #
st.set_page_config(
    page_title="InsightCore Dashboard",
    page_icon="🚀",
    layout="wide",
)

# ---------------- UI STYLES ---------------- #
st.markdown("""
<style>
.stApp {
    background: radial-gradient(circle at top, #0f172a, #020617);
    color: #e5e7eb;
}
section[data-testid="stSidebar"] {
    background: #020617;
    border-right: 1px solid #1e293b;
}
h1, h2, h3 {
    color: #f8fafc;
}
.card {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 16px;
    padding: 20px;
    margin-bottom: 15px;
    box-shadow: 0 10px 30px rgba(0,0,0,0.35);
}
.metric {
    text-align: center;
}
.metric h2 {
    font-size: 34px;
}
.metric p {
    opacity: 0.7;
}
.section {
    margin-top: 40px;
}
.stButton>button {
    border-radius: 12px;
    font-weight: 600;
    background: linear-gradient(135deg, #6366f1, #22d3ee);
    color: black;
}
</style>
""", unsafe_allow_html=True)

# ---------------- HEADER ---------------- #
st.markdown("""
<h1>🚀 InsightCore</h1>
<h4 style="opacity:0.8;">AI-Powered Market Growth Intelligence</h4>
<p style="opacity:0.6;">News • Reddit • Sentiment • Trends • Competitors • Strategy</p>
""", unsafe_allow_html=True)

# ---------------- SESSION STATE ---------------- #
if "run_triggered" not in st.session_state:
    st.session_state.run_triggered = False
if "current_query" not in st.session_state:
    st.session_state.current_query = ""

# ---------------- SIDEBAR ---------------- #
st.sidebar.header("🔍 Market Analysis")
query = st.sidebar.text_input("Product / Brand / Goal")
run_button = st.sidebar.button("🚀 Analyze Market")
refresh_trends = st.sidebar.button("🔁 Refresh Trends")

# ---------------- RUN AGENTS ---------------- #
if run_button and query.strip():
    st.session_state.run_triggered = True
    st.session_state.current_query = query.strip().lower()

    with st.spinner("Running AI agents..."):
        DataCollectorAgent().run(query=query)
        SentimentAgent().run(query=query, limit=200)
        TrendAgent().run(query=query, limit=200)
        CompetitorActivityAgent().run(query=query, limit=200)
        StrategyGeneratorAgent().run(query=query)

elif refresh_trends and st.session_state.run_triggered:
    TrendAgent().run(query=st.session_state.current_query, limit=200)
    st.success("Trend data refreshed")

# ---------------- EMPTY STATE ---------------- #
if not st.session_state.run_triggered:
    st.info("👈 Enter a product or brand and click **Analyze Market** to begin.")
    st.stop()

q = st.session_state.current_query

# ---------------- METRIC CARDS ---------------- #
articles_count = db["articles"].count_documents({"query": q})

# 🔥 ROBUST TREND COUNT
trend_docs = list(db["trends"].find({"query": q}))
trend_count = 0
for doc in trend_docs:
    summary = doc.get("summary", "")
    items = re.split(r"\n|•|\d+\.|- ", summary)
    items = [i.strip() for i in items if len(i.strip()) > 25]
    trend_count += len(items)

# 🔥 ROBUST COMPETITOR COUNT
comp_doc = db["competitor_activity"].find_one({"query": q})
competitor_count = 0
if comp_doc:
    summary = comp_doc.get("summary", "")
    items = re.split(r"\n|\*|•|\d+\.|- ", summary)
    items = [i.strip() for i in items if len(i.strip()) > 25]
    competitor_count = len(items)

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown(f"<div class='card metric'><h2>{articles_count}</h2><p>Articles Analyzed</p></div>", unsafe_allow_html=True)
with c2:
    st.markdown(f"<div class='card metric'><h2>{trend_count}</h2><p>Trends Detected</p></div>", unsafe_allow_html=True)
with c3:
    st.markdown(f"<div class='card metric'><h2>{competitor_count}</h2><p>Competitor Signals</p></div>", unsafe_allow_html=True)

# ---------------- SENTIMENT ANALYSIS ---------------- #
st.markdown("<div class='section'></div>", unsafe_allow_html=True)
st.header("📊 Sentiment Analysis")

docs = list(db["articles"].find({"query": q}).limit(200))
df = pd.DataFrame(docs)

if not df.empty and "sentiment" in df.columns:
    df["sentiment_label"] = df["sentiment"].apply(lambda s: s.get("label") if isinstance(s, dict) else None)
    df["sentiment_score"] = df["sentiment"].apply(lambda s: s.get("compound") if isinstance(s, dict) else None)
    df.dropna(inplace=True)

    left, right = st.columns([1, 2])

    with left:
        fig_pie = px.pie(df, names="sentiment_label", hole=0.45)
        st.plotly_chart(fig_pie, use_container_width=True)

    with right:
        df["publishedAt"] = pd.to_datetime(df["publishedAt"], errors="coerce")

        # Try time-series first
        trend_df = (
            df.dropna(subset=["publishedAt"])
            .groupby(df["publishedAt"].dt.date)["sentiment_score"]
            .mean()
            .reset_index()
        )

        if len(trend_df) >= 2:
            fig = px.line(
                trend_df,
                x="publishedAt",
                y="sentiment_score",
                markers=True,
                title="📈 Average Sentiment Over Time"
            )
            st.plotly_chart(fig, use_container_width=True)

        else:
            # 🔥 FALLBACK 1: Sentiment Score Distribution
            fig = px.histogram(
                df,
                x="sentiment_score",
                color="sentiment_label",
                nbins=20,
                opacity=0.8,
                title="📊 Sentiment Score Distribution",
            )
            fig.update_layout(
                xaxis_title="Sentiment Score (Negative → Positive)",
                yaxis_title="Number of Articles",
                bargap=0.1
            )
            st.plotly_chart(fig, use_container_width=True)

            # 🔥 FALLBACK 2 (BONUS): Avg sentiment by source
            # if "source_type" in df.columns:
            #     src_df = (
            #         df.groupby("source_type")["sentiment_score"]
            #         .mean()
            #         .reset_index()
            #     )

            #     fig2 = px.bar(
            #         src_df,
            #         x="source_type",
            #         y="sentiment_score",
            #         color="source_type",
            #         title="🧠 Average Sentiment by Source"
            #     )
            #     st.plotly_chart(fig2, use_container_width=True)

# ---------------- COLLECTED DATA TABLE ---------------- #
st.markdown("<div class='section'></div>", unsafe_allow_html=True)
st.subheader("📄 Data Collected")

display_cols = ["title", "source", "source_type", "sentiment_label", "sentiment_score", "url"]
available_cols = [c for c in display_cols if c in df.columns]

st.dataframe(
    df[available_cols].sort_values("sentiment_score", ascending=False),
    use_container_width=True,
    hide_index=True
)

# ---------------- TRENDING TOPICS ---------------- #
st.markdown("<div class='section'></div>", unsafe_allow_html=True)
st.header("🔥 Trending Topics")

if trend_docs:
    for doc in trend_docs:
        st.markdown(f"<div class='card'>{doc.get('summary')}</div>", unsafe_allow_html=True)
else:
    st.info("No trend data available.")

# ---------------- COMPETITOR INTELLIGENCE ---------------- #
st.markdown("<div class='section'></div>", unsafe_allow_html=True)
st.header("🏁 Competitor Intelligence")

if comp_doc:
    st.markdown("<div class='card'>", unsafe_allow_html=True)

    summary = comp_doc.get("summary", "")
    points = re.split(r"\n|\*|•|\d+\.|- ", summary)
    points = [p.strip() for p in points if len(p.strip()) > 25]

    for p in points:
        st.markdown(f"- {p}")

    st.markdown("</div>", unsafe_allow_html=True)

    if "competitors" in comp_doc:
        st.caption("Competitors: " + ", ".join(comp_doc["competitors"]))
else:
    st.info("No competitor activity detected.")

st.markdown("<div class='section'></div>", unsafe_allow_html=True)
st.header("📈 AI Strategy Insights")

strategy = db["strategies"].find_one({"query": q}, sort=[("date", -1)])

if strategy:
    st.markdown("<div class='card'>", unsafe_allow_html=True)

    strategy_text = strategy.get("strategy_summary", "")

    # 🔥 Robust split: handles numbered lists, paragraphs, newlines
    points = re.split(r"\n|\d+\.\s+", strategy_text)
    points = [p.strip() for p in points if len(p.strip()) > 30]

    # Render nicely formatted numbered list
    for i, point in enumerate(points, start=1):
        st.markdown(f"**{i}.** {point}")

    st.markdown("</div>", unsafe_allow_html=True)

else:
    st.info("No strategy available yet.")

# ---------------- REPORT ---------------- #
st.markdown("<div class='section'></div>", unsafe_allow_html=True)
st.header("📄 Market Report")

if st.button("📥 Generate PDF Report"):
    try:
        import agents.report_generator as rg
        importlib.reload(rg)
        path = rg.ReportGeneratorAgent().generate_report(q)
        with open(path, "rb") as f:
            st.download_button(
                "⬇️ Download Report",
                f,
                file_name=f"{q}_Market_Report.pdf",
                mime="application/pdf"
            )
    except Exception as e:
        st.error(str(e))
        st.text(traceback.format_exc())
