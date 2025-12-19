# agents/marketing_agent.py
import os
import io
import json
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from db.mongo_client import db
from agents.llm_client import generate_text


# ----------------- Utilities -----------------
def parse_published_at(value) -> Optional[datetime]:
    """
    Try to parse publishedAt values stored in DB. Handles:
     - ISO 8601 strings
     - numeric epoch strings/ints
     - plain stringified floats
    Returns None if cannot parse.
    """
    if not value:
        return None
    # If already datetime
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        try:
            return datetime.utcfromtimestamp(float(value))
        except Exception:
            return None
    # string
    s = str(value).strip()
    # try ISO (handles Z)
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(tz=None).replace(tzinfo=None)
    except Exception:
        pass
    # try float epoch
    try:
        return datetime.utcfromtimestamp(float(s))
    except Exception:
        pass
    # fallback: try common formats
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%a, %d %b %Y %H:%M:%S %Z"):
        try:
            return datetime.strptime(s, fmt)
        except Exception:
            continue
    return None


# ----------------- MarketingAgent -----------------
class MarketingAgent:
    """
    MarketingAgent watches signals and generates tactical marketing actions via an LLM.
    - stores outputs in `actions` collection
    - baseline stored/updated in `baselines` collection (7d average)
    """

    def __init__(self, query: str):
        self.query = query.lower().strip()
        self.articles_col = db["articles"]
        self.actions_col = db["actions"]
        self.baselines_col = db["baselines"]
        self.comp_activity_col = db["competitor_activity"]

        # Parameters (tweakable)
        self.baseline_window_days = 7
        self.recent_window_hours = 48
        self.sentiment_drop_threshold = 0.15  # baseline - recent >= threshold triggers

    # ---------- DB helpers ----------
    def _fetch_all_brand_articles(self) -> List[Dict[str, Any]]:
        """Fetch all articles for this query (small datasets assumed)."""
        docs = list(self.articles_col.find({"query": self.query}))
        return docs

    def _filter_by_window(self, docs: List[Dict[str, Any]], since: datetime) -> List[Dict[str, Any]]:
        out = []
        for d in docs:
            pa = parse_published_at(d.get("publishedAt"))
            if pa and pa >= since:
                out.append(d)
        return out

    # ---------- baseline compute ----------
    def compute_and_update_baseline(self) -> float:
        """
        Compute 7-day baseline average sentiment and save to baselines collection.
        Returns baseline average (float).
        """
        all_docs = self._fetch_all_brand_articles()
        now = datetime.utcnow()
        week_ago = now - timedelta(days=self.baseline_window_days)
        week_docs = self._filter_by_window(all_docs, week_ago)

        scores = []
        for d in week_docs:
            s = d.get("sentiment")
            if isinstance(s, dict):
                val = s.get("compound")
                if isinstance(val, (int, float)):
                    scores.append(float(val))
        baseline_avg = float(sum(scores) / len(scores)) if scores else 0.4  # fallback baseline
        # upsert baseline doc
        self.baselines_col.update_one(
            {"query": self.query},
            {"$set": {"avg_sentiment": baseline_avg, "last_updated": datetime.utcnow()}},
            upsert=True
        )
        return baseline_avg

    # ---------- recent activity ----------
    def get_recent_metrics(self) -> Dict[str, Any]:
        """
        Returns dict with keys:
         - docs (list recent docs)
         - avg_sentiment (float or None)
         - negative_count (int)
         - sample_negatives (list of summaries)
        """
        all_docs = self._fetch_all_brand_articles()
        now = datetime.utcnow()
        cutoff = now - timedelta(hours=self.recent_window_hours)
        recent_docs = self._filter_by_window(all_docs, cutoff)

        scores = []
        neg_summaries = []
        for d in recent_docs:
            s = d.get("sentiment")
            if isinstance(s, dict):
                val = s.get("compound")
                label = s.get("label")
                if isinstance(val, (int, float)):
                    scores.append(float(val))
                if label == "negative":
                    if d.get("summary"):
                        neg_summaries.append(d.get("summary"))
        avg = float(sum(scores) / len(scores)) if scores else None
        return {
            "docs": recent_docs,
            "avg_sentiment": avg,
            "negative_count": len(neg_summaries),
            "sample_negatives": neg_summaries[:6]
        }

    # ---------- competitor summary ----------
    def get_latest_competitor_summary(self) -> str:
        doc = self.comp_activity_col.find_one({"query": self.query}, sort=[("date", -1)])
        if not doc:
            return "No competitor activity summary found."
        return doc.get("summary", "No summary text provided.")

    # ---------- LLM call ----------
    def _call_llm_generate_actions(self, trigger_summary: str, neg_quotes: List[str], competitor_summary: str) -> str:
        """
        Calls the configured LLM (GROQ) to generate 3 short tactical actions.
        The prompt requests a JSON array of objects to ease parsing.
        """
        # Build compact prompt
        prompt = f"""
You are an experienced growth marketing strategist.

Brand: {self.query}
Trigger: {trigger_summary}

Provide exactly 3 tactical marketing actions (short), each formatted as a JSON object with keys:
"title", "channel", "rationale", "cta".

Constraints:
- Each action's text values should be <= 40 words.
- Return ONLY a JSON array (e.g. [{{...}}, {{...}}, {{...}}]).

Recent negative quotes:
{json.dumps(neg_quotes, ensure_ascii=False)}

Competitor activity summary:
{competitor_summary}
"""
        out = generate_text(prompt)
        if out:
            return out
        return '{"error": "LLM call failed or no provider configured."}'

    # ---------- parse LLM output ----------
    def _parse_actions_from_llm(self, llm_text: str) -> (List[Dict[str, Any]], str):
        """
        Try to parse LLM output as JSON array of actions.
        If parsing fails, return empty list and raw text.
        """
        try:
            parsed = json.loads(llm_text)
            if isinstance(parsed, list):
                # basic validation: ensure dict-like items
                cleaned = []
                for item in parsed:
                    if isinstance(item, dict):
                        # ensure required keys exist
                        title = str(item.get("title", "")).strip()
                        channel = str(item.get("channel", "")).strip()
                        rationale = str(item.get("rationale", "")).strip()
                        cta = str(item.get("cta", "")).strip()
                        cleaned.append({"title": title, "channel": channel, "rationale": rationale, "cta": cta})
                return cleaned, llm_text
            # if parsed but not list -> store raw
            return [], llm_text
        except Exception:
            # attempt simple extraction if LLM returned newline bullets
            return [], llm_text

    # ---------- main orchestration ----------
    def run(self) -> Optional[Dict[str, Any]]:
        """
        Run the agent once. If a trigger fires, generate actions, insert into DB.
        Returns the action record inserted, or None if no trigger.
        """
        # 1) baseline
        baseline_avg = self.compute_and_update_baseline()

        # 2) recent metrics
        recent = self.get_recent_metrics()
        recent_avg = recent.get("avg_sentiment")

        # 3) decide trigger
        if recent_avg is None:
            # Not enough recent data
            return None

        if recent_avg >= baseline_avg - self.sentiment_drop_threshold:
            # no trigger
            return None

        # Trigger fired
        trigger_summary = f"Sentiment dropped from baseline {baseline_avg:.2f} to recent {recent_avg:.2f}"
        neg_quotes = recent.get("sample_negatives", [])
        competitor_summary = self.get_latest_competitor_summary()

        # 4) call LLM
        llm_out = self._call_llm_generate_actions(trigger_summary, neg_quotes, competitor_summary)

        # 5) try to parse
        parsed_actions, raw_text = self._parse_actions_from_llm(llm_out)

        # 6) save record
        record = {
            "query": self.query,
            "date": datetime.utcnow(),
            "trigger": trigger_summary,
            "generated_text": raw_text,
            "actions_parsed": parsed_actions,
            "status": "pending",
            "metadata": {
                "baseline_avg": baseline_avg,
                "recent_avg": recent_avg,
                "negative_count": recent.get("negative_count", 0),
            }
        }
        res = self.actions_col.insert_one(record)
        record["_id"] = res.inserted_id

        # No notifications are sent (Telegram / Email removed intentionally)

        return record


# ----------------- Manual test hook -----------------
if __name__ == "__main__":
    # Basic interactive test
    test_query = os.getenv("TEST_BRAND") or input("Enter brand query (e.g. dot and key sunscreen): ").strip()
    agent = MarketingAgent(test_query)
    out = agent.run()
    if out:
        print("Generated actions record ID:", out.get("_id"))
        print("Parsed actions:", out.get("actions_parsed"))
        print("Raw text snippet:", (out.get("generated_text") or "")[:1000])
    else:
        print("No trigger fired or not enough data.")
