from __future__ import annotations

import tomllib
from pathlib import Path


def test_only_queue_and_a2ui_tools_are_registered() -> None:
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    registered = project["project"]["entry-points"]["nanobot.tools"]

    assert registered == {
        "ask_panel_queue": "nanobot_ask_panel.tools:GetPanelQueueTool",
        "ask_panel_a2ui": "nanobot_ask_panel.tools:RenderA2uiTool",
    }
