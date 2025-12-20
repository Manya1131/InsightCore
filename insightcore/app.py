# test change
import streamlit as st
import re
import pandas as pd
import plotly.express as px

from agents.data_collector import DataCollectorAgent
from agents.sentiment_agent import SentimentAgent
from agents.trend_agent import TrendAgent
from agents.competitor_agent import CompetitorActivityAgent
from agents.strategy_agent import StrategyGeneratorAgent
from db.mongo_client import db


def is_meaningful_query(q: str) -> bool:
    """Simple heuristic to detect gibberish inputs.
    Returns False for very short or non-meaningful strings (e.g., "fsncjscn").
    """
    if not q:
        return False
    s = q.strip()
    # allowlist for known short brand names (lowercase)
    ALLOWED_SHORT_BRANDS = {"3m", "hp", "lg", "kfc", "kia", "ibm", "bmw", "axa", "pwc"}
    if s.lower() in ALLOWED_SHORT_BRANDS:
        return True
    # require some alphabetic characters
    letters = [c for c in s.lower() if c.isalpha()]
    if len(letters) < 3:
        return False
    vowels = sum(1 for c in letters if c in "aeiou")
    # too few vowels likely gibberish
    if vowels / max(1, len(letters)) < 0.2:
        return False
    # single-word very short alpha-only inputs are likely invalid (but allow longer single words)
    if len(s.split()) == 1 and len(letters) < 4:
        return False
    return True

# ---------------- CONFIG ---------------- #
st.set_page_config(
    page_title="InsightCore",
    page_icon="🚀",
    layout="wide"
)

# ---------------- STYLES ---------------- #
st.markdown("""
<style>
.stApp {
    background: radial-gradient(circle at top, #0f172a, #020617);
    color: #e5e7eb;
}
.hero {
    padding: 70px 40px;
}
.hero h1 {
    font-size: 58px;
    font-weight: 800;
}
.hero p {
    font-size: 18px;
    opacity: 0.8;
}
.card {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 18px;
    padding: 26px;
    box-shadow: 0 15px 40px rgba(0,0,0,0.45);
}
.metric h2 {
    font-size: 44px;
    margin-bottom: 0;
}
.metric p {
    opacity: 0.7;
}
.stButton > button {
    font-size: 18px;
    padding: 12px 26px;
    border-radius: 14px;
    background: linear-gradient(135deg, #6366f1, #22d3ee);
    color: black;
    font-weight: 700;
}
</style>
""", unsafe_allow_html=True)

# ---------------- SESSION ---------------- #
if "run_triggered" not in st.session_state:
    st.session_state.run_triggered = False
if "current_query" not in st.session_state:
    st.session_state.current_query = ""

# ---------------- HERO ---------------- #
left, right = st.columns([1.4, 1])

with left:
    st.markdown("""
    <div class="hero">
        <h1>🚀 InsightCore</h1>
        <p>
        AI-Powered Market Growth Intelligence Platform  
        <br>Analyze news, Reddit, sentiment, trends & competitors in seconds.
        </p>
    </div>
    """, unsafe_allow_html=True)

with right:
    st.markdown("<div class='card'>", unsafe_allow_html=True)

    st.subheader("🔍 Product / Brand / Goal")

    query = st.text_input(
        "Market query",
        placeholder="e.g. iPhone 17, Nike Shoes, Renee Perfume",
        label_visibility="collapsed"
    )

    run = st.button("🚀 Analyze Market", use_container_width=True)

    if run and query.strip():
        # Validate input to avoid running agents on gibberish
        if not is_meaningful_query(query):
            st.warning(f"No results found for '{query}'. Please enter a valid brand, product or phrase.")
            st.session_state.run_triggered = False
            st.session_state.current_query = ""
        else:
            st.session_state.current_query = query.lower()
            st.session_state.run_triggered = True

            with st.spinner("Running AI agents..."):
                DataCollectorAgent().run(query=query)
                SentimentAgent().run(query=query)
                TrendAgent().run(query=query)
                CompetitorActivityAgent().run(query=query)
                StrategyGeneratorAgent().run(query=query)

            st.success("Analysis completed 🎉")

    st.markdown("</div>", unsafe_allow_html=True)

# ---------------- METRICS ---------------- #
if st.session_state.run_triggered:
    q = st.session_state.current_query

    # 🔥 Dynamic Heading above metrics
    st.markdown(
        f"""
        <div style="margin-top:40px; margin-bottom:10px;">
            <h2 style="font-weight:700;">
                📊 Market Overview for <span style="color:#38bdf8;">“{q.title()}”</span>
            </h2>
            <p style="opacity:0.65;">
                Real-time insights generated from news, Reddit & market signals
            </p>
        </div>
        """,
        unsafe_allow_html=True
    )


    articles_count = db["articles"].count_documents({"query": q})

    trend_docs = list(db["trends"].find({"query": q}))
    trend_count = sum(
        len([p for p in re.split(r"\n|•|\d+\.|- ", d.get("summary", "")) if len(p.strip()) > 25])
        for d in trend_docs
    )

    comp_doc = db["competitor_activity"].find_one({"query": q})
    competitor_count = 0
    if comp_doc:
        competitor_count = len([
            p for p in re.split(r"\n|\*|•|\d+\.|- ", comp_doc.get("summary", ""))
            if len(p.strip()) > 25
        ])

    st.markdown("<br>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown(f"<div class='card metric'><h2>{articles_count}</h2><p>Articles Analyzed</p></div>", unsafe_allow_html=True)
    with c2:
        st.markdown(f"<div class='card metric'><h2>{trend_count}</h2><p>Trends Detected</p></div>", unsafe_allow_html=True)
    with c3:
        st.markdown(f"<div class='card metric'><h2>{competitor_count}</h2><p>Competitor Signals</p></div>", unsafe_allow_html=True)

    # ===================== AGENT OUTPUT TABS ===================== #
    st.markdown("<br>", unsafe_allow_html=True)

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Sentiment",
        "🔥 Trends",
        "🏁 Competitors",
        "📄 Data Collected",
        "📈 Strategy"
    ])

    # ---------- SENTIMENT ---------- #
    with tab1:
        docs = list(db["articles"].find({"query": q}).limit(200))
        df = pd.DataFrame(docs)

        if not df.empty and "sentiment" in df.columns:
            df["sentiment_label"] = df["sentiment"].apply(lambda s: s.get("label"))
            df["sentiment_score"] = df["sentiment"].apply(lambda s: s.get("compound"))
            df.dropna(inplace=True)

            c1, c2 = st.columns([1, 2])
            with c1:
                fig = px.pie(df, names="sentiment_label", hole=0.45)
                st.plotly_chart(fig, use_container_width=True)
            with c2:
                fig = px.histogram(df, x="sentiment_score", color="sentiment_label", nbins=20)
                st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No sentiment data available.")

    # ---------- TRENDS ---------- #
    with tab2:
        if trend_docs:
            for d in trend_docs:
                st.markdown(f"<div class='card'>{d.get('summary')}</div>", unsafe_allow_html=True)
        else:
            st.info("No trends found.")

    # ---------- COMPETITORS ---------- #
    with tab3:
        if comp_doc:
            points = re.split(r"\n|\*|•|\d+\.|- ", comp_doc.get("summary", ""))
            for p in [p for p in points if len(p.strip()) > 25]:
                st.markdown(f"- {p}")
        else:
            st.info("No competitor data.")

    # ---------- DATA ---------- #
    with tab4:
        if not df.empty:
            st.dataframe(
                df[["title", "source", "sentiment_label", "sentiment_score", "url"]],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No collected data.")

    # ---------- STRATEGY ---------- #
    with tab5:
        strategy = db["strategies"].find_one({"query": q}, sort=[("date", -1)])
        if strategy:
            points = re.split(r"\n|\d+\.\s+", strategy.get("strategy_summary", ""))
            for i, p in enumerate([p for p in points if len(p.strip()) > 30], 1):
                st.markdown(f"**{i}.** {p}")
        else:
            st.info("No strategy generated yet.")

# ---------------- VALUE PROP ---------------- #
st.markdown("<br><br>", unsafe_allow_html=True)
st.subheader("✨ Why InsightCore?")

v1, v2, v3 = st.columns(3)
with v1:
    st.markdown("<div class='card'><h3>📊 Deep Market Intelligence</h3><p>Unified insights from news & Reddit.</p></div>", unsafe_allow_html=True)
with v2:
    st.markdown("<div class='card'><h3>🧠 AI Strategy</h3><p>Actionable strategies backed by real data.</p></div>", unsafe_allow_html=True)
with v3:
    st.markdown("<div class='card'><h3>⚡ Built to Scale</h3><p>Agent-based architecture for SaaS.</p></div>", unsafe_allow_html=True)
