"""Centralized HTTP client for Nidhara FastAPI backend APIs."""

from typing import Any
import requests

from config import FrontendConfig, get_config


class ApiError(Exception):
    """Raised when the Nidhara backend returns an error or is unreachable."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        endpoint: str = "",
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.endpoint = endpoint
        self.detail = detail


class NidharaApiClient:
    """Thin, stateless HTTP wrapper around existing Nidhara FastAPI v1 endpoints."""

    def __init__(self, config: FrontendConfig | None = None) -> None:
        self.config = config or get_config()

    @property
    def base_url(self) -> str:
        return self.config.backend_url

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {
            "X-Nidhara-Subject": self.config.subject_id,
            "X-Nidhara-Role": self.config.role,
        }
        if self.config.business_ids:
            headers["X-Nidhara-Business-Ids"] = self.config.business_ids
        if extra:
            headers.update(extra)
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        expect_bytes: bool = False,
        timeout: int | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        req_timeout = timeout or self.config.timeout_seconds
        try:
            resp = requests.request(
                method=method,
                url=url,
                headers=self._headers(),
                json=json_body,
                params=params,
                files=files,
                data=data,
                timeout=req_timeout,
            )
        except requests.ConnectionError as exc:
            raise ApiError(
                f"Cannot connect to Nidhara backend at {self.base_url}. Is the FastAPI server running?",
                endpoint=path,
            ) from exc
        except requests.Timeout as exc:
            raise ApiError(
                f"Request timed out after {req_timeout}s calling {path}.",
                endpoint=path,
            ) from exc
        except requests.RequestException as exc:
            raise ApiError(f"Network error calling {path}: {exc}", endpoint=path) from exc

        if resp.status_code >= 400:
            detail: Any = resp.text
            try:
                body = resp.json()
                detail = body.get("detail", body)
            except ValueError:
                pass
            raise ApiError(
                f"Backend HTTP {resp.status_code} on {method} {path}: {detail}",
                status_code=resp.status_code,
                endpoint=path,
                detail=detail,
            )

        if expect_bytes:
            return resp.content, dict(resp.headers)
        if not resp.content:
            return {}
        return resp.json()

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------
    def get_health(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/health", timeout=10)

    # ------------------------------------------------------------------
    # Intake Session & Conversation
    # ------------------------------------------------------------------
    def create_intake_session(
        self,
        *,
        business_id: str,
        preferred_language: str = "ta-IN",
        workflow_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "business_id": business_id,
            "preferred_language": preferred_language,
        }
        if workflow_id:
            payload["workflow_id"] = workflow_id
        return self._request("POST", "/api/v1/intake/sessions", json_body=payload)

    def get_intake_session(
        self, *, session_id: str, include_history: bool = True
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/api/v1/intake/sessions/{session_id}",
            params={"include_history": str(include_history).lower()},
        )

    def send_intake_turn(
        self,
        *,
        session_id: str,
        text: str | None = None,
        audio_base64: str | None = None,
        audio_mime_type: str = "audio/wav",
        language_hint: str | None = None,
        return_audio: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "text": text,
            "audio_base64": audio_base64,
            "audio_mime_type": audio_mime_type,
            "language_hint": language_hint,
            "return_audio": return_audio,
        }
        return self._request(
            "POST",
            f"/api/v1/intake/sessions/{session_id}/turns",
            json_body=payload,
            timeout=max(self.config.timeout_seconds, 90),
        )

    def correct_profile_fact(
        self,
        *,
        session_id: str,
        fact_id: str,
        new_value: Any,
        reason: str = "Owner correction via testing console",
    ) -> dict[str, Any]:
        return self._request(
            "PATCH",
            f"/api/v1/intake/sessions/{session_id}/profile/facts/{fact_id}",
            json_body={"new_value": new_value, "reason": reason, "affected_record_ids": []},
        )

    def submit_intake_session(
        self, *, session_id: str, trigger_evidence_agent: bool = True
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/intake/sessions/{session_id}/submit",
            json_body={"trigger_evidence_agent": trigger_evidence_agent},
        )

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    def upload_document(
        self,
        *,
        session_id: str,
        filename: str,
        mime_type: str,
        file_bytes: bytes,
        document_category: str = "OTHER",
        upload_source: str = "INDEPENDENT_LIBRARY",
        enqueue_job: bool = True,
    ) -> dict[str, Any]:
        files = {"file": (filename, file_bytes, mime_type)}
        data = {
            "document_category": document_category,
            "upload_source": upload_source,
            "enqueue_job": "true" if enqueue_job else "false",
        }
        return self._request(
            "POST",
            f"/api/v1/intake/sessions/{session_id}/documents",
            files=files,
            data=data,
            timeout=max(self.config.timeout_seconds, 90),
        )

    def get_document_status(self, *, session_id: str, document_id: str) -> dict[str, Any]:
        return self._request(
            "GET", f"/api/v1/intake/sessions/{session_id}/documents/{document_id}"
        )

    # ------------------------------------------------------------------
    # Clarifications
    # ------------------------------------------------------------------
    def list_clarifications(self, *, session_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/intake/sessions/{session_id}/clarifications")

    def respond_to_clarification(
        self,
        *,
        session_id: str,
        clarification_id: str,
        owner_response: str,
        language_code: str = "ta-IN",
        transcript_text: str | None = None,
        attachment_refs: list[str] | None = None,
        input_modality: str = "TEXT",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/intake/sessions/{session_id}/clarifications/{clarification_id}/responses",
            json_body={
                "owner_response": owner_response,
                "language_code": language_code,
                "transcript_text": transcript_text,
                "attachment_refs": attachment_refs or [],
                "input_modality": input_modality,
            },
        )

    # ------------------------------------------------------------------
    # Agent Monitoring & Activity Logs
    # ------------------------------------------------------------------
    def list_admin_tasks(
        self, *, business_id: str | None = None, status: str | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if business_id:
            params["business_id"] = business_id
        if status:
            params["status"] = status
        return self._request("GET", "/api/v1/intake/admin/tasks", params=params)

    def get_evidence_run(self, *, workflow_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/evidence/runs/{workflow_id}")

    def get_graph_versions(self, *, business_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/evidence/businesses/{business_id}/versions")

    def get_evidence_graph(
        self, *, business_id: str, graph_version: str | None = None
    ) -> dict[str, Any]:
        params = {"graph_version": graph_version} if graph_version else None
        return self._request(
            "GET", f"/api/v1/evidence/businesses/{business_id}/graph", params=params
        )

    def get_verification_run(self, *, verification_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/verification/runs/{verification_id}")

    def get_verification_audit_trail(self, *, verification_id: str) -> dict[str, Any]:
        return self._request(
            "GET", f"/api/v1/verification/runs/{verification_id}/audit-trail"
        )

    def get_verification_clarifications(self, *, verification_id: str) -> dict[str, Any]:
        return self._request(
            "GET", f"/api/v1/verification/runs/{verification_id}/clarifications"
        )

    def get_case_status(self, *, case_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/cases/{case_id}")

    def get_case_history(self, *, case_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/cases/{case_id}/history")

    # ------------------------------------------------------------------
    # Dossiers & Lender PDF Reports
    # ------------------------------------------------------------------
    def get_intake_dossier(self, *, session_id: str, explain: bool = False) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/api/v1/intake/sessions/{session_id}/dossier",
            params={"explain": str(explain).lower()},
        )

    def get_case_dossier(
        self, *, case_id: str, stage: str | None = None
    ) -> dict[str, Any]:
        params = {"stage": stage} if stage else None
        return self._request("GET", f"/api/v1/cases/{case_id}/dossier", params=params)

    def download_lender_report_pdf(
        self,
        *,
        case_id: str,
        version_id: str | None = None,
        language: str = "en",
        allow_fallback: bool = True,
    ) -> tuple[bytes, dict[str, str]]:
        params: dict[str, Any] = {
            "language": language,
            "allow_fallback": str(allow_fallback).lower(),
        }
        if version_id:
            params["version_id"] = version_id
        return self._request(
            "GET",
            f"/api/v1/cases/{case_id}/lender-report.pdf",
            params=params,
            expect_bytes=True,
            timeout=max(self.config.timeout_seconds, 90),
        )
