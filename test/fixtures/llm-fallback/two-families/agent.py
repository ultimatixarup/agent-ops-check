import os
from openai import OpenAI
import anthropic

gpt = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
claude = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
PRIMARY = "gpt-4o-mini-2024-07-18"
OTHER = "claude-haiku-4-5-20251001"


def draft(ticket):
    gpt.chat.completions.create(model=PRIMARY, max_tokens=200, messages=[{"role": "user", "content": ticket}])
    return claude.messages.create(model=OTHER, max_tokens=200, messages=[{"role": "user", "content": ticket}])
