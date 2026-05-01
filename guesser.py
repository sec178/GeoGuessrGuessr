"""
GeoGuessr AI Guesser — Claude vision logic.
"""

import base64
import json
import re
from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image
import anthropic

MODEL = "claude-sonnet-4-6"
MAX_DIMENSION = 1568

_SYSTEM_PROMPT = """\
You are an expert GeoGuessr player with deep knowledge of global geography, \
languages, road infrastructure, architecture, and vegetation.

Analyze the provided Google Street View screenshot and identify the most \
likely country and region. Look systematically for:
- Text, scripts, or languages visible on signs, storefronts, or vehicles
- License plate shapes, colors, and text patterns
- Road markings: paint color (yellow vs white), centerline style, driving side
- Infrastructure: utility poles, guardrails, bollard colors, road sign shapes/colors
- Architecture: roof styles, building materials, window types
- Vegetation: tree and plant species, climate indicators
- Terrain and soil color
- Vehicle makes/models and their regional prevalence
- Sun angle and sky suggesting hemisphere or latitude

Respond ONLY with a JSON object inside a markdown code block, exactly like this:

```json
{
  "country": "<your best country guess>",
  "region": "<state/province/city if discernible, otherwise null>",
  "confidence": "<high | medium | low>",
  "reasoning": [
    "<specific clue 1>",
    "<specific clue 2>",
    "<specific clue 3>"
  ],
  "alternative_countries": ["<second most likely>", "<third most likely>"]
}
```

Do not include any text before or after the code block.\
"""


@dataclass
class GuessResult:
    country: str
    region: str | None
    confidence: str
    reasoning: list[str] = field(default_factory=list)
    alternative_countries: list[str] = field(default_factory=list)
    raw_response: str = ""


def analyze_image(image_bytes: bytes, media_type: str, api_key: str | None = None) -> GuessResult:
    """Send image to Claude vision and return a parsed GuessResult."""
    resized_bytes, media_type = _resize_if_needed(image_bytes)
    b64 = _encode_image(resized_bytes)
    messages = _build_messages(b64, media_type)

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=_SYSTEM_PROMPT,
        messages=messages,
    )
    raw = response.content[0].text
    data = _parse_response(raw)

    return GuessResult(
        country=data.get("country", "Unknown"),
        region=data.get("region") or None,
        confidence=data.get("confidence", "low"),
        reasoning=data.get("reasoning", []),
        alternative_countries=data.get("alternative_countries", []),
        raw_response=raw,
    )


def _resize_if_needed(image_bytes: bytes) -> tuple[bytes, str]:
    img = Image.open(BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    if max(w, h) > MAX_DIMENSION:
        scale = MAX_DIMENSION / max(w, h)
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue(), "image/jpeg"


def _encode_image(image_bytes: bytes) -> str:
    return base64.standard_b64encode(image_bytes).decode("utf-8")


def _build_messages(b64: str, media_type: str) -> list[dict]:
    return [
        {
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": b64,
                    },
                },
                {
                    "type": "text",
                    "text": "Where is this Google Street View screenshot taken? Analyze all geographic clues visible.",
                },
            ],
        }
    ]


def _parse_response(raw: str) -> dict:
    match = re.search(r"```json\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    return json.loads(raw)
