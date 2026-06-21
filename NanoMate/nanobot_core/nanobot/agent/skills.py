"""Skills loader for agent capabilities."""

import json
import os
import re
import shutil
import zipfile
from pathlib import Path

# Default builtin skills directory (relative to this file)
BUILTIN_SKILLS_DIR = Path(__file__).parent.parent / "skills"

_EXTRA_SKILL_DIRS: list[Path] = []

def register_skill_dir(path: Path) -> None:
    """Register an extra directory to search for skills."""
    if path not in _EXTRA_SKILL_DIRS:
        _EXTRA_SKILL_DIRS.append(path)

class SkillsLoader:
    """
    Loader for agent skills.

    Skills are markdown files (SKILL.md) that teach the agent how to use
    specific tools or perform certain tasks.
    """

    def __init__(self, workspace: Path, builtin_skills_dir: Path | None = None, extra_skill_dirs: list[Path] | None = None):
        self.workspace = workspace
        self.workspace_skills = workspace / "skills"
        self.builtin_skills = builtin_skills_dir or BUILTIN_SKILLS_DIR
        self.extra_skill_dirs = extra_skill_dirs or _EXTRA_SKILL_DIRS

    def list_skills(self, filter_unavailable: bool = True) -> list[dict[str, str]]:
        """
        List all available skills.

        Args:
            filter_unavailable: If True, filter out skills with unmet requirements.

        Returns:
            List of skill info dicts with 'name', 'path', 'source'.
        """
        skills = []

        for root, source in self._skill_roots():
            self._append_skills_from_root(skills, root, source)

        # Filter by requirements
        if filter_unavailable:
            return [s for s in skills if self._check_requirements(self._get_skill_meta(s["name"]))]
        return skills

    def load_skill(self, name: str) -> str | None:
        """
        Load a skill by name.

        Args:
            name: Skill name (directory name).

        Returns:
            Skill content or None if not found.
        """
        for root, _source in self._skill_roots():
            skill_file = root / name / "SKILL.md"
            if skill_file.exists():
                return skill_file.read_text(encoding="utf-8")

            packaged_skill = root / f"{name}.skill"
            if packaged_skill.exists():
                content = self._read_packaged_skill(packaged_skill)
                if content:
                    return content

        return None

    def load_skills_for_context(self, skill_names: list[str]) -> str:
        """
        Load specific skills for inclusion in agent context.

        Args:
            skill_names: List of skill names to load.

        Returns:
            Formatted skills content.
        """
        parts = []
        for name in skill_names:
            content = self.load_skill(name)
            if content:
                content = self._strip_frontmatter(content)
                parts.append(f"### Skill: {name}\n\n{content}")

        return "\n\n---\n\n".join(parts) if parts else ""

    def build_skills_summary(self) -> str:
        """
        Build a summary of all skills (name, description, path, availability).

        This is used for progressive loading - the agent can read the full
        skill content using read_file when needed.

        Returns:
            XML-formatted skills summary.
        """
        all_skills = self.list_skills(filter_unavailable=False)
        if not all_skills:
            return ""

        def escape_xml(s: str) -> str:
            return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        lines = ["<skills>"]
        for s in all_skills:
            name = escape_xml(s["name"])
            path = s["path"]
            desc = escape_xml(self._get_skill_description(s["name"]))
            skill_meta = self._get_skill_meta(s["name"])
            available = self._check_requirements(skill_meta)

            lines.append(f"  <skill available=\"{str(available).lower()}\">")
            lines.append(f"    <name>{name}</name>")
            lines.append(f"    <description>{desc}</description>")
            lines.append(f"    <location>{path}</location>")

            # Show missing requirements for unavailable skills
            if not available:
                missing = self._get_missing_requirements(skill_meta)
                if missing:
                    lines.append(f"    <requires>{escape_xml(missing)}</requires>")

            lines.append("  </skill>")
        lines.append("</skills>")

        return "\n".join(lines)

    def _get_missing_requirements(self, skill_meta: dict) -> str:
        """Get a description of missing requirements."""
        missing = []
        requires = skill_meta.get("requires", {})
        for b in requires.get("bins", []):
            if not shutil.which(b):
                missing.append(f"CLI: {b}")
        for env in requires.get("env", []):
            if not os.environ.get(env):
                missing.append(f"ENV: {env}")
        return ", ".join(missing)

    def _skill_roots(self) -> list[tuple[Path, str]]:
        """Return skill roots in precedence order."""
        roots: list[tuple[Path, str]] = [(self.workspace_skills, "workspace")]
        if self.builtin_skills:
            roots.append((self.builtin_skills, "builtin"))
        roots.extend((extra_dir, "extra") for extra_dir in self.extra_skill_dirs)
        return roots

    def _append_skills_from_root(self, skills: list[dict[str, str]], root: Path, source: str) -> None:
        """Append directory and packaged skills from one root without overriding higher precedence entries."""
        if not root.exists():
            return

        known = {s["name"] for s in skills}
        for skill_dir in sorted(root.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_file = skill_dir / "SKILL.md"
            if skill_file.exists() and skill_dir.name not in known:
                skills.append({
                    "name": skill_dir.name,
                    "path": str(skill_file),
                    "source": source,
                    "source_type": "directory",
                })
                known.add(skill_dir.name)

        for skill_package in sorted(root.glob("*.skill")):
            name = skill_package.stem
            if name in known:
                continue
            if not self._packaged_skill_member(skill_package):
                continue
            skills.append({
                "name": name,
                "path": str(skill_package),
                "source": source,
                "source_type": "package",
            })
            known.add(name)

    @staticmethod
    def _packaged_skill_member(skill_package: Path) -> str:
        try:
            with zipfile.ZipFile(skill_package) as archive:
                names = archive.namelist()
                if "SKILL.md" in names:
                    return "SKILL.md"
                return next((name for name in names if name.endswith("/SKILL.md")), "")
        except (OSError, zipfile.BadZipFile):
            return ""

    @classmethod
    def _read_packaged_skill(cls, skill_package: Path) -> str | None:
        member = cls._packaged_skill_member(skill_package)
        if not member:
            return None
        try:
            with zipfile.ZipFile(skill_package) as archive:
                return archive.read(member).decode("utf-8", errors="replace")
        except (OSError, zipfile.BadZipFile, KeyError):
            return None

    def _get_skill_description(self, name: str) -> str:
        """Get the description of a skill from its frontmatter."""
        meta = self.get_skill_metadata(name)
        if meta and meta.get("description"):
            return meta["description"]
        return name  # Fallback to skill name

    def _strip_frontmatter(self, content: str) -> str:
        """Remove YAML frontmatter from markdown content."""
        if content.startswith("---"):
            match = re.match(r"^---\n.*?\n---\n", content, re.DOTALL)
            if match:
                return content[match.end():].strip()
        return content

    def _parse_nanobot_metadata(self, raw: str) -> dict:
        """Parse skill metadata JSON from frontmatter (supports nanobot and openclaw keys)."""
        try:
            data = json.loads(raw)
            return data.get("nanobot", data.get("openclaw", {})) if isinstance(data, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}

    def _check_requirements(self, skill_meta: dict) -> bool:
        """Check if skill requirements are met (bins, env vars)."""
        requires = skill_meta.get("requires", {})
        for b in requires.get("bins", []):
            if not shutil.which(b):
                return False
        for env in requires.get("env", []):
            if not os.environ.get(env):
                return False
        return True

    def _get_skill_meta(self, name: str) -> dict:
        """Get nanobot metadata for a skill (cached in frontmatter)."""
        meta = self.get_skill_metadata(name) or {}
        return self._parse_nanobot_metadata(meta.get("metadata", ""))

    def get_always_skills(self) -> list[str]:
        """Get skills marked as always=true that meet requirements."""
        result = []
        for s in self.list_skills(filter_unavailable=True):
            meta = self.get_skill_metadata(s["name"]) or {}
            skill_meta = self._parse_nanobot_metadata(meta.get("metadata", ""))
            if skill_meta.get("always") or meta.get("always"):
                result.append(s["name"])
        return result

    def get_skill_metadata(self, name: str) -> dict | None:
        """
        Get metadata from a skill's frontmatter.

        Args:
            name: Skill name.

        Returns:
            Metadata dict or None.
        """
        content = self.load_skill(name)
        if not content:
            return None

        if content.startswith("---"):
            match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
            if match:
                # Simple YAML parsing
                metadata = {}
                for line in match.group(1).split("\n"):
                    if ":" in line:
                        key, value = line.split(":", 1)
                        metadata[key.strip()] = value.strip().strip('"\'')
                return metadata

        return None
