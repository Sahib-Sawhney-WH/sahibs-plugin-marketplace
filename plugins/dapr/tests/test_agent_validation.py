"""
Agent Configuration Validation Tests (dapr-agents v1.x)
=======================================================

Tests for open-source CNCF dapr-agents (v1.x) DurableAgent, AgentRunner, and @tool patterns.
"""

import re


class TestToolDecoratorValidation:
    """Test @tool decorator validation for agent tools."""

    def test_tool_with_decorator_passes(self, temp_dir):
        code = '''
from dapr_agents.tool import tool

@tool
async def search(query: str) -> str:
    """Search for information based on query."""
    return f"Results for: {query}"
'''
        path = temp_dir / "search_tool.py"
        path.write_text(code, encoding="utf-8")

        issues = validate_tool_file(path.read_text(encoding="utf-8"))
        assert len(issues) == 0, f"Valid tool should pass: {issues}"

    def test_tool_without_docstring_warns(self, temp_dir):
        code = '''
from dapr_agents.tool import tool

@tool
async def search(query: str) -> str:
    return f"Results for: {query}"
'''
        path = temp_dir / "no_docstring_tool.py"
        path.write_text(code, encoding="utf-8")

        issues = validate_tool_file(path.read_text(encoding="utf-8"))
        assert any("docstring" in issue.lower() for issue in issues)


class TestDurableAgentConfigValidation:
    """Test DurableAgent v1.x configuration validation."""

    def test_valid_durable_agent_config_passes(self, temp_dir):
        code = '''
from dapr_agents.agents.durable import DurableAgent
from dapr_agents.llm.dapr import DaprChatClient
from dapr_agents.tool import tool

@tool
def search(query: str) -> str:
    """Search for information."""
    return f"Results for: {query}"

agent = DurableAgent(
    name="research-assistant",
    role="Research Assistant",
    goal="Answer user questions accurately",
    instructions=["Help users find information."],
    llm=DaprChatClient(component_name="llm-provider"),
    tools=[search],
)
'''
        path = temp_dir / "my_agent.py"
        path.write_text(code, encoding="utf-8")

        issues = validate_agent_file(path.read_text(encoding="utf-8"))
        assert len(issues) == 0, f"Valid DurableAgent should pass: {issues}"

    def test_agent_without_name_fails(self, temp_dir):
        code = '''
from dapr_agents.agents.durable import DurableAgent

agent = DurableAgent(
    role="Research Assistant",
    instructions=["Help users find information."],
)
'''
        path = temp_dir / "nameless_agent.py"
        path.write_text(code, encoding="utf-8")

        issues = validate_agent_file(path.read_text(encoding="utf-8"))
        assert any("name" in issue.lower() for issue in issues)

    def test_removed_pre_v1_assistant_agent_fails(self, temp_dir):
        code = '''
from dapr_agents import AssistantAgent

agent = AssistantAgent(
    name="legacy",
    role="Helper",
    instructions="Removed pre-1.0 class"
)
'''
        path = temp_dir / "legacy_agent.py"
        path.write_text(code, encoding="utf-8")

        issues = validate_agent_file(path.read_text(encoding="utf-8"))
        assert any("AssistantAgent" in issue for issue in issues)

    def test_agent_with_hardcoded_api_key_fails(self, temp_dir):
        code = '''
from dapr_agents.agents.durable import DurableAgent
import openai

openai.api_key = "sk-abc123456789"

agent = DurableAgent(
    name="assistant",
    role="Helper",
    instructions=["Help users."]
)
'''
        path = temp_dir / "hardcoded_key_agent.py"
        path.write_text(code, encoding="utf-8")

        issues = validate_agent_file(path.read_text(encoding="utf-8"))
        assert any("api key" in issue.lower() for issue in issues)


class TestAsyncAndPydanticValidation:
    """Test async/await and Pydantic args_model patterns."""

    def test_async_tool_with_io_passes(self, temp_dir):
        code = '''
from dapr_agents.tool import tool
import aiohttp

@tool
async def fetch_data(url: str) -> str:
    """Fetch data from URL."""
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            return await response.text()
'''
        path = temp_dir / "async_tool.py"
        path.write_text(code, encoding="utf-8")
        assert validate_async_patterns(path.read_text(encoding="utf-8")) == []

    def test_pydantic_args_model_with_descriptions_passes(self, temp_dir):
        code = '''
from pydantic import BaseModel, Field
from dapr_agents.tool import tool

class SearchInput(BaseModel):
    query: str = Field(..., description="The search query string")
    max_results: int = Field(10, description="Maximum number of results")

@tool(args_model=SearchInput)
def search(query: str, max_results: int = 10) -> str:
    """Search with structured input."""
    return f"Found {max_results} results for {query}"
'''
        path = temp_dir / "pydantic_tool.py"
        path.write_text(code, encoding="utf-8")
        assert validate_pydantic_usage(path.read_text(encoding="utf-8")) == []


def validate_tool_file(content: str) -> list:
    issues = []
    tool_pattern = re.compile(r"@tool(?:\([^)]*\))?\s*\n\s*(async\s+)?def\s+(\w+)\s*\([^)]*\)[^:]*:", re.MULTILINE)
    for _, func_name in tool_pattern.findall(content):
        doc_re = re.compile(rf'def\s+{func_name}\s*\([^)]*\)[^:]*:\s*\n\s*("""|\'\'\')', re.MULTILINE)
        if not doc_re.search(content):
            issues.append(f"Tool '{func_name}' should have a docstring for LLM understanding")
    return issues


def validate_agent_file(content: str) -> list:
    issues = []
    for pattern in (
        r'api_key\s*=\s*["\']sk-[^"\']+["\']',
        r'OPENAI_API_KEY\s*=\s*["\'][^"\']+["\']',
        r'openai\.api_key\s*=\s*["\'][^"\']+["\']',
    ):
        if re.search(pattern, content):
            issues.append("API key should be loaded from Dapr secret/conversation component or env var, not hardcoded")
            break

    if "AssistantAgent(" in content:
        issues.append("AssistantAgent was removed in dapr-agents v1.x; use DurableAgent + AgentRunner")

    if "DurableAgent(" in content:
        match = re.search(r"DurableAgent\s*\(([\s\S]*?)\)\s*$", content, re.MULTILINE)
        if match:
            args_block = match.group(1)
            for field in ("name", "role", "instructions"):
                if f"{field}=" not in args_block and f"{field} =" not in args_block:
                    issues.append(f"DurableAgent should define '{field}'")
    return issues


def validate_async_patterns(content: str) -> list:
    issues = []
    for pattern, msg in (
        (r"\brequests\.get\b", "Use httpx/aiohttp for async I/O"),
        (r"\brequests\.post\b", "Use httpx/aiohttp for async I/O"),
    ):
        if re.search(pattern, content) and "async def" not in content:
            issues.append(msg)
    return issues


def validate_pydantic_usage(content: str) -> list:
    issues = []
    if "BaseModel" in content and "Field(" in content:
        if not re.search(r"Field\([^)]*description\s*=", content, re.DOTALL):
            issues.append("Pydantic Fields should include 'description' for LLM understanding")
    return issues
