"""FastAPI REST & SSE endpoints for the NanoMate Adversarial Tribunal."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.tribunal_service import TribunalService, get_tribunal_service
from app.utils.logger import api_logger

router = APIRouter()


class CreateCaseRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    preset: str = "default"
    config_overrides: Optional[dict[str, Any]] = None
    project_path: Optional[str] = None
    workspace_path: Optional[str] = None
    role_overrides: Optional[dict[str, Any]] = None
    seat_overrides: Optional[dict[str, Any]] = None
    auto_start: bool = True


class ValidateProjectPathRequest(BaseModel):
    path: str = ""


class BrowseDirectoryRequest(BaseModel):
    initial_dir: Optional[str] = None


class InterveneRequest(BaseModel):
    note: str = Field(..., min_length=1)
    veto_proposal_id: Optional[str] = None


class HotSwapModelRequest(BaseModel):
    provider_name: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    family: Optional[str] = None


class HitlResolveRequest(BaseModel):
    decision: str = Field(..., min_length=1)
    note: Optional[str] = None
    selected_proposal_id: Optional[str] = None


class ContinueRoundsRequest(BaseModel):
    additional_rounds: int = Field(default=1, ge=1, le=5)
    max_cost_usd: Optional[float] = Field(default=None, gt=0.0)
    max_duration_sec: Optional[float] = Field(default=None, gt=0.0)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    rebuttal_word_limit: Optional[int] = Field(default=None, ge=50, le=2000)
    patience_rounds: Optional[int] = Field(default=None, ge=1, le=10)
    language: Optional[str] = None
    note: Optional[str] = None


class ExecuteVerdictRequest(BaseModel):
    session_id: str = "cli:direct"
    extra_instruction: Optional[str] = None


class NotifyChannelsRequest(BaseModel):
    channel: Optional[str] = None
    chat_id: Optional[str] = None


class EscalateHitlRequest(BaseModel):
    action_text: str = Field(..., min_length=1)
    session_id: str = "cli:direct"
    context: Optional[dict[str, Any]] = None
    task_id: Optional[str] = None
    project_path: Optional[str] = None
    workspace_path: Optional[str] = None
    max_rounds: int = Field(default=2, ge=1, le=2)


@router.get("/presets")
@router.get("/templates")
async def list_tribunal_presets(
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    return {
        "presets": service.list_presets(),
        "groups": service.list_preset_groups(),
    }


@router.get("/providers")
async def list_tribunal_providers(
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    return service.list_providers()


@router.get("/precedents")
async def search_tribunal_precedents(
    topic: str = Query(""),
    top_k: int = Query(3, ge=1, le=20),
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    return {"precedents": service.search_precedents(topic=topic, top_k=top_k)}


@router.post("/validate-project-path")
async def validate_tribunal_project_path(
    request: ValidateProjectPathRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    return service.validate_project_path(request.path)


@router.post("/browse-directory")
async def browse_tribunal_directory(
    request: BrowseDirectoryRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    return await service.browse_directory(initial_dir=request.initial_dir)


@router.get("/cases")
async def list_tribunal_cases(
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    return {"cases": service.list_cases()}


@router.post("/cases")
async def create_tribunal_case(
    request: CreateCaseRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        api_logger.info(f"[TRIBUNAL] Creating case preset={request.preset}")
        return await service.create_case(
            topic=request.topic,
            preset=request.preset,
            config_overrides=request.config_overrides,
            project_path=request.project_path,
            workspace_path=request.workspace_path,
            role_overrides=request.role_overrides,
            seat_overrides=request.seat_overrides,
            auto_start=request.auto_start,
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/cases/{case_id}")
async def delete_tribunal_case(
    case_id: str,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return await service.delete_case(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/cases/{case_id}")
async def get_tribunal_case(
    case_id: str,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    case = service.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Tribunal case not found: {case_id}")
    return case


@router.get("/cases/{case_id}/events")
async def stream_tribunal_case_events(
    case_id: str,
    request: Request,
    since_seq: int = Query(0, ge=0),
    follow: bool = Query(True),
    service: TribunalService = Depends(get_tribunal_service),
) -> StreamingResponse:
    if service.get_case(case_id) is None:
        raise HTTPException(status_code=404, detail=f"Tribunal case not found: {case_id}")

    last_event_id = request.headers.get("last-event-id")
    effective_since = since_seq
    if since_seq == 0 and last_event_id and last_event_id.isdigit():
        effective_since = int(last_event_id)

    async def event_generator():
        async for chunk in service.stream_events(
            case_id=case_id,
            since_seq=effective_since,
            follow=follow,
        ):
            if await request.is_disconnected():
                break
            yield chunk

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/cases/{case_id}/pause")
async def pause_tribunal_case(
    case_id: str,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return service.pause_case(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/cases/{case_id}/resume")
async def resume_tribunal_case(
    case_id: str,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return service.resume_case(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/cases/{case_id}/continue")
async def continue_tribunal_case_rounds(
    case_id: str,
    request: ContinueRoundsRequest = ContinueRoundsRequest(),
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    for key in (
        "max_cost_usd",
        "max_duration_sec",
        "max_tokens",
        "rebuttal_word_limit",
        "patience_rounds",
        "language",
    ):
        val = getattr(request, key, None)
        if val is not None:
            overrides[key] = val
    try:
        return await service.continue_case_rounds(
            case_id=case_id,
            additional_rounds=request.additional_rounds,
            config_overrides=overrides or None,
            note=request.note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/cases/{case_id}/force-verdict")
async def force_tribunal_verdict(
    case_id: str,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return service.force_verdict(case_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/cases/{case_id}/intervene")
async def intervene_tribunal_case(
    case_id: str,
    request: InterveneRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return service.intervene(
            case_id=case_id,
            note=request.note,
            veto_proposal_id=request.veto_proposal_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/cases/{case_id}/seats/{seat_id}/model")
async def hot_swap_tribunal_seat_model(
    case_id: str,
    seat_id: str,
    request: HotSwapModelRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return service.hot_swap_seat_model(
            case_id=case_id,
            seat_id=seat_id,
            provider_name=request.provider_name,
            model=request.model,
            family=request.family,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/cases/{case_id}/hitl-resolve")
async def resolve_tribunal_deadlock_hitl(
    case_id: str,
    request: HitlResolveRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return service.resolve_deadlock_hitl(
            case_id=case_id,
            decision=request.decision,
            note=request.note,
            selected_proposal_id=request.selected_proposal_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/cases/{case_id}/execute")
async def execute_tribunal_verdict(
    case_id: str,
    request: ExecuteVerdictRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return await service.execute_verdict(
            case_id=case_id,
            session_id=request.session_id,
            extra_instruction=request.extra_instruction,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/cases/{case_id}/notify")
async def notify_tribunal_channels(
    case_id: str,
    request: NotifyChannelsRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return await service.notify_channels(
            case_id=case_id,
            channel=request.channel,
            chat_id=request.chat_id,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/escalate-hitl")
async def escalate_hitl_to_tribunal(
    request: EscalateHitlRequest,
    service: TribunalService = Depends(get_tribunal_service),
) -> dict[str, Any]:
    try:
        return await service.escalate_hitl(
            action_text=request.action_text,
            session_id=request.session_id,
            context=request.context,
            task_id=request.task_id,
            project_path=request.project_path,
            workspace_path=request.workspace_path,
            max_rounds=request.max_rounds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
