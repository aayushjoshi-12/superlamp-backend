import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
import httpx
from typing import List, Optional
from pydantic import BaseModel

load_dotenv()

from src.models import (
    NLPAnalysisRequest,
    NLPAnalysisResponse,
    DropletRequest, 
    DropletResponse,
    UserInputAnalysis
)
from src.docker_suggester import DockerSuggester
from pydantic import BaseModel
from src.nlp_parser import DigitalOceanNLPParser, create_parameter_extraction_workflow
from src.config import config
from src.auth import get_current_user
from src.cloud_init_templates import generate_user_data

class SimpleUserInput(BaseModel):
    """Simple request model for user input only"""
    user_input: str

class DropletConfigurationRequest(BaseModel):
    """Request model for droplet configuration from Next.js frontend"""
    user_input: str
    user_id: Optional[str] = None
    project_name: Optional[str] = None


class DockerSuggestionRequest(BaseModel):
    """Request model for Docker image/command suggestion"""
    user_input: str
    is_gpu: bool = False
    env_type: Optional[str] = None  # Comma-separated, e.g. "nodejs,bun"
    env_types: Optional[List[str]] = None  # ["nodejs", "bun"]

class DropletCreationResponse(BaseModel):
    """Response model for droplet creation"""
    success: bool
    message: str
    droplet_id: Optional[int] = None
    droplet_name: Optional[str] = None
    droplet_status: Optional[str] = None
    duration_minutes: Optional[int] = None
    analysis: Optional[UserInputAnalysis] = None
    error: Optional[str] = None

# Initialize FastAPI app
app = FastAPI(
    title="DigitalOcean Droplet NLP Parser",
    description="NLP-powered API for creating DigitalOcean droplets from natural language input",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize NLP parser and Docker suggester
nlp_parser = DigitalOceanNLPParser(groq_api_key=config.get("groq.api_key"))
docker_suggester = DockerSuggester(groq_api_key=config.get("groq.api_key"))

# DigitalOcean API configuration
DIGITALOCEAN_API_BASE = "https://api.digitalocean.com/v2"

def get_api_token() -> str:
    """Get DigitalOcean API token from configuration"""
    api_token = config.get("digitalocean.api_token")
    if not api_token:
        raise HTTPException(
            status_code=500,
            detail="API_TOKEN not found in configuration. Please set API_TOKEN in your .env file or config.yaml."
        )
    return api_token

async def delete_digitalocean_droplet(droplet_id: int, api_token: str) -> dict:
    """Delete a DigitalOcean droplet using the API"""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.delete(
                f"{DIGITALOCEAN_API_BASE}/droplets/{droplet_id}",
                headers=headers,
                timeout=30.0
            )
            response.raise_for_status()
            
            return {
                "success": True,
                "message": f"Droplet {droplet_id} deleted successfully",
                "droplet_id": droplet_id
            }
            
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return {
                    "success": False,
                    "message": f"Droplet {droplet_id} not found",
                    "droplet_id": droplet_id,
                    "error": "Droplet not found"
                }
            else:
                error_detail = f"DigitalOcean API error: {e.response.status_code} - {e.response.text}"
                raise HTTPException(status_code=e.response.status_code, detail=error_detail)
        except httpx.RequestError as e:
            raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")

async def list_digitalocean_droplets(api_token: str) -> dict:
    """List all DigitalOcean droplets"""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{DIGITALOCEAN_API_BASE}/droplets",
                headers=headers,
                params={"per_page": 200},  # Get up to 200 droplets
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            droplets = data.get("droplets", [])
            
            return {
                "total": len(droplets),
                "droplets": [
                    {
                        "id": d["id"],
                        "name": d["name"],
                        "status": d["status"],
                        "region": d["region"]["slug"],
                        "size": d["size"]["slug"],
                        "created_at": d["created_at"]
                    }
                    for d in droplets
                ]
            }
        except httpx.HTTPStatusError as e:
            error_detail = ""
            try:
                error_data = e.response.json()
                error_detail = error_data.get("message", str(e.response.text))
            except:
                error_detail = str(e.response.text) or str(e)
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"Failed to list droplets: {error_detail}"
            )
        except httpx.RequestError as e:
            raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")

async def create_digitalocean_droplet(droplet_request: DropletRequest, api_token: str, job_id: Optional[str] = None) -> DropletResponse:
    """Create a DigitalOcean droplet using the API"""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    
    # Determine if GPU droplet based on size slug
    is_gpu = droplet_request.size.value.startswith("gpu-")
    print(f"[DEBUG] [user_data] Droplet type: {'GPU' if is_gpu else 'CPU'} (size: {droplet_request.size.value})")
    
    # Get Next.js API URL from config or environment.
    # This URL is embedded in the droplet's user_data; the droplet must be able to reach it
    # (use a public URL like your dev tunnel or production origin, not localhost).
    nextjs_api_url = (
        config.get("nextjs.api_url") or 
        os.getenv("NEXTJS_API_URL") or 
        os.getenv("NEXT_PUBLIC_API_URL") or
        "http://localhost:3000/api"
    )
    # Ensure it ends with /api if it doesn't already
    if not nextjs_api_url.endswith("/api"):
        if nextjs_api_url.endswith("/"):
            nextjs_api_url = nextjs_api_url + "api"
        else:
            nextjs_api_url = nextjs_api_url + "/api"
    
    backend_url = nextjs_api_url
    print(f"[DEBUG] [user_data] Backend URL for config endpoint: {backend_url}")
    print(f"[DEBUG] [user_data] Job ID provided: {job_id}")
    print(f"[DEBUG] [user_data] Note: Droplet must reach this URL from the internet for log streaming. Dev tunnels that block external IPs will not receive logs.")
    
    # Generate user_data if not provided and job_id is available
    user_data = droplet_request.user_data
    user_data_provided = bool(user_data and user_data.strip())
    print(f"[DEBUG] [user_data] User_data already provided in request: {user_data_provided}")
    
    if not user_data and job_id:
        print(f"[DEBUG] [user_data] Generating user_data for {'GPU' if is_gpu else 'CPU'} droplet")
        print(f"[DEBUG] [user_data] Parameters - backend_url: {backend_url}, job_id: {job_id}, is_gpu: {is_gpu}")
        user_data = generate_user_data(backend_url, job_id, is_gpu)
        user_data_length = len(user_data)
        user_data_preview = user_data.split('\n')[:5]  # First 5 lines
        print(f"[DEBUG] [user_data] Generated user_data successfully")
        print(f"[DEBUG] [user_data] User_data length: {user_data_length} characters")
        print(f"[DEBUG] [user_data] User_data preview (first 5 lines):")
        for i, line in enumerate(user_data_preview, 1):
            print(f"[DEBUG] [user_data]   {i}: {line}")
        # Show key replacements
        if "{BACKEND_URL}" in user_data or "{JOB_ID}" in user_data:
            print(f"[DEBUG] [user_data] ⚠️ WARNING: Placeholders not replaced! Found {{BACKEND_URL}} or {{JOB_ID}} in user_data")
        else:
            print(f"[DEBUG] [user_data] ✓ Placeholders successfully replaced")
    elif user_data_provided:
        print(f"[DEBUG] [user_data] Using provided user_data (length: {len(user_data)} characters)")
    elif not job_id:
        print(f"[DEBUG] [user_data] ⚠️ No job_id provided, user_data will not be generated")
    
    payload = {
        "name": droplet_request.name,
        "region": droplet_request.region.value,
        "size": droplet_request.size.value,
        "image": droplet_request.image.value,
        "ssh_keys": droplet_request.ssh_keys or [],
        "backups": droplet_request.backups,
        "ipv6": droplet_request.ipv6,
        "monitoring": droplet_request.monitoring,
        "tags": droplet_request.tags or []
    }
    
    # Add user_data if available
    if user_data:
        payload["user_data"] = user_data
        print(f"[DEBUG] [user_data] ✓ User_data added to payload (length: {len(user_data)} characters)")
    else:
        print(f"[DEBUG] [user_data] ⚠️ No user_data in payload - droplet will be created without cloud-init script")
    
    # Add VPC UUID if configured and valid
    # Note: VPC is optional - if it fails, we'll try without it
    vpc_uuid = config.get("digitalocean.vpc_uuid")
    # Only add VPC if it's a valid UUID format and not empty
    if vpc_uuid and vpc_uuid.strip() and vpc_uuid != "":
        try:
            # Validate VPC UUID format (should be a UUID)
            import uuid
            uuid.UUID(vpc_uuid)  # This will raise ValueError if invalid
            payload["vpc_uuid"] = vpc_uuid
        except (ValueError, AttributeError):
            # Invalid VPC UUID format, skip it
            print(f"[WARNING] Invalid VPC UUID format: {vpc_uuid}, skipping VPC configuration")
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{DIGITALOCEAN_API_BASE}/droplets",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            droplet_data = data["droplet"]
            
            droplet_id = droplet_data["id"]
            print(f"[DEBUG] [user_data] ✓ Droplet created successfully via DigitalOcean API")
            print(f"[DEBUG] [user_data] Droplet ID: {droplet_id} (type: {type(droplet_id)})")
            print(f"[DEBUG] [user_data] Droplet name: {droplet_data['name']}, Status: {droplet_data['status']}")
            print(f"[DEBUG] [user_data] User_data was {'included' if 'user_data' in payload else 'NOT included'} in creation request")
            
            return DropletResponse(
                id=droplet_id,
                name=droplet_data["name"],
                status=droplet_data["status"],
                region=droplet_data["region"]["slug"],
                size=droplet_data["size"]["slug"],
                image=droplet_data["image"]["slug"],
                ip_address=droplet_data.get("networks", {}).get("v4", [{}])[0].get("ip_address") if droplet_data.get("networks", {}).get("v4") else None
            )
            
        except httpx.HTTPStatusError as e:
            # Get the actual error message from DigitalOcean
            error_detail = ""
            try:
                error_data = e.response.json()
                error_detail = error_data.get("message", "")
                if "errors" in error_data:
                    errors = error_data["errors"]
                    if isinstance(errors, list) and len(errors) > 0:
                        error_detail = errors[0].get("detail", str(errors))
                    elif isinstance(errors, dict):
                        error_detail = str(errors)
                if not error_detail:
                    error_detail = str(e.response.text)
            except:
                error_detail = str(e.response.text) or str(e)
            
            # If VPC error and VPC was included, try again without VPC
            if "vpc" in error_detail.lower() and "vpc_uuid" in payload:
                print(f"[WARNING] VPC error detected: {error_detail}. Retrying without VPC...")
                # Remove VPC and try again
                payload_without_vpc = {k: v for k, v in payload.items() if k != "vpc_uuid"}
                try:
                    retry_response = await client.post(
                        f"{DIGITALOCEAN_API_BASE}/droplets",
                        headers=headers,
                        json=payload_without_vpc,
                        timeout=30.0
                    )
                    retry_response.raise_for_status()
                    
                    data = retry_response.json()
                    droplet_data = data["droplet"]
                    
                    print(f"[INFO] Successfully created droplet without VPC")
                    return DropletResponse(
                        id=droplet_data["id"],
                        name=droplet_data["name"],
                        status=droplet_data["status"],
                        region=droplet_data["region"]["slug"],
                        size=droplet_data["size"]["slug"],
                        image=droplet_data["image"]["slug"],
                        ip_address=droplet_data.get("networks", {}).get("v4", [{}])[0].get("ip_address") if droplet_data.get("networks", {}).get("v4") else None
                    )
                except Exception as retry_error:
                    # If retry also fails, raise the original error
                    print(f"[ERROR] Retry without VPC also failed: {retry_error}")
            
            raise HTTPException(
                status_code=e.response.status_code,
                detail=f"DigitalOcean API error: {error_detail}"
            )
        except httpx.RequestError as e:
            raise HTTPException(status_code=500, detail=f"Request failed: {str(e)}")

@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "DigitalOcean Droplet NLP Parser API",
        "version": "1.0.0",
        "endpoints": {
            "analyze": "/analyze - Analyze user input and extract droplet parameters",
            "create_droplet": "/create-droplet - Create a DigitalOcean droplet",
            "create_from_text": "/create-from-text - Create droplet from text (uses env API_TOKEN)",
            "create_droplet_from_chat": "/create-droplet-from-chat - Create droplet from chat (Next.js frontend, requires auth)",
            "suggest_docker_config": "/suggest-docker-config - Suggest Docker image and command for a job (LLM-powered)",
            "delete_droplet": "/delete-droplet/{droplet_id} - Delete a DigitalOcean droplet",
            "analyze_and_create": "/analyze-and-create - Analyze and create in one step",
            "available_options": "/available-options - Get available regions, sizes, images",
            "health": "/health - Health check endpoint"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "DigitalOcean Droplet NLP Parser API"
    }

@app.get("/list-droplets")
async def list_droplets(api_token: str = Depends(get_api_token)):
    """List all DigitalOcean droplets"""
    try:
        result = await list_digitalocean_droplets(api_token)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list droplets: {str(e)}"
        )

@app.post("/analyze", response_model=NLPAnalysisResponse)
async def analyze(request: NLPAnalysisRequest):
    """
    Analyze user input and extract droplet parameters using Pydantic output parser
    """
    try:
        analysis = nlp_parser.analyze_user_input(request.user_input)
        
        return NLPAnalysisResponse(
            success=True,
            analysis=analysis,
            message="Analysis completed successfully"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Analysis failed: {str(e)}"
        )

@app.post("/create-droplet", response_model=DropletResponse)
async def create_droplet(request: DropletRequest, api_token: str = Depends(get_api_token)):
    """
    Create a DigitalOcean droplet
    """
    try:
        droplet_response = await create_digitalocean_droplet(request, api_token)
        return droplet_response
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Droplet creation failed: {str(e)}"
        )

@app.post("/create-from-text", response_model=dict)
async def create_droplet_from_text(request: SimpleUserInput):
    """
    Create a DigitalOcean droplet from natural language input
    Uses API_TOKEN from environment variables - no need to provide token in request
    """
    try:
        api_token = get_api_token()
        analysis = nlp_parser.analyze_user_input(request.user_input)
        if analysis.missing_parameters:
            return {
                "success": False,
                "message": f"Missing required parameters: {', '.join(analysis.missing_parameters)}",
                "analysis": analysis,
                "suggestions": analysis.suggestions
            }
        droplet_request = nlp_parser.create_droplet_request(analysis)
        if not droplet_request:
            return {
                "success": False,
                "message": "Failed to create droplet request",
                "analysis": analysis
            }
        droplet_response = await create_digitalocean_droplet(droplet_request, api_token)
        return {
            "success": True,
            "message": "Droplet created successfully",
            "analysis": analysis,
            "droplet_request": droplet_request,
            "droplet_response": droplet_response
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Create from text failed: {str(e)}"
        )


@app.post("/create-droplet-from-chat", response_model=DropletCreationResponse)
async def create_droplet_from_chat(
    request: DropletConfigurationRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Create a DigitalOcean droplet from chat input (for Next.js frontend)
    Requires Clerk authentication
    """
    try:
        # Get API token from environment
        api_token = get_api_token()
        
        # Analyze the user input using Pydantic extraction
        analysis = nlp_parser.analyze_user_input(request.user_input)
        
        if analysis.missing_parameters:
            return DropletCreationResponse(
                success=False,
                message=f"Missing required parameters: {', '.join(analysis.missing_parameters)}",
                analysis=analysis,
                error=f"Missing parameters: {', '.join(analysis.missing_parameters)}"
            )
        
        # Create droplet request
        droplet_request = nlp_parser.create_droplet_request(analysis)
        if not droplet_request:
            return DropletCreationResponse(
                success=False,
                message="Failed to create droplet request",
                analysis=analysis,
                error="Failed to create droplet request"
            )
        
        # Sanitize and add user context to droplet name if provided
        def sanitize_name(name: str) -> str:
            """Sanitize name to only contain valid hostname characters"""
            import re
            # Remove invalid characters and replace with hyphens
            sanitized = re.sub(r'[^a-zA-Z0-9.-]', '-', name)
            # Remove multiple consecutive hyphens
            sanitized = re.sub(r'-+', '-', sanitized)
            # Remove leading/trailing hyphens
            sanitized = sanitized.strip('-')
            # Ensure it's not empty and has a reasonable length
            if not sanitized:
                sanitized = "droplet"
            return sanitized[:63]  # DigitalOcean hostname limit
        
        # Build the final name
        base_name = droplet_request.name or "droplet"
        final_name = base_name
        
        if request.project_name:
            final_name = f"{sanitize_name(request.project_name)}-{sanitize_name(base_name)}"
        
        if request.user_id:
            final_name = f"{final_name}-{sanitize_name(request.user_id[:8])}"
        
        droplet_request.name = sanitize_name(final_name)
        
        # Check current droplet count before creating
        try:
            droplets_info = await list_digitalocean_droplets(api_token)
            print(f"[DEBUG] Current droplets in DigitalOcean: {droplets_info['total']}")
            if droplets_info['total'] > 0:
                print(f"[DEBUG] Existing droplets: {[d['name'] for d in droplets_info['droplets']]}")
        except Exception as e:
            print(f"[DEBUG] Could not list droplets: {e}")
        
        # Use droplet name as job_id initially
        # The config endpoint will accept droplet ID and return config for that droplet
        # Note: We'll use droplet ID in the config endpoint, but user_data needs a value at creation time
        job_id = droplet_request.name
        print(f"[DEBUG] [POST /create-droplet-from-chat] Preparing to create droplet")
        print(f"[DEBUG] [POST /create-droplet-from-chat] Droplet name: {droplet_request.name}")
        print(f"[DEBUG] [POST /create-droplet-from-chat] Droplet size: {droplet_request.size.value}")
        print(f"[DEBUG] [POST /create-droplet-from-chat] Droplet region: {droplet_request.region.value}")
        print(f"[DEBUG] [POST /create-droplet-from-chat] Droplet image: {droplet_request.image.value}")
        print(f"[DEBUG] [POST /create-droplet-from-chat] Job ID for user_data: {job_id}")
        print(f"[DEBUG] [POST /create-droplet-from-chat] User_data in request: {'Yes' if droplet_request.user_data else 'No (will be generated)'}")
        
        # Create the droplet using environment API token with user_data
        droplet_response = await create_digitalocean_droplet(droplet_request, api_token, job_id=job_id)
        
        print(f"[DEBUG] Droplet created - ID: {droplet_response.id}, Name: {droplet_response.name}, Status: {droplet_response.status}")
        print(f"[DEBUG] Returning DropletCreationResponse with droplet_id: {droplet_response.id}")
        
        return DropletCreationResponse(
            success=True,
            message="Droplet created successfully",
            droplet_id=droplet_response.id,
            droplet_name=droplet_response.name,
            droplet_status=droplet_response.status,
            duration_minutes=analysis.extracted_duration_minutes,
            analysis=analysis
        )
        
    except HTTPException as e:
        error_detail = str(e.detail)
        
        # Log the full error for debugging
        print(f"[DEBUG] Full error detail: {error_detail}")
        print(f"[DEBUG] Error status code: {e.status_code}")
        
        # Handle specific DigitalOcean errors
        if "droplet limit" in error_detail.lower() or "limit exceeded" in error_detail.lower():
            # Try to get current droplet count for better error message
            try:
                api_token = get_api_token()
                droplets_info = await list_digitalocean_droplets(api_token)
                current_count = droplets_info['total']
                
                if current_count == 0:
                    # Check if this is a GPU droplet - GPU droplets often have separate/stricter limits
                    is_gpu = 'gpu' in str(analysis.extracted_size).lower() if 'analysis' in locals() and analysis.extracted_size else False
                    
                    if is_gpu:
                        error_message = f"❌ Droplet limit exceeded. Your account may have restrictions on GPU droplets.\n\nTry creating a regular (non-GPU) droplet first, or:\n1. Contact DigitalOcean support to enable GPU droplets on your account\n2. Check if your account needs verification for GPU resources\n3. Visit https://cloud.digitalocean.com/account/limits to see your account limits\n\nError: {error_detail}"
                    else:
                        error_message = f"❌ Droplet limit exceeded. Your DigitalOcean account appears to have a limit of 0 droplets. This usually means:\n1. Your account needs to be upgraded/verified\n2. There's a billing/payment issue\n3. Your account is in a restricted state\n\nPlease check your DigitalOcean account status at https://cloud.digitalocean.com/account/billing\n\nError: {error_detail}"
                else:
                    error_message = f"❌ Droplet limit exceeded. You currently have {current_count} droplet(s) in DigitalOcean. Please delete some existing droplets and try again. Error: {error_detail}"
            except Exception as e:
                print(f"[DEBUG] Error getting droplet count: {e}")
                error_message = f"❌ Droplet limit exceeded. Error details: {error_detail}\n\nThis usually means your account has reached its droplet limit. Please check your DigitalOcean dashboard or account settings."
            
            return DropletCreationResponse(
                success=False,
                message=error_message,
                error="Droplet limit exceeded",
                analysis=analysis if 'analysis' in locals() else None
            )
        elif "unprocessable_entity" in error_detail.lower() or e.status_code == 422:
            return DropletCreationResponse(
                success=False,
                message=f"❌ Invalid request. DigitalOcean error: {error_detail}",
                error=error_detail,
                analysis=analysis if 'analysis' in locals() else None
            )
        else:
            # Show the actual error message from DigitalOcean
            return DropletCreationResponse(
                success=False,
                message=f"❌ DigitalOcean API Error: {error_detail}",
                error=error_detail,
                analysis=analysis if 'analysis' in locals() else None
            )
    except Exception as e:
        return DropletCreationResponse(
            success=False,
            message=f"Unexpected error: {str(e)}",
            error=str(e)
        )


@app.delete("/delete-droplet/{droplet_id}")
async def delete_droplet(droplet_id: int, current_user: dict = Depends(get_current_user)):
    """
    Delete a DigitalOcean droplet
    Requires Clerk authentication
    """
    try:
        api_token = get_api_token()
        result = await delete_digitalocean_droplet(droplet_id, api_token)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Droplet deletion failed: {str(e)}"
        )

@app.post("/suggest-docker-config")
async def suggest_docker_config(request: DockerSuggestionRequest):
    """
    Suggest Docker images and commands for one or more env types.
    Returns workloads: [{ image, command }, ...] - one per env (e.g. nodejs and bun -> 2 workloads).
    """
    try:
        workloads = docker_suggester.suggest_many(
            user_input=request.user_input,
            is_gpu=request.is_gpu,
            env_type=request.env_type,
            env_types=request.env_types,
        )
        return {
            "workloads": [{"image": w.image, "command": w.command} for w in workloads],
            "image": workloads[0].image if workloads else "python:3.11-slim",
            "command": workloads[0].command if workloads else "python -c \"print('Hello')\"",
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Docker suggestion failed: {str(e)}",
        )


@app.get("/available-options")
async def get_available_options():
    """
    Get available options for droplet creation (regions, sizes, images)
    """
    from .models import DropletRegion, DropletSize, DropletImage
    
    return {
        "regions": [{"value": region.value, "name": region.name} for region in DropletRegion],
        "sizes": [{"value": size.value, "name": size.name} for size in DropletSize],
        "images": [{"value": image.value, "name": image.name} for image in DropletImage]
    }


if __name__ == "__main__":
    import uvicorn
    api_config = config.get_api_config()
    uvicorn.run(
        app,
        host=api_config.get("host", "0.0.0.0"),
        port=api_config.get("port", 8000),
        # reload=api_config.get("reload", False),
        log_level=api_config.get("log_level", "info")
    )

