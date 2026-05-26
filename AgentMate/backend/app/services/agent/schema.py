from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field

class ToolCall(BaseModel):
    tool_name: str = Field(description="The name of the tool to execute.")
    parameters: Dict[str, Any] = Field(description="The parameters extracted for the tool.")

class MissingParam(BaseModel):
    param_name: str = Field(description="The name of the missing parameter.")
    question: str = Field(description="A friendly question to ask the user to provide this missing information.")

class AskUserAction(BaseModel):
    action: Literal["ASK_USER"] = "ASK_USER"
    tool_name: str = Field(description="The name of the tool that requires these parameters.")
    missing_params: List[MissingParam] = Field(description="List of parameters that are required but missing.")
    emotion: Optional[str] = Field(description="The emotion associated with the question (e.g., curious, neutral).", default="neutral")

class ExecuteToolAction(BaseModel):
    action: Literal["EXECUTE_TOOL"] = "EXECUTE_TOOL"
    tool_call: ToolCall = Field(description="The tool and parameters to execute.")
    emotion: Optional[str] = Field(description="The emotion associated with the action (e.g., happy, neutral).", default="happy")

class ChatAction(BaseModel):
    action: Literal["CHAT"] = "CHAT"
    response: str = Field(description="The conversational response to the user.")
    emotion: Optional[str] = Field(description="The emotion associated with the response (e.g., happy, sad, angry, neutral).", default="neutral")

class AgentResponse(BaseModel):
    text: Optional[str] = None
    audio: Optional[str] = None
    emotion: Optional[str] = None
    action: Optional[str] = None
    status: str  # processing, thinking, speaking, idle

class AgentDecision(BaseModel):
    thought: str = Field(description="Internal reasoning process analyzing the user's intent, the required tool, and whether all required parameters are present in the conversation history.")
    action_type: Literal["ASK_USER", "EXECUTE_TOOL", "CHAT"] = Field(description="The type of action to take.")
    payload: Union[AskUserAction, ExecuteToolAction, ChatAction] = Field(description="The specific action payload.")
