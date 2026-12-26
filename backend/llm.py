"""Gemini client with back-off for free-tier rate limits and safe JSON parsing."""
import json
import os
import re
import time
from google import genai
from google.genai import errors, types


def _parse_json(raw):
    text = (raw or "").strip()
    if not text:
        raise ValueError("Model returned an empty response")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object from model")
    return data


class Gemini:
    def __init__(self):
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is missing. Add it to .env")
        self.client = genai.Client(api_key=key)
        self.model = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
        self.embed_model = os.getenv("EMBED_MODEL") or "gemini-embedding-2"

    def _retry(self, call):
        for wait in (5, 15, 40, None):
            try:
                return call()
            except errors.APIError as error:
                if wait is None or error.code not in (429, 500, 503):
                    raise
                time.sleep(wait)

    def json(self, prompt):
        config = types.GenerateContentConfig(response_mime_type="application/json")
        reply = self._retry(lambda: self.client.models.generate_content(
            model=self.model, contents=prompt, config=config))
        return _parse_json(reply.text)

    def embed(self, texts):
        vectors = []
        for start in range(0, len(texts), 50):
            # One Content per text: gemini-embedding-2 merges a plain list into ONE vector.
            batch = [types.Content(parts=[types.Part(text=t)]) for t in texts[start:start + 50]]
            reply = self._retry(lambda: self.client.models.embed_content(
                model=self.embed_model, contents=batch))
            vectors += [list(e.values) for e in reply.embeddings]
        if len(vectors) != len(texts):
            raise RuntimeError("Embedding count does not match text count")
        return vectors
