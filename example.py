#!/usr/bin/env python3
"""
Example script demonstrating the DigitalOcean NLP Parser functionality
"""

import asyncio
import httpx
from src.nlp_parser import DigitalOceanNLPParser
from src.models import NLPAnalysisRequest


async def test_nlp_analysis():
    """Test the NLP analysis functionality"""
    
    # Initialize the parser
    parser = DigitalOceanNLPParser()
    
    # Test cases
    test_inputs = [
        "Create a GPU droplet named 'ai-server' in Toronto with Ubuntu 25.04",
        "I need a basic 4GB server in New York called 'web-app'",
        "Set up a large droplet in Singapore with Debian",
        "Create a droplet with GPU in Amsterdam",
        "I want a server"  # This should show missing parameters
    ]
    
    print("=== DigitalOcean NLP Parser Test ===\n")
    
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
    """Test the FastAPI endpoints"""
    
    base_url = "http://localhost:8000"
    
    print("=== API Endpoint Tests ===\n")
    
    async with httpx.AsyncClient() as client:
        # Test health endpoint
        try:
            response = await client.get(f"{base_url}/health")
            print(f"Health Check: {response.status_code} - {response.json()}")
        except httpx.ConnectError:
            print("❌ API server not running. Start it with: uv run uvicorn src.main:app --reload")
            return
        
        # Test analyze endpoint
        test_request = {
            "user_input": "Create a GPU droplet named 'test-server' in Toronto with Ubuntu 25.04",
            "api_token": "dummy_token"
        }
        
        try:
            response = await client.post(f"{base_url}/analyze", json=test_request)
            print(f"Analyze Endpoint: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Success: {data['success']}")
                print(f"Message: {data['message']}")
                if data['droplet_request']:
                    req = data['droplet_request']
                    print(f"Generated Request: {req['name']} ({req['region']}, {req['size']}, {req['image']})")
        except Exception as e:
            print(f"Analyze endpoint error: {e}")
        
        # Test available options endpoint
        try:
            response = await client.get(f"{base_url}/available-options")
            print(f"Available Options: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"Regions: {len(data['regions'])} available")
                print(f"Sizes: {len(data['sizes'])} available")
                print(f"Images: {len(data['images'])} available")
        except Exception as e:
            print(f"Available options error: {e}")


def main():
    """Main function to run all tests"""
    print("DigitalOcean NLP Parser - Example Usage\n")
    
    # Test NLP analysis
    asyncio.run(test_nlp_analysis())
    
    # Test API endpoints
    asyncio.run(test_api_endpoints())


if __name__ == "__main__":
    main()


