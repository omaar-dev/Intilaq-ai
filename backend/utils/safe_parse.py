import json

def safe_parse(self, text: str):
    try:
        return json.loads(text)
    except:
        cleaned = text.strip()

        if "```" in cleaned:
            cleaned = cleaned.split("```")[-1]

        return json.loads(cleaned)