#!/usr/bin/env python3
"""Quick test to check Perplexity API format"""

import httpx
import os
import json
from dotenv import load_dotenv

load_dotenv()

async def test_perplexity_api():
    api_key = os.getenv('API_KEY')
    api_url = os.getenv('API_URL', 'https://api.perplexity.ai/chat/completions')
    
    print(f"API URL: {api_url}")
    print(f"API Key: {api_key[:10]}..." if api_key else "No API key found")
    
    client = httpx.AsyncClient(
        timeout=30.0,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    )
    
    # Try likely Claude Sonnet model identifiers via Perplexity
    models_to_try = [
        "claude-sonnet-4-20250514",  # user's preferred naming
        "claude-3-5-sonnet-20241022", # dated variant
        "claude-3.5-sonnet",          # common alias
        "claude-sonnet-4.5",          # user's exact text
        "sonar"                        # Perplexity native fallback
    ]
    
    for model in models_to_try:
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": "Say hello"
                }
            ]
        }
        
        print("\n" + "="*60)
        print(f"Testing model: {model}")
        print("="*60)
        print(f"Payload: {json.dumps(payload, indent=2)}")
        
        try:
            response = await client.post(api_url, json=payload)
            print(f"Status Code: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                preview = data.get('choices', [{}])[0].get('message', {}).get('content', '')
                print(f"✅ SUCCESS with model: {model}")
                print(f"Response preview: {preview[:100]}...")
                print(f"\n🎉 USE THIS MODEL: {model}")
                break
            else:
                try:
                    err = response.json()
                    msg = err.get('error', {}).get('message', response.text)
                except Exception:
                    msg = response.text
                print(f"❌ Failed for {model}: {msg[:300]}")
        
        except Exception as e:
            print(f"❌ Exception for {model}: {str(e)[:300]}")
    
    await client.aclose()

if __name__ == "__main__":
    import asyncio
    asyncio.run(test_perplexity_api())
