import os
from pymongo import MongoClient, errors
from dotenv import load_dotenv

# ---------------- LOAD ENV ---------------- #
load_dotenv()

try:
    client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)
    client.server_info()  # verify connection

    db_name = os.getenv("MONGO_DB", "insightcore")
    db = client[db_name]
    print(f"✅ MongoDB connected successfully: {db_name}")

    # Ensure indexes
    db["articles"].create_index("query")
    db["articles"].create_index("competitor")
    db["trends"].create_index("query")
    db["competitor_activity"].create_index("query")

except errors.ServerSelectionTimeoutError:
    print("❌ MongoDB connection failed. Check your MONGO_URI or network connection.")
    db = None


# ---------------- UTILITY FUNCTIONS ---------------- #
def clear_articles():
    """
    Delete all documents from 'articles' collection
    but keep the database & collection intact.
    """
    if db is None:
        print("⚠️ No active DB connection. Cannot clear articles.")
        return

    result = db["articles"].delete_many({})
    print(f"🗑️ Cleared {result.deleted_count} documents from 'articles' collection.")


def clear_all_collections():
    """
    Clear all InsightCore collections:
    articles, trends, competitor_activity, strategies
    """
    if db is None:
        print("⚠️ No active DB connection. Cannot clear data.")
        return

    collections = [
        "articles",
        "trends",
        "competitor_activity",
        "strategies"
    ]

    for col in collections:
        result = db[col].delete_many({})
        print(f"🗑️ Cleared {result.deleted_count} documents from '{col}'")



def count_articles():
    """
    Print total articles and per-query breakdown.
    """
    if db is None:
        print("⚠️ No active DB connection. Cannot count articles.")
        return

    total = db["articles"].count_documents({})
    print(f"📊 Total articles in DB: {total}")

    for q in db["articles"].distinct("query"):
        count = db["articles"].count_documents({"query": q})
        print(f"• {q}: {count} documents")
