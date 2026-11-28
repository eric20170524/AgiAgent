import pytest
import shutil
import tempfile
from pathlib import Path

from nanobot.agent.tools.verify_project import VerifyWebProjectTool
from nanobot.agent.tools.playwright import RunPlaywrightTestTool
from nanobot.agent.tools.app_builder import BootstrapWebAppTool
from nanobot.agent.tools.glob_tool import GlobFilesTool
from nanobot.agent.tools.grep_tool import GrepSearchTool

@pytest.mark.asyncio
async def test_verify_web_project_invalid_cwd():
    tool = VerifyWebProjectTool()
    res = await tool.execute(cwd="/nonexistent/directory/path/here")
    assert "错误" in res

@pytest.mark.asyncio
async def test_verify_web_project_no_checks():
    # Test directory with empty package.json and no scripts
    temp_dir = tempfile.mkdtemp()
    try:
        package_json = Path(temp_dir) / "package.json"
        package_json.write_text("{}", encoding="utf-8")
        
        tool = VerifyWebProjectTool()
        res = await tool.execute(cwd=temp_dir)
        assert "未检测到任何可运行的校验脚本" in res
    finally:
        shutil.rmtree(temp_dir)

@pytest.mark.asyncio
async def test_run_playwright_test_invalid_url():
    tool = RunPlaywrightTestTool()
    # Port 65530 is unlikely to be listening, should fail fast and gracefully
    res = await tool.execute(script_path="test_script.py", target_url="http://localhost:65530")
    assert "无法连接到测试目标服务器" in res

@pytest.mark.asyncio
async def test_bootstrap_web_app_existing_dir():
    temp_dir = tempfile.mkdtemp()
    try:
        project_dir = Path(temp_dir) / "my_project"
        project_dir.mkdir()
        
        tool = BootstrapWebAppTool()
        res = await tool.execute(project_name="my_project", path=temp_dir, framework="vite-react")
        assert "已存在" in res
    finally:
        shutil.rmtree(temp_dir)

@pytest.mark.asyncio
async def test_glob_files_matching():
    temp_dir = tempfile.mkdtemp()
    try:
        Path(temp_dir).mkdir(parents=True, exist_ok=True)
        # Create some files
        (Path(temp_dir) / "test1.py").write_text("print('hello')", encoding="utf-8")
        (Path(temp_dir) / "test2.txt").write_text("hello world", encoding="utf-8")
        
        # Test glob matching *.py
        tool = GlobFilesTool(workspace=Path(temp_dir))
        res = await tool.execute(pattern="*.py", path=temp_dir)
        assert "test1.py" in res
        assert "test2.txt" not in res
    finally:
        shutil.rmtree(temp_dir)

@pytest.mark.asyncio
async def test_grep_search_matching():
    temp_dir = tempfile.mkdtemp()
    try:
        Path(temp_dir).mkdir(parents=True, exist_ok=True)
        # Create a file with searchable content
        (Path(temp_dir) / "code.py").write_text("class MySpecialAgentClass:\n    pass\n", encoding="utf-8")
        
        # Test grep search for MySpecialAgentClass
        tool = GrepSearchTool(workspace=Path(temp_dir))
        res = await tool.execute(query="MySpecialAgentClass", path=temp_dir, is_regex=False)
        assert "code.py" in res
        assert "class MySpecialAgentClass:" in res
    finally:
        shutil.rmtree(temp_dir)
