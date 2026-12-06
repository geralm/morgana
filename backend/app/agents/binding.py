from __future__ import annotations

from langchain_core.tools import BaseTool

from app.agents.tools.analysis_tools import AnalysisTools
from app.agents.tools.plan_tools import PlanTools
from app.agents.tools.propose_tools import ProposeTools
from app.agents.tools.python_tools import PythonTools
from app.agents.tools.read_tools import ReadTools
from app.agents.tools.review_tools import ReviewTools
from app.agents.tools.turn_context import TurnContext
from app.agents.tools.write_tools import WriteTools
from app.domain.models.enums import Mode


class ToolBinder:
    """The tool set per mode (agents.md §3, requirements §8.2, rule 3), chosen when the graph is built.

    Planning: read + analyse + plan. Pilot and Automatic: read + analyse + write + propose + propose_resolution.
    A tool that is not bound cannot be called; the operations layer checks the mode again on every write.
    """

    def __init__(self, read: ReadTools, write: WriteTools, propose: ProposeTools, plan: PlanTools,
                 review: ReviewTools, analysis: AnalysisTools,
                 python: PythonTools) -> None:
        self._python = python
        self._analysis = analysis
        self._review = review
        self._read = read
        self._write = write
        self._propose = propose
        self._plan = plan

    def tools_for(self, mode: Mode, turn: TurnContext) -> list[BaseTool]:
        tools = (self._read.tools(turn) + self._analysis.tools(turn) + self._python.tools(turn)   # run_python: every mode
                 + self._review.read(turn))
        if mode is Mode.PLANNING:
            return tools + self._plan.tools(turn)
        return tools + self._write.tools(turn) + self._propose.tools(turn) + self._review.resolve(turn)
