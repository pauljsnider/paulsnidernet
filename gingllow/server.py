#!/usr/bin/env python3
"""
Gingllow Local Server — Dead-simple local backend for 5th Grade Gingerbread Real Estate.

Features:
- Serves the static Gingllow web app at http://127.0.0.1:8765/gingllow/
- Persists houses & uploaded photos locally in gingllow/local-data/ (gitignored)
- Calls OpenAI Vision API (gpt-4o) to turn photos of handwritten kid descriptions into real Zillow listings

Usage:
  export OPENAI_API_KEY="sk-..."   # or enter it right in the Gingllow UI
  python3 gingllow/server.py
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

GINGLLOW_DIR = Path(__file__).resolve().parent
REPO_ROOT = GINGLLOW_DIR.parent
DATA_DIR = GINGLLOW_DIR / "local-data"
UPLOADS_DIR = DATA_DIR / "uploads"
LISTINGS_FILE = DATA_DIR / "listings.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
ENV_LOCAL_FILE = GINGLLOW_DIR / ".env.local"

HOST = os.environ.get("GINGLLOW_HOST", "127.0.0.1")
PORT = int(os.environ.get("GINGLLOW_PORT", "8765"))
OPENAI_MODEL = os.environ.get("GINGLLOW_OPENAI_MODEL", "gpt-4o")

# Overland Trail Elementary 5th Grade Teachers (update in one place if needed)
TEACHERS = [
    "Mrs. Emily Moore",
    "Mrs. Hannah Saysoff",
    "Mrs. Rachelle LeValley",
    "Ms. AuBree Zuehl",
]

EXAMPLE_LISTINGS: list[dict[str, Any]] = [
    {
        "id": "example-gumdrop-castle",
        "isExample": True,
        "studentName": "Leo M. (Example)",
        "teacher": "Mrs. Emily Moore",
        "address": "77 Gumdrop Castle Way, Royal Icing Estates, NP",
        "price": 1250000,
        "beds": 6,
        "baths": 4,
        "sqin": 240,
        "style": "Castle",
        "description": (
            "Commanding the crown of Royal Icing Estates, 77 Gumdrop Castle Way is a 6-bedroom gingerbread fortress "
            "built for candy royalty. Twin sprinkle-dusted sugar-cone watchtowers flank glowing yellow Jolly Rancher "
            "stained-glass windows and a graham-cracker licorice drawbridge."
        ),
        "highlights": [
            "Tall sugar-cone watchtowers",
            "Glowing Jolly Rancher stained-glass windows",
            "Graham-cracker & licorice drawbridge",
            "48 hand-placed gumdrops on the roof",
        ],
        "rawTranscript": (
            "MY GINGERBREAD LISTING\nHouse: 77 Gumdrop Castle Way\nPrice: $1,250,000\n"
            "Rooms: 6 beds, 4 baths\nMy gingerbread castle has huge sugar cone towers and real Jolly Rancher "
            "windows that glow when you shine a flashlight! It has a licorice drawbridge so dragons cant get in. "
            "The roof has 48 gumdrops and tons of frosting snow."
        ),
        "photos": ["/gingllow/examples/gumdrop-castle.jpg"],
        "handwritingPhoto": "/gingllow/examples/handwriting-castle.jpg",
        "mapPos": {"x": 66, "y": 24},
        "createdAt": 1765150000000,
        "updatedAt": 1765150000000,
    },
    {
        "id": "example-cocoa-aframe",
        "isExample": True,
        "studentName": "Avery P. (Example)",
        "teacher": "Mrs. Hannah Saysoff",
        "address": "19 Hot Cocoa Trail, Cocoa Valley, NP",
        "price": 645000,
        "beds": 3,
        "baths": 2,
        "sqin": 128,
        "style": "A-Frame Cabin",
        "description": (
            "Tucked two minutes from Hot Cocoa Creek, this steep-pitched A-frame ski cabin delivers cozy winter "
            "charm. Features chocolate-wafer roof tiles dusted in powdered sugar, candy-cane porch pillars, a "
            "pretzel-rod woodpile, and two cheerful marshmallow snowmen out front."
        ),
        "highlights": [
            "Chocolate-wafer snow roof",
            "Candy-cane porch pillars",
            "Two marshmallow snowmen in the front yard",
            "Pretzel-rod firewood stack",
        ],
        "rawTranscript": (
            "GINGLOW HOUSE SHEET\nAddress: 19 Hot Cocoa Trail\nPrice: $645,000\n3 beds, 2 baths\n"
            "Welcome to the coziest A-frame ski cabin in Gingerbread Village! Made with chocolate wafer roof tiles, "
            "candy cane porch posts, and two marshmallow snowmen out front. Walk to Hot Cocoa Creek in 2 minutes."
        ),
        "photos": ["/gingllow/examples/cocoa-aframe.jpg"],
        "handwritingPhoto": "/gingllow/examples/handwriting-cabin.jpg",
        "mapPos": {"x": 27, "y": 73},
        "createdAt": 1765145000000,
        "updatedAt": 1765145000000,
    },
    {
        "id": "example-peppermint-cottage",
        "isExample": True,
        "studentName": "Maya T. (Example)",
        "teacher": "Mrs. Rachelle LeValley",
        "address": "412 Peppermint Lane, Gumdrop Heights, NP",
        "price": 685000,
        "beds": 4,
        "baths": 2,
        "sqin": 144,
        "style": "Cottage",
        "description": (
            "Classic two-story Gumdrop Heights cottage featuring rainbow gumdrop roof shingles, sculpted royal-icing "
            "icicles, a showstopping peppermint swirl chimney, and a crunchy pretzel-stick picket fence."
        ),
        "highlights": [
            "Peppermint swirl chimney",
            "Rainbow gumdrop roof shingles",
            "Pretzel-stick picket fence",
            "Crushed peppermint walkway",
        ],
        "rawTranscript": (
            "412 Peppermint Lane - $685,000 - 4 beds 2 baths. Cozy 2-story gingerbread cottage with a giant "
            "peppermint swirl chimney and 36 rainbow gumdrops on the roof."
        ),
        "photos": ["/gingllow/examples/peppermint-cottage.jpg"],
        "handwritingPhoto": "",
        "mapPos": {"x": 24, "y": 42},
        "createdAt": 1765140000000,
        "updatedAt": 1765140000000,
    },
    {
        "id": "example-sugarplum-mansion",
        "isExample": True,
        "studentName": "Chloe W. (Example)",
        "teacher": "Ms. AuBree Zuehl",
        "address": "800 Sugarplum Blvd, Royal Icing Estates, NP",
        "price": 1490000,
        "beds": 7,
        "baths": 5,
        "sqin": 288,
        "style": "Mansion",
        "description": (
            "Sprawling two-wing gingerbread mansion with hand-set M&M mosaic walls, pastel frosting trim, a "
            "wafer-cookie balcony, and a sparkling blue-frosting swimming pool stocked with gummy bear swimmers."
        ),
        "highlights": [
            "Blue-frosting swimming pool",
            "Gummy bear swimmers",
            "Colorful M&M mosaic walls",
            "Wafer-cookie sunset balcony",
        ],
        "rawTranscript": (
            "800 Sugarplum Blvd! $1,490,000. 7 bedrooms, 5 bathrooms. Two whole wings, colorful M&M walls, "
            "a wafer cookie balcony, and a blue frosting pool with gummy bears swimming inside!"
        ),
        "photos": ["/gingllow/examples/sugarplum-mansion.jpg"],
        "handwritingPhoto": "",
        "mapPos": {"x": 60, "y": 42},
        "createdAt": 1765135000000,
        "updatedAt": 1765135000000,
    },
    {
        "id": "example-frosting-treehouse",
        "isExample": True,
        "studentName": "Ethan M. (Example)",
        "teacher": "Mrs. Emily Moore",
        "address": "55 Pine Cone Hollow, Candy Cane Woods, NP",
        "price": 760000,
        "beds": 3,
        "baths": 2,
        "sqin": 162,
        "style": "Treehouse",
        "description": (
            "Elevated high above Candy Cane Woods on thick pretzel-rod stilts, this whimsical gingerbread treehouse "
            "includes frosted sugar-cone evergreens, Skittles stepping stones, and a sour-belt rainbow slide."
        ),
        "highlights": [
            "Pretzel-rod stilts",
            "Sour-belt rainbow porch slide",
            "Sugar-cone evergreen forest",
            "Skittles stepping-stone path",
        ],
        "rawTranscript": (
            "55 Pine Cone Hollow - $760,000 - 3 beds 2 baths. Why walk down stairs when you can slide off the "
            "porch on a rainbow sour belt?! Elevated on pretzel stilts with sugar cone pine trees."
        ),
        "photos": ["/gingllow/examples/frosting-treehouse.jpg"],
        "handwritingPhoto": "",
        "mapPos": {"x": 74, "y": 76},
        "createdAt": 1765132000000,
        "updatedAt": 1765132000000,
    },
    {
        "id": "example-snickerdoodle-ranch",
        "isExample": True,
        "studentName": "Zoe K. (Example)",
        "teacher": "Mrs. Hannah Saysoff",
        "address": "210 Snickerdoodle Ct, 5th Grade Plaza, NP",
        "price": 535000,
        "beds": 3,
        "baths": 2,
        "sqin": 150,
        "style": "Ranch",
        "description": (
            "Single-story gingerbread ranch right by 5th Grade Plaza featuring pastel Necco wafer roof scallops, "
            "a full-size chocolate-bar garage door, marshmallow chimney smoke, and a candy-corn garden bed."
        ),
        "highlights": [
            "Chocolate-bar garage door",
            "Pastel Necco wafer roof tiles",
            "Mini-marshmallow chimney puffs",
            "Candy-corn flower garden",
        ],
        "rawTranscript": (
            "210 Snickerdoodle Court. $535,000. 3 beds, 2 baths. One-story ranch with a chocolate bar garage door "
            "for your candy sled, Necco wafer roof tiles, and marshmallow chimney smoke."
        ),
        "photos": ["/gingllow/examples/snickerdoodle-ranch.jpg"],
        "handwritingPhoto": "",
        "mapPos": {"x": 42, "y": 54},
        "createdAt": 1765130000000,
        "updatedAt": 1765130000000,
    },
]

DATA_URL_RE = re.compile(r"^data:image/(jpeg|jpg|png|webp|gif);base64,(.+)$", re.IGNORECASE | re.DOTALL)
AUDIO_DATA_URL_RE = re.compile(r"^data:audio/([a-z0-9.+-]+)(?:;[^,]*)?;base64,(.+)$", re.IGNORECASE | re.DOTALL)


def load_settings() -> dict[str, Any]:
    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {}


def save_settings(settings: dict[str, Any]) -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def append_missing_examples(listings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing_ids = {item.get("id") for item in listings}
    result = list(listings)
    for ex in EXAMPLE_LISTINGS:
        if ex["id"] not in existing_ids:
            result.append(json.loads(json.dumps(ex)))
    return result


def ensure_storage() -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    if not LISTINGS_FILE.exists():
        LISTINGS_FILE.write_text("[]", encoding="utf-8")
    settings = load_settings()
    if not settings.get("examplesInitialized"):
        current = []
        try:
            parsed = json.loads(LISTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(parsed, list):
                current = parsed
        except (OSError, json.JSONDecodeError):
            current = []
        seeded = append_missing_examples(current)
        LISTINGS_FILE.write_text(json.dumps(seeded, indent=2), encoding="utf-8")
        settings["examplesInitialized"] = True
        save_settings(settings)


def get_openai_key() -> str:
    env_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if env_key:
        return env_key
    if ENV_LOCAL_FILE.exists():
        for raw_line in ENV_LOCAL_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("OPENAI_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def save_openai_key(api_key: str) -> None:
    ENV_LOCAL_FILE.write_text(f"OPENAI_API_KEY={api_key.strip()}\n", encoding="utf-8")
    try:
        os.chmod(ENV_LOCAL_FILE, 0o600)
    except OSError:
        pass


def load_listings() -> list[dict[str, Any]]:
    ensure_storage()
    try:
        data = json.loads(LISTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def write_listings(listings: list[dict[str, Any]]) -> None:
    ensure_storage()
    tmp = LISTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(listings, indent=2), encoding="utf-8")
    tmp.replace(LISTINGS_FILE)


def persist_image_if_data_url(value: str, prefix: str) -> str:
    """If value is a base64 data URL, save it to local-data/uploads/ and return its local URL path."""
    if not value or not isinstance(value, str):
        return ""
    value = value.strip()
    match = DATA_URL_RE.match(value)
    if not match:
        return value
    ext = match.group(1).lower()
    if ext == "jpeg":
        ext = "jpg"
    raw_b64 = match.group(2)
    raw_bytes = base64.b64decode(raw_b64)
    filename = f"{prefix}-{uuid.uuid4().hex[:12]}.{ext}"
    out_path = UPLOADS_DIR / filename
    out_path.write_bytes(raw_bytes)
    return f"/gingllow/local-data/uploads/{filename}"


def sanitize_highlights(items: Any) -> list[str]:
    if isinstance(items, str):
        items = [x.strip() for x in items.split(",")]
    if not isinstance(items, list):
        return []
    cleaned = []
    for item in items:
        text = str(item or "").strip()
        if text:
            cleaned.append(text[:140])
    return cleaned[:20]


def normalize_listing_payload(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    now_ms = int(time.time() * 1000)
    existing = existing or {}

    raw_photos = payload.get("photos")
    if raw_photos is None:
        raw_photos = existing.get("photos", [])
    photos: list[str] = []
    if isinstance(raw_photos, list):
        for p in raw_photos:
            saved = persist_image_if_data_url(str(p or ""), "house")
            if saved:
                photos.append(saved)

    paper_raw = payload.get("handwritingPhoto")
    if paper_raw is None:
        paper_saved = existing.get("handwritingPhoto", "")
    else:
        paper_saved = persist_image_if_data_url(str(paper_raw or ""), "paper")

    raw_price = payload.get("price", existing.get("price", 500000))
    if isinstance(raw_price, str):
        cleaned_price = re.sub(r"[^0-9.]", "", raw_price)
        raw_price = cleaned_price if cleaned_price else 0
    try:
        price = max(0, int(float(raw_price)))
    except (ValueError, TypeError):
        price = 0

    try:
        beds = max(0, int(float(payload.get("beds", existing.get("beds", 3)))))
    except (ValueError, TypeError):
        beds = 3

    try:
        baths = max(0, int(float(payload.get("baths", existing.get("baths", 2)))))
    except (ValueError, TypeError):
        baths = 2

    try:
        sqin = max(0, int(float(payload.get("sqin", existing.get("sqin", 144)))))
    except (ValueError, TypeError):
        sqin = 144

    map_pos = existing.get("mapPos") or {
        "x": random.randint(18, 82),
        "y": random.randint(20, 78),
    }

    return {
        "id": existing.get("id") or f"ging-{uuid.uuid4().hex[:10]}",
        "isExample": bool(payload.get("isExample", existing.get("isExample", False))),
        "studentName": str(payload.get("studentName", existing.get("studentName", ""))).strip()[:80],
        "teacher": str(payload.get("teacher", existing.get("teacher", TEACHERS[0]))).strip()[:80],
        "address": str(payload.get("address", existing.get("address", "123 Gumdrop Lane, Gingerbread Village, NP"))).strip()[:160],
        "price": price,
        "beds": beds,
        "baths": baths,
        "sqin": sqin,
        "style": str(payload.get("style", existing.get("style", "Gingerbread Home"))).strip()[:60] or "Gingerbread Home",
        "description": str(payload.get("description", existing.get("description", ""))).strip()[:4000],
        "highlights": sanitize_highlights(payload.get("highlights", existing.get("highlights", []))),
        "rawTranscript": str(payload.get("rawTranscript", existing.get("rawTranscript", ""))).strip()[:4000],
        "photos": photos,
        "handwritingPhoto": paper_saved,
        "mapPos": map_pos,
        "createdAt": existing.get("createdAt", now_ms),
        "updatedAt": now_ms,
    }


def call_openai_scan_handwriting(image_data_url: str, student_name: str = "", teacher: str = "") -> dict[str, Any]:
    api_key = get_openai_key()
    if not api_key:
        raise RuntimeError(
            "OpenAI API key is not configured. Click 'Set OpenAI Key' in the top bar or export OPENAI_API_KEY before starting the server."
        )

    system_prompt = (
        "You are Gingllow, a playful, kid-friendly Zillow-style real estate assistant for 5th-grade gingerbread houses. "
        "You are given a photo of a 5th-grade student's handwritten description of their gingerbread house. "
        "Carefully read every word of their handwriting (handle kid spelling gracefully without losing their creative ideas). "
        "Return ONLY valid JSON with these exact keys:\n"
        "- address (string): Street address written on the paper; if none is written, invent a fun gingerbread street address inspired by their house.\n"
        "- price (integer): Asking price in dollars from the paper; if none is written, pick a fun realistic-sounding Zillow number like 650000.\n"
        "- beds (integer): Number of bedrooms from the paper (default 3 if not mentioned).\n"
        "- baths (integer): Number of bathrooms from the paper (default 2 if not mentioned).\n"
        "- sqin (integer): Square inches or square feet number if mentioned, otherwise an estimate between 100 and 260.\n"
        "- style (string): Short home style like Cottage, Castle, Cabin, Mansion, Treehouse, Ranch, or Gingerbread Home.\n"
        "- studentName (string): Student's name if written on the paper, otherwise empty string.\n"
        "- highlights (array of 3 to 7 short strings): Specific candy features, rooms, or fun details mentioned in the handwriting.\n"
        "- rawTranscript (string): Clean faithful transcription of what the student wrote on the paper.\n"
        "- description (string): A cheerful, polished 2-4 sentence Zillow-style real estate listing built faithfully from the student's handwritten description."
    )

    user_hint = "Please read this 5th grader's handwritten gingerbread house sheet and turn it into a Gingllow listing JSON."
    if student_name or teacher:
        user_hint += f" (Context: student='{student_name}', teacher='{teacher}')"

    body = {
        "model": OPENAI_MODEL,
        "response_format": {"type": "json_object"},
        "max_tokens": 900,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_hint},
                    {"type": "image_url", "image_url": {"url": image_data_url, "detail": "high"}},
                ],
            },
        ],
    }

    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        try:
            err_msg = json.loads(err_text).get("error", {}).get("message", err_text)
        except json.JSONDecodeError:
            err_msg = err_text
        raise RuntimeError(f"OpenAI API error ({exc.code}): {err_msg}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach OpenAI API: {exc.reason}") from exc

    content = resp_data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    return _normalize_openai_listing(parsed)


def _normalize_openai_listing(parsed: dict[str, Any]) -> dict[str, Any]:
    raw_price = parsed.get("price", 650000)
    if isinstance(raw_price, str):
        cleaned = re.sub(r"[^0-9.]", "", raw_price)
        raw_price = cleaned if cleaned else 650000
    try:
        price = max(0, int(float(raw_price)))
    except (ValueError, TypeError):
        price = 650000

    return {
        "address": str(parsed.get("address", "")).strip(),
        "price": price,
        "beds": int(parsed.get("beds") or 3),
        "baths": int(parsed.get("baths") or 2),
        "sqin": int(parsed.get("sqin") or 144),
        "style": str(parsed.get("style") or "Gingerbread Home").strip(),
        "studentName": str(parsed.get("studentName") or "").strip(),
        "highlights": sanitize_highlights(parsed.get("highlights", [])),
        "rawTranscript": str(parsed.get("rawTranscript") or "").strip(),
        "description": str(parsed.get("description") or "").strip(),
    }


def call_openai_transcribe_audio(audio_data_url: str) -> str:
    api_key = get_openai_key()
    if not api_key:
        raise RuntimeError(
            "OpenAI API key is not configured. Click 'Set OpenAI Key' in the top bar first."
        )

    match = AUDIO_DATA_URL_RE.match(audio_data_url.strip())
    if not match:
        raise ValueError("Unsupported audio format.")

    subtype = match.group(1).lower()
    ext_map = {"webm": "webm", "mp4": "m4a", "mpeg": "mp3", "mp3": "mp3", "ogg": "ogg", "wav": "wav", "x-m4a": "m4a"}
    ext = ext_map.get(subtype, "webm")
    audio_bytes = base64.b64decode(match.group(2))

    boundary = f"----GingllowBoundary{uuid.uuid4().hex}"
    parts = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="model"\r\n\r\nwhisper-1\r\n'.encode(),
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="dictation.{ext}"\r\n'.encode(),
        f"Content-Type: audio/{subtype}\r\n\r\n".encode(),
        audio_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    payload = b"".join(parts)

    req = urllib.request.Request(
        "https://api.openai.com/v1/audio/transcriptions",
        data=payload,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        try:
            err_msg = json.loads(err_text).get("error", {}).get("message", err_text)
        except json.JSONDecodeError:
            err_msg = err_text
        raise RuntimeError(f"OpenAI Whisper error ({exc.code}): {err_msg}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach OpenAI API: {exc.reason}") from exc

    return str(resp_data.get("text", "")).strip()


def call_openai_listing_from_voice(transcript: str, student_name: str = "", teacher: str = "") -> dict[str, Any]:
    api_key = get_openai_key()
    if not api_key:
        raise RuntimeError(
            "OpenAI API key is not configured. Click 'Set OpenAI Key' in the top bar first."
        )

    system_prompt = (
        "You are Gingllow, a playful, kid-friendly Zillow-style real estate assistant for 5th-grade gingerbread houses. "
        "A 5th-grade student dictated a spoken description of their gingerbread house. "
        "Turn what they said into a real Gingllow listing while keeping all of their fun details and exact numbers! "
        "Return ONLY valid JSON with these exact keys:\n"
        "- address (string): Street address they said; if they didn't say one, invent a fun gingerbread street address inspired by their house.\n"
        "- price (integer): Exact asking price in dollars they said; if none mentioned, pick a fun Zillow price like 650000.\n"
        "- beds (integer): Bedrooms mentioned (default 3 if not mentioned).\n"
        "- baths (integer): Bathrooms mentioned (default 2 if not mentioned).\n"
        "- sqin (integer): Square inches/feet if mentioned, otherwise an estimate between 100 and 260.\n"
        "- style (string): Short home style like Cottage, Castle, Cabin, Mansion, Treehouse, Ranch, or Gingerbread Home.\n"
        "- studentName (string): Student's name if they said it, otherwise empty string.\n"
        "- highlights (array of 3 to 7 short strings): Specific candy features, rooms, or fun details they described.\n"
        "- rawTranscript (string): Clean faithful copy of what the student said.\n"
        "- description (string): A cheerful, polished 2-4 sentence Zillow-style real estate listing built faithfully from what the student said."
    )

    user_text = f"Student dictation:\n{transcript}"
    if student_name or teacher:
        user_text += f"\n\n(Context: student='{student_name}', teacher='{teacher}')"

    body = {
        "model": OPENAI_MODEL,
        "response_format": {"type": "json_object"},
        "max_tokens": 900,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
    }

    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp_data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_text = exc.read().decode("utf-8", errors="replace")
        try:
            err_msg = json.loads(err_text).get("error", {}).get("message", err_text)
        except json.JSONDecodeError:
            err_msg = err_text
        raise RuntimeError(f"OpenAI API error ({exc.code}): {err_msg}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach OpenAI API: {exc.reason}") from exc

    content = resp_data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    if not parsed.get("rawTranscript"):
        parsed["rawTranscript"] = transcript
    return _normalize_openai_listing(parsed)


class GingllowHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(REPO_ROOT), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, status: int, data: Any) -> None:
        encoded = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 35 * 1024 * 1024:
            raise ValueError("Upload too large (max 35 MB).")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]

        if path == "/" or path == "/gingllow":
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/gingllow/")
            self.end_headers()
            return

        if path == "/api/status":
            self._send_json(
                HTTPStatus.OK,
                {
                    "hasOpenAiKey": bool(get_openai_key()),
                    "model": OPENAI_MODEL,
                    "teachers": TEACHERS,
                },
            )
            return

        if path == "/api/examples/clear":
            listings = load_listings()
            kept = [x for x in listings if not x.get("isExample")]
            write_listings(kept)
            settings = load_settings()
            settings["examplesInitialized"] = True
            save_settings(settings)
            self._send_json(HTTPStatus.OK, {"listings": kept, "removed": len(listings) - len(kept)})
            return

        if path == "/api/examples/load":
            listings = load_listings()
            updated = append_missing_examples(listings)
            write_listings(updated)
            self._send_json(HTTPStatus.OK, {"listings": updated})
            return

        if path == "/api/listings":
            self._send_json(HTTPStatus.OK, {"listings": load_listings()})
            return

        # Block direct HTTP reads of .env.local
        if ".env" in path:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return

        super().do_GET()

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if path == "/api/config/openai-key":
            api_key = str(body.get("apiKey", "")).strip()
            if not api_key or not api_key.startswith("sk-"):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Please enter a valid OpenAI API key starting with 'sk-'."},
                )
                return
            save_openai_key(api_key)
            self._send_json(HTTPStatus.OK, {"ok": True, "hasOpenAiKey": True})
            return

        if path == "/api/scan-handwriting":
            image = str(body.get("image", "")).strip()
            if not image.startswith("data:image/"):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Please upload a photo of the handwritten paper first."})
                return
            try:
                result = call_openai_scan_handwriting(
                    image_data_url=image,
                    student_name=str(body.get("studentName", "")),
                    teacher=str(body.get("teacher", "")),
                )
                self._send_json(HTTPStatus.OK, {"listing": result})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return

        if path == "/api/dictate-listing":
            audio = str(body.get("audio", "")).strip()
            transcript = str(body.get("transcript", "")).strip()
            if not audio and not transcript:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Please record audio or dictate a description first."},
                )
                return
            try:
                if audio:
                    transcript = call_openai_transcribe_audio(audio)
                    if not transcript:
                        raise RuntimeError("No speech was detected in the recording. Try speaking a bit closer to the mic.")
                result = call_openai_listing_from_voice(
                    transcript=transcript,
                    student_name=str(body.get("studentName", "")),
                    teacher=str(body.get("teacher", "")),
                )
                self._send_json(HTTPStatus.OK, {"listing": result, "transcript": transcript})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc)})
            return

        if path == "/api/examples/clear":
            listings = load_listings()
            kept = [x for x in listings if not x.get("isExample")]
            write_listings(kept)
            settings = load_settings()
            settings["examplesInitialized"] = True
            save_settings(settings)
            self._send_json(HTTPStatus.OK, {"listings": kept, "removed": len(listings) - len(kept)})
            return

        if path == "/api/examples/load":
            listings = load_listings()
            updated = append_missing_examples(listings)
            write_listings(updated)
            self._send_json(HTTPStatus.OK, {"listings": updated})
            return

        if path == "/api/listings":
            try:
                listings = load_listings()
                item = normalize_listing_payload(body)
                listings.insert(0, item)
                write_listings(listings)
                self._send_json(HTTPStatus.CREATED, {"listing": item})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})

    def do_PUT(self) -> None:
        path = self.path.split("?", 1)[0]
        if not path.startswith("/api/listings/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})
            return

        listing_id = path.removeprefix("/api/listings/").strip("/")
        try:
            body = self._read_json_body()
            listings = load_listings()
            idx = next((i for i, x in enumerate(listings) if x.get("id") == listing_id), None)
            if idx is None:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "House not found"})
                return
            updated = normalize_listing_payload(body, existing=listings[idx])
            listings[idx] = updated
            write_listings(listings)
            self._send_json(HTTPStatus.OK, {"listing": updated})
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    def do_DELETE(self) -> None:
        path = self.path.split("?", 1)[0]
        if not path.startswith("/api/listings/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})
            return

        listing_id = path.removeprefix("/api/listings/").strip("/")
        listings = load_listings()
        remaining = [x for x in listings if x.get("id") != listing_id]
        if len(remaining) == len(listings):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "House not found"})
            return
        write_listings(remaining)
        self._send_json(HTTPStatus.OK, {"deleted": listing_id})


def main() -> None:
    parser = argparse.ArgumentParser(description="Gingllow local server")
    parser.add_argument("--host", default=HOST, help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=PORT, help="Bind port (default: 8765)")
    args = parser.parse_args()

    ensure_storage()
    server = ThreadingHTTPServer((args.host, args.port), GingllowHandler)
    key_status = "configured" if get_openai_key() else "not set yet (set in UI or OPENAI_API_KEY)"
    print(f"Gingllow running at http://{args.host}:{args.port}/gingllow/")
    print(f"OpenAI key: {key_status} | Model: {OPENAI_MODEL}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Gingllow server.")
        server.server_close()


if __name__ == "__main__":
    main()
