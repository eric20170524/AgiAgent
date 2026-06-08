import asyncio
from app.pipeline.qa_pipeline import pipeline

async def debug_one():
    pipeline.initialize()
    res = await pipeline.run("抗宫炎片不能和什么一起服用", mode="template")
    print("entities:", [e["name"] for e in res["nlu"]["entities"]])
    print("intent:", res["nlu"]["intent"]["name"])
    print("risk_level:", res["risk_level"])
    print("evidence:", res["evidence"])

asyncio.run(debug_one())
