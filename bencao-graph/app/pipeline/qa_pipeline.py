from typing import Dict, Any, List
from loguru import logger
from app.core.config import settings

class AnswerGenerator:
    """
    Generates natural language answers based on graph evidence.
    """
    def __init__(self):
        self.disclaimer = "以上内容仅供健康科普参考，不能替代专业医疗建议。"
        
        self.intent_templates = {
            "disease_symptom": "关于“{entity}”的症状表现，知识图谱中查询到以下信息：\n{evidence_list}\n\n如有不适，请及时就医。{disclaimer}",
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
            "disease_acompany": "“{entity}”可能伴随或引发的并发症包括：\n{evidence_list}\n\n{disclaimer}"
        }

    def generate_template_answer(self, intent_name: str, entity_name: str, evidence: List[Dict[str, Any]]) -> str:
        """
        Generates a predefined template answer based on retrieved evidence.
        """
        if not evidence:
            return f"抱歉，关于“{entity_name}”的相关信息，当前知识库中暂无足够证据。{self.disclaimer}"
            
        template = self.intent_templates.get(intent_name)
        if not template:
            # Fallback template
            template = "查询到关于“{entity}”的相关信息如下：\n{evidence_list}\n\n{disclaimer}"

        # Format evidence list
        evidence_texts = []
        for ev in evidence:
            # Check if it's a 3-part or 2-part dictionary
            if "predicate" in ev:
                 # Map predicate to a readable relation (simplification)
                rel_map = {
                    "COMMON_DRUG": "常用药物", "RECOMMEND_DRUG": "推荐药物",
                    "HAS_SYMPTOM": "症状", "DO_EAT": "适宜食用", "RECOMMEND_EAT": "推荐食谱"
                }
                rel_text = rel_map.get(ev['predicate'], "相关")
                evidence_texts.append(f"- {rel_text}: {ev['object']}")
            elif "object" in ev:
                evidence_texts.append(f"- {ev['object']}")
            else:
                 # If it's something like disease_cause which just returns string directly
                 evidence_texts.append(f"{ev}")

        evidence_str = "\n".join(evidence_texts)
        
        return template.format(
            entity=entity_name,
            evidence_list=evidence_str,
            disclaimer=self.disclaimer
        )

# Pipeline Orchestrator Placeholder
class QAPipeline:
    def __init__(self):
        from app.nlu.entity_extractor import extractor
        from app.nlu.intent_classifier import classifier
        from app.retrieval.query_planner import planner
        from app.retrieval.graph_retriever import retriever
        
        self.extractor = extractor
        self.classifier = classifier
        self.planner = planner
        self.retriever = retriever
        self.generator = AnswerGenerator()

    def run(self, question: str) -> Dict[str, Any]:
        logger.info(f"Processing question: {question}")
        
        # 1. NLU
        entities = self.extractor.extract(question)
        intent = self.classifier.classify(question, extracted_entities=entities)
        
        nlu_result = {"entities": entities, "intent": intent}
        logger.debug(f"NLU Result: {nlu_result}")

        # 2. Planning & Retrieval
        plan = self.planner.build_query(nlu_result, limit=settings.max_evidence_items)
        evidence = self.retriever.retrieve(plan)
        
        # 3. Generation (Template for now)
        entity_name = entities[0]["name"] if entities else "未知实体"
        answer = self.generator.generate_template_answer(intent.get("name", ""), entity_name, evidence)

        return {
            "question": question,
            "answer": answer,
            "nlu": nlu_result,
            "evidence": evidence,
            "mode": "template"
        }

pipeline = QAPipeline()
