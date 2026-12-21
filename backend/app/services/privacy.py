import re


def redact_identity(text: str, profile: dict) -> str:
    """Remove candidate names and contact details before text reaches an AI model."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    text = re.sub(r"(?<!\w)\+?(?:\d[\s().-]*){8,14}\d(?!\w)", "[phone]", text)
    text = re.sub(r"(?:https?://|www\.)\S+|(?:linkedin|github)\.com/\S+", "[link]", text)
    name = str(profile.get("name") or "")
    for part in [name, *name.split()]:
        if len(part) > 2:
            text = re.sub(re.escape(part), "[name]", text, flags=re.I)
    return text
