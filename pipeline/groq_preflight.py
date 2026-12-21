
import os
import sys
import requests

model = os.getenv("GROQ_MODEL", "").strip()
key = os.getenv("GROQ_API_KEY_1", "").strip()

if os.getenv("VM_FREE_TIER_CONFIRMED") != "1":
    sys.exit("STOP: Free-tier confirmation required.")

if not model:
    sys.exit("STOP: Configure GROQ_MODEL repository variable.")

if not key:
    sys.exit("STOP: GROQ_API_KEY_1 is missing.")

try:
    response = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": "Bearer " + key},
        timeout=15
    )
except requests.RequestException:
    sys.exit("STOP: Groq connection failed.")

if not response.ok:
    sys.exit(
        f"STOP: Groq model discovery HTTP {response.status_code}"
    )

available = {
    item["id"]
    for item in response.json().get("data", [])
    if item.get("id")
}

if model not in available:
    print("Configured model unavailable:", model)
    print("Available model IDs:")
    for item in sorted(available):
        print(" -", item)

    sys.exit(
        "STOP: Select an available, confirmed free-tier model."
    )

print("PASS: Configured Groq model is available:", model)
print("PASS: No automatic model fallback enabled.")
