"""Interactive cmd shell for IG Prism."""

from __future__ import annotations

import cmd
import os
import readline
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.commands.handler import ALL_COMMANDS, CommandHandler, command_groups
from src.utils.validators import normalize_username


class InstagramShell(cmd.Cmd):
    intro = "Type help to list commands. Try: doctor, feature_status, info, posts, comment_help, dorks. Type exit to quit."

    def __init__(self, handler: CommandHandler) -> None:
        super().__init__()
        self.handler = handler
        self.console = Console()
        self.history_path = Path.home() / ".ig_prism_cli_history"
        self._setup_history()
        self._refresh_prompt()

    def _setup_history(self) -> None:
        try:
            if self.history_path.exists():
                readline.read_history_file(self.history_path)
            readline.set_history_length(3000)
            readline.set_completer_delims(" \t\n")
        except Exception:
            pass

    def postloop(self) -> None:
        try:
            readline.write_history_file(self.history_path)
        except Exception:
            pass

    def _refresh_prompt(self) -> None:
        self.prompt = f"[IG Prism:@{self.handler.session.target_username}]> "

    def completenames(self, text: str, *ignored: Any) -> list[str]:
        names = list(ALL_COMMANDS) + ["help", "clear", "target", "exit", "quit"]
        return [name for name in names if name.startswith(text)]

    def default(self, line: str) -> None:
        command, args = self._split(line)
        try:
            self.handler.execute(command, args)
        except Exception as exc:
            self.console.print(f"[bold red]Error:[/bold red] {exc}")

    def emptyline(self) -> None:
        return None

    @staticmethod
    def _split(line: str) -> tuple[str, str]:
        parts = line.strip().split(maxsplit=1)
        if not parts:
            return "", ""
        return parts[0], parts[1] if len(parts) > 1 else ""

    def do_help(self, arg: str) -> None:  # noqa: D401
        """Show command list."""
        table = Table(title="IG Prism Commands", border_style="bright_magenta", header_style="bold white on dark_magenta")
        table.add_column("Group", style="bold cyan", no_wrap=True)
        table.add_column("Commands", style="white")
        for group, commands in command_groups().items():
            table.add_row(group, ", ".join(commands))
        table.add_row("System", "help, clear, target <username>, exit, quit")
        self.console.print(table)
        self.console.print(Panel.fit(
            "[bold green]Good first run:[/bold green] doctor → feature_status → open_profile → info → posts → captions → hashtags → export_csv\n"
            "[bold yellow]Comments:[/bold yellow] comment_help or comments https://www.instagram.com/p/SHORTCODE/\n"
            "[bold cyan]Firefox/public search:[/bold cyan] dorks, dork_profile, dork_all, browser_search <query>",
            title="Quick tips",
            border_style="green",
        ))

    def do_clear(self, arg: str) -> None:
        """Clear the terminal."""
        os.system("cls" if os.name == "nt" else "clear")

    def do_target(self, arg: str) -> None:
        """Change target username: target nasa"""
        username = normalize_username(arg)
        if not username:
            self.console.print(f"Current target: [bold]@{self.handler.session.target_username}[/bold]")
            return
        self.handler.session.set_target(username)
        self._refresh_prompt()
        self.console.print(Panel.fit(f"Target changed to [bold cyan]@{username}[/bold cyan]. Cache cleared.", title="Target", border_style="cyan"))

    def do_exit(self, arg: str) -> bool:
        """Exit shell."""
        return True

    def do_quit(self, arg: str) -> bool:
        """Exit shell."""
        return True

    def do_EOF(self, arg: str) -> bool:  # noqa: N802
        self.console.print()
        return True
