import asyncio
from typing import Dict, Any, List
from loguru import logger
from app.core.config import settings
from app.nlu.entity_extractor import EntityExtractor
from app.nlu.intent_classifier import IntentClassifier
from app.retrieval.graph_retriever import GraphRetriever
from app.pipeline.context_manager import ContextManager

class AnswerGenerator:
    """
    Generates natural language answers based on graph evidence.
    """
    def __init__(self):
        self.disclaimer = "以上内容仅供健康科普参考，不能替代专业医疗建议。"
        self.high_risk_disclaimer = "⚠️ 【高风险提示】以上为资料提取的用药与治疗信息，仅供学术与科普参考，绝对不构成个体化用药或治疗建议。请务必在医生或药师的指导下用药，切勿自行购药服用或更改剂量。"

        self.intent_templates = {
            "disease_symptom": "关于“{entity}”的症状表现，知识图谱中查询到以下信息：\n{evidence_list}\n\n如 有不适，请及时就医。{disclaimer}",
            "symptom_disease": "表现为“{entity}”的常见疾病可能包括：\n{evidence_list}\n\n症状原因复杂，{disclaimer}",
            "disease_drug": "关于“{entity}”的用药信息，知识图谱中查询到常用药物包括：\n{evidence_list}\n\n具体用药需要结合年龄、症状、过敏史和基础疾病情况，建议咨询医生或药师。{disclaimer}",
            "disease_cause": "“{entity}”的病因主要有：\n{evidence_list}\n\n{disclaimer}",
            "disease_prevent": "关于“{entity}”的预防建议如下：\n{evidence_list}\n\n{disclaimer}",
            "disease_do_food": "关于“{entity}”，推荐的饮食包括：\n{evidence_list}\n\n{disclaimer}",
            "disease_not_food": "关于“{entity}”，建议尽量少吃或忌口的食物包括：\n{evidence_list}\n\n{disclaimer}",
            "food_not_disease": "食用“{entity}”可能会加重以下疾病的症状，或对以下疾病人群不宜：\n{evidence_list}\n\n{disclaimer}",
            "food_do_disease": "食用“{entity}”对以下疾病人群可能比较适宜：\n{evidence_list}\n\n{disclaimer}",
            "disease_check": "如果怀疑或患有“{entity}”，通常建议进行以下检查：\n{evidence_list}\n\n{disclaimer}",
            "check_disease": "“{entity}”检查通常用于辅助诊断以下疾病：\n{evidence_list}\n\n{disclaimer}",
            "disease_department": "关于“{entity}”，建议前往以下科室就诊：\n{evidence_list}\n\n{disclaimer}",
            "disease_cureway": "“{entity}”常见的治疗方式包括：\n{evidence_list}\n\n{disclaimer}",
            "disease_lasttime": "“{entity}”的治疗周期或恢复时间大约为：\n{evidence_list}\n\n{disclaimer}",
            "disease_cureprob": "“{entity}”的治愈概率或预后情况为：\n{evidence_list}\n\n{disclaimer}",
            "disease_easyget": "“{entity}”的易感人群主要包括：\n{evidence_list}\n\n{disclaimer}",
            "disease_desc": "关于“{entity}”的简介：\n{evidence_list}\n\n{disclaimer}",
            "disease_acompany": "“{entity}”可能伴随或引发的并发症包括 ：\n{evidence_list}\n\n{disclaimer}",
            "document_query": "根据文档资料，关于“{entity}”的相关内容如下：\n{evidence_list}\n\n{disclaimer}",
            "high_risk_fallback": "关于“{entity}”的医疗高风险信息（如剂量、禁忌等）：\n{evidence_list}\n\n{disclaimer}"
            }

    def _check_high_risk(self, evidence: List[Dict[str, Any]]) -> bool:
        return any(ev.get("risk_level") == "high_risk" for ev in evidence)

    def generate_template_answer(self, intent_name: str, entity_name: str, evidence: List[Dict[str, Any]]) -> str:
        """
        Generates a predefined template answer based on retrieved evidence.
        """
        is_high_risk = self._check_high_risk(evidence)
        current_disclaimer = self.high_risk_disclaimer if is_high_risk else self.disclaimer

        if not evidence:
            return f"抱歉，关于“{entity_name}”的相关信息，当前知识库中暂无足够证据。{current_disclaimer}"

        template = self.intent_templates.get(intent_name)
        if not template:
            template = self.intent_templates["high_risk_fallback"] if is_high_risk else "查询到关于“{entity}”的相关信息如下：\n{evidence_list}\n\n{disclaimer}"

        # Format evidence list
        evidence_texts = []
        for ev in evidence:
            # Check if it's a 3-part or 2-part dictionary
            if "predicate" in ev:
                 # Map predicate to a readable relation (simplification)
                rel_map = {
                    "COMMON_DRUG": "常用药物", "RECOMMEND_DRUG": "推荐药物",
                    "HAS_SYMPTOM": "症状", "DO_EAT": "适宜食用", "RECOMMEND_EAT": "推荐食谱",
                    "HAS_DOSAGE": "用法用量", "HAS_CONTRAINDICATION": "禁忌", "HAS_INTERACTION": "相互作用",
                    "HAS_ADVERSE_REACTION": "不良反应", "HAS_PRECAUTION": "注意事项"
                }
                rel_text = rel_map.get(ev['predicate'], ev['predicate'])
                evidence_texts.append(f"- {rel_text}: {ev['object']}")
            elif "object" in ev:
                evidence_texts.append(f"- {ev['object']}")
            else:
                 # Filter out metadata keys like source, risk_level, confidence
                 safe_ev = {k: v for k, v in ev.items() if k not in ["source", "risk_level", "normalized_relation", "confidence", "import_batch", "d.name"]}
                 if safe_ev:
                     parts = [f"{k}: {v}" for k, v in safe_ev.items() if v]
                     evidence_texts.append(f"- {', '.join(parts)}")

        evidence_str = "\n".join(evidence_texts)

        return template.format(
            entity=entity_name,
            evidence_list=evidence_str,
            disclaimer=current_disclaimer
        )

    async def generate_llm_answer(self, question: str, intent_name: str, entity_name: str, evidence: List[Dict[str, Any]]) -> str:
        """
        Generates an answer using an LLM via the OpenAI compatible API.
        """
        is_high_risk = self._check_high_risk(evidence)
        current_disclaimer = self.high_risk_disclaimer if is_high_risk else self.disclaimer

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
                evidence_texts.append(f"- [{ev.get('source', 'KG')}] {rel_text}: {ev['object']}")
            elif "object" in ev:
                evidence_texts.append(f"- [{ev.get('source', 'KG')}] {ev['object']}")
            elif isinstance(ev, dict) and "subject" not in ev and "object" not in ev:
                # Wide table dictionary
                parts = []
                for k, v in ev.items():
                    if v and k not in ["source", "risk_level", "normalized_relation", "confidence", "import_batch", "d.name"]:
                        parts.append(f"{k}: {v}")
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

        prompt = f"""你是 BenCao-Graph，一个医疗知识科普助手。

请严格基于下方“知识库证据”回答用户问题，不要编造证据之外的医学结论。
如果知识库证据不足，请明确说明“当前知识库中没有足够信息”。
{high_risk_prompt_addition}
【输出结构要求】
请强制使用以下结构输出回答（如某项证据缺失可略过该项）：
1. 简短结论：一句话直接回答用户核心关切。
2. 疾病分型/注意事项提示：指出该疾病是否包含多种亚型（如白血病包含急性/慢性等），或者对特殊人群（老人/儿童）的注意事项。
3. 图谱核心证据：总结本库中记录的疾病预后、治疗方式、周期、治愈率等核心信息。
4. 就医建议：推荐挂号科室或必需的辅助检查项目。
5. 免责声明：必须包含“{current_disclaimer}”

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

请用中文回答，要求结构清晰、简洁准确、语气友好。"""

        try:
            from openai import AsyncOpenAI
            import httpx
            # Use a custom httpx client bypassing proxies to avoid local connection issues
            http_client = httpx.AsyncClient()
            client = AsyncOpenAI(
                api_key="sk-not-needed", # Proxy handles auth
                base_url=settings.llm_base_url,
                http_client=http_client
            )
            
            logger.info(f"Calling LLM API at {settings.llm_base_url}")
            response = await client.chat.completions.create(
                model=settings.llm_model,
                messages=[{"role": "user", "content": prompt}],
                stream=False
            )
            
            ans = response.choices[0].message.content
            if current_disclaimer not in ans:
                ans += f"\n\n{current_disclaimer}"
            return ans
            
        except Exception as e:
            logger.error(f"LLM generation failed: {e}. Falling back to template.")
            return self.generate_template_answer(intent_name, entity_name, evidence)

# Pipeline Orchestrator Placeholder
class QAPipeline:
    def __init__(self):
        self.extractor = None
        self.classifier = None
        self.planner = None
        self.retriever = None
        self.generator = AnswerGenerator()
        from app.pipeline.context_manager import ContextManager
        self.context_manager = ContextManager()
        self._is_initialized = False

    def initialize(self):
        if self._is_initialized:
            return
            
        logger.info("Initializing QAPipeline components...")
        from app.nlu.entity_extractor import extractor
        from app.nlu.intent_classifier import classifier
        from app.retrieval.query_planner import planner
        from app.retrieval.graph_retriever import retriever
        
        self.extractor = extractor
        self.classifier = classifier
        self.planner = planner
        self.retriever = retriever
        self._is_initialized = True
        logger.info("QAPipeline initialization complete.")

    async def run(self, question: str, mode: str = "auto", history: List[Dict[str, str]] = None) -> Dict[str, Any]:
        if not self._is_initialized:
            self.initialize()
            
        history = history or []
        logger.info(f"Processing question: {question} with history length: {len(history)}")
        
        # 1. Query Rewriting (Context Management)
        effective_question = question
        openai_key = getattr(settings, 'OPENAI_API_KEY', None)
        if history and (mode == "llm" or (mode == "auto" and openai_key)):
            effective_question = await self.context_manager.rewrite_query(question, history)
        
        # 2. NLU
        entities = self.extractor.extract(effective_question)
        intent = self.classifier.classify(effective_question, extracted_entities=entities)
        
        nlu_result = {"entities": entities, "intent": intent}
        logger.info(f"NLU Match -> Intent: {intent.get('name')} (conf: {intent.get('confidence', 0):.2f}) | Entities: {[e.get('name') for e in entities]}")


        # 2. Planning & Retrieval
        plan = self.planner.build_query(nlu_result, limit=settings.max_evidence_items)
        evidence = self.retriever.retrieve(plan)
        
        # 3. Fallback to document_query if no graph evidence found
        if not evidence and intent.get("name") != "document_query" and nlu_result["entities"]:
            logger.info(f"Graph evidence empty for {effective_question}. Falling back to document_query.")
            fallback_nlu = {
                "entities": nlu_result["entities"], 
                "intent": {"name": "document_query"}
            }
            plan = self.planner.build_query(fallback_nlu, limit=3)
            evidence = self.retriever.retrieve(plan)
            # Update intent so generator knows we fell back
            if evidence:
                intent["name"] = "document_query"
                nlu_result["intent"] = intent
                logger.info("Fallback retrieved document evidence.")
        
        # 4. Generation
        entity_name = entities[0]["name"] if entities else "未知实体"
        
        # Determine actual mode
        actual_mode = mode
        if mode == "auto":
            if settings.enable_llm:
                actual_mode = "llm"
            else:
                actual_mode = "template"
                
        if actual_mode == "llm":
            answer = await self.generator.generate_llm_answer(effective_question, intent.get("name", ""), entity_name, evidence)
        else:
            answer = self.generator.generate_template_answer(intent.get("name", ""), entity_name, evidence)

        return {
            "question": question,
            "rewritten_query": effective_question if effective_question != question else None,
            "answer": answer,
            "nlu": nlu_result,
            "evidence": evidence,
            "mode": actual_mode
        }

pipeline = QAPipeline()
