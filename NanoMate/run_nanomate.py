#!/usr/bin/env python3
import sys
import os
import warnings

# Suppress Google Auth warning about ADC quota projects
warnings.filterwarnings(
    "ignore", 
    message="Your application has authenticated using end user credentials from Google Cloud SDK without a quota project", 
    category=UserWarning, 
    module="google.auth._default"
)

# Add the current directory to sys.path so nanobot can be imported
base_dir = os.path.abspath(os.path.dirname(__file__))
sys.path.insert(0, base_dir)
sys.path.insert(0, os.path.join(base_dir, "nanobot_core"))

import logging
from nanobot.cli.commands import app, agent
import typer

try:
    from nanomate_ext.tribunal.integration import register_tribunal_extension

    register_tribunal_extension()
except Exception as _tribunal_exc:
    logging.getLogger("nanomate").debug(f"Tribunal extension not loaded: {_tribunal_exc}")

@app.command(name="chat", help="Interact with the agent directly, loading recent history")
def chat_cmd(
    message: str = typer.Option(None, "--message", "-m", help="Message to send to the agent"),
    session_id: str = typer.Option("cli:direct", "--session", "-s", help="Session ID"),
    workspace: str | None = typer.Option(None, "--workspace", "-w", help="Workspace directory"),
    config: str | None = typer.Option(None, "--config", "-c", help="Config file path"),
    markdown: bool = typer.Option(True, "--markdown/--no-markdown", help="Render assistant output as Markdown"),
    logs: bool = typer.Option(False, "--logs/--no-logs", help="Show nanobot runtime logs during chat"),
):
    if not message:
        try:
            from pathlib import Path
            from nanobot.config.loader import load_config
            from nanobot.session.manager import SessionManager
            from nanobot.cli.commands import console
            from rich.markdown import Markdown
            from rich.text import Text

            # Resolve config to get workspace
            cfg = load_config(Path(config).expanduser().resolve() if config else None)
            ws_path = Path(workspace).expanduser().resolve() if workspace else cfg.workspace_path
            sm = SessionManager(ws_path)
            session = sm.get_or_create(session_id)
            
            # Get last few messages for context
            history = session.get_history(max_messages=20)
            
            if history:
                console.print("\n[dim]--- Recent Context ---[/dim]\n")
                for msg in history:
                    role = msg.get("role")
                    content = msg.get("content")
                    if not content:
                        continue
                        
                    if role == "user":
                        console.print(f"[bold blue]You:[/bold blue] {content}\n")
                    elif role == "assistant":
                        console.print("[bold cyan]NanoMate:[/bold cyan]")
                        if markdown:
                            console.print(Markdown(content))
                        else:
                            console.print(Text(content))
                        console.print()
                console.print("[dim]--- End of Context ---[/dim]\n")
        except Exception as e:
            pass  # Silently continue if history loading fails
            
    # Delegate to the original agent command
    agent(
        message=message,
        session_id=session_id,
        workspace=workspace,
        config=config,
        markdown=markdown,
        logs=logs
    )

if __name__ == "__main__":
    app()
