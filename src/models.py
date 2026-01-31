from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum


class DropletSize(str, Enum):
    """Available DigitalOcean droplet sizes"""
    GPU_4000ADAX1_20GB = "gpu-4000adax1-20gb"
    GPU_6000ADAX1_48GB = "gpu-6000adax1-48gb"
    GPU_H100X1_80GB = "gpu-h100x1-80gb"
    GPU_H200X1_141GB = "gpu-h200x1-141gb"
    BASIC_1GB = "s-1vcpu-1gb"
    BASIC_2GB = "s-1vcpu-2gb"
    BASIC_4GB = "s-2vcpu-4gb"
    BASIC_8GB = "s-4vcpu-8gb"
    BASIC_16GB = "s-8vcpu-16gb"


class DropletRegion(str, Enum):
    """Available DigitalOcean regions"""
    TORONTO = "tor1"
    NEW_YORK = "nyc1"
    NEW_YORK_2 = "nyc2"
    SAN_FRANCISCO = "sfo3"
    SAN_FRANCISCO_2 = "sfo2"
    AMSTERDAM = "ams3"
    SINGAPORE = "sgp1"
    LONDON = "lon1"
    FRANKFURT = "fra1"
    BANGALORE = "blr1"


class DropletImage(str, Enum):
    """Available DigitalOcean images"""
    UBUNTU_25_10 = "ubuntu-25-10-x64"
    UBUNTU_25_04 = "ubuntu-25-04-x64"
    UBUNTU_24_04 = "ubuntu-24-04-x64"
    UBUNTU_22_04 = "ubuntu-22-04-x64"
    DEBIAN_12 = "debian-12-x64"
    CENTOS_9 = "centos-9-x64"


class DropletRequest(BaseModel):
    """Pydantic model for DigitalOcean droplet creation request"""
    name: str = Field(..., description="Name of the droplet")
    region: DropletRegion = Field(..., description="Region where the droplet will be created")
    size: DropletSize = Field(..., description="Size/specification of the droplet")
    image: DropletImage = Field(..., description="Operating system image for the droplet")
    ssh_keys: List[str] = Field(default_factory=list, description="SSH key fingerprints")
    backups: bool = Field(default=False, description="Enable backups")
    ipv6: bool = Field(default=False, description="Enable IPv6")
    monitoring: bool = Field(default=True, description="Enable monitoring")
    tags: List[str] = Field(default_factory=list, description="Tags for the droplet")
    user_data: str = Field(default="", description="User data script")
    vpc_uuid: Optional[str] = Field(default=None, description="VPC UUID")


class DropletResponse(BaseModel):
    """Pydantic model for DigitalOcean droplet creation response"""
    id: int = Field(..., description="Droplet ID")
    name: str = Field(..., description="Droplet name")
    status: str = Field(..., description="Droplet status")
    region: str = Field(..., description="Region slug")
    size: str = Field(..., description="Size slug")
    image: str = Field(..., description="Image slug")
    ip_address: Optional[str] = Field(default=None, description="IP address")


class UserInputAnalysis(BaseModel):
    """Pydantic model for analyzing user input and extracting droplet parameters"""
    raw_input: str = Field(..., description="Original user input")
    extracted_name: Optional[str] = Field(default=None, description="Extracted droplet name")
    extracted_region: Optional[DropletRegion] = Field(default=None, description="Extracted region")
    extracted_size: Optional[DropletSize] = Field(default=None, description="Extracted size")
    extracted_image: Optional[DropletImage] = Field(default=None, description="Extracted image")
    extracted_duration_minutes: Optional[int] = Field(default=None, description="Extracted duration in minutes (1-60, default 30)")
    extracted_env_types: Optional[List[str]] = Field(default=None, description="Extracted runtime envs: [nodejs, python, bun, pytorch, tensorflow, rust, go, etc.]")
    confidence_score: float = Field(..., description="Confidence score for extraction (0-1)")
    missing_parameters: List[str] = Field(default_factory=list, description="Missing required parameters")
    suggestions: List[str] = Field(default_factory=list, description="Suggestions for missing parameters")


class NLPAnalysisRequest(BaseModel):
    """Request model for NLP analysis endpoint"""
    user_input: str = Field(..., description="User input to analyze")
    api_token: str = Field(..., description="DigitalOcean API token")


class NLPAnalysisResponse(BaseModel):
    """Response model for NLP analysis endpoint"""
    analysis: UserInputAnalysis = Field(..., description="Analysis results")
    droplet_request: Optional[DropletRequest] = Field(default=None, description="Generated droplet request if all parameters are available")
    success: bool = Field(..., description="Whether analysis was successful")
    message: str = Field(..., description="Response message")


class ExtractedParameters(BaseModel):
    """Pydantic model for structured parameter extraction from natural language"""
    name: Optional[str] = Field(default=None, description="The desired name for the droplet")
    region: Optional[str] = Field(default=None, description="Region code (tor1, nyc1, nyc2, sfo2, sfo3, ams3, sgp1, lon1, fra1, blr1)")
    size: Optional[str] = Field(default=None, description="Size code (gpu-4000adax1-20gb, gpu-6000adax1-48gb, gpu-h100x1-80gb, gpu-h200x1-141gb, s-1vcpu-1gb, s-1vcpu-2gb, s-2vcpu-4gb, s-4vcpu-8gb, s-8vcpu-16gb)")
    image: Optional[str] = Field(default=None, description="Image code (ubuntu-25-10-x64, ubuntu-25-04-x64, ubuntu-24-04-x64, ubuntu-22-04-x64, debian-12-x64, centos-9-x64)")
    duration_minutes: Optional[int] = Field(default=None, description="Duration in minutes before droplet expires (1-60 minutes, default 30)")
    env_types: Optional[List[str]] = Field(default=None, description="List of runtime environments. Extract ALL mentioned: nodejs, bun, python, pytorch, tensorflow, rust, go, java. E.g. 'nodejs and bun setup' -> [\"nodejs\", \"bun\"]. Use lowercase.")
    confidence: float = Field(default=0.0, description="Confidence score for the extraction (0-1)")
    reasoning: Optional[str] = Field(default=None, description="Reasoning for the extracted parameters")
