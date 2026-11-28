from pathlib import Path
import pytest
from nanobot.agent.context import ContextBuilder


def test_load_local_rules_empty(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    builder = ContextBuilder(workspace)
    assert builder._load_local_rules() is None


def test_load_local_rules_hierarchical(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    
    sub_dir = workspace / "src" / "components"
    sub_dir.mkdir(parents=True)
    
    # 1. Create CLAUDE.md in workspace root
    claude_root = workspace / "CLAUDE.md"
    claude_root.write_text("root rules", encoding="utf-8")
    
    # 2. Create CLAUDE.local.md in sub_dir
    claude_sub = sub_dir / "CLAUDE.local.md"
    claude_sub.write_text("---\ntitle: Sub Rules\n---\nsub local rules", encoding="utf-8")
    
    # 3. Create a modular rule under .nanobot/rules/
    rules_dir = workspace / ".nanobot" / "rules"
    rules_dir.mkdir(parents=True)
    mod_rule = rules_dir / "01_formatting.md"
    mod_rule.write_text("modular formatting rules", encoding="utf-8")
    
    # Set CWD to sub_dir
    monkeypatch.chdir(sub_dir)
    
    builder = ContextBuilder(workspace)
    res = builder._load_local_rules()
    
    assert res is not None
    assert "### Local Rules (CLAUDE.md)\n\nroot rules" in res
    assert "### Local Rules (src/components/CLAUDE.local.md)\n\nsub local rules" in res
    assert "### Modular Rule: 01_formatting\n\nmodular formatting rules" in res
    # Frontmatter should be stripped
    assert "title: Sub Rules" not in res


def test_load_local_rules_outside_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    
    # Create CLAUDE.md in workspace root
    claude_root = workspace / "CLAUDE.md"
    claude_root.write_text("root rules", encoding="utf-8")
    
    # Set CWD to outside_dir
    monkeypatch.chdir(outside_dir)
    
    builder = ContextBuilder(workspace)
    res = builder._load_local_rules()
    
    # When CWD is outside workspace, it should fallback to workspace_root,
    # so workspace CLAUDE.md should still be loaded.
    assert res is not None
    assert "### Local Rules (CLAUDE.md)\n\nroot rules" in res
