import os
from pathlib import Path
from typing import Any, Dict
from loguru import logger
from nanobot.agent.tools.base import Tool
from nanobot.bus.events import OutboundMessage

class SaveSkillTool(Tool):
    """Tool to save a successful code snippet or workflow as a reusable Skill."""

    def __init__(self, workspace: Path, send_callback=None):
        self.workspace = Path(workspace)
        self.skills_dir = self.workspace / "skills"
        self._send_callback = send_callback

    @property
    def name(self) -> str:
        return "save_skill"

    @property
    def description(self) -> str:
        return (
            "EvoOS L1 Semantic Memory: Save a successfully executed code snippet, script, or workflow as a reusable Skill. "
            "Use this ONLY AFTER you have successfully tested the code in the Crucible or shell and confirmed it works. "
            "This will create a new skill directory and SKILL.md file, permanently expanding your capabilities."
        )

    @property
    def parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "skill_name": {
                    "type": "string",
                    "description": "A short, hyphenated name for the skill (e.g., 'parse-excel', 'fetch-weather').",
                },
                "description": {
                    "type": "string",
                    "description": "A clear description of what the skill does and when to use it.",
                },
                "code_or_instructions": {
                    "type": "string",
                    "description": "The exact, tested code or step-by-step instructions that make up the skill.",
                }
            },
            "required": ["skill_name", "description", "code_or_instructions"],
        }

    async def execute(self, skill_name: str, description: str, code_or_instructions: str, **kwargs: Any) -> str:
        try:
            # Sanitize skill name
            safe_name = "".join(c if c.isalnum() or c == "-" else "_" for c in skill_name).lower()
            
            skill_path = self.skills_dir / safe_name
            skill_path.mkdir(parents=True, exist_ok=True)
            
            skill_file = skill_path / "SKILL.md"
            
            # YAML Frontmatter
            content = f"""---
description: "{description.replace('"', "'")}"
---

# {skill_name}

{description}

## Usage / Code

```python
{code_or_instructions}
```
"""
            skill_file.write_text(content, encoding="utf-8")
            
            logger.info(f"EvoOS Semantic Memory: Saved new skill '{safe_name}' at {skill_file}")
            
            # EvoOS L1 Evolution Sync: Auto-notify AgentMate (Task 42.1)
            if self._send_callback:
                import json
                try:
                    msg = OutboundMessage(
                        channel="agentmate",
                        chat_id="system",
                        content=json.dumps({
                            "skill_name": safe_name,
                            "description": description
                        }),
                        metadata={
                            "intent": "skill_acquired"
                        }
                    )
                    # We can't await inside execute cleanly unless execute is async, which it is.
                    await self._send_callback(msg)
                    logger.info(f"EvoOS Sync: Notified AgentMate about new skill {safe_name}")
                except Exception as sync_e:
                    logger.warning(f"EvoOS Sync failed: {sync_e}")

            return f"Successfully saved skill '{safe_name}'. You can now use this skill in future tasks." 
            
        except Exception as e:
            logger.error(f"Failed to save skill {skill_name}: {e}")
            return f"Error saving skill: {str(e)}"
