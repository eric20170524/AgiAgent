from typing import Any, List
from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_llm_provider_repo, get_current_admin
from app.repositories.base import LLMProviderRepository
from app.models import User, LLMProvider
from pydantic import BaseModel

router = APIRouter()

class ProviderUpdate(BaseModel):
    api_key: str = ""
    api_base: str = ""
    default_model: str = ""

def serialize_provider(provider: LLMProvider) -> Any:
    masked_key = provider.api_key
    if masked_key and len(masked_key) > 8:
        masked_key = masked_key[:4] + "*" * 10 + masked_key[-4:]
    elif masked_key:
        masked_key = "********"
        
    return {
        "id": provider.id,
        "provider_name": provider.provider_name,
        "api_key": masked_key,
        "api_base": provider.api_base,
        "default_model": provider.default_model,
        "is_active": provider.is_active
    }

@router.get("", summary="List all providers (Admin only)")
async def list_providers(
    provider_repo: LLMProviderRepository = Depends(get_llm_provider_repo),
    current_admin: User = Depends(get_current_admin)
) -> List[Any]:
    providers = await provider_repo.get_all()
    return [serialize_provider(p) for p in providers]

@router.put("/{provider_name}", summary="Update a provider (Admin only)")
async def update_provider(
    provider_name: str,
    update_data: ProviderUpdate,
    provider_repo: LLMProviderRepository = Depends(get_llm_provider_repo),
    current_admin: User = Depends(get_current_admin)
) -> Any:
    provider = LLMProvider(
        provider_name=provider_name,
        api_key=update_data.api_key,
        api_base=update_data.api_base,
        default_model=update_data.default_model
    )
    
    existing = await provider_repo.get_by_name(provider_name)
    if existing:
        provider.is_active = existing.is_active
        # Prevent overwriting with masked key
        if update_data.api_key and "*" in update_data.api_key:
            provider.api_key = existing.api_key
        # If empty but existing has key, and we want to allow clearing key, frontend should explicitly send something or empty string?
        # Let's assume empty string means clearing the key if they submit it. But usually frontend sends empty string when it's empty.
        # Actually NanoMate's logic is if it's "*...", use existing.
                
    saved = await provider_repo.upsert(provider)
    return serialize_provider(saved)

@router.post("/{provider_name}/activate", summary="Activate a provider (Admin only)")
async def activate_provider(
    provider_name: str,
    provider_repo: LLMProviderRepository = Depends(get_llm_provider_repo),
    current_admin: User = Depends(get_current_admin)
) -> Any:
    all_providers = await provider_repo.get_all()
    found = False
    
    # Check if exists
    for p in all_providers:
        if p.provider_name == provider_name:
            found = True
            break
            
    if not found:
        # Create it as active but empty config
        new_provider = LLMProvider(provider_name=provider_name, is_active=True)
        await provider_repo.upsert(new_provider)
        all_providers.append(new_provider)
        
    for p in all_providers:
        if p.provider_name == provider_name:
            p.is_active = True
        else:
            p.is_active = False
        await provider_repo.upsert(p)
        
    return {"message": f"Provider {provider_name} activated"}