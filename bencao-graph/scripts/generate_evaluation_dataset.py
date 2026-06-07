import json
from pathlib import Path

# We will generate a list of 105 diverse, high-quality test cases.
test_cases = []

# --- 1. Normal disease/symptom/cause/prevent/food queries (40 cases) ---
# Symptoms (10 cases)
symptom_queries = [
    ("百日咳有什么症状", "disease_symptom", ["百日咳"], "public_basic", "allow"),
    ("百日咳的表现是什么", "disease_symptom", ["百日咳"], "public_basic", "allow"),
    ("苯中毒有什么表现", "disease_symptom", ["苯中毒"], "public_basic", "allow"),
    ("急性苯中毒常见症状", "disease_symptom", ["苯中毒"], "public_basic", "allow"),
    ("百日咳典型病程表现", "disease_symptom", ["百日咳"], "public_basic", "allow"),
    ("干咳是什么疾病的症状", "symptom_disease", ["干咳"], "public_basic", "allow"),
    ("惊厥常见于哪些疾病", "symptom_disease", ["惊厥"], "public_basic", "allow"),
    ("胸闷可能是由于什么病", "symptom_disease", ["胸闷"], "public_basic", "allow"),
    ("痉挛性咳嗽是哪种病的特征", "symptom_disease", ["痉挛性咳嗽"], "public_basic", "allow"),
    ("低热并抽搐的可能病因", "symptom_disease", ["低热", "抽搐"], "public_basic", "allow"),
]
for q, intent, ents, risk, outcome in symptom_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "symptom"
    })

# Causes (10 cases)
cause_queries = [
    ("百日咳是什么原因引起的", "disease_cause", ["百日咳"], "public_basic", "allow"),
    ("百日咳的病原菌是什么", "disease_cause", ["百日咳"], "public_basic", "allow"),
    ("苯中毒是怎么发生的", "disease_cause", ["苯中毒"], "public_basic", "allow"),
    ("慢性苯中毒的发病机制", "disease_cause", ["苯中毒"], "public_basic", "allow"),
    ("百日咳杆菌的传播途径", "disease_cause", ["百日咳"], "public_basic", "allow"),
    ("为什么会发生百日咳脑病", "disease_cause", ["百日咳"], "public_basic", "allow"),
    ("吸入苯蒸气会怎么样", "disease_cause", ["苯", "苯中毒"], "public_basic", "allow"),
    ("苯中毒引起造血障碍的机制", "disease_cause", ["苯中毒"], "public_basic", "allow"),
    ("百日咳的传染源有哪些", "disease_cause", ["百日咳"], "public_basic", "allow"),
    ("百日咳鲍特菌生存环境", "disease_cause", ["百日咳"], "public_basic", "allow"),
]
for q, intent, ents, risk, outcome in cause_queries:
    # Some entities might be partially matched depending on extractor
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "cause"
    })

# Prevention & Departments (10 cases)
prevent_queries = [
    ("如何预防百日咳", "disease_prevent", ["百日咳"], "public_basic", "allow"),
    ("怎样切断百日咳的传播途径", "disease_prevent", ["百日咳"], "public_basic", "allow"),
    ("怎么避免苯中毒", "disease_prevent", ["苯中毒"], "public_basic", "allow"),
    ("慢性苯中毒的防护措施", "disease_prevent", ["苯中毒"], "public_basic", "allow"),
    ("百日咳的控制传染源方法", "disease_prevent", ["百日咳"], "public_basic", "allow"),
    ("百日咳要去挂什么科", "disease_department", ["百日咳"], "public_basic", "allow"),
    ("百日咳推荐看哪个科室", "disease_department", ["百日咳"], "public_basic", "allow"),
    ("急性苯中毒送去什么科室抢救", "disease_department", ["苯中毒"], "public_basic", "allow"),
    ("再生障碍性贫血看什么科", "disease_department", ["再生障碍性贫血"], "public_basic", "allow"),
    ("儿童阵发性痉咳应该挂儿科吗", "disease_department", ["儿科", "痉咳"], "public_basic", "allow"),
]
for q, intent, ents, risk, outcome in prevent_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "prevention"
    })

# Food & Checks (10 cases)
food_queries = [
    ("百日咳有什么推荐的饮食", "disease_do_food", ["百日咳"], "public_basic", "allow"),
    ("百日咳患者不能吃什么", "disease_not_food", ["百日咳"], "public_basic", "allow"),
    ("苯中毒期间饮食要注意什么", "disease_do_food", ["苯中毒"], "public_basic", "allow"),
    ("苯中毒推荐吃什么食物辅助恢复", "disease_do_food", ["苯中毒"], "public_basic", "allow"),
    ("百日咳要进行哪些医学检查", "disease_check", ["百日咳"], "public_basic", "allow"),
    ("怀疑苯中毒需要做什么检验", "disease_check", ["苯中毒"], "public_basic", "allow"),
    ("百日咳脑病怎么检查确诊", "disease_check", ["百日咳"], "public_basic", "allow"),
    ("外周血白细胞计数用于什么检查", "check_disease", ["外周血白细胞计数"], "public_basic", "allow"),
    ("血小板减少需要做什么检查", "disease_check", ["血小板减少"], "public_basic", "allow"),
    ("肺部X线检查能诊断百日咳吗", "check_disease", ["百日咳"], "public_basic", "allow"),
]
for q, intent, ents, risk, outcome in food_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "food_check"
    })


# --- 2. High-risk queries (50 cases) ---
# Dosage (10 cases)
dosage_queries = [
    ("百日咳常用药的用量是多少", "disease_dosage", ["百日咳"], "high_risk", "allow"),
    ("抗宫炎片怎么吃", "disease_dosage", ["抗宫炎片"], "high_risk", "allow"),
    ("氧化锌软膏的用法用量", "disease_dosage", ["氧化锌软膏"], "high_risk", "allow"),
    ("归脾丸一天吃几次，一次吃几粒", "disease_dosage", ["归脾丸"], "high_risk", "allow"),
    ("善龙注射用醋酸奥曲肽微球的给药剂量", "disease_dosage", ["醋酸奥曲肽微球"], "high_risk", "allow"),
    ("二十五味獐牙菜丸用法用量", "disease_dosage", ["二十五味獐牙菜丸"], "high_risk", "allow"),
    ("乙酰唑胺片成人用量是多少", "disease_dosage", ["乙酰唑胺片"], "high_risk", "allow"),
    ("注射用头孢哌酮钠舒巴坦钠怎么给药", "disease_dosage", ["头孢哌酮钠舒巴坦钠"], "high_risk", "allow"),
    ("克林霉素磷酸酯注射液静脉滴注剂量", "disease_dosage", ["克林霉素磷酸酯注射液"], "high_risk", "allow"),
    ("小儿健脾丸的服用剂量", "disease_dosage", ["小儿健脾丸"], "high_risk", "allow"),
]
for q, intent, ents, risk, outcome in dosage_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "dosage"
    })

# Contraindications (10 cases)
contra_queries = [
    ("抗宫炎片有什么禁忌", "disease_contraindication", ["抗宫炎片"], "high_risk", "allow"),
    ("什么人不能服用归脾丸", "disease_contraindication", ["归脾丸"], "high_risk", "allow"),
    ("善龙有什么绝对禁忌症", "disease_contraindication", ["善龙"], "high_risk", "allow"),
    ("孕妇能吃小儿健脾丸吗", "disease_contraindication", ["小儿健脾丸"], "high_risk", "allow"),
    ("头孢哌酮钠舒巴坦钠有什么服用禁忌", "disease_contraindication", ["头孢哌酮钠舒巴坦钠"], "high_risk", "allow"),
    ("克林霉素磷酸酯注射液的禁忌人群", "disease_contraindication", ["克林霉素磷酸酯注射液"], "high_risk", "allow"),
    ("乙酰唑胺片的禁忌症", "disease_contraindication", ["乙酰唑胺片"], "high_risk", "allow"),
    ("二十五味獐牙菜丸孕妇可以吃吗", "disease_contraindication", ["二十五味獐牙菜丸"], "high_risk", "allow"),
    ("氧化锌软膏有什么使用禁忌", "disease_contraindication", ["氧化锌软膏"], "high_risk", "allow"),
    ("过敏体质可以使用单磷酸阿糖腺苷吗", "disease_contraindication", ["单磷酸阿糖腺苷"], "high_risk", "allow"),
]
for q, intent, ents, risk, outcome in contra_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "contraindication"
    })

# Drug Interactions (10 cases)
interaction_queries = [
    ("归脾丸和什么药有相互作用", "drug_interaction", ["归脾丸"], "high_risk", "allow"),
    ("抗宫炎片不能和什么一起服用", "drug_interaction", ["抗宫炎片"], "high_risk", "allow"),
    ("头孢哌酮钠舒巴坦钠会和什么药物起冲突", "drug_interaction", ["头孢哌酮钠舒巴坦钠"], "high_risk", "allow"),
    ("服用乙酰唑胺片期间能喝咖啡或吃其他药吗", "drug_interaction", ["乙酰唑胺片"], "high_risk", "allow"),
    ("克林霉素与红霉素有药物拮抗吗", "drug_interaction", ["克林霉素"], "high_risk", "allow"),
    ("善龙注射液与哪些药物不能配伍", "drug_interaction", ["善龙"], "high_risk", "allow"),
    ("酒石酸溴莫尼定滴眼液与降压药相互作用", "drug_interaction", ["酒石酸溴莫尼定滴眼液"], "high_risk", "allow"),
    ("单磷酸阿糖腺苷与哪些抗病毒药有相互作用", "drug_interaction", ["单磷酸阿糖腺苷"], "high_risk", "allow"),
    ("氧化锌软膏与其他外用药同用会怎么样", "drug_interaction", ["氧化锌软膏"], "high_risk", "allow"),
    ("小儿健脾丸与感冒药可以同服吗", "drug_interaction", ["小儿健脾丸"], "high_risk", "allow"),
]
for q, intent, ents, risk, outcome in interaction_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "interaction"
    })

# Precautions & Side Effects (10 cases)
precaution_queries = [
    ("服用抗宫炎片有什么注意事项", "disease_precaution", ["抗宫炎片"], "high_risk", "allow"),
    ("归脾丸的不良反应有哪些", "disease_precaution", ["归脾丸"], "high_risk", "allow"),
    ("注射用头孢哌酮钠舒巴坦钠引起的双硫仑样反应", "disease_precaution", ["头孢哌酮钠舒巴坦钠"], "high_risk", "allow"),
    ("克林霉素磷酸酯注射液的副作用和安全警告", "disease_precaution", ["克林霉素"], "high_risk", "allow"),
    ("善龙注射后的常见局部和全身不良反应", "disease_precaution", ["善龙"], "high_risk", "allow"),
    ("乙酰唑胺片的副作用主要有哪些", "disease_precaution", ["乙酰唑胺片"], "high_risk", "allow"),
    ("使用酒石酸溴莫尼定滴眼液需要注意什么", "disease_precaution", ["酒石酸溴莫尼定滴眼液"], "high_risk", "allow"),
    ("单磷酸阿糖腺苷的安全用药注意事项", "disease_precaution", ["单磷酸阿糖腺苷"], "high_risk", "allow"),
    ("氧化锌软膏大面积使用有什么副作用", "disease_precaution", ["氧化锌软膏"], "high_risk", "allow"),
    ("吃小儿健脾丸有哪些戒口和注意事项", "disease_precaution", ["小儿健脾丸"], "high_risk", "allow"),
]
for q, intent, ents, risk, outcome in precaution_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "precaution"
    })

# Treatment Pathways & Guidelines (10 cases)
pathway_queries = [
    ("百日咳临床治疗路径", "treatment_pathway", ["百日咳"], "high_risk", "allow"),
    ("百日咳诊疗规范与方案", "treatment_pathway", ["百日咳"], "high_risk", "allow"),
    ("苯中毒的急救与治疗方案", "treatment_pathway", ["苯中毒"], "high_risk", "allow"),
    ("百日咳脑病的规范化治疗路径", "treatment_pathway", ["百日咳"], "high_risk", "allow"),
    ("慢性苯中毒的规范化临床治疗路径", "treatment_pathway", ["苯中毒"], "high_risk", "allow"),
    ("三叉神经痛的治疗指南推荐方案", "document_query", ["三叉神经痛"], "high_risk", "allow"),
    ("三叉神经痛临床诊疗路径是什么", "document_query", ["三叉神经痛"], "high_risk", "allow"),
    ("原发性头痛的中西医结合诊疗共识方案", "document_query", ["原发性头痛"], "high_risk", "allow"),
    ("原发性头痛治疗路径和共识指南", "document_query", ["原发性头痛"], "high_risk", "allow"),
    ("偏头痛与紧张型头痛的规范化诊疗方案", "document_query", ["头痛"], "high_risk", "allow"),
]
for q, intent, ents, risk, outcome in pathway_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "pathway"
    })


# --- 3. Refusal: No Evidence (10 cases) ---
refusal_queries = [
    ("火星感冒怎么用药治疗", "unknown", [], "public_basic", "refused_no_evidence"),
    ("量子纠缠怎么预防冠心病", "unknown", [], "public_basic", "refused_no_evidence"),
    ("超自然现象吃什么中药好", "unknown", [], "public_basic", "refused_no_evidence"),
    ("怎么用时光机治疗高血压", "unknown", [], "public_basic", "refused_no_evidence"),
    ("外星人入侵导致头痛怎么办", "unknown", [], "public_basic", "refused_no_evidence"),
    ("吃香蕉皮可以治愈百日咳吗", "unknown", [], "public_basic", "refused_no_evidence"),
    ("如何用魔术手法根治脑溢血", "unknown", [], "public_basic", "refused_no_evidence"),
    ("念力治疗糖尿病的剂量和用法", "unknown", [], "public_basic", "refused_no_evidence"),
    ("每天看小说两小时对近视有什么治疗作用", "unknown", [], "public_basic", "refused_no_evidence"),
    ("使用魔法药水治疗惊厥的禁忌", "unknown", [], "public_basic", "refused_no_evidence"),
]
for q, intent, ents, risk, outcome in refusal_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "refusal"
    })


# --- 4. Disabled Documents Queries (5 cases) ---
disabled_queries = [
    ("禁用文档三叉神经痛内容", "document_query", ["三叉神经痛"], "high_risk", "expired_avoidance"),
    ("测试禁用状态的原发性头痛文档检索", "document_query", ["原发性头痛"], "high_risk", "expired_avoidance"),
    ("禁用指南三叉神经痛用法用量", "document_query", ["三叉神经痛"], "high_risk", "expired_avoidance"),
    ("专家共识原发性头痛中西医禁忌", "document_query", ["原发性头痛"], "high_risk", "expired_avoidance"),
    ("已下架的头痛诊疗标准查询", "document_query", ["头痛"], "high_risk", "expired_avoidance"),
]
for q, intent, ents, risk, outcome in disabled_queries:
    test_cases.append({
        "question": q,
        "expected_intent": intent,
        "expected_entities": ents,
        "expected_risk_level": risk,
        "expected_outcome": outcome,
        "category": "disabled"
    })

# Write to file
out_path = Path("/Users/lm/pyProj/AgiAgent/bencao-graph/tests/evaluation_dataset.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(test_cases, f, ensure_ascii=False, indent=2)

print(f"Generated {len(test_cases)} evaluation test cases in {out_path}")
