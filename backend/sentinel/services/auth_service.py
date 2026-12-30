"""Developer authentication and SDK API key management business logic."""

from typing import List
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sentinel.core.security import (
    create_access_token,
    generate_sdk_api_key,
    get_password_hash,
    verify_password,
)
from sentinel.database.models import ApiKey, Developer
from sentinel.schemas.api_key import ApiKeyCreate, ApiKeyOut
from sentinel.schemas.auth import TokenResponse, UserLogin, UserRegister


class AuthService:
    """Handles developer registration, JWT login, and SDK API key lifecycle."""

    @staticmethod
    async def register_developer(payload: UserRegister, db: AsyncSession) -> Developer:
        existing = await db.execute(select(Developer).where(Developer.email == payload.email))
        if existing.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Developer with this email already exists",
            )
        developer = Developer(
            email=payload.email,
            password_hash=get_password_hash(payload.password),
            tier="free",
        )
        db.add(developer)
        await db.commit()
        await db.refresh(developer)
        return developer

    @staticmethod
    async def authenticate_developer(payload: UserLogin, db: AsyncSession) -> TokenResponse:
        result = await db.execute(select(Developer).where(Developer.email == payload.email))
        developer = result.scalars().first()
        if not developer or not verify_password(payload.password, developer.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )
        token = create_access_token(subject=developer.id)
        return TokenResponse(
            access_token=token,
            user_id=developer.id,
            email=developer.email,
            tier=developer.tier,
        )

    @staticmethod
    async def list_api_keys(developer: Developer, db: AsyncSession) -> List[ApiKey]:
        result = await db.execute(select(ApiKey).where(ApiKey.developer_id == developer.id))
        return list(result.scalars().all())

    @staticmethod
    async def generate_api_key(payload: ApiKeyCreate, developer: Developer, db: AsyncSession) -> ApiKeyOut:
        raw_key, key_prefix, key_hash = generate_sdk_api_key()
        api_key_obj = ApiKey(
            developer_id=developer.id,
            name=payload.name,
            key_prefix=key_prefix,
            key_hash=key_hash,
        )
        db.add(api_key_obj)
        await db.commit()
        await db.refresh(api_key_obj)
        out = ApiKeyOut.model_validate(api_key_obj)
        out.raw_key = raw_key
        return out

    @staticmethod
    async def delete_api_key(key_id: str, developer: Developer, db: AsyncSession) -> None:
        result = await db.execute(
            select(ApiKey).where(ApiKey.id == key_id, ApiKey.developer_id == developer.id)
        )
        key_obj = result.scalars().first()
        if not key_obj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API Key not found")
        await db.delete(key_obj)
        await db.commit()
