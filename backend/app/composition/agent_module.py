from __future__ import annotations

from app.agents.assistant.assistant_graph import AssistantGraph
from app.agents.assistant.chat_turn_runner import ChatTurnRunner
from app.agents.assistant.conversation_memory import ConversationMemory
from app.agents.assistant.file_plan import FilePlan
from app.agents.assistant.prompt_builder import PromptBuilder
from app.agents.binding import ToolBinder
from app.agents.tools.analysis_tools import AnalysisTools
from app.agents.tools.plan_tools import PlanTools
from app.agents.tools.propose_tools import ProposeTools
from app.agents.tools.python_tools import PythonTools
from app.agents.tools.read_tools import ReadTools
from app.agents.tools.review_tools import ReviewTools
from app.agents.tools.tool_result import ToolResult
from app.agents.tools.write_command_factory import WriteCommandFactory
from app.agents.tools.write_tools import WriteTools
from app.application.classification.catalog_view import CatalogView
from app.application.plans.plan_decisions import PlanDecisions
from app.application.plans.plan_executor import PlanExecutor
from app.application.plans.plan_targets import PlanTargets
from app.application.query.candidate_finder import CandidateFinder
from app.application.query.chart_series import ChartSeries
from app.application.reports.completion_report import CompletionReport
from app.application.review.review_subjects import ReviewSubjects
from app.application.support.turn_metrics import TurnMetrics
from app.application.unprocessed.provider_retry_worker import ProviderRetryWorker
from app.application.unprocessed.unanswered_messages import UnansweredMessages
from app.application.unprocessed.unprocessed_queries import UnprocessedQueries
from app.composition.insights_module import InsightsModule
from app.composition.intake_module import IntakeModule
from app.composition.ledger_module import LedgerModule
from app.composition.platform_module import PlatformModule


class AgentModule:
    """The assistant (agents.md): tools bound per mode (rule 3), the chat turn runner, plans and their executor,
    and the retry of inputs a provider did not answer (DL-139)."""

    def __init__(self, p: PlatformModule, ledger: LedgerModule, intake: IntakeModule,
                 insights: InsightsModule) -> None:
        tool_results = ToolResult()
        self.write_commands = WriteCommandFactory(p.money, p.text_normalizer, insights.movement_queries)
        self.tool_binder = ToolBinder(
            ReadTools(insights.movement_queries,
                      CandidateFinder(p.unit_of_work_factory, p.text_normalizer), p.money, tool_results,
                      CatalogView(p.unit_of_work_factory)),
            WriteTools(ledger.operations, self.write_commands, tool_results),
            ProposeTools(ledger.operations, tool_results),
            PlanTools(ledger.operations, self.write_commands, ledger.command_serializer, tool_results),
            ReviewTools(ledger.review_queries, ledger.operations, tool_results),
            AnalysisTools(insights.query_engine, insights.excel_exporter, ChartSeries(), p.money, tool_results),
            PythonTools(insights.query_engine, insights.sandbox, tool_results))
        self.assistant = AssistantGraph(p.agent_llm, self.tool_binder, PromptBuilder())
        self.chat_turns = ChatTurnRunner(self.assistant, intake.messages, intake.conversation, ConversationMemory(),
                                         p.event_bus, ledger.review_queries, intake.ingestion, intake.voice_intake,
                                         UnprocessedQueries(p.unit_of_work_factory),
                                         CompletionReport(p.unit_of_work_factory, ledger.review_queries),
                                         FilePlan(ledger.operations, ledger.command_serializer, p.money),
                                         UnansweredMessages(p.unit_of_work_factory, ledger.operations),
                                         intake.conversation_titler, TurnMetrics(p.unit_of_work_factory, p.clock))
        self.retry_worker = ProviderRetryWorker(   # DL-139: inputs the provider did not answer, retried
            p.unit_of_work_factory, ledger.operations, intake.document_files, intake.conversation, p.event_bus,
            p.clock, p.id_generator, self.chat_turns.retry_quietly, p.instance_store.is_open)
        self.plan_decisions = PlanDecisions(p.unit_of_work_factory, ledger.review_queries)
        self.plan_executor = PlanExecutor(p.unit_of_work_factory, ledger.operations, self.plan_decisions,
                                          PlanTargets(ReviewSubjects()), ledger.command_serializer,
                                          CompletionReport(p.unit_of_work_factory, ledger.review_queries),
                                          ledger.review_queries, intake.conversation, p.event_bus, p.id_generator)
