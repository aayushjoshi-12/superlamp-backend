#!/usr/bin/env python3
"""
Example script demonstrating the DigitalOcean NLP Parser with Pydantic output parser
"""

import asyncio
import httpx
from src.nlp_parser import DigitalOceanNLPParser
from src.models import NLPAnalysisRequest
from src.config import config


async def test_pydantic_extraction():
    """Test the Pydantic-based parameter extraction"""
    
    # Initialize the parser
    parser = DigitalOceanNLPParser()
    
    print("=== DigitalOcean NLP Parser with Pydantic Output Parser ===\n")
    print(f"Groq LLM initialized: {parser.llm is not None}")
    print(f"Pydantic output parser initialized: {parser.output_parser is not None}")
    print(f"Groq model: {config.get('groq.model', 'Not configured')}")
    print(f"Temperature: {config.get('groq.temperature', 'Not configured')}")
    print()
    
    # Test cases
    test_inputs = [
        "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04",
        "I need a basic 4GB server in New York called 'web-app'",
        "Set up a large droplet in Singapore with Debian",
        "Create a droplet with GPU in Amsterdam",
        "I want a server",  # This should show missing parameters
        "Build me a medium server in London running Ubuntu 24.04",
        "Deploy a small instance in Frankfurt with CentOS"
    ]
    
    for i, user_input in enumerate(test_inputs, 1):
        print(f"Test {i}: '{user_input}'")
        print("-" * 60)
        
        # Analyze the input using Pydantic extraction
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
    """Test the FastAPI endpoints with Pydantic extraction"""
    
    base_url = "http://localhost:8000"
    
    print("=== API Endpoint Tests with Pydantic Extraction ===\n")
    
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
            "user_input": "Create a GPU droplet named 'pydantic-test-server' in Toronto with Ubuntu 25.04"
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
        
        # Test analyze endpoint
        test_analyze_request = {
            "user_input": "I need a medium server in London with Ubuntu 24.04",
            "api_token": "dummy_token"
        }
        
        try:
            response = await client.post(f"{base_url}/analyze", json=test_analyze_request)
            print(f"Analyze Endpoint: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Success: {data['success']}")
                print(f"Confidence: {data['analysis']['confidence_score']}")
                print(f"Missing: {data['analysis']['missing_parameters']}")
        except Exception as e:
            print(f"Analyze endpoint error: {e}")


def test_pydantic_model():
    """Test the Pydantic extraction model directly"""
    from src.nlp_parser import DigitalOceanNLPParser
    
    print("=== Direct Pydantic Model Test ===\n")
    
    parser = DigitalOceanNLPParser()
    
    test_input = "Create a GPU droplet named 'direct-test' in Singapore with Debian 12"
    
    # Test direct Pydantic extraction
    extracted = parser.extract_parameters_with_pydantic(test_input)
    
    print(f"Input: {test_input}")
    print(f"Extracted Name: {extracted.name}")
    print(f"Extracted Region: {extracted.region}")
    print(f"Extracted Size: {extracted.size}")
    print(f"Extracted Image: {extracted.image}")
    print(f"Confidence: {extracted.confidence}")
    print(f"Reasoning: {extracted.reasoning}")
    print()


def main():
    """Main function to run all tests"""
    print("DigitalOcean NLP Parser with Pydantic Output Parser - Example Usage\n")
    
    # Test direct Pydantic model
    test_pydantic_model()
    
    # Test Pydantic extraction
    asyncio.run(test_pydantic_extraction())
    
    # Test API endpoints
    asyncio.run(test_api_endpoints())


if __name__ == "__main__":
    main()


