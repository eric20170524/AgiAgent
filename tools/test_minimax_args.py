import json
import asyncio
import os
import litellm
from litellm import acompletion

async def main():
    model = "minimax/minimax-m2.5"
    api_base = "https://api.minimaxi.com/v1"
    
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get weather",
                "parameters": {
                    "type": "object",
                    "properties": {}
                }
            }
        }
    ]
    
    assistant_msg = {
        "role": "assistant",
        "tool_calls": [
            {
                "id": "ksQUjAjxv",
                "type": "function",
                "function": {
                    "name": "get_weather",
                    "arguments": json.dumps("") # THIS IS THE BUG!
                }
            }
        ]
    }
    
    tool_msg = {
        "role": "tool",
        "tool_call_id": "ksQUjAjxv",
        "name": "get_weather",
        "content": '{"temp": 25}'
    }
    
    messages = [
        {"role": "user", "content": "上海天气如何？"},
        assistant_msg,
        tool_msg
    ]
    
    try:
        res = await acompletion(
            model=model,
            messages=messages,
            tools=tools,
            api_base=api_base,
            temperature=0.7
        )
        print("Success:", res.choices[0].message.content)
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    asyncio.run(main())