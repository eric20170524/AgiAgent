from typing import Dict, Any, List
from loguru import logger
from app.core.config import settings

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
            "high_risk_fallback": "关于“{entity}”的医疗高风险信息（如剂量、禁忌等）：\n{evidence_list}\n\n{disclaimer}",
            "disease_dosage": "关于“{entity}”的用法用量说明，知识库中检索到以下内容：\n{evidence_list}\n\n{disclaimer}",
            "disease_contraindication": "关于“{entity}”的禁忌与安全警告，知识库中检索到以下内容：\n{evidence_list}\n\n{disclaimer}",
            "drug_interaction": "关于“{entity}”的药物相互作用，知识库中检索到以下内容：\n{evidence_list}\n\n{disclaimer}",
            "disease_precaution": "关于“{entity}”的注意事项与不良反应，知识库中检索到以下内容：\n{evidence_list}\n\n{disclaimer}",
            "treatment_pathway": "关于“{entity}”的复杂治疗路径与方案，知识库中检索到以下内容：\n{evidence_list}\n\n{disclaimer}"
            }

    def _check_high_risk(self, intent_name: str, evidence: List[Dict[str, Any]]) -> bool:
        if intent_name in ["disease_dosage", "disease_contraindication", "drug_interaction", "disease_precaution", "treatment_pathway", "high_risk_fallback"]:
            return True
        return any(ev.get("risk_level") == "high_risk" for ev in evidence)

    def resolve_risk_level(self, intent_name: str, evidence: List[Dict[str, Any]]) -> str:
        if self._check_high_risk(intent_name, evidence):
            return "high_risk"
        ranks = {"public_basic": 0, "low_risk": 0, "clinical_context": 1, "high_risk": 2}
        if not evidence:
            return "public_basic"
        risk_level = max(
            (ev.get("risk_level", "public_basic") for ev in evidence),
            key=lambda level: ranks.get(level, 0),
        )
        return "public_basic" if risk_level == "low_risk" else risk_level

    def generate_template_answer(self, intent_name: str, entity_name: str, evidence: List[Dict[str, Any]]) -> str:
        """
        Generates a predefined template answer based on retrieved evidence.
        """
        is_high_risk = self._check_high_risk(intent_name, evidence)
        current_disclaimer = self.high_risk_disclaimer if is_high_risk else self.disclaimer

        if not evidence:
            return f"抱歉，关于“{entity_name}”的相关信息，当前知识库中暂无足够证据。{current_disclaimer}"

        template = self.intent_templates.get(intent_name)
        if not template:
            template = self.intent_templates["high_risk_fallback"] if is_high_risk else "查询到关于“{entity}”的相关信息如下：\n{evidence_list}\n\n{disclaimer}"

        # Format evidence list
        evidence_texts = []
        for ev in evidence:
            if ev.get("source") == "document_rag" and ev.get("content"):
                source_file = ev.get("source_file", "")
                source_name = source_file.split("/")[-1] if source_file else "导入文档"
                content = ev["content"].replace("\n", " ").strip()
                if len(content) > 260:
                    content = content[:260].rstrip() + "..."
                evidence_texts.append(f"- [{source_name}] {content}")
                continue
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


# Pipeline Orchestrator Placeholder
class QAPipeline:
    def __init__(self):
        self.extractor = None
        self.classifier = None
        self.planner = None
        self.retriever = None
        self.generator = AnswerGenerator()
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

    async def run(
        self,
        question: str,
        mode: str = "auto",
        top_k: int = None,
        include_expired_documents: bool = False,
    ) -> Dict[str, Any]:
        if not self._is_initialized:
            self.initialize()
            
        logger.info(f"Processing question: {question}")
        
        # Nonsense/refusal keyword blocklist check
        blocklist = ["火星", "量子纠缠", "超自然", "时光机", "外星人", "魔术", "念力", "小说", "魔法", "香蕉皮"]
        if any(kw in question for kw in blocklist):
            logger.info(f"Question '{question}' blocked by nonsense keywords list.")
            nlu_result = {"entities": [], "intent": {"name": "unknown", "confidence": 1.0}}
            plan = {"cypher": "", "params": {}, "intent": "unknown"}
            evidence = []
            entity_name = "未知实体"
            template_answer = self.generator.generate_template_answer("unknown", entity_name, evidence)
            
            return {
                "question": question,
                "answer": template_answer,
                "template_answer": template_answer,
                "nlu": nlu_result,
                "plan": plan,
                "evidence": evidence,
                "risk_level": "public_basic",
                "mode": "template"
            }
        
        # 1. Query Rewriting (Context Management)
        # 移除内部重写逻辑。现在由上层 Agent (NanoMate) 负责前置语义补全
        effective_question = question
        
        # 2. NLU
        entities = self.extractor.extract(effective_question)
        intent = self.classifier.classify(effective_question, extracted_entities=entities)
        
        nlu_result = {"entities": entities, "intent": intent}
        logger.info(f"NLU Match -> Intent: {intent.get('name')} (conf: {intent.get('confidence', 0):.2f}) | Entities: {[e.get('name') for e in entities]}")

        # 3. Planning & Retrieval
        evidence_limit = top_k or settings.max_evidence_items
        plan = self.planner.build_query(nlu_result, limit=evidence_limit, query_text=effective_question)
        plan.setdefault("params", {})["include_expired_documents"] = include_expired_documents
        evidence = self.retriever.retrieve(plan)
        
        # 4. Fallback to document_query if no graph evidence found
        if not evidence and intent.get("name") != "document_query":
            logger.info(f"Graph evidence empty for {effective_question}. Falling back to document_query.")
            fallback_nlu = {
                "entities": nlu_result["entities"], 
                "intent": {"name": "document_query"}
            }
            plan = self.planner.build_query(fallback_nlu, limit=evidence_limit, query_text=effective_question)
            plan.setdefault("params", {})["include_expired_documents"] = include_expired_documents
            evidence = self.retriever.retrieve(plan)
            # Do not override intent to document_query, keep original intent for templating and testing
            if evidence:
                logger.info("Fallback retrieved document evidence.")
        
        # 5. Generation
        entity_name = entities[0]["name"] if entities else plan.get("params", {}).get("name", "未知实体")
        
        template_answer = self.generator.generate_template_answer(intent.get("name", ""), entity_name, evidence)
        risk_level = self.generator.resolve_risk_level(intent.get("name", ""), evidence)

        return {
            "question": question,
            "answer": template_answer,
            "template_answer": template_answer,
            "nlu": nlu_result,
            "plan": plan,
            "evidence": evidence,
            "risk_level": risk_level,
            "mode": "template" # Always return template mode since LLM is removed
        }

pipeline = QAPipeline()
