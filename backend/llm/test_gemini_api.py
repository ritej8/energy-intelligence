import os
from dotenv import load_dotenv
from google import genai

# Load environment variables from .env
from pathlib import Path
import json
from pathlib import Path
project_root = Path(__file__).resolve().parents[2]
load_dotenv(project_root / ".env")
# Locate the project root
project_root = Path(__file__).resolve().parents[2]

# Load LLM configuration
config_path = project_root / "config" / "llm.json"

with open(config_path, "r", encoding="utf-8") as file:
    config = json.load(file)
# Retrieve the API key
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY not found")

# Initialize Gemini client
client = genai.Client(api_key=api_key)

# Send a simple request
response = client.models.generate_content(
    model=config["model"],
    contents="Reply with OK only."
)

# Display the response
print("Response:", response.text)

# Display token usage
print("Input tokens:", response.usage_metadata.prompt_token_count)
print("Output tokens:", response.usage_metadata.candidates_token_count)
print("Total tokens:", response.usage_metadata.total_token_count)

print("Provider:", config["provider"])
print("Model:", config["model"])
print("Timeout:", config["timeout"])
print("Max retries:", config["max_retries"])