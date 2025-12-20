import requests
from bs4 import BeautifulSoup
import hashlib
from db.mongo_client import db
import feedparser
import urllib.parse
import os
import praw
from dotenv import load_dotenv
from agents.llm_client import generate_text

load_dotenv()

# LLM client: uses GROQ via `agents.llm_client.generate_text`


class DataCollectorAgent:
    def __init__(self):
        self.collection = db["articles"]

        # Initialize Reddit client
        self.reddit = praw.Reddit(
            client_id=os.getenv("REDDIT_CLIENT_ID"),
            client_secret=os.getenv("REDDIT_CLIENT_SECRET"),
            user_agent=os.getenv("REDDIT_USER_AGENT", "insightcore-app")
        )

    # ------------------- Utility Methods ------------------- #
    def _hash(self, text: str):
        """Create a SHA-256 hash (for duplicate checking)."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def _is_valid_query(self, query: str) -> bool:
        """Basic validation to avoid running collection on gibberish inputs."""
        if not query:
            return False
        s = query.strip()
        # allowlist for known short brand names (lowercase)
        ALLOWED_SHORT_BRANDS = {"3m", "hp", "lg", "kfc", "kia", "ibm", "bmw", "axa", "pwc"}
        if s.lower() in ALLOWED_SHORT_BRANDS:
            return True

        letters = [c for c in s.lower() if c.isalpha()]
        if len(letters) < 3:
            return False
        vowels = sum(1 for c in letters if c in "aeiou")
        if vowels / max(1, len(letters)) < 0.2:
            return False
        if len(s.split()) == 1 and len(letters) < 4:
            return False
        return True

    # ------------------- Competitor Detection ------------------- #
    def detect_competitors(self, brand: str, max_competitors: int = 5):
        """
        Uses the configured LLM (GROQ) to detect competitors for a given brand/product.
        Returns a clean Python list.
        """
        prompt = f"""
        List top {max_competitors} direct competitors of the brand or product "{brand}"
        in the Indian market.

        Rules:
        - Only return competitor brand names
        - One competitor per line
        - No numbering
        - No explanations
        """

        out = generate_text(prompt)
        if not out:
            print("[LLM Error] Competitor detection failed or no provider configured")
            return []
        competitors = [
            line.strip()
            for line in str(out).split("\n")
            if line.strip()
        ]
        return competitors[:max_competitors]

    # ------------------- Google News ------------------- #
    def from_google_news(self, query: str, count: int = 10):
        encoded = urllib.parse.quote_plus(query)
        rss = f"https://news.google.com/rss/search?q={encoded}&hl=en-IN&gl=IN&ceid=IN:en"
        feed = feedparser.parse(rss)

        articles = []
        for entry in feed.entries[:count]:
            articles.append({
                "query": query.lower().strip(),
                "source_type": "google_news",
                "source": entry.get("source", {}).get("title", "Google News"),
                "url": entry.get("link"),
                "title": entry.get("title"),
                "summary": entry.get("summary", "")[:300],
                "publishedAt": entry.get("published", ""),
                "hash": self._hash(entry.get("link", "")),
            })
        return articles

    # ------------------- Reddit ------------------- #
    def from_reddit(self, query: str, count: int = 10):
        posts = []
        try:
            subreddit = self.reddit.subreddit("all")
            for submission in subreddit.search(query, limit=count):
                posts.append({
                    "query": query.lower().strip(),
                    "source_type": "reddit",
                    "source": f"r/{submission.subreddit.display_name}",
                    "url": submission.url,
                    "title": submission.title,
                    "summary": submission.selftext[:300],
                    "publishedAt": str(submission.created_utc),
                    "author": str(submission.author),
                    "hash": self._hash(submission.id),
                })
            print(f"[INFO] Collected {len(posts)} Reddit posts for '{query}'")
        except Exception as e:
            print("Reddit fetch error:", e)
        return posts

    # ------------------- Save to MongoDB ------------------- #
    def save(self, items):
        saved = []
        for item in items:
            try:
                result = self.collection.update_one(
                    {"hash": item["hash"]},
                    {"$setOnInsert": item},
                    upsert=True
                )
                if result.upserted_id:
                    print(f"[DB] Inserted: {item.get('title')}")
                saved.append(item)
            except Exception as e:
                print("[DB ERROR]", e)
        return saved

    # ------------------- Main Runner ------------------- #
    def run(self, query=None):
        items = []

        if not query:
            return []

        # guard against gibberish inputs
        if not self._is_valid_query(query):
            print(f"[DataCollectorAgent] Invalid or no-results query '{query}'. Skipping collection.")
            return []

        query_clean = query.lower().strip()

        # 1️⃣ Clear old data
        self.collection.delete_many({"query": query_clean})
        print(f"[DB] Cleared old records for '{query_clean}'")

        # 2️⃣ Collect MAIN brand data
        print(f"[INFO] Collecting main data for '{query_clean}'")
        items += self.from_google_news(query_clean, count=10)
        items += self.from_reddit(query_clean, count=10)

        # 3️⃣ Detect competitors automatically
        competitors = self.detect_competitors(query)
        print(f"[INFO] Detected competitors: {competitors}")

        # 4️⃣ Collect competitor data
        for competitor in competitors:
            print(f"[INFO] Collecting competitor data for '{competitor}'")

            comp_articles = self.from_google_news(competitor, count=5)
            comp_posts = self.from_reddit(competitor, count=5)

            for doc in comp_articles + comp_posts:
                doc["query"] = query_clean
                doc["competitor"] = competitor

            items += comp_articles + comp_posts

        # 5️⃣ Save all data
        return self.save(items)


if __name__ == "__main__":
    agent = DataCollectorAgent()
    brand = input("Enter brand/product name: ").strip()
    agent.run(brand)
