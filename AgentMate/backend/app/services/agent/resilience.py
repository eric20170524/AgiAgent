import json
import logging
from typing import TypeVar, Type, Any, Dict, Optional
from pydantic import BaseModel, ValidationError

from app.services.llm_universal import LlmUniversal

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

MAX_RETRIES = 3

REPAIR_TEMPLATE = """
Your previous output failed to parse as valid JSON conforming to the required schema.
Error details: {error_message}

Previous invalid output:
{invalid_output}

Please fix the errors and return ONLY a valid JSON object matching the requested schema. Do not include markdown formatting like ```json.
"""

def extract_json_from_text(text: str) -> str:
    """Extract JSON object from a string that might contain markdown formatting."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()

async def call_llm_with_retry(
    model_id: str,
    prompt: str,
    schema_model: Type[T],
    options: Optional[Dict[str, Any]] = None
) -> T:
    """
    Calls the LLM and guarantees the output matches the provided Pydantic schema.
    If the output is invalid, it retries by asking the LLM to fix the JSON.
    """
    if options is None:
        options = {}
    
    current_prompt = prompt
    attempts = 0

    while attempts < MAX_RETRIES:
        try:
            # 1. Execute LLM Call
            logger.info(f"Agent OS calling LLM (attempt {attempts + 1}/{MAX_RETRIES})")
            result = await LlmUniversal.execute(model_id, current_prompt, options)
            raw_output = result.content
            
            # 2. Extract and Parse JSON
            json_str = extract_json_from_text(raw_output)
            parsed_data = json.loads(json_str)
            
            # 3. Validate against Pydantic schema
            validated_data = schema_model.parse_obj(parsed_data)
            return validated_data
            
        except json.JSONDecodeError as e:
            error_msg = f"Invalid JSON format: {str(e)}"
            logger.warning(f"JSON Parsing failed: {error_msg}")
            
        except ValidationError as e:
            error_msg = f"Schema validation failed: {str(e)}"
            logger.warning(f"Schema Validation failed: {error_msg}")
            
        except Exception as e:
            error_msg = f"Unexpected error during LLM execution: {str(e)}"
            logger.error(error_msg)
            # If it's not a parsing error, we might not want to retry, or maybe we do.
            # Let's retry on any error for resilience, but raise after max retries.
            
        # 4. Self-Healing: Construct repair prompt
        attempts += 1
        if attempts >= MAX_RETRIES:
            raise ValueError(f"Failed to generate valid JSON after {MAX_RETRIES} attempts. Last error: {error_msg}")
            
        repair_instruction = REPAIR_TEMPLATE.format(
            error_message=error_msg,
            invalid_output=raw_output if 'raw_output' in locals() else "N/A"
        )
        current_prompt += f"\\n\\n{repair_instruction}"

