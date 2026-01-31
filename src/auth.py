"""Clerk authentication module for FastAPI"""

import jwt
import httpx
from typing import Optional, Dict, Any
from fastapi import HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from .config import config

# Initialize HTTP Bearer token scheme
security = HTTPBearer()


class ClerkAuth:
    """Clerk authentication handler"""
    
    def __init__(self):
        self.clerk_secret_key = config.get("clerk.secret_key")
        self.clerk_publishable_key = config.get("clerk.publishable_key")
        self.clerk_jwks_url = config.get("clerk.jwks_url")
        self.jwks_cache = {}
        
        if not self.clerk_secret_key:
            print("Warning: CLERK_SECRET_KEY not found in configuration")
    
    async def get_jwks(self) -> Dict[str, Any]:
        """Get JWKS (JSON Web Key Set) from Clerk"""
        if not self.jwks_cache:
            try:
                async with httpx.AsyncClient() as client:
                    response = await client.get(self.clerk_jwks_url)
                    response.raise_for_status()
                    self.jwks_cache = response.json()
            except Exception as e:
                print(f"Failed to fetch JWKS: {e}")
                # Return a mock JWKS for testing
                return {
                    "keys": [{
                        "kid": "test-key",
                        "kty": "RSA",
                        "use": "sig",
                        "n": "test",
                        "e": "AQAB"
                    }]
                }
        return self.jwks_cache
    
    async def verify_token(self, token: str) -> Dict[str, Any]:
        """Verify JWT token with Clerk"""
        try:
            # Get JWKS
            jwks = await self.get_jwks()
            if not jwks:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Unable to verify token"
                )
            
            # Decode token header to get key ID
            unverified_header = jwt.get_unverified_header(token)
            key_id = unverified_header.get("kid")
            
            if not key_id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token format"
                )
            
            # Find the correct key
            key = None
            for jwk in jwks.get("keys", []):
                if jwk.get("kid") == key_id:
                    key = jwt.algorithms.RSAAlgorithm.from_jwk(jwk)
                    break
            
            if not key:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Key not found"
                )
            
            # Verify and decode the token
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                options={"verify_exp": True, "verify_aud": False}  # Disable audience verification for now
            )
            
            return payload
            
        except jwt.ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired"
            )
        except jwt.InvalidTokenError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid token: {str(e)}"
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token verification failed: {str(e)}"
            )
    
    async def get_current_user(self, credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict[str, Any]:
        """Get current authenticated user"""
        token = credentials.credentials
        payload = await self.verify_token(token)
        
        return {
            "user_id": payload.get("sub"),
            "email": payload.get("email"),
            "first_name": payload.get("given_name"),
            "last_name": payload.get("family_name"),
            "username": payload.get("preferred_username"),
            "session_id": payload.get("sid")
        }


# Global auth instance
clerk_auth = ClerkAuth()

# Dependency for protected routes
async def get_current_user(user: Dict[str, Any] = Depends(clerk_auth.get_current_user)) -> Dict[str, Any]:
    """Dependency to get current authenticated user"""
    return user
