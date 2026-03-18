# from pydantic import BaseModel, Field, field_validator
# from uuid import UUID
# from datetime import datetime
# from typing import Optional
 
 
# class CompanyBase(BaseModel):
#     name: str = Field(..., min_length=1, max_length=255)
#     ticker: Optional[str] = Field(None, min_length=1, max_length=10)
#     industry_id: UUID
#     position_factor: float = Field(default=0.0, ge=-1.0, le=1.0)
#     leadership_url: Optional[str] = Field(None, max_length=500)
 
#     @field_validator("ticker")
#     @classmethod
#     def uppercase_ticker(cls, v: Optional[str]) -> Optional[str]:
#         return v.upper() if v else None
 
 
# class CompanyCreate(CompanyBase):
#     pass
 
 
# class CompanyResponse(CompanyBase):
#     id: UUID
#     created_at: datetime
#     updated_at: datetime
 
#     class Config:
#         from_attributes = True



"""
Company models with leadership_url support.

CHANGES FROM ORIGINAL:
- Added optional leadership_url field to CompanyBase
- Added URL validator for leadership_url
- Backwards compatible - leadership_url is optional

NO BREAKING CHANGES - all existing code continues to work.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional
from uuid import UUID
from datetime import datetime


class CompanyBase(BaseModel):
    """Base company model with core fields."""
    name: str = Field(..., min_length=1, max_length=255)
    ticker: Optional[str] = Field(None, min_length=1, max_length=10)
    industry_id: UUID
    position_factor: float = Field(default=0.0, ge=-1.0, le=1.0)
    
    # NEW: Optional leadership URL for LLM extraction
    leadership_url: Optional[str] = Field(None, max_length=500)
 
    @field_validator("ticker")
    @classmethod
    def uppercase_ticker(cls, v: Optional[str]) -> Optional[str]:
        """Ensure ticker is uppercase."""
        return v.upper() if v else None
    
    @field_validator("leadership_url")
    @classmethod
    def validate_leadership_url(cls, v: Optional[str]) -> Optional[str]:
        """Validate and normalize leadership URL."""
        try:
            print(f"\nPYDANTIC VALIDATOR - leadership_url")
            print(f"  Input value: '{v}'")
            print(f"  Input type: {type(v)}")
        except:
            pass  # Ignore print errors

        if v is None or v.strip() == "":
            try:
                print(f"  -> Returning None (empty or None)")
            except:
                pass
            return None

        # Strip whitespace
        v = v.strip()

        # Ensure it starts with http:// or https://
        if not v.startswith(("http://", "https://")):
            try:
                print(f"  -> INVALID: doesn't start with http:// or https://")
            except:
                pass
            raise ValueError("Leadership URL must start with http:// or https://")

        try:
            print(f"  -> Returning: '{v}'")
        except:
            pass
        return v
 
 
class CompanyCreate(CompanyBase):
    """Model for creating a new company."""
    pass
 
 
class CompanyResponse(CompanyBase):
    """Model for company API responses."""
    id: UUID
    created_at: datetime
    updated_at: datetime
 
    class Config:
        from_attributes = True


class CompanyUpdate(BaseModel):
    """Model for updating company fields (all optional)."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    ticker: Optional[str] = Field(None, min_length=1, max_length=10)
    industry_id: Optional[UUID] = None
    position_factor: Optional[float] = Field(None, ge=-1.0, le=1.0)
    leadership_url: Optional[str] = Field(None, max_length=500)
    
    @field_validator("ticker")
    @classmethod
    def uppercase_ticker(cls, v: Optional[str]) -> Optional[str]:
        return v.upper() if v else None
    
    @field_validator("leadership_url")
    @classmethod
    def validate_leadership_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("Leadership URL must start with http:// or https://")
        return v