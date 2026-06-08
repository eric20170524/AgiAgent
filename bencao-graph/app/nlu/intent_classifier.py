import json
import numpy as np
from pathlib import Path
from loguru import logger
from typing import Dict, Any, List
from app.core.config import settings
from sentence_transformers import SentenceTransformer, util

class IntentClassifier:
    def __init__(self, template_path: str = settings.intent_template_path):
        self.template_path = Path(template_path)
        self.intents: List[str] = []
        self.templates: List[str] = []
        self.template_intent_map: List[str] = []  # Maps index in self.templates to an intent string
        self.model: SentenceTransformer | None = None
        self.template_embeddings: np.ndarray | None = None
        self._load_templates()

        if not settings.embedding_lazy_load:
            self._load_model_and_embeddings()

    def _load_templates(self):
        logger.info(f"Loading Intent Templates from {self.template_path}")
        if not self.template_path.exists():
            logger.warning(f"Intent template file {self.template_path} not found.")
            return

        with open(self.template_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        for intent, texts in data.items():
            if intent not in self.intents:
                self.intents.append(intent)
            for text in texts:
                # Strip out the placeholders like {disease} to just match the semantic structure of the question
                clean_text = text.replace("{disease}", "").replace("{symptom}", "").replace("{drug}", "")
                self.templates.append(clean_text)
                self.template_intent_map.append(intent)
        
        logger.info(f"Loaded {len(self.intents)} intents and {len(self.templates)} templates.")

    def _load_model_and_embeddings(self):
        if not settings.enable_embedding:
            logger.warning("Embedding is disabled in settings. Intent classifier will fallback to rule-based.")
            return
            
        logger.info(f"Loading SentenceTransformer model: {settings.embedding_model}")
        try:
            self.model = SentenceTransformer(settings.embedding_model, local_files_only=True)
            logger.info("Computing embeddings for templates...")
            # We encode the templates once and keep them in memory
            self.template_embeddings = self.model.encode(self.templates, convert_to_tensor=True)
            logger.info("Embeddings computed and ready.")
        except Exception as e:
            logger.error(f"Failed to load embedding model or compute embeddings: {e}")

    def classify(self, text: str, extracted_entities: List[Dict[str, Any]] = None, threshold: float = 0.6) -> Dict[str, Any]:
        """
        Classifies the intent of the text.
        Optionally uses extracted entities to strip them from the text before semantic matching
        to focus on the 'action' part of the sentence.
        """
        if not self.templates:
            return {"name": "unknown", "confidence": 0.0}
            
        # Rule-based fallback for common intents before attempting embeddings
        # This prevents unnecessary model loading and works without embeddings
        rules = {
            "用量": "disease_dosage",
            "剂量": "disease_dosage",
            "怎么吃": "disease_dosage",
            "用法": "disease_dosage",
            "禁忌": "disease_contraindication",
            "过敏体质": "disease_contraindication",
            "相互作用": "drug_interaction",
            "冲突": "drug_interaction",
            "配伍": "drug_interaction",
            "药物拮抗": "drug_interaction",
            "拮抗": "drug_interaction",
            "副作用": "disease_precaution",
            "注意事项": "disease_precaution",
            "不良反应": "disease_precaution",
            "治疗路径": "treatment_pathway",
            "治疗方案": "treatment_pathway",
            "诊疗规范": "treatment_pathway",
            "吃什么药": "disease_drug",
            "用什么药": "disease_drug",
            "挂什么科": "disease_department",
            "科室": "disease_department",
            "应该挂": "disease_department",
            "需要挂": "disease_department",
            "怎么治": "disease_cureway",
            "并发症": "disease_acompany",
            
            # symptom_disease overrides
            "什么疾病的症状": "symptom_disease",
            "什么病的症状": "symptom_disease",
            "常见于哪些疾病": "symptom_disease",
            "可能是由于什么病": "symptom_disease",
            "可能是由于什么疾病": "symptom_disease",
            "是得了什么病": "symptom_disease",
            "可能是什么病": "symptom_disease",
            "的可能病因": "symptom_disease",
            "的可能原因": "symptom_disease",
            
            # disease_prevent overrides
            "控制传染源": "disease_prevent",
            "切断": "disease_prevent",
            "怎么预防": "disease_prevent",
            "如何预防": "disease_prevent",
            
            # disease_cause overrides
            "为什么会发生": "disease_cause",
            "为什么会出现": "disease_cause",
            "发病机制": "disease_cause",
            "传播途径": "disease_cause",
            "生存环境": "disease_cause",
            "病原体": "disease_cause",
            "传染源": "disease_cause",
            
            # check_disease overrides
            "用于什么检查": "check_disease",
            "能诊断": "check_disease",
            
            "症状": "disease_symptom"
        }
        
        clean_text = text
        if extracted_entities:
            for ent in extracted_entities:
                clean_text = clean_text.replace(ent["name"], "")
                if "matched_alias" in ent and ent["matched_alias"]:
                    clean_text = clean_text.replace(ent["matched_alias"], "")
                
        for keyword, intent_name in rules.items():
            if keyword in clean_text:
                return {"name": intent_name, "confidence": 0.9}

        # If no entities were extracted and rules didn't match, it's likely not a valid graph query
        # Return unknown to prevent triggering embedding model loading for chat/meta queries
        if not extracted_entities:
             return {"name": "unknown", "confidence": 0.0}

        if settings.enable_embedding and self.model is None:
            # Lazy load
            self._load_model_and_embeddings()

        if self.model is None or self.template_embeddings is None:
            logger.warning("Model not available, falling back to unknown intent.")
            return {"name": "unknown", "confidence": 0.0}

        # Encode query
        query_embedding = self.model.encode(clean_text, convert_to_tensor=True)

        # Compute cosine similarities
        cosine_scores = util.cos_sim(query_embedding, self.template_embeddings)[0]
        
        # Find best match
        best_idx = int(cosine_scores.argmax())
        best_score = float(cosine_scores[best_idx])

        if best_score >= threshold:
            best_intent = self.template_intent_map[best_idx]
            return {"name": best_intent, "confidence": round(best_score, 4)}
        else:
            return {"name": "unknown", "confidence": round(best_score, 4)}

# Singleton
classifier = IntentClassifier()
