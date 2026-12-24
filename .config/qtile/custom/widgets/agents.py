"""
Claude Code, Codex and Grok sessions and usage, read from the files the hooks write

The hooks send a D-Bus signal on every change, so the widget does not poll
"""

import asyncio
import os
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from dbus_fast import Message
from libqtile.utils import add_signal_receiver
from libqtile.widget.base import _Widget
from qtile_extras import widget

from custom.theme import (
    ICON_SIZE,
    TEXT_FONT,
    colors,
)
from custom.widgets.blocks import (
    BLOCK_PADDING,
    left_deco,
    right_deco,
    separator,
    status_icon,
)

RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
STATE_DIR = RUNTIME / "claude-state"
USAGE_DIR = RUNTIME / "claude-usage"
CLAUDE_PERSONAL = "personal"
CLAUDE_WORK = "invera"
CLAUDE_WORK_LABEL = "inv"
CLAUDE_ORANGE = "#d77757"
CODEX_AQUA = "#7aa89f"
GROK_VIOLET = "#957fb8"
IDLE = "#9a9a9a"
STATES = ("waiting", "working", "done")
ICONS = Path(__file__).resolve().parents[2] / "icons"
STALE = 12 * 3600
SIGNAL_PATH = "/dev/gabox/Claude"
SIGNAL_INTERFACE = "dev.gabox.Claude"


def claude_accounts() -> tuple[str, ...]:
    """
    The work account only if its config folder exists
    """
    if (Path.home() / f".claude-{CLAUDE_WORK}").is_dir():
        return (CLAUDE_PERSONAL, CLAUDE_WORK)
    return (CLAUDE_PERSONAL,)


@dataclass(frozen=True, slots=True)
class Agent:
    """
    Accounts are the names the hooks write under
    """

    name: str
    color: str
    accounts: tuple[str, ...]


def session_states(account: str) -> list[str]:
    """
    Recent session states, most urgent first
    """
    folder = STATE_DIR / account
    if not folder.is_dir():
        return []
    cutoff = time.time() - STALE
    states = []
    for path in folder.iterdir():
        try:
            if path.stat().st_mtime > cutoff:
                states.append(path.read_text().strip())
        except FileNotFoundError:
            continue
    return sorted((s for s in states if s in STATES), key=STATES.index)


@dataclass(frozen=True, slots=True)
class UsageWindow:
    """
    A usage window (5h or 7d): percent used and reset time
    """

    label: str
    used: int
    resets_at: int

    def current_used(self, now: float) -> int:
        if self.used < 0:
            return -1
        return 0 if now >= self.resets_at else self.used


def account_usage(account: str) -> list[UsageWindow]:
    """
    Usage as written by the statusline script
    """
    try:
        fields = (USAGE_DIR / account).read_text().split()
        u5, r5, u7, r7 = (int(field) for field in fields)
    except (FileNotFoundError, ValueError):
        return []
    return [UsageWindow("5h", u5, r5), UsageWindow("7d", u7, r7)]


def usage_color(used: int) -> str:
    if used >= 85:
        return colors.fail
    if used >= 60:
        return "#ffa066"
    return colors.text


def reset_label(resets_at: int, now: float) -> str:
    """
    Weekday only when the reset is not today
    """
    reset = datetime.fromtimestamp(resets_at)
    today = reset.date() == datetime.fromtimestamp(now).date()
    return reset.strftime("%H:%M" if today else "%a %H:%M")


def usage_markup(windows: list[UsageWindow], now: float) -> str:
    """
    Remaining percent of each known window

    An exhausted window blocks the agent, so only its reset time shows
    """
    known = [window for window in windows if window.current_used(now) >= 0]
    exhausted = [window for window in known if window.current_used(now) >= 100]
    if exhausted:
        last = max(exhausted, key=lambda window: window.resets_at)
        label = status_icon(last.label, colors.inactive)
        return f"{label} {status_icon(reset_label(last.resets_at, now), colors.fail)}"
    return " ".join(
        f"{status_icon(window.label, colors.inactive)} "
        f"{status_icon(f'{100 - used}%', usage_color(used))}"
        for window in known
        for used in (window.current_used(now),)
    )


def agent_status(agent: Agent, account: str) -> str:
    states = session_states(account)
    styles = {"waiting": colors.fail, "working": agent.color, "done": IDLE}
    squares = "".join(status_icon("■", styles[state]) for state in states)
    parts = (
        status_icon(CLAUDE_WORK_LABEL, colors.inactive)
        if account == CLAUDE_WORK
        else "",
        squares,
        usage_markup(account_usage(account), time.time()),
    )
    text = " ".join(part for part in parts if part)
    return text or status_icon("■", colors.inactive)


class AgentBlock(widget.GenPollText):
    """
    Click switches account
    """

    def __init__(self, agent: Agent, logo: widget.Image, **config: Any) -> None:
        super().__init__(**config)
        self.agent = agent
        self.logo = logo
        self.account = agent.accounts[0]
        self._reset_timer: asyncio.TimerHandle | None = None
        self.add_callbacks({"Button1": self.next_account})
        logo.add_callbacks({"Button1": self.next_account})

    async def _config_async(self) -> None:
        await super()._config_async()
        await add_signal_receiver(
            self._on_signal,
            session_bus=True,
            signal_name="Changed",
            dbus_interface=SIGNAL_INTERFACE,
            path=SIGNAL_PATH,
        )

    def _on_signal(self, _message: Message) -> None:
        self.force_update()

    def next_account(self) -> None:
        accounts = self.agent.accounts
        index = accounts.index(self.account)
        self.account = accounts[(index + 1) % len(accounts)]
        self.force_update()

    def poll(self) -> str:
        return agent_status(self.agent, self.account)

    def _paint_logo(self) -> None:
        """
        Agent color with open sessions, dimmed without
        """
        active = bool(session_states(self.account))
        self.logo.colour = self.agent.color if active else colors.inactive
        if self.logo.configured:
            self.logo.draw()

    def update(self, text: str) -> None:
        super().update(text)
        self._paint_logo()
        if self._reset_timer is not None:
            self._reset_timer.cancel()
        now = time.time()
        windows = account_usage(self.account)
        upcoming = [w.resets_at for w in windows if w.resets_at > now]
        self._reset_timer = (
            self.timeout_add(min(upcoming) - now + 1, self.force_update)
            if upcoming
            else None
        )


def make_agent(agent: Agent) -> list[_Widget]:
    logo = widget.Image(
        name=f"{agent.name}_logo",
        filename=str(ICONS / f"{agent.name}.svg"),
        mask=True,
        colour=colors.inactive,
        margin_x=0,
        margin_y=(28 - ICON_SIZE) // 2,
        padding=BLOCK_PADDING,
        decorations=left_deco(colors.value_block),
    )
    block = AgentBlock(
        agent,
        logo,
        name=agent.name,
        update_interval=None,
        font=TEXT_FONT,
        padding=BLOCK_PADDING,
        decorations=right_deco(),
    )
    return [logo, block, separator()]


def make_agents() -> list[_Widget]:
    """
    Only the agents installed on this machine
    """
    agents = (
        Agent("claude", CLAUDE_ORANGE, claude_accounts()),
        Agent("codex", CODEX_AQUA, ("codex",)),
        Agent("grok", GROK_VIOLET, ("grok",)),
    )
    return [
        part
        for agent in agents
        if (Path.home() / f".{agent.name}").is_dir()
        for part in make_agent(agent)
    ]
