#!/usr/bin/env python3
"""
FCG Configuration Test Script
Verifies all components are properly configured and ready for production
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient
import tweepy
import google.generativeai as genai
import json

# Add parent directory to path
sys.path.append(str(Path(__file__).parent))

# Load environment variables
env_path = Path(__file__).parent / 'config' / '.env'
load_dotenv(env_path)

# Color codes for terminal output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
ENDC = '\033[0m'

def print_header(text):
    """Print a section header."""
    print(f"\n{BLUE}{'='*60}{ENDC}")
    print(f"{BLUE}{text}{ENDC}")
    print(f"{BLUE}{'='*60}{ENDC}")

def print_success(text):
    """Print success message."""
    print(f"{GREEN}✓ {text}{ENDC}")

def print_error(text):
    """Print error message."""
    print(f"{RED}✗ {text}{ENDC}")

def print_warning(text):
    """Print warning message."""
    print(f"{YELLOW}⚠ {text}{ENDC}")

def test_environment_variables():
    """Test that all required environment variables are set."""
    print_header("Testing Environment Variables")

    required_vars = {
        'Core': [
            'GEMINI_API_KEY',
            'MONGODB_URI',
            'MONGODB_DATABASE'
        ],
        'X API': [
            'X_API_KEY',
            'X_API_KEY_SECRET',
            'X_ACCESS_TOKEN',
            'X_ACCESS_TOKEN_SECRET',
            'X_BEARER_TOKEN',
            'X_BOT_USERNAME'
        ],
        'Google Search': [
            'GOOGLE_SEARCH_API_KEY',
            'GOOGLE_SEARCH_ENGINE_ID'
        ],
        'Service Config': [
            'BATCH_SIZE',
            'POLL_INTERVAL',
            'LOCK_TIMEOUT_MINUTES',
            'LOG_LEVEL',
            'ENVIRONMENT'
        ]
    }

    all_good = True
    for category, vars in required_vars.items():
        print(f"\n{category}:")
        for var in vars:
            value = os.getenv(var)
            if value:
                # Mask sensitive values
                if 'KEY' in var or 'SECRET' in var or 'TOKEN' in var or 'URI' in var:
                    display_value = value[:8] + '...' if len(value) > 8 else '***'
                else:
                    display_value = value
                print_success(f"{var}: {display_value}")
            else:
                print_error(f"{var}: NOT SET")
                all_good = False

    return all_good

def test_mongodb_connection():
    """Test MongoDB connection."""
    print_header("Testing MongoDB Connection")

    try:
        uri = os.getenv('MONGODB_URI')
        database_name = os.getenv('MONGODB_DATABASE', 'signify_fcg')

        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        # Test connection
        client.server_info()

        print_success(f"Connected to MongoDB cluster")

        # Check database
        db = client[database_name]
        collections = db.list_collection_names()
        print_success(f"Database '{database_name}' accessible")

        # Check or create collection
        if 'signify_fcg_pipeline' not in collections:
            print_warning("Collection 'signify_fcg_pipeline' doesn't exist (will be created on first use)")
        else:
            doc_count = db.signify_fcg_pipeline.count_documents({})
            print_success(f"Collection 'signify_fcg_pipeline' exists ({doc_count} documents)")

        client.close()
        return True

    except Exception as e:
        print_error(f"MongoDB connection failed: {e}")
        return False

def test_x_api_credentials():
    """Test X (Twitter) API credentials."""
    print_header("Testing X API Credentials")

    try:
        # Test OAuth 2.0 with full credentials (matches fcg_xbot.py implementation)
        client = tweepy.Client(
            bearer_token=os.getenv('X_BEARER_TOKEN'),
            consumer_key=os.getenv('X_API_KEY'),
            consumer_secret=os.getenv('X_API_KEY_SECRET'),
            access_token=os.getenv('X_ACCESS_TOKEN'),
            access_token_secret=os.getenv('X_ACCESS_TOKEN_SECRET'),
            wait_on_rate_limit=True
        )

        # Get authenticated user
        me = client.get_me()
        if me and me.data:
            print_success(f"Authenticated as @{me.data.username} (ID: {me.data.id})")

        # Test search capability
        test_query = f"@{os.getenv('X_BOT_USERNAME', 'SignifyNews')} -from:{os.getenv('X_BOT_USERNAME', 'SignifyNews')}"
        tweets = client.search_recent_tweets(query=test_query, max_results=10)
        print_success(f"Search API working (found {len(tweets.data) if tweets.data else 0} recent mentions)")

        # Test OAuth 1.0a for v1.1 API
        auth = tweepy.OAuthHandler(
            os.getenv('X_API_KEY'),
            os.getenv('X_API_KEY_SECRET')
        )
        auth.set_access_token(
            os.getenv('X_ACCESS_TOKEN'),
            os.getenv('X_ACCESS_TOKEN_SECRET')
        )
        api = tweepy.API(auth, wait_on_rate_limit=True)

        # Verify credentials
        verify = api.verify_credentials()
        if verify:
            print_success(f"OAuth 1.0a authentication successful")

        return True

    except Exception as e:
        print_error(f"X API authentication failed: {e}")
        return False

def test_gemini_api():
    """Test Gemini API configuration."""
    print_header("Testing Gemini API")

    try:
        api_key = os.getenv('GEMINI_API_KEY')
        genai.configure(api_key=api_key)

        # List available models
        models = genai.list_models()
        gemini_models = [m.name for m in models if 'gemini' in m.name.lower()]

        if gemini_models:
            print_success(f"Gemini API configured, {len(gemini_models)} models available")

            # Test with a simple prompt
            model = genai.GenerativeModel('gemini-2.0-flash-exp')
            response = model.generate_content("Test: Reply with 'OK'")

            if response and response.text:
                print_success("Gemini API test successful")
                return True
        else:
            print_error("No Gemini models available")
            return False

    except Exception as e:
        print_error(f"Gemini API test failed: {e}")
        return False

def test_google_search_api():
    """Test Google Search API configuration."""
    print_header("Testing Google Search API")

    try:
        import aiohttp
        import asyncio

        api_key = os.getenv('GOOGLE_SEARCH_API_KEY')
        search_engine_id = os.getenv('GOOGLE_SEARCH_ENGINE_ID')

        async def test_search():
            url = "https://www.googleapis.com/customsearch/v1"
            params = {
                'key': api_key,
                'cx': search_engine_id,
                'q': 'test query',
                'num': 1
            }

            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        total_results = data.get('searchInformation', {}).get('totalResults', '0')
                        print_success(f"Google Search API working ({total_results} results)")
                        return True
                    else:
                        error = await response.text()
                        print_error(f"Google Search API failed: {error}")
                        return False

        return asyncio.run(test_search())

    except Exception as e:
        print_error(f"Google Search API test failed: {e}")
        return False

def test_file_structure():
    """Test that all required files and directories exist."""
    print_header("Testing File Structure")

    required_items = {
        'Directories': [
            'services',
            'models',
            'config',
            'tests',
            'docs',
            'logs'
        ],
        'Service Files': [
            'services/base_fcg_service.py',
            'services/fcg_gemini_service.py',
            'services/gemini_prompt_engine.py',
            'services/fcg_xbot.py'
        ],
        'Config Files': [
            'config/.env',
            'config/deployment.yaml',
            'config/signify-fcg-gemini.service'
        ],
        'Run Scripts': [
            'run_fcg_gemini.py',
            'run_fcg_xbot.py',
            'run_all.sh',
            'deploy.sh'
        ],
        'Docker Files': [
            'Dockerfile',
            'docker-compose.yml'
        ],
        'Documentation': [
            'README.md',
            'requirements.txt',
            'docs/FCG_ARCHITECTURE.md'
        ]
    }

    all_good = True
    for category, items in required_items.items():
        print(f"\n{category}:")
        for item in items:
            path = Path(item)
            if path.exists():
                print_success(f"{item}")
            else:
                print_error(f"{item} - NOT FOUND")
                all_good = False

    return all_good

def main():
    """Run all configuration tests."""
    print("\n" + "="*60)
    print("     FCG CONFIGURATION TEST SUITE")
    print("="*60)

    results = {
        'Environment Variables': test_environment_variables(),
        'MongoDB Connection': test_mongodb_connection(),
        'X API Credentials': test_x_api_credentials(),
        'Gemini API': test_gemini_api(),
        'Google Search API': test_google_search_api(),
        'File Structure': test_file_structure()
    }

    # Summary
    print_header("Test Summary")

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for test_name, result in results.items():
        if result:
            print_success(f"{test_name}")
        else:
            print_error(f"{test_name}")

    print(f"\n{BLUE}{'='*60}{ENDC}")
    if passed == total:
        print(f"{GREEN}✓ ALL TESTS PASSED ({passed}/{total}){ENDC}")
        print(f"{GREEN}✓ FCG is PRODUCTION READY!{ENDC}")
        print("\nNext steps:")
        print("1. Local testing: ./run_all.sh")
        print("2. Docker deployment: docker-compose up")
        print("3. AWS deployment: ./deploy.sh")
    else:
        print(f"{RED}✗ TESTS FAILED ({passed}/{total} passed){ENDC}")
        print(f"{YELLOW}Please fix the failing tests before deployment{ENDC}")
    print(f"{BLUE}{'='*60}{ENDC}\n")

    return 0 if passed == total else 1


if __name__ == "__main__":
    exit(main())