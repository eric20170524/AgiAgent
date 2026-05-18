import openai
from typing import List, Dict, Any
from loguru import logger
from app.core.config import settings
import httpx

class ContextManager:
    def __init__(self):
        self.api_key = getattr(settings, 'OPENAI_API_KEY', None)
        self.api_base = getattr(settings, 'OPENAI_API_BASE', None)
        self.model = getattr(settings, 'OPENAI_MODEL_NAME', 'gpt-3.5-turbo')

        if self.api_key:
            self.client = openai.AsyncOpenAI(api_key=self.api_key, base_url=self.api_base)
        else:
            self.client = None

    async def rewrite_query(self, question: str, history: List[Dict[str, str]]) -> str:
        """
        Rewrites the current question based on conversation history to make it semantically independent.
        Returns the original question if no history or no LLM configured.
        """
        if not history or not self.client:
            return question

        # Keep only the last 6 messages to avoid context bloat
        recent_history = history[-6:]
        
        prompt = f"""
你是一个专业的医疗领域实体指代消解和问题重写专家。
你的任务是根据提供的近期对话历史，将用户当前的简短提问或包含代词（如“它”、“这个病”、“怎么治”）的提问，重写为一个完全独立、不包含任何指代词、且保留核心医疗实体的完整问题。

【重要规则】：
1. 仅仅输出重写后的问题，**绝不要**回答问题或输出任何其他解释！
2. 如果当前提问已经很完整（例如“感冒吃什么药”），不需要重写，直接原样输出。
3. 必须保留历史记录中探讨的核心医疗实体（疾病名、药物名、症状名）。

当前用户提问: {question}
"""
        messages = [{"role": "system", "content": prompt}]
        for msg in recent_history:
            # We don't want to pass massive strings if the assistant's previous answer was long
            # Just trim the assistant's response to keep context lightweight
            content = msg.get("content", "")
            if msg.get("role") == "assistant" and len(content) > 300:
                 content = content[:300] + "..."
            messages.append({"role": msg.get("role", "user"), "content": content})
            
        messages.append({"role": "user", "content": f"请仅输出重写后的问题。当前问题：{question}"})

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.0,
                max_tokens=100
            )
            rewritten = response.choices[0].message.content.strip()
            # Remove any unwanted quotes if the LLM adds them
            rewritten = rewritten.replace('"', '').replace("'", "")
            logger.info(f"Query rewritten: '{question}' -> '{rewritten}'")
            return rewritten
        except Exception as e:
            logger.error(f"Failed to rewrite query: {e}")
            return question
