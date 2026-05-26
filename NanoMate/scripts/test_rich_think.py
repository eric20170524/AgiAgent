import sys
from rich.console import Console
from rich.markdown import Markdown

console = Console()

def _preprocess_think(text: str) -> str:
    if "<think>" not in text:
        return text
    
    parts = text.split("<think>", 1)
    before_think = parts[0]
    rest = parts[1]
    
    if "</think>" in rest:
        think_parts = rest.split("</think>", 1)
        think_content = think_parts[0]
        after_think = think_parts[1]
        
        # Clean think_content lines
        think_lines = think_content.strip("\r\n").split("\n")
        formatted_think = "\n".join(f"> {line}" for line in think_lines)
        
        # Strip leading newlines from after_think to avoid massive blank spaces
        after_think_clean = after_think.lstrip("\r\n")
        
        return f"{before_think}> **Thinking:**\n{formatted_think}\n\n{after_think_clean}"
    else:
        # Currently streaming thinking
        think_lines = rest.split("\n")
        formatted_think = "\n".join(f"> {line}" for line in think_lines)
        return f"{before_think}> **Thinking:**\n{formatted_think}"

# Test stream progression
chunks = [
    "<think>",
    "\nAnalyzing the project structure...",
    "\nFound litellm_provider.py",
    "\nUpdating the provider class.",
    "</think>",
    "\n\nHere is the plan to update the provider class:\n1. Update chat_stream method."
]

buf = ""
for chunk in chunks:
    buf += chunk
    console.print("\n--- Raw Buffer ---")
    console.print(repr(buf))
    console.print("\n--- Rendered Markdown ---")
    processed = _preprocess_think(buf)
    console.print(Markdown(processed))
