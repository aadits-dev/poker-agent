"""List the Gemini models this API key can use for generateContent."""
from llm import _get_client

for m in _get_client().models.list():
    if "generateContent" in (getattr(m, "supported_actions", None) or []):
        print(m.name.replace("models/", ""))
