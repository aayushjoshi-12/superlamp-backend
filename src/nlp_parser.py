import re
from typing import Dict, List, Optional, Tuple
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langchain_core.tools import tool
from .config import config

from .models import (
    UserInputAnalysis, 
    DropletRequest, 
    DropletRegion, 
    DropletSize, 
    DropletImage,
    ExtractedParameters
)


class DigitalOceanNLPParser:
    """NLP parser for extracting DigitalOcean droplet parameters from natural language input using Pydantic output parser"""
    
    def __init__(self, groq_api_key: Optional[str] = None):
        """Initialize the NLP parser with Groq API key"""
        self.groq_api_key = groq_api_key or config.get("groq.api_key")
        self.llm = None
        self.output_parser = None
        
        if self.groq_api_key and self.groq_api_key != "your_groq_api_key_here":
            groq_config = config.get_groq_config()
            self.llm = ChatGroq(
                model=groq_config.get("model", "llama-3.1-8b-instant"),
                temperature=groq_config.get("temperature", 0.1),
                max_tokens=groq_config.get("max_tokens", 1000),
                timeout=groq_config.get("timeout", 30),
                groq_api_key=self.groq_api_key
            )
            
            # Initialize Pydantic output parser
            self.output_parser = PydanticOutputParser(pydantic_object=ExtractedParameters)
    
    def extract_parameters_with_pydantic(self, user_input: str) -> ExtractedParameters:
        """Extract parameters using Groq LLM with Pydantic output parser"""
        if not self.llm or not self.output_parser:
            # Fallback to basic extraction if LLM is not available
            return ExtractedParameters(
                name=None,
                region=None,
                size=None,
                image=None,
                duration_minutes=None,
                env_types=None,
                confidence=0.0,
                reasoning="LLM not available"
            )
        
        # Create a detailed prompt for parameter extraction
        system_prompt = f"""You are an expert at extracting DigitalOcean droplet parameters from natural language input.

Extract the following parameters from the user input:
- name: The desired name for the droplet (extract from phrases like "named X", "call it X", "create X")
- region: One of these region codes: tor1, nyc1, nyc2, sfo2, sfo3, ams3, sgp1, lon1, fra1, blr1
- size: One of these size codes: gpu-4000adax1-20gb, gpu-6000adax1-48gb, gpu-h100x1-80gb, gpu-h200x1-141gb, s-1vcpu-1gb, s-1vcpu-2gb, s-2vcpu-4gb, s-4vcpu-8gb, s-8vcpu-16gb
- image: One of these image codes: ubuntu-25-10-x64, ubuntu-25-04-x64, ubuntu-24-04-x64, ubuntu-22-04-x64, debian-12-x64, centos-9-x64
- duration_minutes: Extract time duration from phrases like "for 15 minutes", "delete after 45 min", "keep for 1 hour", "30 min", "for 20 minutes", etc.
  - Minimum: 1 minute, Maximum: 60 minutes, Default: 30 minutes
  - Convert hours to minutes (e.g., "1 hour" = 60)
- env_types: A JSON ARRAY of ALL runtime environments the user wants. Extract EVERY runtime mentioned. This is NOT the host OS.
  - "nodejs and bun" -> ["nodejs", "bun"]
  - "nodejs setup" -> ["nodejs"]
  - "with node, python and bun" -> ["nodejs", "python", "bun"]
  - "pytorch", "torch" -> ["pytorch"]
  - "tensorflow", "tf" -> ["tensorflow"]
  - "bun" (JavaScript runtime) -> ["bun"]
  - "rust", "go" -> ["rust", "go"]
  - Use lowercase. Valid: nodejs, bun, python, pytorch, tensorflow, rust, go, java
  - Return [] if no runtime mentioned

Region mapping:
- toronto, tor -> tor1
- new york, nyc, nyc1 -> nyc1
- new york 2, nyc2 -> nyc2
- san francisco, sfo, sfo3 -> sfo3
- san francisco 2, sfo2 -> sfo2
- amsterdam, ams -> ams3
- singapore, sgp -> sgp1
- london, lon -> lon1
- frankfurt, fra -> fra1
- bangalore, blr -> blr1

Size mapping:
- gpu, gpu-4000adax1-20gb, gpu 4000, gpu 4000 ada -> gpu-4000adax1-20gb
- gpu-6000adax1-48gb, gpu 6000, gpu 48gb, gpu-6000, gpu 6000 ada -> gpu-6000adax1-48gb
- gpu-h100x1-80gb, h100, h100 gpu, gpu h100, h100 80gb, gpu h100 80gb -> gpu-h100x1-80gb
- gpu-h200x1-141gb, h200, h200 gpu, gpu h200, h200 141gb, gpu h200 141gb -> gpu-h200x1-141gb
- basic 1gb, small, 1gb, small instance, small server -> s-1vcpu-1gb
- basic 2gb, 2gb -> s-1vcpu-2gb
- basic 4gb, medium, 4gb, medium server, medium instance -> s-2vcpu-4gb
- basic 8gb, large, 8gb, large server, large instance -> s-4vcpu-8gb
- basic 16gb, xlarge, 16gb, xlarge server, xlarge instance -> s-8vcpu-16gb

Image mapping:
- ubuntu 25.10, ubuntu 25.10 x64 -> ubuntu-25-10-x64
- ubuntu 25.04, ubuntu -> ubuntu-25-04-x64
- ubuntu 24.04 -> ubuntu-24-04-x64
- ubuntu 22.04 -> ubuntu-22-04-x64
- debian 12, debian -> debian-12-x64
- centos 9, centos -> centos-9-x64

If a parameter is not mentioned or unclear, set it to null.
Provide a confidence score (0-1) based on how clear the extraction was.
Include reasoning for your extraction decisions.

{self.output_parser.get_format_instructions()}"""
        
        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=f"Extract parameters from: {user_input}")
            ]
            
            response = self.llm.invoke(messages)
            
            # Parse the response using Pydantic output parser
            parsed_result = self.output_parser.parse(response.content)
            return parsed_result
            
        except Exception as e:
            print(f"Pydantic extraction failed: {e}")
            return ExtractedParameters(
                name=None,
                region=None,
                size=None,
                image=None,
                duration_minutes=None,
                env_types=None,
                confidence=0.0,
                reasoning=f"Extraction failed: {str(e)}"
            )
    
    
    
    def generate_suggestions(self, missing_params: List[str]) -> List[str]:
        """Generate suggestions for missing parameters"""
        suggestions = []
        
        if 'name' in missing_params:
            suggestions.append("Please specify a name for your droplet (e.g., 'my-server', 'web-app-1')")
        
        if 'region' in missing_params:
            suggestions.append("Please specify a region (e.g., 'toronto', 'new york', 'singapore')")
        
        if 'size' in missing_params:
            suggestions.append("Please specify a size (e.g., 'gpu', 'basic 4gb', 'large')")
        
        if 'image' in missing_params:
            suggestions.append("Please specify an OS image (e.g., 'ubuntu', 'debian', 'centos')")
        
        return suggestions
    
    def analyze_user_input(self, user_input: str) -> UserInputAnalysis:
        """Main method to analyze user input and extract droplet parameters using Pydantic output parser"""
        # Extract parameters using Pydantic output parser
        extracted_params = self.extract_parameters_with_pydantic(user_input)
        
        # Determine missing parameters
        missing_params = []
        if not extracted_params.name:
            missing_params.append('name')
        if not extracted_params.region:
            missing_params.append('region')
        if not extracted_params.size:
            missing_params.append('size')
        if not extracted_params.image:
            missing_params.append('image')
        
        # Generate suggestions
        suggestions = self.generate_suggestions(missing_params)
        
        # Convert string values to enums where possible
        region_enum = None
        if extracted_params.region:
            try:
                region_enum = DropletRegion(extracted_params.region)
            except ValueError:
                # If enum conversion fails, add to missing parameters
                if 'region' not in missing_params:
                    missing_params.append('region')
        
        size_enum = None
        if extracted_params.size:
            try:
                size_enum = DropletSize(extracted_params.size)
            except ValueError:
                # If enum conversion fails, add to missing parameters
                if 'size' not in missing_params:
                    missing_params.append('size')
        
        image_enum = None
        if extracted_params.image:
            try:
                image_enum = DropletImage(extracted_params.image)
            except ValueError:
                # If enum conversion fails, add to missing parameters
                if 'image' not in missing_params:
                    missing_params.append('image')
        
        # Extract and validate duration_minutes
        duration_minutes = None
        if extracted_params.duration_minutes is not None:
            # Clamp between 1 and 60 minutes
            duration_minutes = max(1, min(60, extracted_params.duration_minutes))
        else:
            # Default to 30 minutes if not specified
            duration_minutes = 30

        return UserInputAnalysis(
            raw_input=user_input,
            extracted_name=extracted_params.name,
            extracted_region=region_enum,
            extracted_size=size_enum,
            extracted_image=image_enum,
            extracted_duration_minutes=duration_minutes,
            extracted_env_types=extracted_params.env_types,
            confidence_score=extracted_params.confidence,
            missing_parameters=missing_params,
            suggestions=suggestions
        )
    
    def create_droplet_request(self, analysis: UserInputAnalysis, vpc_uuid: Optional[str] = None) -> Optional[DropletRequest]:
        """Create a DropletRequest from analysis if all required parameters are available"""
        if analysis.missing_parameters:
            return None
        
        # Additional validation: ensure all required enum fields are not None
        if not analysis.extracted_name:
            return None
        if not analysis.extracted_region:
            return None
        if not analysis.extracted_size:
            return None
        if not analysis.extracted_image:
            return None
        
        return DropletRequest(
            name=analysis.extracted_name or "unnamed-droplet",
            region=analysis.extracted_region,
            size=analysis.extracted_size,
            image=analysis.extracted_image,
            vpc_uuid=vpc_uuid
        )


# LangGraph workflow for advanced parameter extraction
def create_parameter_extraction_workflow(parser: DigitalOceanNLPParser) -> StateGraph:
    """Create a LangGraph workflow for parameter extraction"""
    
    @tool
    def extract_parameters_tool(user_input: str) -> str:
        """Tool to extract parameters from user input"""
        analysis = parser.analyze_user_input(user_input)
        return analysis.model_dump_json()
    
    def extract_parameters_node(state: Dict) -> Dict:
        """Node to extract parameters"""
        user_input = state.get("user_input", "")
        analysis = parser.analyze_user_input(user_input)
        
        return {
            "analysis": analysis,
            "extraction_complete": len(analysis.missing_parameters) == 0
        }
    
    def validate_parameters_node(state: Dict) -> Dict:
        """Node to validate extracted parameters"""
        analysis = state.get("analysis")
        if not analysis:
            return {"validation_complete": False, "errors": ["No analysis available"]}
        
        errors = []
        if not analysis.extracted_name:
            errors.append("Name is required")
        if not analysis.extracted_region:
            errors.append("Region is required")
        if not analysis.extracted_size:
            errors.append("Size is required")
        if not analysis.extracted_image:
            errors.append("Image is required")
        
        return {
            "validation_complete": len(errors) == 0,
            "errors": errors
        }
    
    def create_request_node(state: Dict) -> Dict:
        """Node to create droplet request"""
        analysis = state.get("analysis")
        vpc_uuid = state.get("vpc_uuid")
        
        if analysis and not analysis.missing_parameters:
            droplet_request = parser.create_droplet_request(analysis, vpc_uuid)
            return {"droplet_request": droplet_request}
        
        return {"droplet_request": None}
    
    # Create the workflow
    workflow = StateGraph(dict)
    
    # Add nodes
    workflow.add_node("extract", extract_parameters_node)
    workflow.add_node("validate", validate_parameters_node)
    workflow.add_node("create_request", create_request_node)
    
    # Add edges
    workflow.add_edge("extract", "validate")
    workflow.add_edge("validate", "create_request")
    workflow.add_edge("create_request", END)
    
    # Set entry point
    workflow.set_entry_point("extract")
    
    return workflow.compile()
