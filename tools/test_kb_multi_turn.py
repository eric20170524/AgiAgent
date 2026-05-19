import asyncio
import httpx
import json
import sys

URL = "http://127.0.0.1:18000/api/v1/nanobot/knowledge/chat"
BENCAO_PORT = 18010

async def send_chat(client, question, history):
    payload = {
        "question": question,
        "mode": "auto",
        "history": history,
        "bencao_port": BENCAO_PORT
    }
    
    print(f"\nUser: {question}")
    try:
        response = await client.post(URL, json=payload, timeout=30)
        if response.status_code == 200:
            data = response.json()
            answer = data.get("answer", "")
            rewritten = data.get("nlu", {}).get("query", "N/A")  # Might be in rewritten_query or nlu.query depending on backend proxy
            if "rewritten_query" in data:
                rewritten = data["rewritten_query"]
                
            print(f"Assistant: {answer}")
            print(f"[Debug] Rewritten Query: {rewritten}")
            return answer
        else:
            print(f"Error: HTTP {response.status_code} - {response.text}")
            return None
    except httpx.ConnectError:
        print("Connection failed. Is the NanoMate proxy running on port 18000?")
        return None
    except Exception as e:
        print(f"Error occurred: {e}")
        return None

async def run_automated_test():
    questions = [
        "你好，我感觉头疼发烧，可能是感冒了，怎么治？",
        "可以吃阿莫西林吗？",
        "那我还伴有咳嗽，有什么药推荐？",
        "饮食上有什么需要注意的吗？"
    ]
    
    history = []
    
    async with httpx.AsyncClient() as client:
        print("Starting Automated Multi-Turn Knowledge Base Chat Test...")
        print("-" * 50)
        
        for q in questions:
            answer = await send_chat(client, q, history)
            if not answer:
                break
                
            # Update history
            history.append({"role": "user", "content": q})
            history.append({"role": "assistant", "content": answer})
            
            # Keep history manageable (e.g. last 3 turns)
            if len(history) > 6:
                history = history[-6:]
                
            # Brief pause
            await asyncio.sleep(1)

async def interactive_mode():
    history = []
    print("Interactive Knowledge Base Chat started. Type 'quit' or 'exit' to stop.")
    print("Testing multi-turn context (proxy rewriting + Graph-RAG).")
    print("-" * 50)
    
    async with httpx.AsyncClient() as client:
        while True:
            try:
                q = input("\nUser: ")
                if q.strip().lower() in ['quit', 'exit']:
                    break
                if not q.strip():
                    continue
                    
                answer = await send_chat(client, q, history)
                if answer:
                    history.append({"role": "user", "content": q})
                    history.append({"role": "assistant", "content": answer})
                    if len(history) > 6:
                        history = history[-6:]
                        
            except (KeyboardInterrupt, EOFError):
                break

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "-i":
        asyncio.run(interactive_mode())
    else:
        print("Usage: python test_kb_multi_turn.py [-i for interactive mode]")
        asyncio.run(run_automated_test())
