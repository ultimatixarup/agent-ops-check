import os
from openai import OpenAI

client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
MODEL = "gpt-4o"
FALLBACK_MODEL = "gpt-4o-mini"


def draft(ticket):
    return client.chat.completions.create(model=MODEL, max_tokens=300, messages=[{"role": "user", "content": ticket}])
