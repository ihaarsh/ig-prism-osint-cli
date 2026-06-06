"""Entry point for IG Prism OSINT CLI v3."""

from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from src.api.client import APIClient
from src.api.exceptions import InstagramAnalyticsError
from src.commands.handler import CommandHandler, SAFE_VERSION
from src.commands.shell import InstagramShell
from src.utils.config import ConfigurationManager
from src.utils.logging import setup_logger
from src.utils.output import OutputManager
from src.utils.session import SessionManager
from src.utils.validators import normalize_username


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="IG Prism: provider-based Instagram analytics + safe public dork CLI.")
    parser.add_argument("target_username", help="Instagram username or profile URL")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser.parse_args()


def banner(target: str) -> Panel:
    text = Text()
    text.append("IG Prism OSINT CLI\n", style="bold bright_magenta")
    text.append(f"Target: @{target}\n", style="bold cyan")
    text.append("Mode: documented provider APIs + safe public browser dorks only\n", style="green")
    text.append("No Instagram passwords. No bypassing. Public/authorized data only.", style="dim")
    return Panel.fit(text, title=SAFE_VERSION, border_style="bright_magenta")


def main() -> int:
    console = Console()
    args = parse_args()
    logger = setup_logger(args.log_level)
    try:
        config = ConfigurationManager.load(args.config)
        session = SessionManager(normalize_username(args.target_username))
        output = OutputManager(
            base_dir=config.get("output.base_dir", "output"),
            autosave_csv=bool(config.get("output.autosave_csv", True)),
            autosave_excel=bool(config.get("output.autosave_excel", False)),
        )
        api_client = APIClient(config, logger)
        handler = CommandHandler(api_client, session, output, config, logger)

        console.print(banner(session.target_username))
        InstagramShell(handler).cmdloop()
        return 0
    except InstagramAnalyticsError as exc:
        console.print(f"[red]Startup error:[/red] {exc}")
        return 2
    except KeyboardInterrupt:
        console.print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
