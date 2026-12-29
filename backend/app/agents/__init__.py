"""LangGraph-based multi-step agent workflow for EnterpriseGenAI."""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from langgraph.checkpoint import MemorySaver
from langgraph.graph import End, StateGraph
from langgraph.graph.message import add_messages

from app.schemas import AgentIntent, AgentState

logger = logging.getLogger(__name__)


# Type-annotated state for the agent
@dataclass
class AgentWorkflowState:
    """State model for the LangGraph agent workflow."""
    query: str = ""
    intent: AgentIntent | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    answer: str | None = None
    sources: list[dict[str, Any]] = field(default_factory=list)
    approval_required: bool = False
    approval_status: str | None = None
    error: str | None = None
    step_counter: int = 0
    max_steps: int = 10


class LangGraphAgent:
    """LangGraph-based multi-step agent for document-driven AI workflows."""

    def __init__(self, db_session=None):
        self.db = db_session or SessionLocal()
        self.rag_pipeline = RAGPipeline(self.db)
        self.max_steps = 10

        # Build the workflow graph
        self._workflow = self._build_workflow()
        self._checkpoint_saver = MemorySaver()
        self._compiled_graph = self._workflow.compile(
            checkpointer=self._checkpoint_saver
        )

    def _build_workflow(self) -> StateGraph:
        """Build the LangGraph workflow for multi-step agent operations."""

        # Define state type
        workflow = StateGraph(AgentState)

        # Add workflow nodes
        workflow.add_node("intake", self._node_query_intake)
        workflow.add_node("identify_intent", self._node_identify_intent)
        workflow.add_node("retrieve_knowledge", self._node_retrieve_knowledge)
        workflow.add_node("evaluate_evidence", self._node_evaluate_evidence)
        workflow.add_node("generate_response", self._node_generate_response)
        workflow.add_node("request_approval", self._node_request_approval)
        workflow.add_node("finalize", self._node_finalize)

        # Define edges (flow)
        workflow.set_entry_point("intake")

        workflow.add_edge("intake", "identify_intent")
        workflow.add_edge("identify_intent", "retrieve_knowledge")
        workflow.add_edge("retrieve_knowledge", "evaluate_evidence")
        workflow.add_edge("evaluate_evidence", "generate_response")

        # Conditional: check if approval is needed
        workflow.add_conditional_edges(
            "generate_response",
            self._should_request_approval,
            {
                "approve": "request_approval",
                "no_approval": "finalize",
            }
        )

        workflow.add_edge("request_approval", "finalize")
        workflow.add_edge("finalize", End())

        return workflow

    def _node_query_intake(self, state: AgentState) -> dict[str, Any]:
        """Node 1: Intake user query."""
        return {
            "query": state.query,
            "step_counter": state.step_counter + 1,
        }

    def _node_identify_intent(self, state: AgentState) -> dict[str, Any]:
        """Node 2: Identify user intent and extract parameters."""
        query = state.query

        # Simple intent classification based on query keywords
        query_lower = query.lower()

        if any(word in query_lower for word in ['search', 'find', 'look for', 'retrieve']):
            intent_type = "search"
            # Try to extract document names or topics
            params = {}
            # Simple extraction: look for capitalized phrases or quoted terms
            import re
            quoted = re.findall(r'"([^"]+)"', query)
            if quoted:
                params['search_term'] = quoted[0]
            else:
                # Extract potential topics after common verbs
                params['search_term'] = query_lower.replace('search ', '').strip()

        elif any(word in query_lower for word in ['summarize', 'summary', 'overview']):
            intent_type = "summarize"
            params = {'focus': 'general'}

        elif any(word in query_lower for word in ['classify', 'category', 'type']):
            intent_type = "classify"
            params = {'document_id': None}

        elif any(word in query_lower for word in ['compare', 'difference', 'versus']):
            intent_type = "compare"
            params = {'comparison_type': 'content'}

        else:
            intent_type = "query"
            params = {'search_term': query}

        intent = AgentIntent(
            intent_type=intent_type,
            confidence=0.8,
            parameters=params
        )

        return {
            "intent": intent,
            "step_counter": state.step_counter + 1,
        }

    def _node_retrieve_knowledge(self, state: AgentState) -> dict[str, Any]:
        """Node 3: Retrieve relevant knowledge using RAG."""
        query = state.query
        intent = state.intent

        # Execute RAG query
        try:
            # Get document IDs from intent parameters or all documents
            doc_ids = None
            params = intent.parameters if intent else {}
            if 'document_ids' in params:
                doc_ids = params['document_ids']

            result = asyncio.get_event_loop().run_until_complete(
                self.rag_pipeline.query(
                    query=query,
                    document_ids=doc_ids,
                )
            )

            # Convert to evidence format
            evidence = []
            sources = result.get("sources", [])
            citation_info = result.get("citation_info", [])

            for i, source in enumerate(sources):
                evidence.append({
                    "content": source.get("content_preview", "")[:500],
                    "document_id": source.get("document_id"),
                    "page": source.get("page_number"),
                    "similarity": source.get("similarity_score"),
                    "rank": i + 1,
                })

            # Update sources
            updated_sources = [
                {
                    "id": s.get("document_id"),
                    "page": s.get("page_number"),
                    "content_preview": s.get("content_preview", ""),
                    "similarity": s.get("similarity_score"),
                }
                for s in sources
            ]

        except Exception as e:
            logger.error(f"Error retrieving knowledge: {e}")
            evidence = []
            updated_sources = []
            result = None

        return {
            "evidence": evidence,
            "sources": updated_sources,
            "step_counter": state.step_counter + 1,
        }

    def _node_evaluate_evidence(self, state: AgentState) -> dict[str, Any]:
        """Node 4: Evaluate retrieved evidence for relevance and quality."""
        evidence = state.evidence
        query = state.query

        # Evaluate evidence relevance
        if evidence:
            # Score evidence based on similarity and content relevance
            scored_evidence = []
            for item in evidence:
                similarity = item.get("similarity", 0)
                content = item.get("content", "")

                # Check if query terms appear in content
                query_words = set(query.lower().split())
                content_words = set(content.lower().split())
                query_overlap = len(query_words & content_words) / max(len(query_words), 1)

                # Combined score
                combined_score = 0.7 * similarity + 0.3 * min(query_overlap * 2, 1.0)

                scored_evidence.append({
                    **item,
                    "relevance_score": combined_score,
                    "is_relevant": combined_score > 0.3,
                })

            # Sort by relevance score
            scored_evidence.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)

            # Update evidence with scored results
            evidence = scored_evidence
        else:
            evidence = []

        # Check if we have sufficient evidence
        relevant_count = sum(1 for e in evidence if e.get("is_relevant", False))
        has_sufficient_evidence = relevant_count > 0 or len(evidence) > 0

        return {
            "evidence": evidence,
            "step_counter": state.step_counter + 1,
        }

    def _node_generate_response(self, state: AgentState) -> dict[str, Any]:
        """Node 5: Generate grounded answer using LLM or fallback."""
        query = state.query
        evidence = state.evidence
        sources = state.sources

        # Build context from evidence
        context_parts = []
        for i, item in enumerate(evidence[:5]):  # Top 5 evidence
            if item.get("is_relevant", False):
                context_parts.append(f"[Source {i+1}] {item.get('content', '')}")

        context = "\n\n".join(context_parts) if context_parts else ""

        # Generate answer
        if context and evidence:
            # Extract relevant sentences from context
            answer_sentences = []
            for part in context_parts:
                # Take first meaningful sentence
                sentences = part.split('. ')
                for sent in sentences:
                    if len(sent.strip()) > 15:
                        answer_sentences.append(sent.strip())
                        break

            if answer_sentences:
                answer = '. '.join(answer_sentences[:3])
                if not answer.endswith('.'):
                    answer += '.'
            else:
                # Fallback to context summary
                answer = context[:500] + "..." if len(context) > 500 else context
        else:
            answer = "I need to search for more information to answer your question."

        # Update sources information
        updated_sources = []
        for i, src in enumerate(sources[:5]):
            updated_sources.append({
                "id": src.get("id"),
                "page": src.get("page"),
                "content_preview": src.get("content_preview", "")[:200],
                "similarity": src.get("similarity"),
            })

        return {
            "answer": answer,
            "sources": updated_sources,
            "step_counter": state.step_counter + 1,
        }

    def _should_request_approval(self, state: AgentState) -> str:
        """Determine if approval is needed based on workflow state."""
        # Check if approval is marked required
        if state.approval_required:
            return "approve"

        # Check if answer requires sensitive action
        answer = state.answer or ""
        sensitive_keywords = ['delete', 'remove', 'modify', 'change settings', 'admin']
        if any(keyword in answer.lower() for keyword in sensitive_keywords):
            return "approve"

        return "no_approval"

    def _node_request_approval(self, state: AgentState) -> dict[str, Any]:
        """Node 6: Request human approval for sensitive actions."""
        # In a real system, this would create an approval request
        # For now, we mark the status and continue
        answer = state.answer or ""

        return {
            "approval_status": "pending_review",
            "approval_required": True,
            "answer": answer,
            "step_counter": state.step_counter + 1,
        }

    def _node_finalize(self, state: AgentState) -> dict[str, Any]:
        """Node 7: Finalize the workflow and produce final response."""
        return {
            "answer": state.answer,
            "sources": state.sources,
            "approval_status": state.approval_status,
            "error": state.error,
            "step_counter": state.step_counter,
            **{k: v for k, v in state.model_dump().items()
               if k not in ['query', 'intent', 'evidence', 'answer', 'sources',
                            'approval_required', 'approval_status', 'error', 'step_counter']},
        }

    async def execute(
        self,
        query: str,
        user_id: int = None,
        document_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Execute the agent workflow for a given query.

        Args:
            query: User query string
            user_id: Optional user ID for document access control
            document_ids: Optional specific document IDs to search within

        Returns:
            Final workflow result with answer and metadata
        """
        # Initialize state
        initial_state = AgentState(
            query=query,
        )

        # Execute workflow
        try:
            # Run the graph
            config = {"configurable": {"thread_id": f"user_{user_id or 'anon'}"}}
            final_state = await self._compiled_graph.ainvoke(
                initial_state,
                config=config,
            )

            # Return final result
            result = {
                "query": query,
                "answer": final_state.get("answer", ""),
                "sources": final_state.get("sources", []),
                "approval_status": final_state.get("approval_status"),
                "error": final_state.get("error"),
                "steps_completed": final_state.get("step_counter", 0),
            }

            return result

        except Exception as e:
            logger.error(f"Error executing agent workflow: {e}")
            return {
                "query": query,
                "answer": f"Error executing agent workflow: {e!s}",
                "sources": [],
                "approval_status": None,
                "error": str(e),
                "steps_completed": 0,
            }