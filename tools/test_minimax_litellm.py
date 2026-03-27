import os
import asyncio
import json
import litellm
from litellm import acompletion

# Set your MiniMax API key here or via environment variable
# os.environ["MINIMAX_API_KEY"] = "your-api-key"

async def test_minimax():
    model = "minimax/minimax-m2.5"
    api_base = "https://api.minimaxi.com/v1" # or https://api.minimax.io/v1
    
    print(f"Testing model: {model}")
    print(f"API Base: {api_base}")
    
    messages = [
        {"role": "user", "content": "Hello, who are you?"}
    ]
    
    try:
        print("\n--- Testing Simple Completion ---")
        response = await acompletion(
            model=model,
            messages=messages,
            api_base=api_base,
            temperature=0.7
        )
        print("Response:", response.choices[0].message.content)
    except Exception as e:
        print("Simple Completion Error:", e)

    print("\n--- Testing Tool Calling ---")
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "Get the current weather in a given location",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "location": {
                            "type": "string",
                            "description": "The city and state, e.g. San Francisco, CA",
                        },
                        "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
                    },
                    "required": ["location"],
                },
            },
        }
    ]
    
    messages = [
        {"role": "user", "content": "上海的天气怎么样？"}
    ]
    
    try:
        print("\n--- Testing Tool Calling with Chinese ---")
        response = await acompletion(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            api_base=api_base,
            temperature=0.7
        )
        print("Tool Call Response:", response.choices[0].message)
        
        if response.choices[0].message.tool_calls:
            tool_call = response.choices[0].message.tool_calls[0]
            print("Detected Tool Call ID:", tool_call.id)
            print("Detected Tool Call Name:", tool_call.function.name)
            print("Detected Tool Call Args:", tool_call.function.arguments)
            
            # Simulate tool response and next turn
            # Ensure we are passing back the tool call correctly
            assistant_msg = response.choices[0].message.model_dump()
            # Litellm doesn't always clean up internal fields
            if "function_call" in assistant_msg:
                del assistant_msg["function_call"]
            
            # Shorten the tool call ID to test if it breaks MiniMax
            original_id = tool_call.id
            short_id = "ksQUjAjxv"
            assistant_msg["tool_calls"][0]["id"] = short_id
            
            # AgentLoop re-serializes the arguments, let's test if this causes the error
            args_str = assistant_msg["tool_calls"][0]["function"]["arguments"]
            args_dict = json.loads(args_str)
            re_serialized = json.dumps(args_dict, ensure_ascii=False)
            assistant_msg["tool_calls"][0]["function"]["arguments"] = re_serialized
            
            # LiteLLM tool response format
            tool_msg = {
                "role": "tool",
                "tool_call_id": short_id,
                "name": tool_call.function.name,
                "content": '{"temperature": 25, "unit": "celsius", "condition": "晴"}'
            }
            
            next_messages = messages + [assistant_msg, tool_msg]
            
            print("\n--- Testing Next Turn after Tool Call (Chinese) ---")
            response2 = await acompletion(
                model=model,
                messages=next_messages,
                tools=tools,
                api_base=api_base,
                temperature=0.7
            )
            print("Final Response:", response2.choices[0].message.content)
    except Exception as e:
        print("OpenAI-prefix Error:", e)
            
    # Test with openai/ prefix as alternative
    print("\n--- Testing with openai/ prefix (bypass minimax-specific logic) ---")
    try:
        response = await acompletion(
            model="openai/minimax-m2.5",
            messages=messages,
            tools=tools,
            api_base=api_base,
            api_key=os.environ.get("MINIMAX_API_KEY"),
            temperature=0.7
        )
        print("OpenAI-prefix Response:", response.choices[0].message)
    except Exception as e:
        print("OpenAI-prefix Error:", e)

if __name__ == "__main__":
    import json
    if not os.environ.get("MINIMAX_API_KEY"):
        print("WARNING: MINIMAX_API_KEY environment variable not set. Please set it before running.")
    asyncio.run(test_minimax())
