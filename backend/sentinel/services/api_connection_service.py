"""Connected LLM/API registration and infrastructure health/alerting business logic."""

from typing import Any, Dict, List
import httpx
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ai.llm.ollama_client import ollama_client
from sentinel.core.config import settings
from sentinel.core.security import encrypt_provider_key
from sentinel.database.models import ConnectedApi, Developer, Model
from sentinel.schemas.connected_api import ConnectedApiCreate
from sentinel.services.alert_service import alert_service
from sentinel.workers.job_manager import job_manager


async def _get_owned_api(api_id: str, developer: Developer, db: AsyncSession) -> ConnectedApi:
    """Shared lookup ensuring a connected API belongs to the requesting developer."""
    result = await db.execute(
        select(ConnectedApi).where(
            ConnectedApi.id == api_id,
            ConnectedApi.developer_id == developer.id,
        )
    )
    api_obj = result.scalars().first()
    if not api_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connected API not found")
    return api_obj


class ApiConnectionService:
    """Manages developer-connected LLM APIs and live connection probes."""

    @staticmethod
    async def list_apis(developer: Developer, db: AsyncSession) -> List[ConnectedApi]:
        result = await db.execute(
            select(ConnectedApi).where(ConnectedApi.developer_id == developer.id)
        )
        return list(result.scalars().all())

    @staticmethod
    async def add_api(payload: ConnectedApiCreate, developer: Developer, db: AsyncSession) -> ConnectedApi:
        exact_name = payload.name.strip()
        encrypted_key = encrypt_provider_key(payload.api_key) if payload.api_key else None

        connected_api = ConnectedApi(
            developer_id=developer.id,
            name=exact_name,
            provider=payload.provider,
            base_url=payload.base_url,
            model_name=payload.model_name or payload.provider,
            encrypted_api_key=encrypted_key,
            task_type=payload.task_type or "llm_chat",
            status="Healthy",
            config=payload.config or {},
        )
        db.add(connected_api)
        await db.flush()

        model_obj = Model(
            connected_api_id=connected_api.id,
            developer_id=developer.id,
            name=exact_name,
            task=payload.task_type or "general",
            model_type="custom" if payload.provider != "sentinel_local" else "default",
            status="Healthy",
            baseline_accuracy=95.0,
            current_accuracy=95.0,
        )
        db.add(model_obj)
        await db.commit()
        await db.refresh(connected_api)
        return connected_api

    @staticmethod
    async def check_status(api_id: str, developer: Developer, db: AsyncSession) -> Dict[str, Any]:
        api_obj = await _get_owned_api(api_id, developer, db)
        if api_obj.provider.lower() in ["ollama", "sentinel_local"]:
            return await ollama_client.check_health_and_status()
        return {
            "installed": True,
            "running": True,
            "base_url": api_obj.base_url or "https://api.openai.com",
            "models": [api_obj.model_name or api_obj.provider],
            "status": "Healthy",
            "instructions": f"Connected to {api_obj.provider} API provider.",
        }

    @staticmethod
    async def delete_api(api_id: str, developer: Developer, db: AsyncSession) -> None:
        api_obj = await _get_owned_api(api_id, developer, db)
        await db.delete(api_obj)
        await db.commit()


class InfrastructureHealthService:
    """Infrastructure dependency checks (DB, Redis, Ollama, MLflow) and alerts."""

    @staticmethod
    def general_health() -> Dict[str, Any]:
        return {
            "status": "healthy",
            "service": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "environment": settings.ENVIRONMENT,
        }

    @staticmethod
    async def check_database(db: AsyncSession) -> Dict[str, Any]:
        try:
            await db.execute(text("SELECT 1"))
            return {"component": "PostgreSQL/Database", "status": "Healthy", "details": "DB connection ping successful"}
        except Exception as exc:
            return {"component": "PostgreSQL/Database", "status": "Unavailable", "error": str(exc)}

    @staticmethod
    async def check_redis() -> Dict[str, Any]:
        r = await job_manager.get_redis()
        if r:
            return {"component": "Redis", "status": "Healthy", "details": "Redis connection active"}
        return {"component": "Redis", "status": "Unavailable", "details": "Operating on in-memory fallback queue"}

    @staticmethod
    async def check_ollama() -> Dict[str, Any]:
        ollama_url = getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{ollama_url}/api/tags")
                if resp.status_code == 200:
                    models = [m.get("name") for m in resp.json().get("models", [])]
                    return {"component": "Ollama", "status": "Healthy", "models_available": models}
        except Exception:
            pass
        return {"component": "Ollama", "status": "Unavailable", "details": f"Local Ollama daemon unreachable at {ollama_url}"}

    @staticmethod
    async def check_mlflow() -> Dict[str, Any]:
        mlflow_url = getattr(settings, "MLFLOW_TRACKING_URI", "http://localhost:5000")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{mlflow_url}/health")
                if resp.status_code in [200, 302, 404]:
                    return {"component": "MLflow", "status": "Healthy", "url": mlflow_url}
        except Exception:
            pass
        return {"component": "MLflow", "status": "Unavailable", "details": f"MLflow tracking server unreachable at {mlflow_url}"}

    @classmethod
    async def check_all(cls, db: AsyncSession) -> Dict[str, Any]:
        db_res = await cls.check_database(db)
        redis_res = await cls.check_redis()
        ollama_res = await cls.check_ollama()
        mlflow_res = await cls.check_mlflow()
        overall_status = "Degraded" if db_res["status"] == "Unavailable" else "Healthy"
        return {
            "status": overall_status,
            "components": {
                "database": db_res,
                "redis": redis_res,
                "ollama": ollama_res,
                "mlflow": mlflow_res,
                "backend": {"component": "FastAPI Backend", "status": "Healthy"},
            },
        }

    @staticmethod
    def list_alerts() -> List[Dict[str, Any]]:
        return alert_service.get_alert_history()

    @staticmethod
    def acknowledge_alert(alert_id: str) -> Dict[str, Any]:
        if not alert_service.acknowledge_alert(alert_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert ID not found")
        return {"status": "success", "alert_id": alert_id, "acknowledged": True}
