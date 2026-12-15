"""Domain and infrastructure exceptions for the Evidence Agent backend."""


class NidharaError(Exception):
    """Base exception for Nidhara Evidence Backend."""


class ConfigurationError(NidharaError):
    """Raised when required configuration (e.g. API keys) is missing."""


class LLMProviderError(NidharaError):
    """Raised when the LLM provider fails or returns an invalid response."""


class IntakeValidationError(NidharaError):
    """Raised when an IntakePackage fails structural or reference validation."""


class ToolExecutionError(NidharaError):
    """Raised when a tool invocation fails validation, permission, or execution."""


class BusinessScopeViolationError(ToolExecutionError):
    """Raised when a tool attempts to access or mutate data outside the active business."""


class GraphSchemaViolationError(ToolExecutionError):
    """Raised when a graph operation violates allowed node/relationship schema."""


class GraphVersionImmutableError(ToolExecutionError):
    """Raised when attempting to modify a graph version already submitted for verification."""


class AllocationValidationError(ToolExecutionError):
    """Raised when a payment-to-invoice allocation violates monetary or currency constraints."""


class AgentExecutionLimitError(NidharaError):
    """Raised when the Evidence Agent exceeds iteration or tool call limits."""


class OrchestratorHandoffError(NidharaError):
    """Raised when an orchestrator handoff (clarification or verification) fails."""


class ReadOnlyGraphViolationError(ToolExecutionError):
    """Raised if Verification Agent attempts any graph write or unrestricted query."""


class VerificationWorkflowError(NidharaError):
    """Raised when a Verification Agent verification workflow operation fails."""


class CaseAssessmentError(NidharaError):
    """Raised when a Case Agent assessment or job operation fails."""


class CaseVersionImmutableError(CaseAssessmentError):
    """Raised when attempting to modify or delete a locked case assessment version."""


class IntakeAgentError(NidharaError):
    """Raised when an Intake Agent session or workflow operation fails."""


class VoiceProviderError(NidharaError):
    """Raised when an STT or TTS provider call fails."""


class DocumentExtractionError(NidharaError):
    """Raised when document OCR or structured extraction fails."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code


class DocumentStorageError(NidharaError):
    """Raised when document validation or storage operations fail."""
