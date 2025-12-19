from mongo_client import db

# Count total articles
total = db["articles"].count_documents({})
print(f"📊 Total Articles in Cluster: {total}")

# Count articles per brand/query
print("\n🔍 Articles per Query:")
for q in db["articles"].distinct("query"):
    count = db["articles"].count_documents({"query": q})
    print(f"• {q}: {count} articles")
