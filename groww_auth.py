# ============================================
# groww_auth.py — Handles Groww API Login
# This gets your "access token" (like a 
# temporary password) that expires daily.
# ============================================

from growwapi import GrowwAPI
from dotenv import load_dotenv
import os
import json
from datetime import datetime

# Load secret keys from .env file
load_dotenv()

def get_groww_client():
    """
    Logs into Groww and returns a ready-to-use client.
    Think of this like opening the Groww app on your phone.
    """
    
    # Read your API keys from .env
    api_key = os.getenv("GROWW_API_KEY")
    api_secret = os.getenv("GROWW_API_SECRET")
    
    # Check if keys exist
    if not api_key or not api_secret:
        print("❌ ERROR: Groww API keys not found!")
        print("   Make sure your .env file has:")
        print("   GROWW_API_KEY=your_key")
        print("   GROWW_API_SECRET=your_secret")
        return None
    
    try:
        # Step 1: Get access token using your API key + secret
        print("🔐 Logging into Groww...")
        access_token = GrowwAPI.get_access_token(
            api_key=api_key, 
            secret=api_secret
        )
        
        # Step 2: Create the Groww client with the token
        groww = GrowwAPI(access_token)
        
        print("✅ Successfully connected to Groww!")
        print(f"   Login time: {datetime.now().strftime('%I:%M %p, %d %b %Y')}")
        print(f"   ⚠️  Token expires at 6:00 AM IST tomorrow")
        print()
        
        return groww
        
    except Exception as e:
        error_msg = str(e)
        print(f"❌ Login failed: {error_msg}")
        print()
        
        if "approval" in error_msg.lower() or "pending" in error_msg.lower():
            print("👉 FIX: Go to cloud.groww.in/apikeys")
            print("   and approve today's API session.")
        elif "invalid" in error_msg.lower():
            print("👉 FIX: Check your API key and secret")
            print("   in the .env file. They might be wrong.")
        else:
            print("👉 FIX: Make sure you have an active")
            print("   Groww API subscription (Free Trial or paid).")
        
        return None


# ---- Run this file directly to test login ----
if __name__ == "__main__":
    print("=" * 50)
    print("🔐 GROWW LOGIN TEST")
    print("=" * 50)
    print()
    
    client = get_groww_client()
    
    if client:
        print("🎉 Login successful! You're ready for the")
        print("   next step: portfolio_monitor.py")
    else:
        print("Fix the error above and try again.")