#!/usr/bin/env python3
"""
Example script demonstrating the DigitalOcean NLP Parser with Groq integration
"""

import asyncio
import httpx
from src.nlp_parser import DigitalOceanNLPParser
from src.models import NLPAnalysisRequest
from src.config import config


async def test_groq_nlp_analysis():
    """Test the NLP analysis functionality with Groq"""
    
    # Initialize the parser (will use Groq if API key is available)
    parser = DigitalOceanNLPParser()
    
    print("=== DigitalOcean NLP Parser with Groq Test ===\n")
    print(f"Groq LLM initialized: {parser.llm is not None}")
    print(f"Groq model: {config.get('groq.model', 'Not configured')}")
    print(f"Temperature: {config.get('groq.temperature', 'Not configured')}")
    print()
    
    # Test cases
    test_inputs = [
        "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04",
        "I need a basic 4GB server in New York called 'web-app'",
        "Set up a large droplet in Singapore with Debian",
        "Create a droplet with GPU in Amsterdam",
        "I want a server"  # This should show missing parameters
    ]
    
    for i, user_input in enumerate(test_inputs, 1):
        print(f"Test {i}: '{user_input}'")
        print("-" * 50)
        
        # Analyze the input
        analysis = parser.analyze_user_input(user_input)
        
        print(f"Extracted Name: {analysis.extracted_name}")
        print(f"Extracted Region: {analysis.extracted_region}")
        print(f"Extracted Size: {analysis.extracted_size}")
        print(f"Extracted Image: {analysis.extracted_image}")
        print(f"Confidence Score: {analysis.confidence_score:.2f}")
        print(f"Missing Parameters: {analysis.missing_parameters}")
        
        if analysis.suggestions:
            print("Suggestions:")
            for suggestion in analysis.suggestions:
                print(f"  - {suggestion}")
        
        # Try to create a droplet request
        droplet_request = parser.create_droplet_request(analysis)
        if droplet_request:
            print(f"✅ Generated Droplet Request: {droplet_request.name} ({droplet_request.region.value}, {droplet_request.size.value}, {droplet_request.image.value})")
        else:
            print("❌ Could not generate droplet request - missing parameters")
        
        print("\n")


async def test_api_endpoints():
    """Test the FastAPI endpoints with Groq integration"""
    
    base_url = "http://localhost:8000"
    
    print("=== API Endpoint Tests with Groq ===\n")
    
    async with httpx.AsyncClient() as client:
        # Test health endpoint
        try:
            response = await client.get(f"{base_url}/health")
            print(f"Health Check: {response.status_code} - {response.json()}")
        except httpx.ConnectError:
            print("❌ API server not running. Start it with: uv run uvicorn src.main:app --reload")
            return
        
        # Test create-from-text endpoint (uses environment API token)
        test_request = {
            "user_input": "Create a GPU droplet named 'groq-test-server' in Toronto with Ubuntu 25.04"
        }
        
        try:
            response = await client.post(f"{base_url}/create-from-text", json=test_request)
            print(f"Create from Text Endpoint: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Success: {data['success']}")
                print(f"Message: {data['message']}")
                if data.get('droplet_request'):
                    req = data['droplet_request']
                    print(f"Generated Request: {req['name']} ({req['region']}, {req['size']}, {req['image']})")
        except Exception as e:
            print(f"Create from text endpoint error: {e}")
        
        # Test configuration endpoint
        try:
            response = await client.get(f"{base_url}/")
            print(f"Root endpoint: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Available endpoints: {list(data.get('endpoints', {}).keys())}")
        except Exception as e:
            print(f"Root endpoint error: {e}")


def test_configuration():
    """Test configuration loading"""
    print("=== Configuration Test ===\n")
    
    print(f"Groq Configuration:")
    print(f"  Model: {config.get('groq.model')}")
    print(f"  Temperature: {config.get('groq.temperature')}")
    print(f"  Max Tokens: {config.get('groq.max_tokens')}")
    print(f"  Timeout: {config.get('groq.timeout')}")
    print()
    
    print(f"DigitalOcean Configuration:")
    print(f"  API Token: {'Set' if config.get('digitalocean.api_token') else 'Not set'}")
    print(f"  VPC UUID: {config.get('digitalocean.vpc_uuid', 'Not set')}")
    print(f"  Default Region: {config.get('digitalocean.default_region')}")
    print()
    
    print(f"NLP Parser Configuration:")
    print(f"  Confidence Threshold: {config.get('nlp_parser.confidence_threshold')}")
    print(f"  Enable LLM Extraction: {config.get('nlp_parser.enable_llm_extraction')}")
    print(f"  Enable Regex Fallback: {config.get('nlp_parser.enable_regex_fallback')}")
    print()
    
    print(f"API Configuration:")
    print(f"  Host: {config.get('api.host')}")
    print(f"  Port: {config.get('api.port')}")
    print(f"  Reload: {config.get('api.reload')}")
    print()


def main():
    """Main function to run all tests"""
    print("DigitalOcean NLP Parser with Groq - Example Usage\n")
    
    # Test configuration
    test_configuration()
    
    # Test NLP analysis
    asyncio.run(test_groq_nlp_analysis())
    
    # Test API endpoints
    asyncio.run(test_api_endpoints())


if __name__ == "__main__":
    main()


