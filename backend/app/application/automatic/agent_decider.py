from __future__ import annotations

import dataclasses
import logging

from pydantic import BaseModel, Field

from app.ports.llm import ContentPart, IAgentLLMResolver
from app.shared.result import ErrorDetail, Result

_logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)
class DecisionQuestion:
    """A question a Pilot card would ask, for the agent to settle in Automatic (FR-DUP-4, FR-MOV-3, FR-EDT-1).
    `options` maps an option id to a short masked description; the agent can only pick one of these ids."""

    id: str
    about: str
    options: dict[str, str]


class _Choice(BaseModel):
    question: str = Field(description="The question code, e.g. q2.")
    option: str | None = Field(default=None, description="An option code of that question, e.g. o1, or null.")


class _Choices(BaseModel):
    choices: list[_Choice] = Field(default_factory=list)


class AgentDecider:
    """Asks the `agent` capability to choose one option per question (DL-100). Questions and options are sent as
    codes and mapped back, so the answer can only be one of the given ids: never a new value (rule 4). A question
    without a usable answer is left out of the result; its card then opens as in Pilot (DL-103)."""

    def __init__(self, agent_llm: IAgentLLMResolver, instructions: str) -> None:
        self._agent_llm = agent_llm
        self._instructions = instructions

    @staticmethod
    def _one_line(text: str) -> str:
        """Each question and option on one line, so the codes stay unambiguous."""
        return " / ".join(part.strip() for part in text.splitlines() if part.strip())

    async def decide(self, questions: list[DecisionQuestion]) -> Result[dict[str, str], ErrorDetail]:
        if not questions:
            return Result.ok({})
        agent = await self._agent_llm.resolve()
        if not agent.is_success:
            return agent.propagate()
        codes: dict[str, tuple[DecisionQuestion, dict[str, str]]] = {}
        lines: list[str] = []
        for n, question in enumerate(questions, start=1):
            options = {f"o{k}": option_id for k, option_id in enumerate(question.options, start=1)}
            codes[f"q{n}"] = (question, options)
            lines.append(f"q{n}: {self._one_line(question.about)}")
            lines += [f"  {code}: {self._one_line(question.options[option_id])}" for code, option_id in options.items()]
        answer = await agent.value.structured(self._instructions, [ContentPart(text="\n".join(lines))], _Choices)
        if not answer.is_success:
            _logger.warning("decision_failed", extra={"fields": {"code": answer.error_details.code}})
            return answer
        chosen: dict[str, str] = {}
        for choice in answer.value.choices:   # type: ignore[attr-defined]
            found = codes.get(choice.question.strip())
            if found is not None and choice.option is not None and choice.option.strip() in found[1]:
                chosen.setdefault(found[0].id, found[1][choice.option.strip()])
        _logger.info("decisions_made", extra={"fields": {"questions": len(questions), "decided": len(chosen)}})
        return Result.ok(chosen)
