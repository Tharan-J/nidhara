"""Case Agent LangGraph runtime for synchronous graph investigation, interpretation, and Q&A."""

import json
import time
from typing import Any
import uuid
from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.case.prompts.system_prompt import CASE_SYSTEM_PROMPT, CASE_SYSTEM_PROMPT_VERSION
from agents.case.state import CaseAgentState
from app.core.config import get_settings
from app.core.exceptions import AgentExecutionLimitError, CaseAssessmentError, LLMProviderError
from app.db.models import (
    CaseAssessmentVersionRecord,
    CaseDossierVersionRecord,
    CaseMetricResultRecord,
    ClarificationRequestRecord,
    ToolExecutionTraceRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter, TokenUsage, ToolDefinition
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker


class CaseAgentRuntime:
    """LangGraph-powered Case Agent for synchronous business investigation, interpretation, and Q&A."""

    def __init__(
        self,
        db: Session,
        graph_reader: ReadOnlyEvidenceGraphReader,
        llm: LLMProviderAdapter | None = None,
        tool_timeout_seconds: float | None = None,
    ) -> None:
        self.db = db
        self.graph_reader = graph_reader
        self.llm = llm or GeminiProviderAdapter()
        self.usage_tracker = LLMUsageTracker(db)
        self.tool_timeout_seconds = (
            float(tool_timeout_seconds)
            if tool_timeout_seconds is not None
            else float(get_settings().case_agent_tool_timeout_seconds)
        )

    def _investigation_tools(self) -> list[ToolDefinition]:
        return [
            ToolDefinition(
                name="get_graph_overview",
                description="Get bounded counts of nodes and relationships in the Evidence Graph.",
                parameters={"type": "object", "properties": {}, "required": []},
            ),
            ToolDefinition(
                name="list_nodes_paginated",
                description="List nodes of a given node_type with offset/limit pagination.",
                parameters={
                    "type": "object",
                    "properties": {
                        "node_type": {"type": "string"},
                        "offset": {"type": "integer"},
                        "limit": {"type": "integer"},
                    },
                    "required": [],
                },
            ),
            ToolDefinition(
                name="get_node_details",
                description="Retrieve full properties, provenance, and connected edges for a specific node_id.",
                parameters={
                    "type": "object",
                    "properties": {"node_id": {"type": "string"}},
                    "required": ["node_id"],
                },
            ),
            ToolDefinition(
                name="expand_node",
                description="Traverse connected relationships around a node_id (depth 1-2).",
                parameters={
                    "type": "object",
                    "properties": {
                        "node_id": {"type": "string"},
                        "depth": {"type": "integer"},
                    },
                    "required": ["node_id"],
                },
            ),
            ToolDefinition(
                name="record_business_understanding",
                description="Record structured business understanding attributes extracted from graph evidence.",
                parameters={
                    "type": "object",
                    "properties": {
                        "business_model_summary": {"type": "string"},
                        "products_services": {"type": "string"},
                        "operating_process": {"type": "string"},
                        "sales_channels": {"type": "array", "items": {"type": "string"}},
                        "seasonal_patterns": {"type": "string"},
                        "operating_capacity": {"type": "string"},
                        "source_refs": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["business_model_summary"],
                },
            ),
            ToolDefinition(
                name="record_investigation_finding",
                description="Record an auditable investigation finding, risk, or contradiction.",
                parameters={
                    "type": "object",
                    "properties": {
                        "category": {"type": "string"},
                        "severity": {"type": "string", "enum": ["INFO", "WARNING", "CRITICAL"]},
                        "description": {"type": "string"},
                        "evidence_refs": {"type": "array", "items": {"type": "string"}},
                        "explanation": {"type": "string"},
                        "recommended_next_action": {"type": "string"},
                    },
                    "required": ["category", "severity", "description", "explanation"],
                },
            ),
            ToolDefinition(
                name="request_owner_clarification",
                description="Persist an essential clarification question for the business owner when required info is missing.",
                parameters={
                    "type": "object",
                    "properties": {
                        "question": {"type": "string"},
                        "ambiguity_description": {"type": "string"},
                        "affected_record_ids": {"type": "array", "items": {"type": "string"}},
                        "why_it_matters": {"type": "string"},
                        "priority": {"type": "string", "enum": ["HIGH", "MEDIUM", "LOW"]},
                    },
                    "required": ["question", "ambiguity_description"],
                },
            ),
            ToolDefinition(
                name="complete_investigation",
                description="Signal that graph exploration and business understanding are complete.",
                parameters={
                    "type": "object",
                    "properties": {"summary": {"type": "string"}},
                    "required": ["summary"],
                },
            ),
        ]

    def _qa_tools(self) -> list[ToolDefinition]:
        return self._investigation_tools()[:4]

    def _trace_tool(
        self,
        *,
        execution_id: str,
        business_id: str,
        iteration: int,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        status: str,
        duration_ms: int,
        error_message: str | None = None,
    ) -> None:
        self.db.add(
            ToolExecutionTraceRecord(
                workflow_id=execution_id,
                business_id=business_id,
                iteration=iteration,
                tool_name=tool_name,
                arguments_json=arguments,
                result_json=result,
                status=status,
                error_message=error_message,
                duration_ms=duration_ms,
            )
        )
        self.db.flush()

    def _execute_tool(
        self,
        *,
        name: str,
        args: dict[str, Any],
        state: CaseAgentState,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute a controlled tool and return (tool_result, state_updates)."""
        t0 = time.monotonic()
        updates: dict[str, Any] = {}
        business_id = state["business_id"]
        graph_version = state["graph_version"]
        status = "SUCCESS"
        err_msg: str | None = None

        try:
            if name in {"get_graph_overview", "list_nodes_paginated", "get_node_details", "expand_node"}:
                if name == "get_graph_overview":
                    res = self.graph_reader.get_graph_overview(
                        business_id=business_id, graph_version=graph_version
                    )
                elif name == "list_nodes_paginated":
                    res = self.graph_reader.list_nodes_paginated(
                        business_id=business_id,
                        graph_version=graph_version,
                        node_type=args.get("node_type"),
                        offset=int(args.get("offset") or 0),
                        limit=int(args.get("limit") or 25),
                    )
                elif name == "get_node_details":
                    nid = str(args.get("node_id") or "")
                    res = (
                        self.graph_reader.get_node_details(
                            business_id=business_id, graph_version=graph_version, node_id=nid
                        )
                        or {"error": "Node not found"}
                    )
                else:
                    nid = str(args.get("node_id") or "")
                    res = self.graph_reader.expand_node(
                        business_id=business_id,
                        graph_version=graph_version,
                        node_id=nid,
                        depth=min(2, max(1, int(args.get("depth") or 1))),
                    )
                if (time.monotonic() - t0) > self.tool_timeout_seconds:
                    status = "TIMEOUT"
                    err_msg = f"Tool '{name}' exceeded timeout of {self.tool_timeout_seconds}s"
                    res = {"error": err_msg}
                    updates = {}
                elif name in {"get_node_details", "expand_node"}:
                    nid = str(args.get("node_id") or "")
                    if nid and nid not in state["explored_node_ids"]:
                        updates["explored_node_ids"] = state["explored_node_ids"] + [nid]
            elif name == "record_business_understanding":
                merged = dict(state["business_understanding"])
                existing_refs = list(merged.get("source_refs") or [])
                for k, v in args.items():
                    if v is None:
                        continue
                    if k == "source_refs" and isinstance(v, list):
                        for ref in v:
                            r_str = str(ref).strip()
                            if r_str and r_str not in existing_refs:
                                existing_refs.append(r_str)
                        merged["source_refs"] = existing_refs
                    else:
                        merged[k] = v
                updates["business_understanding"] = merged
                res = {"status": "RECORDED", "keys": list(merged.keys())}
            elif name == "record_investigation_finding":
                finding = {
                    "finding_id": f"cf_{uuid.uuid4().hex[:10]}",
                    "category": str(args.get("category") or "INVESTIGATION"),
                    "severity": str(args.get("severity") or "INFO"),
                    "description": str(args.get("description") or ""),
                    "evidence_refs": list(args.get("evidence_refs") or []),
                    "explanation": str(args.get("explanation") or ""),
                    "recommended_next_action": str(args.get("recommended_next_action") or ""),
                    "graph_version": graph_version,
                }
                updates["investigation_findings"] = state["investigation_findings"] + [finding]
                res = {"status": "RECORDED", "finding_id": finding["finding_id"]}
            elif name == "request_owner_clarification":
                cid = f"clar_case_{uuid.uuid4().hex[:10]}"
                rec = ClarificationRequestRecord(
                    clarification_id=cid,
                    workflow_id=state["workflow_id"],
                    business_id=business_id,
                    affected_record_ids_json=list(args.get("affected_record_ids") or []),
                    ambiguity_description=str(args.get("ambiguity_description") or ""),
                    possible_interpretations_json=[],
                    question_for_business_owner=str(args.get("question") or ""),
                    required_context="",
                    status="PENDING",
                    requested_by_agent="case_agent",
                    graph_version=graph_version,
                    why_it_matters=str(args.get("why_it_matters") or ""),
                    priority=str(args.get("priority") or "HIGH"),
                )
                self.db.add(rec)
                self.db.flush()
                updates["clarification_ids"] = state["clarification_ids"] + [cid]
                updates["clarification_required"] = True
                res = {"status": "CLARIFICATION_PERSISTED", "clarification_id": cid}
            elif name == "complete_investigation":
                updates["investigation_completed"] = True
                res = {"status": "COMPLETED", "summary": args.get("summary", "")}
            else:
                status = "ERROR"
                err_msg = f"Unknown read-only tool '{name}'"
                res = {"error": err_msg}
        except TimeoutError as exc:
            status = "TIMEOUT"
            err_msg = f"Tool '{name}' exceeded timeout of {self.tool_timeout_seconds}s: {exc}"
            res = {"error": err_msg}
            updates = {}
        except Exception as exc:
            status = "ERROR"
            err_msg = str(exc)
            res = {"error": err_msg}

        dur_ms = int((time.monotonic() - t0) * 1000)
        self._trace_tool(
            execution_id=state["execution_id"],
            business_id=business_id,
            iteration=state["iterations"],
            tool_name=name,
            arguments=args,
            result=res,
            status=status,
            duration_ms=dur_ms,
            error_message=err_msg,
        )
        return res, updates

    def _run_langgraph_loop(
        self,
        *,
        init_state: CaseAgentState,
        tools: list[ToolDefinition],
        deadline_monotonic: float | None = None,
    ) -> CaseAgentState:
        sys_prompt = f"{CASE_SYSTEM_PROMPT}\n[SYSTEM_PROMPT_VERSION={CASE_SYSTEM_PROMPT_VERSION}]"

        def _check_deadline(stage: str) -> None:
            if deadline_monotonic is not None and time.monotonic() > deadline_monotonic:
                raise AgentExecutionLimitError(
                    f"Case Agent execution exceeded deadline during {stage}."
                )

        def reason_node(state: CaseAgentState) -> dict[str, Any]:
            _check_deadline("reasoning")
            req_id = f"req_{uuid.uuid4().hex[:10]}"
            try:
                resp = self.llm.generate_with_tools(
                    system_instruction=sys_prompt,
                    messages=state["messages"],
                    tools=tools,
                )
                self.usage_tracker.record_usage(
                    workflow_id=state["case_id"],
                    business_id=state["business_id"],
                    agent_name="case_agent",
                    execution_id=state["execution_id"],
                    component=state["component"],
                    request_id=req_id,
                    status="SUCCESS",
                    provider=resp.provider,
                    model=resp.model,
                    usage=resp.usage,
                )
            except Exception as exc:
                self.usage_tracker.record_usage(
                    workflow_id=state["case_id"],
                    business_id=state["business_id"],
                    agent_name="case_agent",
                    execution_id=state["execution_id"],
                    component=state["component"],
                    request_id=req_id,
                    status="FAILED",
                    provider="unknown",
                    model="unknown",
                    usage=TokenUsage(),
                )
                self.db.commit()
                raise LLMProviderError(f"Case Agent LLM invocation failed: {exc}") from exc

            calls = [
                {"id": c.id, "name": c.name, "arguments": c.arguments, "thought_signature": c.thought_signature}
                for c in resp.tool_calls
            ]
            msgs = list(state["messages"])
            if resp.text:
                msgs.append({"role": "assistant", "content": resp.text})
            return {
                "messages": msgs,
                "pending_tool_calls": calls,
                "iterations": state["iterations"] + 1,
                "answer": resp.text or state["answer"],
            }

        def tools_node(state: CaseAgentState) -> dict[str, Any]:
            _check_deadline("tool execution")
            msgs = list(state["messages"])
            count = state["tool_calls_count"]
            merged_updates: dict[str, Any] = {}
            cur_state = dict(state)
            for call in state["pending_tool_calls"]:
                result, updates = self._execute_tool(
                    name=call["name"],
                    args=call.get("arguments") or {},
                    state=cur_state,  # type: ignore[arg-type]
                )
                _check_deadline("tool completion")
                cur_state.update(updates)
                merged_updates.update(updates)
                count += 1
                msgs.append(
                    {
                        "role": "tool",
                        "name": call["name"],
                        "tool_call_id": call["id"],
                        "content": json.dumps(result, default=str),
                    }
                )
            merged_updates["messages"] = msgs
            merged_updates["pending_tool_calls"] = []
            merged_updates["tool_calls_count"] = count
            return merged_updates

        def route(state: CaseAgentState) -> str:
            if state["clarification_required"] or state["investigation_completed"]:
                return END
            if state["pending_tool_calls"] and state["iterations"] < state["max_iterations"]:
                return "tools"
            return END

        graph = StateGraph(CaseAgentState)
        graph.add_node("reason", reason_node)
        graph.add_node("tools", tools_node)
        graph.add_edge(START, "reason")
        graph.add_conditional_edges("reason", route, {"tools": "tools", END: END})
        graph.add_edge("tools", "reason")
        return graph.compile().invoke(init_state)  # type: ignore[return-value]

    def investigate_and_understand(
        self,
        *,
        case_id: str,
        execution_id: str,
        business_id: str,
        workflow_id: str,
        graph_version: str,
        loan_purpose: str,
        requested_amount: str,
        bravest_findings: list[dict[str, Any]] | None = None,
        max_iterations: int = 10,
        deadline_monotonic: float | None = None,
    ) -> dict[str, Any]:
        """Run synchronous agentic graph investigation and business understanding."""
        prompt_payload = {
            "task": "Investigate the business evidence graph, understand the business model, and identify any findings or required owner clarifications.",
            "case_id": case_id,
            "business_id": business_id,
            "graph_version": graph_version,
            "loan_purpose": loan_purpose,
            "requested_amount_inr": requested_amount,
            "bravest_findings_summary": bravest_findings or [],
        }
        init_state: CaseAgentState = {
            "case_id": case_id,
            "execution_id": execution_id,
            "business_id": business_id,
            "workflow_id": workflow_id,
            "graph_version": graph_version,
            "version_id": "",
            "component": "bravest_reassessment" if bravest_findings is not None else "investigation",
            "messages": [{"role": "user", "content": json.dumps(prompt_payload, default=str)}],
            "pending_tool_calls": [],
            "iterations": 0,
            "max_iterations": max_iterations,
            "tool_calls_count": 0,
            "explored_node_ids": [],
            "business_understanding": {},
            "investigation_findings": [],
            "clarification_ids": [],
            "clarification_required": False,
            "investigation_completed": False,
            "answer": "",
            "error_message": None,
        }
        final_state = self._run_langgraph_loop(
            init_state=init_state,
            tools=self._investigation_tools(),
            deadline_monotonic=deadline_monotonic,
        )
        return {
            "business_understanding": final_state["business_understanding"],
            "investigation_findings": final_state["investigation_findings"],
            "clarification_ids": final_state["clarification_ids"],
            "clarification_required": final_state["clarification_required"],
            "explored_node_ids": final_state["explored_node_ids"],
            "tool_calls_count": final_state["tool_calls_count"],
            "iterations": final_state["iterations"],
            "summary": final_state["answer"],
        }

    def interpret_results(
        self,
        *,
        case_id: str,
        execution_id: str,
        business_id: str,
        workflow_id: str,
        graph_version: str,
        metrics_summary: list[dict[str, Any]],
        schemes_summary: list[dict[str, Any]],
        bravest_findings: list[dict[str, Any]] | None = None,
        deadline_monotonic: float | None = None,
    ) -> dict[str, Any]:
        """Synchronous LLM interpretation of deterministic calculation and scheme results."""
        payload = {
            "task": "Interpret these deterministic financial metrics and scheme eligibility results. Identify key risks, opportunities, and limitations without inventing numbers.",
            "metrics": metrics_summary,
            "schemes": schemes_summary,
            "bravest_findings": bravest_findings or [],
        }
        init_state: CaseAgentState = {
            "case_id": case_id,
            "execution_id": execution_id,
            "business_id": business_id,
            "workflow_id": workflow_id,
            "graph_version": graph_version,
            "version_id": "",
            "component": "interpretation",
            "messages": [{"role": "user", "content": json.dumps(payload, default=str)}],
            "pending_tool_calls": [],
            "iterations": 0,
            "max_iterations": 3,
            "tool_calls_count": 0,
            "explored_node_ids": [],
            "business_understanding": {},
            "investigation_findings": [],
            "clarification_ids": [],
            "clarification_required": False,
            "investigation_completed": False,
            "answer": "",
            "error_message": None,
        }
        final_state = self._run_langgraph_loop(
            init_state=init_state,
            tools=[t for t in self._investigation_tools() if t.name in {"record_investigation_finding", "complete_investigation"}],
            deadline_monotonic=deadline_monotonic,
        )
        return {
            "interpretation_text": final_state["answer"],
            "findings": final_state["investigation_findings"],
        }

    def answer_question(self, *, case_id: str, version_id: str, question: str) -> dict[str, Any]:
        """Run a bounded LangGraph loop to answer a lender/analyst question grounded in assessment & Neo4j."""
        ver = self.db.scalar(
            select(CaseAssessmentVersionRecord).where(
                CaseAssessmentVersionRecord.case_id == case_id,
                CaseAssessmentVersionRecord.version_id == version_id,
            )
        )
        if ver is None:
            raise CaseAssessmentError(f"Version '{version_id}' not found for case '{case_id}'.")

        metrics = list(
            self.db.scalars(select(CaseMetricResultRecord).where(CaseMetricResultRecord.version_id == version_id))
        )
        dossier = self.db.scalar(
            select(CaseDossierVersionRecord).where(CaseDossierVersionRecord.version_id == version_id)
        )
        context_summary = {
            "case_id": case_id,
            "business_id": ver.business_id,
            "graph_version": ver.graph_version,
            "assessment_stage": ver.assessment_stage,
            "metrics": [
                {
                    "code": m.metric_code,
                    "value": str(m.value_numeric) if m.value_numeric is not None else None,
                    "unit": m.unit,
                    "status": m.calculation_status,
                    "limitations": m.limitations_json,
                }
                for m in metrics
            ],
            "dossier_available": dossier is not None,
        }
        exec_id = f"qa_{uuid.uuid4().hex[:10]}"
        init_state: CaseAgentState = {
            "case_id": case_id,
            "execution_id": exec_id,
            "business_id": ver.business_id,
            "workflow_id": case_id,
            "graph_version": ver.graph_version,
            "version_id": version_id,
            "component": "qa",
            "messages": [
                {
                    "role": "user",
                    "content": f"Context:\n{json.dumps(context_summary)}\n\nQuestion:\n{question}",
                }
            ],
            "pending_tool_calls": [],
            "iterations": 0,
            "max_iterations": 6,
            "tool_calls_count": 0,
            "explored_node_ids": [],
            "business_understanding": {},
            "investigation_findings": [],
            "clarification_ids": [],
            "clarification_required": False,
            "investigation_completed": False,
            "answer": "",
            "error_message": None,
        }
        final_state = self._run_langgraph_loop(init_state=init_state, tools=self._qa_tools())
        self.db.commit()
        return {
            "case_id": case_id,
            "version_id": version_id,
            "graph_version": ver.graph_version,
            "answer": final_state["answer"],
            "tool_calls_count": final_state["tool_calls_count"],
        }
