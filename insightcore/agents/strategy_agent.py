# agents/strategy_agent.py
import os
from datetime import datetime
from db.mongo_client import db
from agents.llm_client import generate_text

class StrategyGeneratorAgent:
    def __init__(self):
        self.strategy_collection = db["strategies"]

    def _generate_recommendations(self, brand, sentiment_summary, trend_summary, competitor_summary):
        prompt = f"""
        You are a market strategist AI.

        Analyze the following information for brand: **{brand}**
        - Sentiment Summary: {sentiment_summary}
        - Trend Insights: {trend_summary}
        - Competitor Highlights: {competitor_summary}

        Based on this, write 3–5 short, actionable **business strategy recommendations**.
        Each point should be concise, practical, and easy to understand.
        
        IMPORTANT: Format your response as a numbered list with each point on a NEW LINE.
        Use this format:
        1. First strategy point here
        2. Second strategy point here
        3. Third strategy point here
        
        Example:
        1. Improve engagement through positive trend alignment.
        2. Focus campaigns on emerging demand segments.
        3. Develop seasonal offerings for peak demand periods.
        """

        out = generate_text(prompt)
        if out:
            return out.strip()
        return "No strategy recommendations available."

    def run(self, query):
        query_clean = query.lower().strip()

        # Fetch latest summaries from other agents
        sentiment_docs = list(db["articles"].find({"query": query_clean}))
        trend_doc = db["trends"].find_one({"query": query_clean}, sort=[("date", -1)])
        competitor_doc = db["competitor_activity"].find_one({"query": query_clean}, sort=[("date", -1)])

        sentiment_summary = f"Total {len(sentiment_docs)} documents analyzed."
        trend_summary = trend_doc.get("summary", "No trend data available.") if trend_doc else "No trend data."
        competitor_summary = competitor_doc.get("summary", "No competitor info available.") if competitor_doc else "No competitor insights."

        # Generate recommendations
        recommendations = self._generate_recommendations(query_clean, sentiment_summary, trend_summary, competitor_summary)

        # Save in DB
        record = {
            "query": query_clean,
            "date": datetime.utcnow(),
            "strategy_summary": recommendations,
            "sources": {
                "trend_id": trend_doc.get("_id") if trend_doc else None,
                "competitor_id": competitor_doc.get("_id") if competitor_doc else None
            }
        }

        db["strategies"].delete_many({"query": query_clean})
        self.strategy_collection.insert_one(record)

        print(f"[StrategyGeneratorAgent] Recommendations generated for '{query_clean}'")
        return record
