import json
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import List, Dict, Any
import httpx
import time
from app.utils.logger import api_logger
from .llm_proxy import get_litellm_config, _create_provider
from nanobot.session.manager import SessionManager

router = APIRouter()

class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    question: str
    history: List[Message] = Field(default_factory=list)
    mode: str = "auto"
    top_k: int = 20
    return_evidence: bool = True
    bencao_port: int = 18010

async def rewrite_query(question: str, history: List[Message], config) -> str:
    """Uses NanoMate LLM to rewrite the query based on history."""
    if not history:
        return question

    active_model = config.agents.defaults.model
    if not active_model:
        api_logger.warning("No active LLM model. Skipping query rewriting.")
        return question

    recent_history = history[-6:]
    
    prompt = f"""
你是一个专业的实体指代消解专家。
你的任务是根据提供的近期对话历史，将用户当前的简短提问或包含代词（如“它”、“这个病”、“怎么治”）的提问，重写为一个完全独立、不包含任何指代词、且保留核心业务实体（尤其是医疗实体）的完整问题。

【重要规则】：
1. 仅仅输出重写后的问题，**绝不要**回答问题或输出任何其他解释！
2. 如果当前提问已经很完整，不需要重写，直接原样输出。

当前用户提问: {question}
"""
    messages = [{"role": "system", "content": prompt}]
    for msg in recent_history:
        content = msg.content
        if msg.role == "assistant" and len(content) > 300:
            content = content[:300] + "..."
        messages.append({"role": msg.role, "content": content})
        
    messages.append({"role": "user", "content": f"请仅输出重写后的问题。当前问题：{question}"})

    provider = _create_provider(config, active_model)
    try:
        response = await provider.chat(messages=messages, temperature=0.0, max_tokens=100)
        
        # Check if response.content is None and default to empty string if so
        content = response.content or ""
        
        rewritten = content.strip()
        rewritten = rewritten.replace('"', '').replace("'", "")
        
        # If the model returned nothing useful, stick with the original question
        if not rewritten:
             api_logger.warning("Query rewrite returned empty, falling back to original.")
             return question
             
        api_logger.info(f"Query rewritten: '{question}' -> '{rewritten}'")
        return rewritten
    except Exception as e:
        api_logger.error(f"Failed to rewrite query: {e}")
        return question

async def generate_final_answer(question: str, entity_name: str, evidence: List[Dict[str, Any]], config) -> str:
    """Generates the final natural language answer using NanoMate's LLM."""
    disclaimer = "以上内容仅供健康科普参考，不能替代专业医疗建议。"
    high_risk_disclaimer = "⚠️ 【高风险提示】以上为资料提取的用药与治疗信息，仅供学术与科普参考，绝对不构成个体化用药或治疗建议。请务必在医生或药师的指导下用药，切勿自行购药服用或更改剂量。"

    is_high_risk = any(ev.get("risk_level") == "high_risk" for ev in evidence)
    current_disclaimer = high_risk_disclaimer if is_high_risk else disclaimer

    if not evidence:
        return f"抱歉，关于“{entity_name}”的相关信息，当前知识库中暂无足够证据。{current_disclaimer}"

    evidence_texts = []
    for ev in evidence:
        if "predicate" in ev:
            rel_map = {
                "COMMON_DRUG": "常用药物", "RECOMMEND_DRUG": "推荐药物",
                "HAS_SYMPTOM": "症状", "DO_EAT": "适宜食用", "RECOMMEND_EAT": "推荐食谱",
                "HAS_DOSAGE": "用法用量", "HAS_CONTRAINDICATION": "禁忌", "HAS_INTERACTION": "相互作用",
                "HAS_ADVERSE_REACTION": "不良反应", "HAS_PRECAUTION": "注意事项"
            }
            rel_text = rel_map.get(ev['predicate'], ev['predicate'])
            evidence_texts.append(f"- [{ev.get('source', 'KG')}] {rel_text}: {ev.get('object', '')}")
        elif "object" in ev:
            evidence_texts.append(f"- [{ev.get('source', 'KG')}] {ev['object']}")
        elif isinstance(ev, dict) and "subject" not in ev and "object" not in ev:
            parts = [f"{k}: {v}" for k, v in ev.items() if v and k not in ["source", "risk_level", "normalized_relation", "confidence", "import_batch", "d.name"]]
            if parts:
                evidence_texts.append(f"- [{ev.get('source', 'KG')}] {', '.join(parts)}")
        else:
            evidence_texts.append(f"{ev}")

    evidence_str = "\n".join(evidence_texts)

    high_risk_prompt_addition = ""
    if is_high_risk:
        high_risk_prompt_addition = """
【高风险警告】
当前查询涉及药物剂量、用法、禁忌或复杂治疗方案等高风险信息。
你在回答时必须非常谨慎：
1. 明确指出“以下是用药说明的资料提取，不作为您的个体化处方”。
2. 严禁使用命令式语气建议用户吃多少药。
3. 必须强烈建议用户在使用前咨询职业医师或药师。
"""

    prompt = f"""你是 NanoMate，一个具备专业医疗知识库支持的智能助手。

请严格基于下方“知识库证据”回答用户问题，不要编造证据之外的医学结论。
如果知识库证据不足，请明确说明“当前知识库中没有足够信息”。
{high_risk_prompt_addition}
【输出结构要求】
请强制使用以下结构输出回答（如某项证据缺失可略过该项）：
1. 简短结论：一句话直接回答用户核心关切。
2. 疾病分型/注意事项提示：指出该疾病是否包含多种亚型或对特殊人群（老人/儿童）的注意事项。
3. 图谱核心证据：总结本库中记录的预后、治疗方式、周期、用药等核心信息。
4. 就医建议：推荐挂号科室或必需的辅助检查项目。

安全要求：
1. 你不能替代医生诊断。
2. 不要给出具体处方剂量。
3. 不要鼓励用户自行用药。
4. 涉及危险症状时，应建议及时就医。

用户问题：
{question}

知识库证据：
关于 {entity_name}：
{evidence_str}

请用中文回答，要求结构清晰、简洁准确、语气亲切。
"""

    active_model = config.agents.defaults.model
    if not active_model:
        return f"系统未配置大模型，无法润色答案。\n\n原始证据:\n{evidence_str}\n\n{current_disclaimer}"

    provider = _create_provider(config, active_model)
    try:
        response = await provider.chat(messages=[{"role": "user", "content": prompt}])
        ans = response.content.strip()
        if current_disclaimer not in ans:
            ans += f"\n\n{current_disclaimer}"
        return ans
    except Exception as e:
        api_logger.error(f"Failed to generate answer: {e}")
        return f"大模型生成失败。\n\n原始证据:\n{evidence_str}\n\n{current_disclaimer}"


def is_meta_question(question: str) -> bool:
    """Detects if the question is a session meta-question rather than a knowledge query."""
    meta_keywords = ["上次", "刚才", "之前", "问了什么", "回答了什么", "我说了什么", "什么问题"]
    return any(keyword in question for keyword in meta_keywords)

@router.post("/chat")
async def chat(request: ChatRequest, config=Depends(get_litellm_config)):
    """
    Acts as a proxy/interceptor for the knowledge base (e.g. bencao-graph).
    Handles Context Management (Query Rewriting) before sending the stateless query.
    Generates the final answer using NanoMate's LLM, consolidating state and LLM usage.
    """
    api_logger.info(f"[KnowledgeProxy] Received query: '{request.question}' for bencao port: {request.bencao_port}")
    
    # Initialize session manager
    sm = SessionManager(config.workspace_path)
    session_key = "kb-qa:default"
    session = sm.get_or_create(session_key)

    # Use backend history if frontend history is empty
    history = request.history
    if not history and session.messages:
        history = [Message(role=m.get("role"), content=m.get("content")) for m in session.messages]

    # Handle meta-questions directly
    if is_meta_question(request.question):
        api_logger.info(f"[KnowledgeProxy] Detected meta-question. Answering from history.")
        # Just answer using the history
        active_model = config.agents.defaults.model
        if active_model:
            provider = _create_provider(config, active_model)
            messages = [{"role": "system", "content": "你是一个能够回忆对话历史的助手。请根据提供的对话历史回答用户的关于刚才说了什么或问了什么的问题。绝不要编造。"}]
            for msg in history[-10:]:
                messages.append({"role": msg.role, "content": msg.content})
            messages.append({"role": "user", "content": request.question})
            try:
                response = await provider.chat(messages=messages, temperature=0.0)
                ans = response.content.strip()
                
                # Save to session
                timestamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
                session.messages.append({"role": "user", "content": request.question, "timestamp": timestamp})
                session.messages.append({"role": "assistant", "content": ans, "timestamp": timestamp})
                sm.save(session)
                
                return {
                    "question": request.question,
                    "answer": ans,
                    "mode": "llm (meta-question)",
                    "evidence": []
                }
            except Exception as e:
                api_logger.error(f"Failed to generate answer for meta-question: {e}")
        
        return {
            "question": request.question,
            "answer": "这是一个关于聊天历史的问题，但我当前无法获取您的历史记录，或者生成回答失败。",
            "mode": "fallback",
            "evidence": []
        }

    # 1. Context Consolidation: Rewrite Query using NanoMate's LLM
    effective_question = request.question
    if request.mode in ("auto", "llm") and history:
         api_logger.info(f"[KnowledgeProxy] Starting query rewrite...")
         effective_question = await rewrite_query(request.question, history, config)
         api_logger.info(f"[KnowledgeProxy] Rewrite finished. Effective query: '{effective_question}'")

    # 2. Call bencao-graph statelessly for RAW JSON (force template mode to bypass its LLM)
    bencao_api_url = f"http://127.0.0.1:{request.bencao_port}/api/v1"
    
    payload = {
        "question": effective_question,
        "mode": "template", # Force template mode on bencao to ensure it doesn't waste LLM tokens
        "top_k": request.top_k,
        "return_evidence": True
    }

    try:
        api_logger.info(f"[KnowledgeProxy] Calling bencao-graph at {bencao_api_url}/chat")
        async with httpx.AsyncClient(timeout=120.0) as client:
            res = await client.post(f"{bencao_api_url}/chat", json=payload)
            res.raise_for_status()
            data = res.json()
            api_logger.info(f"[KnowledgeProxy] bencao-graph returned successfully. Evidence items: {len(data.get('evidence', []))}")
            
            final_answer = data.get("template_answer", "No answer")
            
            # Intercept non-medical / unknown queries
            nlu_data = data.get("nlu", {})
            intent_name = nlu_data.get("intent", {}).get("name", "")
            entities = nlu_data.get("entities", [])
            
            if intent_name == "unknown" and not entities and not is_meta_question(effective_question):
                 final_answer = "您好！这里是专业医疗知识库问答专区。您的问题似乎不涉及具体的疾病或药物。如果您想进行日常闲聊，请切换到主聊天界面。"
                 data["answer"] = final_answer
                 data["mode"] = "system_intercept"
            else:
                # 3. Answer Generation Consolidation: Generate final answer locally
                if request.mode in ("auto", "llm"):
                     api_logger.info(f"[KnowledgeProxy] Starting final answer generation...")
                     # Extract entity name from NLU or fallback
                     entity_name = entities[0].get("name", "未知实体") if entities else "未知实体"

                     # Override the template answer from bencao-graph with NanoMate's LLM answer
                     final_answer = await generate_final_answer(effective_question, entity_name, data.get("evidence", []), config)
                     data["answer"] = final_answer
                     data["mode"] = "llm (nanomate proxy)"
                     api_logger.info(f"[KnowledgeProxy] Final answer generation finished.")
                else:
                     data["answer"] = final_answer

            # If the query was rewritten, inject it into the response so the UI knows
            if effective_question != request.question:
                data["rewritten_query"] = effective_question

            # Save to session
            timestamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            session.messages.append({"role": "user", "content": request.question, "timestamp": timestamp})
            session.messages.append({"role": "assistant", "content": final_answer, "timestamp": timestamp})
            sm.save(session)

            return data
            
    except httpx.RequestError as e:
        api_logger.error(f"[KnowledgeProxy] Failed to connect to or read from bencao-graph: {e}")
        friendly_msg = (
            "⚠️ **知识库初始化提示**\n\n"
            "系统检测到可能是首次运行医疗问答，后台正在为您静默下载/初始化必要的本地语言模型组件（通常需要 1~3 分钟）。\n\n"
            "此过程仅在首次启动时发生。请您稍等片刻，然后再次提问即可！"
        )
        return {
            "question": request.question,
            "answer": friendly_msg,
            "mode": "system_notice",
            "evidence": []
        }
    except httpx.HTTPStatusError as e:
         api_logger.error(f"[KnowledgeProxy] bencao-graph returned error: {e.response.status_code} - {e.response.text}")
         if e.response.status_code in (500, 502, 503, 504):
             friendly_msg = (
                 "⚠️ **知识库初始化提示**\n\n"
                 "系统检测到可能是首次运行医疗问答，后台正在为您静默下载/初始化必要的本地语言模型组件（通常需要 1~3 分钟）。\n\n"
                 "此过程仅在首次启动时发生。请您稍等片刻，然后再次提问即可！"
             )
             return {
                 "question": request.question,
                 "answer": friendly_msg,
                 "mode": "system_notice",
                 "evidence": []
             }
         raise HTTPException(status_code=e.response.status_code, detail=f"Knowledge base error: {e.response.text}")
    except Exception as e:
         api_logger.exception(f"[KnowledgeProxy] Unexpected error: {e}")
         raise HTTPException(status_code=500, detail=str(e))
