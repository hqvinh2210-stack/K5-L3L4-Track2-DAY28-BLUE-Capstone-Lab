"""Luong xu ly mot tac vu A2A: working -> tim tai lieu -> tong hop -> completed.

Bat ky loi nao cung ve `failed` co thong diep: tac vu KHONG BAO GIO treo.
research-agent khong co va khong duoc cap cong cu ghi (create_credit_request).
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from a2a.helpers.proto_helpers import new_task, new_task_from_user_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import Part, TaskState

from services.research_agent.knowledge import DEFAULT_TOP_K, DocumentSearch, FoundDocument
from services.research_agent.metrics import A2A_TASKS
from services.research_agent.summarize import Summarizer

KHONG_TIM_THAY = (
    "Khong tim thay tai lieu chinh sach phu hop voi cau hoi nay. "
    "Toi khong suy doan them de tranh dua ra so lieu sai."
)


def text_part(text: str) -> Part:
    return Part(text=text)


class PolicyResearchExecutor(AgentExecutor):
    """Chi doc tai lieu. Khong cong cu ghi, khong goi create_credit_request."""

    def __init__(
        self, search: DocumentSearch, summarizer: Summarizer, top_k: int = DEFAULT_TOP_K
    ) -> None:
        self._search = search
        self._summarizer = summarizer
        self._top_k = top_k

    @staticmethod
    def _updater(context: RequestContext, event_queue: EventQueue) -> TaskUpdater:
        # task_id/context_id do framework dat; ep kieu de mypy strict khong phai doan.
        return TaskUpdater(event_queue, context.task_id or "", context.context_id or "")

    @staticmethod
    def _new_task(context: RequestContext) -> Any:
        """Task ban dau. Uu tien dung message cua nguoi dung; neu khong co thi dung
        task_id/context_id san co, de executor khong phu thuoc hinh dang day du cua context."""
        message = getattr(context, "message", None)
        if message is not None:
            return new_task_from_user_message(message)
        return new_task(
            context.task_id or str(uuid4()),
            context.context_id or str(uuid4()),
            TaskState.TASK_STATE_SUBMITTED,
        )

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        # a2a-sdk 1.x: phai enqueue Task TRUOC moi duoc phat TaskStatusUpdateEvent,
        # khong thi server tra -32006 INVALID_AGENT_RESPONSE.
        task = context.current_task
        if task is None:
            task = self._new_task(context)
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)

        try:
            await updater.start_work(updater.new_agent_message([text_part("Dang tim tai lieu")]))
            question = context.get_user_input().strip()
            if not question:
                raise ValueError("Cau hoi rong")

            documents: list[FoundDocument] = await self._search.search(question, self._top_k)
            await updater.start_work(
                updater.new_agent_message([text_part(f"Tim thay {len(documents)} tai lieu")])
            )

            if not documents:
                answer = KHONG_TIM_THAY
            else:
                answer = await self._summarizer.summarize(question, documents)

            await updater.add_artifact([text_part(answer)], name="answer")
            await updater.add_artifact(
                [text_part(doc.doc_id) for doc in documents] or [text_part("")],
                name="sources",
            )
            await updater.complete()
            A2A_TASKS.labels(outcome="completed").inc()
        except Exception as exc:  # moi loi deu phai thanh `failed`, khong duoc treo
            A2A_TASKS.labels(outcome="failed").inc()
            await updater.failed(updater.new_agent_message([text_part(f"Tac vu that bai: {exc}")]))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        updater = self._updater(context, event_queue)
        A2A_TASKS.labels(outcome="cancelled").inc()
        await updater.cancel()
