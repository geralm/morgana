from __future__ import annotations


class ActivitySteps:
    """What the assistant is doing, as one word the chat shows while the reply is not there yet (DL-175).

    A step is a key, never text: the frontend words it (DL-171), and an `activity` event carries nothing the owner
    wrote, so it is safe to stream and is never logged (AD-21). A tool not listed here is still `thinking`.
    """

    THINKING = "thinking"
    READING_FILES = "reading_files"

    _BY_TOOL: dict[str, str] = {
        **dict.fromkeys(("list_movements", "get_record", "find_candidates", "list_catalog"), "looking_up"),
        **dict.fromkeys(("query_spending", "compare_periods", "rank", "price_history", "compare_prices"), "analysing"),
        "run_python": "calculating",
        "make_chart": "charting",
        "export_excel": "exporting",
        **dict.fromkeys(("list_review_items", "list_agent_decisions"), "checking_review"),
        **dict.fromkeys(("submit_plan", "propose_resolution", "register_movements", "edit_fields", "edit_item",
                         "classify", "soft_delete", "delete_matching", "restore", "undo_group", "link", "unlink"),
                        "preparing_changes"),
    }

    @classmethod
    def for_tool(cls, name: str) -> str:
        if name.startswith("propose_"):
            return "preparing_changes"
        return cls._BY_TOOL.get(name, cls.THINKING)
