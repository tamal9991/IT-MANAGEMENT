"""Loads settings from backend/.env so the LLM provider can be swapped without code changes."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
LLM_CACHE = os.getenv("LLM_CACHE", "1") == "1"
# Extra sites the sandbox agent may download from with fetch_url. Sites the user names in a task (as a full
# http(s) URL) are always allowed for that task. Comma list such as "example.com,api.github.com" (a domain also
# allows its subdomains); "*" allows any public site, which lets injected text exfiltrate data: avoid it.
FETCH_ALLOWED_DOMAINS = [d.strip().lower() for d in os.getenv("FETCH_ALLOWED_DOMAINS", "").split(",") if d.strip()]
CRITIC = os.getenv("CRITIC", "1") == "1"  # second LLM reviews every new tool; turn off to save quota
DATA_DIR = Path(os.getenv("DATA_DIR", BACKEND_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
