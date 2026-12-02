OPENROUTER_URL = "https://openrouter.ai/api/v1"
BEDROCK = "bedrock-runtime"
MODEL = "claude-3-5-sonnet-20241022"


def draft(ticket):
    return {"url": OPENROUTER_URL, "host": BEDROCK, "model": MODEL, "ticket": ticket}
