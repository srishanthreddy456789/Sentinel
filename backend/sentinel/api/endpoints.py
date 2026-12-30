"""
Unified FastAPI HTTP Endpoints Layer for SENTINEL.

All REST routes live in this single thin controller module while business logic,
database queries, AI orchestration, and statistical computations reside in
``sentinel.services``.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from sentinel.api.dependencies import get_current_developer, verify_sdk_key
from sentinel.database.database import get_db
from sentinel.database.models import ApiKey, Developer
from sentinel.schemas.api_key import ApiKeyCreate, ApiKeyOut
from sentinel.schemas.auth import TokenResponse, UserLogin, UserOut, UserRegister
from sentinel.schemas.connected_api import ConnectedApiCreate, ConnectedApiOut
from sentinel.schemas.evaluation import (
    AblationStudyOut,
    BenchmarkRunRequestSchema,
    BenchmarkSummaryOut,
    EmbeddingRequestSchema,
    QuickEvaluationSchema,
    RunEvaluationJobSchema,
    SimilarityResponseSchema,
    TestCaseCreateSchema,
    TestSuiteCreateSchema,
    VectorEmbeddingOut,
    VectorizeRequestSchema,
)
from sentinel.schemas.failure import (
    DiagnosisRequestSchema,
    DiagnosisResponseSchema,
    FailureRecordSchema,
    ManualHealingTriggerSchema,
    MutatePromptSchema,
    PromoteHealingSchema,
    RequestIngestOut,
    RequestIngestSchema,
)
from sentinel.schemas.healing import HealingLogOut, HealingTrigger
from sentinel.schemas.monitoring import DriftAnalysisOut, FeatureDriftOut, HealthStatusOut
from sentinel.schemas.prediction import (
    BatchPredictionPayload,
    LabelPayload,
    PredictionOut,
    PredictionPayload,
)
from sentinel.schemas.prompt import (
    ExperimentPromoteSchema,
    ExperimentRunSchema,
    ProjectChatCreateSchema,
    ProjectCreateSchema,
    ProjectMessageSendSchema,
    ProjectUpdateSchema,
    PromptVersionCreateSchema,
)
from sentinel.services.api_connection_service import (
    ApiConnectionService,
    InfrastructureHealthService,
)
from sentinel.services.auth_service import AuthService
from sentinel.services.evaluation_service import EvaluationService
from sentinel.services.model_service import ModelService
from sentinel.services.pipeline_service import PipelineService
from sentinel.services.project_service import ProjectService
from sentinel.services.prompt_service import PromptService

root_router = APIRouter()
router = APIRouter()


# =============================================================================
# ROOT & INFRASTRUCTURE HEALTH / ALERTS
# =============================================================================


@root_router.get("/", tags=["Health"])
@root_router.get("/health", tags=["Health"])
async def root_health_check():
    return InfrastructureHealthService.general_health()


@router.get("/health", tags=["Infrastructure Health & Observability"])
async def general_health():
    return InfrastructureHealthService.general_health()


@router.get("/health/database", tags=["Infrastructure Health & Observability"])
async def health_database(db: AsyncSession = Depends(get_db)):
    return await InfrastructureHealthService.check_database(db)


@router.get("/health/redis", tags=["Infrastructure Health & Observability"])
async def health_redis():
    return await InfrastructureHealthService.check_redis()


@router.get("/health/ollama", tags=["Infrastructure Health & Observability"])
async def health_ollama():
    return await InfrastructureHealthService.check_ollama()


@router.get("/health/mlflow", tags=["Infrastructure Health & Observability"])
async def health_mlflow():
    return await InfrastructureHealthService.check_mlflow()


@router.get("/health/all", tags=["Infrastructure Health & Observability"])
async def health_all(db: AsyncSession = Depends(get_db)):
    return await InfrastructureHealthService.check_all(db)


@router.get("/alerts", tags=["Alerts"])
async def get_alerts():
    return InfrastructureHealthService.list_alerts()


@router.post("/alerts/{alert_id}/acknowledge", tags=["Alerts"])
async def acknowledge_alert(alert_id: str):
    return InfrastructureHealthService.acknowledge_alert(alert_id)


# =============================================================================
# AUTH & DEVELOPER API KEYS
# =============================================================================


@router.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED, tags=["Auth"])
async def register(payload: UserRegister, db: AsyncSession = Depends(get_db)):
    return await AuthService.register_developer(payload, db)


@router.post("/auth/login", response_model=TokenResponse, tags=["Auth"])
async def login(payload: UserLogin, db: AsyncSession = Depends(get_db)):
    return await AuthService.authenticate_developer(payload, db)


@router.get("/auth/me", response_model=UserOut, tags=["Auth"])
async def get_me(current_developer: Developer = Depends(get_current_developer)):
    return current_developer


@router.get("/keys/", response_model=List[ApiKeyOut], tags=["API Keys"])
async def list_keys(
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await AuthService.list_api_keys(current_developer, db)


@router.post("/keys/generate", response_model=ApiKeyOut, status_code=status.HTTP_201_CREATED, tags=["API Keys"])
async def generate_key(
    payload: ApiKeyCreate,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await AuthService.generate_api_key(payload, current_developer, db)


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["API Keys"])
async def delete_key(
    key_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    await AuthService.delete_api_key(key_id, current_developer, db)


# =============================================================================
# CONNECTED APIS, MODELS, PREDICTIONS, MONITORING & DASHBOARD
# =============================================================================


@router.get("/apis/", response_model=List[ConnectedApiOut], tags=["Connected APIs"])
async def list_apis(
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ApiConnectionService.list_apis(current_developer, db)


@router.post("/apis/add", response_model=ConnectedApiOut, status_code=status.HTTP_201_CREATED, tags=["Connected APIs"])
async def add_api(
    payload: ConnectedApiCreate,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ApiConnectionService.add_api(payload, current_developer, db)


@router.get("/apis/{api_id}/status", tags=["Connected APIs"])
async def check_connection_status(
    api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ApiConnectionService.check_status(api_id, current_developer, db)


@router.delete("/apis/{api_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Connected APIs"])
async def delete_api(
    api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    await ApiConnectionService.delete_api(api_id, current_developer, db)


@router.get("/models/", tags=["Models"])
async def list_models(
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.list_models(current_developer, db)


@router.get("/models/{model_id}", tags=["Models"])
async def get_model(
    model_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.get_model(model_id, current_developer, db)


@router.post("/predict", response_model=PredictionOut, status_code=status.HTTP_201_CREATED, tags=["Predictions (SDK)"])
@router.post("/predict/", response_model=PredictionOut, status_code=status.HTTP_201_CREATED, tags=["Predictions (SDK)"])
async def capture_prediction(
    payload: PredictionPayload,
    api_key: ApiKey = Depends(verify_sdk_key),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.capture_prediction(payload, db)


@router.post("/predict/batch", status_code=status.HTTP_201_CREATED, tags=["Predictions (SDK)"])
async def capture_batch_predictions(
    payload: BatchPredictionPayload,
    api_key: ApiKey = Depends(verify_sdk_key),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.capture_batch_predictions(payload, db)


@router.post("/predict/label", status_code=status.HTTP_200_OK, tags=["Predictions (SDK)"])
async def update_prediction_label(
    payload: LabelPayload,
    api_key: ApiKey = Depends(verify_sdk_key),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.update_prediction_label(payload, db)


@router.get("/monitor/{model_id}/health", response_model=HealthStatusOut, tags=["Monitoring & Drift"])
async def get_model_health(
    model_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.get_health_status(model_id, current_developer, db)


@router.get("/monitor/{model_id}/drift", response_model=List[DriftAnalysisOut], tags=["Monitoring & Drift"])
async def get_drift_events(
    model_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.get_drift_events(model_id, db)


@router.get("/monitor/{model_id}/features", response_model=List[FeatureDriftOut], tags=["Monitoring & Drift"])
async def get_feature_drift(
    model_id: str,
    current_developer: Developer = Depends(get_current_developer),
):
    return ModelService.get_feature_drift(model_id)


@router.get("/dashboard/global", tags=["Dashboard"])
@router.get("/dashboard/overview", tags=["Dashboard"])
async def get_global_dashboard_overview(
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.get_global_dashboard(current_developer, db)


@router.get("/dashboard/model/{connected_api_id}", tags=["Dashboard"])
async def get_individual_model_dashboard(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ModelService.get_model_dashboard(connected_api_id, current_developer, db)


@router.get("/dashboard/system-metrics", tags=["Dashboard"])
async def get_system_hardware_metrics():
    return ModelService.get_system_metrics()


# =============================================================================
# PROJECTS & MULTI-CHAT WORKSPACES
# =============================================================================


@router.post("/projects/", status_code=status.HTTP_201_CREATED, tags=["Projects"])
async def create_project(
    payload: ProjectCreateSchema,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.create_project(payload, developer, db)


@router.get("/projects/", tags=["Projects"])
async def list_projects(
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.list_projects(developer, db)


@router.get("/projects/{project_id}", tags=["Projects"])
async def get_project(
    project_id: str,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.get_project(project_id, developer, db)


@router.put("/projects/{project_id}", tags=["Projects"])
async def update_project(
    project_id: str,
    payload: ProjectUpdateSchema,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.update_project(project_id, payload, developer, db)


@router.delete("/projects/{project_id}", tags=["Projects"])
async def delete_project(
    project_id: str,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.delete_project(project_id, developer, db)


@router.post("/projects/{project_id}/chats", status_code=status.HTTP_201_CREATED, tags=["Projects"])
async def create_project_chat(
    project_id: str,
    payload: ProjectChatCreateSchema,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.create_chat(project_id, payload, developer, db)


@router.get("/projects/{project_id}/chats", tags=["Projects"])
async def list_project_chats(
    project_id: str,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.list_chats(project_id, developer, db)


@router.get("/projects/{project_id}/chats/{chat_id}", tags=["Projects"])
async def get_project_chat(
    project_id: str,
    chat_id: str,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.get_chat(project_id, chat_id, developer, db)


@router.delete("/projects/{project_id}/chats/{chat_id}", tags=["Projects"])
async def delete_project_chat(
    project_id: str,
    chat_id: str,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.delete_chat(project_id, chat_id, developer, db)


@router.post("/projects/{project_id}/chats/{chat_id}/messages", tags=["Projects"])
async def send_project_message(
    project_id: str,
    chat_id: str,
    payload: ProjectMessageSendSchema,
    developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await ProjectService.send_message(project_id, chat_id, payload, developer, db)


# =============================================================================
# EVALUATIONS, EMBEDDINGS, BENCHMARKS & RESEARCH
# =============================================================================


@router.get("/evaluations/suites/{connected_api_id}", tags=["Evaluations & Test Suites"])
async def list_test_suites(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await EvaluationService.list_suites(connected_api_id, db)


@router.post("/evaluations/suites", tags=["Evaluations & Test Suites"])
async def create_test_suite(
    payload: TestSuiteCreateSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await EvaluationService.create_suite(payload, db)


@router.post("/evaluations/suites/{suite_id}/cases", tags=["Evaluations & Test Suites"])
async def add_test_case(
    suite_id: str,
    payload: TestCaseCreateSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await EvaluationService.add_case(suite_id, payload, db)


@router.get("/evaluations/jobs/{job_id}", tags=["Evaluations & Test Suites"])
async def get_job_status(job_id: str):
    return await EvaluationService.get_job_status(job_id)


@router.post("/evaluations/suites/{suite_id}/run", tags=["Evaluations & Test Suites"])
async def run_evaluation_suite(
    suite_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await EvaluationService.run_suite(suite_id, db)


@router.get("/evaluations/runs/{connected_api_id}", tags=["Evaluations & Test Suites"])
async def list_evaluation_runs(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await EvaluationService.list_runs(connected_api_id, db)


@router.post("/evaluations/evaluate", tags=["Evaluations & Test Suites"])
async def evaluate_single_prediction(
    payload: QuickEvaluationSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return EvaluationService.evaluate_single(payload)


@router.post("/evaluations/run-quick", tags=["Evaluations & Test Suites"])
async def run_quick_evaluation(
    payload: RunEvaluationJobSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await EvaluationService.run_quick_eval(payload, db)


@router.post("/embeddings/similarity", response_model=SimilarityResponseSchema, tags=["Vector Embeddings & Similarity"])
async def compute_similarity(
    payload: EmbeddingRequestSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return EvaluationService.compute_similarity(payload)


@router.post("/embeddings/vectorize", response_model=VectorEmbeddingOut, tags=["Vector Embeddings & Similarity"])
async def vectorize_text(
    payload: VectorizeRequestSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return EvaluationService.vectorize_text(payload)


@router.post("/benchmarks/run", tags=["Research Benchmarks"])
async def run_benchmark(
    payload: BenchmarkRunRequestSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return EvaluationService.run_benchmark(payload)


@router.get("/benchmarks/summary", response_model=BenchmarkSummaryOut, tags=["Research Benchmarks"])
async def get_benchmark_summary(
    current_developer: Developer = Depends(get_current_developer),
):
    return EvaluationService.get_benchmark_summary()


@router.get("/research/ablation", response_model=AblationStudyOut, tags=["Research & Ablation Studies"])
async def get_ablation_study(
    current_developer: Developer = Depends(get_current_developer),
):
    return EvaluationService.get_ablation_study()


# =============================================================================
# FAILURES, DIAGNOSIS, SELF-HEALING & REQUEST PIPELINE
# =============================================================================


@router.get("/failures/{connected_api_id}", tags=["Failures & Diagnosis"])
async def list_failures(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.list_failures(connected_api_id, db)


@router.get("/failures/details/{failure_id}", tags=["Failures & Diagnosis"])
async def get_failure_details(
    failure_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.get_failure_details(failure_id, db)


@router.post("/failures/record", tags=["Failures & Diagnosis"])
async def record_failure(
    payload: FailureRecordSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.record_failure(payload, db)


@router.post("/failures/{failure_id}/resolve", tags=["Failures & Diagnosis"])
async def resolve_failure(
    failure_id: str,
    current_developer: Developer = Depends(get_current_developer),
):
    return PipelineService.resolve_failure(failure_id)


@router.post("/diagnosis/analyze", response_model=DiagnosisResponseSchema, tags=["Failure Diagnosis & Root Cause Analysis"])
async def analyze_diagnosis(
    payload: DiagnosisRequestSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return PipelineService.analyze_diagnosis(payload)


@router.get("/healing/{connected_api_id}", tags=["Self-Healing Engine"])
async def list_healing_events(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.list_healing_events(connected_api_id, db)


@router.post("/healing/trigger", tags=["Self-Healing Engine"])
async def trigger_healing(
    payload: ManualHealingTriggerSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.trigger_healing(payload, current_developer, db)


@router.post("/healing/mutate", tags=["Self-Healing Engine"])
async def mutate_prompt_closed_loop(
    payload: MutatePromptSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return PipelineService.mutate_prompt(payload)


@router.post("/healing/{healing_id}/promote", tags=["Self-Healing Engine"])
async def promote_healing_fix(
    healing_id: str,
    payload: Optional[PromoteHealingSchema] = None,
    current_developer: Developer = Depends(get_current_developer),
):
    return PipelineService.promote_healing(healing_id, payload)


@router.get("/heal/{model_id}/history", response_model=List[HealingLogOut], tags=["Autonomous Healing"])
async def get_healing_history(
    model_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.get_model_healing_history(model_id, db)


@router.post("/heal/{model_id}/trigger", response_model=HealingLogOut, status_code=status.HTTP_201_CREATED, tags=["Autonomous Healing"])
async def trigger_autonomous_healing(
    model_id: str,
    payload: HealingTrigger,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.trigger_model_healing(model_id, payload, current_developer, db)


@router.post("/requests/ingest", response_model=RequestIngestOut, tags=["Requests Pipeline"])
async def ingest_request(
    payload: RequestIngestSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.ingest_request(payload, current_developer, db)


@router.get("/requests/{connected_api_id}/logs", tags=["Requests Pipeline"])
async def get_request_logs(
    connected_api_id: str,
    limit: int = 50,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PipelineService.get_request_logs(connected_api_id, limit, db)


# =============================================================================
# PROMPT VERSIONING & A/B EXPERIMENTS
# =============================================================================


@router.get("/prompts/{connected_api_id}", tags=["Prompt Versioning"])
async def list_prompt_versions(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PromptService.list_prompts(connected_api_id, db)


@router.post("/prompts/", tags=["Prompt Versioning"])
async def create_prompt_version(
    payload: PromptVersionCreateSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PromptService.create_prompt(payload, db)


@router.get("/prompts/compare/{v1_id}/{v2_id}", tags=["Prompt Versioning"])
async def compare_prompt_versions(
    v1_id: str,
    v2_id: str,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PromptService.compare_prompts(v1_id, v2_id, db)


@router.get("/experiments/{connected_api_id}", tags=["A/B Testing Experiments"])
async def list_experiments(
    connected_api_id: str,
    current_developer: Developer = Depends(get_current_developer),
):
    return PromptService.list_experiments(connected_api_id)


@router.post("/experiments/run", tags=["A/B Testing Experiments"])
async def run_experiment(
    payload: ExperimentRunSchema,
    current_developer: Developer = Depends(get_current_developer),
):
    return PromptService.run_experiment(payload)


@router.post("/experiments/{experiment_id}/promote", tags=["A/B Testing Experiments"])
async def promote_winner(
    experiment_id: str,
    payload: ExperimentPromoteSchema,
    current_developer: Developer = Depends(get_current_developer),
    db: AsyncSession = Depends(get_db),
):
    return await PromptService.promote_winner(experiment_id, payload, db)
