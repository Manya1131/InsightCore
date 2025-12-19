import os
import requests
from dotenv import load_dotenv
from openai import OpenAI 

# Ensure .env is loaded when this module is imported (so Streamlit/import order doesn't hide vars)
load_dotenv()

# Simple LLM client wrapper: uses GROQ via `GROQ_API_URL` + `GROQ_API_KEY`.

client = OpenAI(
    api_key=os.environ.get("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1",
)

# Helpful hint when key exists but URL is missing
# if GROQ_API_KEY and not GROQ_API_URL:
#     print("GROQ_API_KEY is set but GROQ_API_URL is missing. Set GROQ_API_URL to your provider endpoint in .env.")


def generate_text(prompt: str) -> str:
    try:
        response = client.responses.create(
            model="llama-3.3-70b-versatile",
            input=prompt,
        )
        return response.output_text
    except Exception as e:
        print("Groq error:", e)
        return None
