# ============================================
# test_setup.py — Your first Python script!
# This checks that everything is installed correctly.
# ============================================

# Step 1: Import the libraries we installed
import requests          # Talks to the internet
import pandas as pd      # Handles data tables
from dotenv import load_dotenv  # Reads our secret .env file
import os                # Accesses system stuff

# Step 2: Load your secret API keys from .env file
load_dotenv()

# Step 3: Check Python libraries work
print("=" * 50)
print("🐍 SETUP VERIFICATION")
print("=" * 50)
print("")
print("✅ requests library loaded — can talk to APIs")
print("✅ pandas library loaded — can handle data")
print("✅ dotenv library loaded — can read secret keys")

# Step 4: Check API keys are loaded
groww_key = os.getenv("GROWW_API_KEY")
anthropic_key = os.getenv("ANTHROPIC_API_KEY")

if groww_key and groww_key != "paste_your_groww_api_key_here":
    print(f"✅ Groww API Key loaded (starts with: {groww_key[:8]}...)")
else:
    print("❌ Groww API Key NOT found — check your .env file")

if anthropic_key and anthropic_key != "paste_your_sk-ant_key_here":
    print(f"✅ Anthropic API Key loaded (starts with: {anthropic_key[:10]}...)")
else:
    print("❌ Anthropic API Key NOT found — check your .env file")

# Step 5: Test internet connection
print("")
print("🌐 Testing internet connection...")
try:
    response = requests.get("https://api.mfapi.in/mf/119551", timeout=10)
    if response.status_code == 200:
        data = response.json()
        fund_name = data.get("meta", {}).get("fund_house", "Unknown")
        nav = data["data"][0]["nav"]
        print(f"✅ Internet works! Fetched sample MF data:")
        print(f"   Fund: {fund_name}")
        print(f"   Latest NAV: ₹{nav}")
    else:
        print(f"⚠️  Got response but status code: {response.status_code}")
except Exception as e:
    print(f"❌ Internet test failed: {e}")

# Step 6: Test Claude AI connection
print("")
print("🤖 Testing Claude AI connection...")
try:
    headers = {
        "x-api-key": anthropic_key,
        "content-type": "application/json",
        "anthropic-version": "2023-06-01"
    }
    body = {
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 100,
        "messages": [
            {"role": "user", "content": "Say 'Hello Sai Nithin! Your AI Stock Agent is ready!' and nothing else."}
        ]
    }
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers=headers,
        json=body,
        timeout=30
    )
    if response.status_code == 200:
        reply = response.json()["content"][0]["text"]
        print(f"✅ Claude AI says: {reply}")
    else:
        error = response.json().get("error", {}).get("message", "Unknown error")
        print(f"❌ Claude API error: {error}")
except Exception as e:
    print(f"❌ Claude test failed: {e}")

print("")
print("=" * 50)
print("🏁 SETUP CHECK COMPLETE")
print("=" * 50)
print("")
print("If you see all ✅ above, you're ready for Phase 1!")
print("If any ❌ appeared, fix that step and run this again.")
print("")
print("Next: We'll build your Portfolio Monitor Agent 📊")