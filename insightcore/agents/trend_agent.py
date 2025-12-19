import re
import pandas as pd
import yake
import os
from datetime import datetime
from db.mongo_client import db
from agents.llm_client import generate_text
from collections import Counter


class TrendAgent:
    def __init__(self, collection_name="articles"):
        self.collection = db[collection_name]
        self.trend_collection = db["trends"]
        self.kw_extractor = yake.KeywordExtractor(lan="en", n=2, top=10, dedupLim=0.9)

        self.ignore_words = set([
            "https", "http", "www", "com", "news", "article", "link",
            "dot key", "blank top", "review", "sale", "advertisement"
        ])

    def _clean_text(self, text):
        text = text.lower()
        text = re.sub(r"http\S+|www\S+|href|https", "", text)
        text = re.sub(r"[^a-z\s]", " ", text)
        return text

    def _filter_keywords(self, keywords):
        return [w for w in keywords if w not in self.ignore_words and len(w) > 3]

    def _generate_trend_summary(self, keywords_list, user_query):
        """Summarize top trends using the configured LLM (GROQ)."""
        prompt = f"""
        You are an expert market analyst.
        The user is interested in trends about: **{user_query}**.

        Keywords from recent news, Reddit posts, and reviews:
        {', '.join(keywords_list)}

        Summarize the top 3–5 emerging trends related to {user_query}.
        Use short, clear bullet points.
        """
        out = generate_text(prompt)
        if out:
            return out.strip()
        return "No summary available."

    def run(self, query=None, limit=500, top_n=30):
        """
        Identify top trends for a given query.
        Works for any product/brand entered by the user.
        """
        if not query:
            print("[TrendAgent] Missing query. Skipping trend detection.")
            return pd.DataFrame()

        query_clean = query.lower().strip()
        docs = list(self.collection.find({"query": query_clean}).sort("publishedAt", -1).limit(limit))
        if not docs:
            print(f"[TrendAgent] No documents found for query '{query_clean}'.")
            return pd.DataFrame()

        # Collect all text for keyword extraction
        all_text = " ".join(
            self._clean_text((doc.get("title", "") + " " + doc.get("summary", "")).strip())
            for doc in docs if (doc.get("title") or doc.get("summary"))
        )

        # Extract and rank keywords
        keywords = [kw for kw, _ in self.kw_extractor.extract_keywords(all_text)]
        meaningful_keywords = self._filter_keywords(keywords)

        freq = Counter(meaningful_keywords)
        top_keywords = [word for word, _ in freq.most_common(top_n)]

        if not top_keywords:
            print(f"[TrendAgent] No meaningful keywords found for '{query_clean}'.")
            return pd.DataFrame()

        summary = self._generate_trend_summary(top_keywords, query_clean)

        # Store trend record for this specific query
        trend_record = {
            "query": query_clean,
            "date": datetime.utcnow(),
            "summary": summary,
            "keywords": ", ".join(top_keywords)
        }

        # Remove old trends only for this query
        self.trend_collection.delete_many({"query": query_clean})
        self.trend_collection.insert_one(trend_record)

        print(f"[TrendAgent] Trend summary generated for '{query_clean}'")
        return pd.DataFrame([trend_record])


if __name__ == "__main__":
    # Example (you can replace with any product/brand)
    agent = TrendAgent()
    user_query = input("Enter brand/product to detect trends: ").strip()
    df = agent.run(query=user_query, limit=200)
    print(df.head())
