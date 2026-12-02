import os
from openai import OpenAI

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
MODEL = "gpt-4o-mini-2024-07-18"

# A comment that names another family must not count: FALLBACK_MODEL = "claude-haiku-4-5-20251001"
note = "Some writeups mention claude-haiku-4-5-20251001 as a fallback model for drafts."


def draft(ticket):
    return client.chat.completions.create(model=MODEL, max_tokens=300, messages=[{"role": "user", "content": ticket}])
