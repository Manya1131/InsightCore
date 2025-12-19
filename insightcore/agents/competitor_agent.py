import os
from datetime import datetime
from db.mongo_client import db
from agents.llm_client import generate_text


class CompetitorActivityAgent:
    def __init__(self, collection_name="articles"):
        self.collection = db[collection_name]
        self.activity_collection = db["competitor_activity"]

        # ✅ Expanded keyword list to detect broader context (reviews, comparisons, marketing)
        self.keywords = [
            "launch", "introduces", "release", "unveils", "announces",
            "price cut", "discount", "deal", "merger", "partnership",
            "expansion", "funding", "investment", "acquisition",
            "campaign", "new product", "collaboration", "CEO", "executive change",
            "review", "comparison", "vs", "trending", "bestseller",
            "popular", "customers", "market", "growth", "promotion"
        ]

    def _is_competitor_related(self, text):
        """Keyword relevance filter (checks for any market-related action or mention)."""
        text = text.lower()
        return any(k in text for k in self.keywords)

    def _summarize_activities(self, docs, query):
        """Summarize competitor activities concisely using the configured LLM (GROQ)."""
        competitors = sorted({d.get("competitor", "") for d in docs if d.get("competitor")})
        combined_text = "\n".join(
            f"- {d.get('title', '')}: {d.get('summary', '')}" for d in docs
        )

        # ✅ Short, to-the-point version of the prompt
        prompt = f"""
        You are a market intelligence analyst.

        The user is analyzing **{query}**.
        Competitors: {', '.join(competitors)}.

        From the following competitor-related articles:
        {combined_text}

        Write **only 3–5 short bullet points** (each ≤ 25 words) summarizing 
        the main competitor moves or insights — such as launches, campaigns, 
        product changes, or market reactions. 
        Do not write long explanations or section headers. Keep it concise, professional, and easy to read.
        """

        out = generate_text(prompt)
        if out:
            return out.strip()
        return "No competitor summary available."


    def run(self, query, limit=200):
        """Main runner for competitor activity detection."""
        query_clean = query.lower().strip()

        # ✅ Only fetch competitor-tagged documents
        docs = list(
            self.collection.find({
                "query": query_clean,
                "competitor": {"$exists": True}
            }).sort("publishedAt", -1).limit(limit)
        )

        if not docs:
            print(f"[CompetitorActivityAgent] No competitor data found for '{query_clean}'.")
            return None

        # ✅ Filter competitor-related articles by keywords
        relevant_docs = [
            d for d in docs if self._is_competitor_related(
                (d.get("title", "") + " " + d.get("summary", ""))
            )
        ]

        # If still no matches, fall back to all competitor docs so the LLM can analyze them
        if not relevant_docs:
            print(f"[CompetitorActivityAgent] No direct competitor actions found for '{query_clean}', using all competitor docs instead.")
            relevant_docs = docs

        # ✅ Generate summary and extract competitor list
        summary = self._summarize_activities(relevant_docs, query_clean)
        competitors = sorted({d.get("competitor", "") for d in relevant_docs if d.get("competitor")})

        record = {
            "query": query_clean,
            "date": datetime.utcnow(),
            "summary": summary,
            "matched_articles": len(relevant_docs),
            "competitors": competitors
        }

        # Replace old records for this query
        self.activity_collection.delete_many({"query": query_clean})
        self.activity_collection.insert_one(record)

        print(f"[CompetitorActivityAgent] Generated summary for '{query_clean}' ({len(relevant_docs)} docs)")
        return record


if __name__ == "__main__":
    agent = CompetitorActivityAgent()
    brand = input("Enter brand/product name: ").strip()
    agent.run(query=brand, limit=300)
