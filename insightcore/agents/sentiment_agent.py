import os
from datetime import datetime, timezone
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from db.mongo_client import db
from dotenv import load_dotenv
from bson.objectid import ObjectId

load_dotenv()

class SentimentAgent:
    def __init__(self, collection_name="articles", model="vader"):
        self.collection = db[collection_name]
        self.model = model
        self.analyzer = SentimentIntensityAnalyzer()

    def _text_for_doc(self, doc):
        """Combine title and summary for sentiment input."""
        parts = []
        if doc.get("title"):
            parts.append(str(doc["title"]))
        if doc.get("summary"):
            parts.append(str(doc["summary"]))
        return " — ".join(parts) if parts else doc.get("url", "")

    def label_from_compound(self, compound_score, pos_thresh=0.05, neg_thresh=-0.05):
        """Convert compound score to sentiment label."""
        if compound_score >= pos_thresh:
            return "positive"
        if compound_score <= neg_thresh:
            return "negative"
        return "neutral"

    def analyze_text(self, text: str):
        """Run sentiment analysis and return structured dict."""
        if not text:
            return None
        scores = self.analyzer.polarity_scores(text)
        label = self.label_from_compound(scores.get("compound", 0.0))
        return {
            "model": self.model,
            "label": label,
            "compound": float(scores.get("compound", 0.0)),
            "pos": float(scores.get("pos", 0.0)),
            "neu": float(scores.get("neu", 0.0)),
            "neg": float(scores.get("neg", 0.0)),
            "analyzed_at": datetime.now(timezone.utc).isoformat()
        }

    def analyze_doc(self, doc):
        text = self._text_for_doc(doc)
        if not text.strip():
            return None
        return self.analyze_text(text)

    def run(self, query=None, limit=200, force=False):
        """
        Analyze all docs belonging to a specific query.
        - query: brand/product (e.g. 'iphone 17', 'dot and key sunscreen')
        - limit: max docs per run
        - force: re-analyze even if sentiment exists
        """
        base_filter = {}
        if query:
            base_filter["query"] = query.lower().strip()
        if not force:
            base_filter["sentiment"] = {"$exists": False}

        cursor = self.collection.find(base_filter).limit(limit)
        processed, skipped = 0, 0

        for doc in cursor:
            sent = self.analyze_doc(doc)
            if not sent:
                skipped += 1
                continue
            try:
                self.collection.update_one(
                    {"_id": doc["_id"]},
                    {"$set": {"sentiment": sent}}
                )
                processed += 1
            except Exception as e:
                print("DB update error:", e)

        print(f"[SentimentAgent] Query='{query}' → Processed={processed}, Skipped={skipped}")
        return processed, skipped


if __name__ == "__main__":
    # Example (you can replace with any product/brand)
    agent = SentimentAgent()
    user_query = input("Enter brand/product to analyze: ").strip()
    agent.run(query=user_query, limit=500)
