"""Configuration management for the DigitalOcean NLP Parser"""

import os
import yaml
from typing import Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class Config:
    """Configuration manager for the application"""
    
    def __init__(self, config_path: str = "config.yaml"):
        """Initialize configuration from YAML file and environment variables"""
        self.config_path = Path(config_path)
        self._config = self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file"""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
        
        with open(self.config_path, 'r') as file:
            config = yaml.safe_load(file)
        
        # Override with environment variables
        self._override_with_env(config)
        
        return config
    
    def _override_with_env(self, config: Dict[str, Any]) -> None:
        """Override configuration values with environment variables"""
        # Groq configuration
        if os.getenv("GROQ_API_KEY"):
            config.setdefault("groq", {})["api_key"] = os.getenv("GROQ_API_KEY")
        
        # DigitalOcean configuration
        if os.getenv("API_TOKEN"):
            config.setdefault("digitalocean", {})["api_token"] = os.getenv("API_TOKEN")
        
        if os.getenv("VPC_UUID"):
            config.setdefault("digitalocean", {})["vpc_uuid"] = os.getenv("VPC_UUID")
        
        # Clerk configuration
        if os.getenv("CLERK_SECRET_KEY"):
            config.setdefault("clerk", {})["secret_key"] = os.getenv("CLERK_SECRET_KEY")
        
        if os.getenv("CLERK_PUBLISHABLE_KEY"):
            config.setdefault("clerk", {})["publishable_key"] = os.getenv("CLERK_PUBLISHABLE_KEY")
        
        if os.getenv("CLERK_JWKS_URL"):
            config.setdefault("clerk", {})["jwks_url"] = os.getenv("CLERK_JWKS_URL")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value using dot notation (e.g., 'groq.model')"""
        keys = key.split('.')
        value = self._config
        
        try:
            for k in keys:
                value = value[k]
            return value
        except (KeyError, TypeError):
            return default
    
    def get_groq_config(self) -> Dict[str, Any]:
        """Get Groq-specific configuration"""
        return self.get("groq", {})
    
    def get_digitalocean_config(self) -> Dict[str, Any]:
        """Get DigitalOcean-specific configuration"""
        return self.get("digitalocean", {})
    
    def get_nlp_parser_config(self) -> Dict[str, Any]:
        """Get NLP parser configuration"""
        return self.get("nlp_parser", {})
    
    def get_api_config(self) -> Dict[str, Any]:
        """Get API configuration"""
        return self.get("api", {})
    
    def get_logging_config(self) -> Dict[str, Any]:
        """Get logging configuration"""
        return self.get("logging", {})


# Global configuration instance
config = Config()


