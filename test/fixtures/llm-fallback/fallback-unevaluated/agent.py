import os
from openai import OpenAI

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
MODEL = "gpt-4o-mini-2024-07-18"
FALLBACK_MODEL = "claude-haiku-4-5-20251001"


def draft(ticket):
    return client.chat.completions.create(model=MODEL, max_tokens=300, messages=[{"role": "user", "content": ticket}])
