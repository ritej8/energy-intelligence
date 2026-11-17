"""Manual check that the Gemini key and model work. NOT a pytest test.

Run from the repository root:   python scripts/smoke_gemini.py
Needs: a .env file with GEMINI_API_KEY, and config/llm.json with provider, model, timeout, max_retries.
"""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

ROOT = Path(__file__).resolve().parents[1]      # scripts/ is directly under the repo root


def main():
    load_dotenv(ROOT / ".env")
    config = json.loads((ROOT / "config" / "llm.json").read_text(encoding="utf-8"))

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY not found: check your .env file")

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(model=config["model"], contents="Reply with OK only.")

    usage = response.usage_metadata
    print("Response:", response.text)
    print("Tokens (input / output / total):",
          usage.prompt_token_count, usage.candidates_token_count, usage.total_token_count)
    print("Provider:", config["provider"], "| Model:", config["model"],
          "| Timeout:", config["timeout"], "| Max retries:", config["max_retries"])


if __name__ == "__main__":
    main()
