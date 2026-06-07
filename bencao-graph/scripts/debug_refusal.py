import asyncio
from app.pipeline.qa_pipeline import pipeline

async def debug():
    pipeline.initialize()
    res = await pipeline.run("火星感冒怎么用药治疗", mode="template")
    print("entities:", [e["name"] for e in res["nlu"]["entities"]])
    print("intent:", res["nlu"]["intent"]["name"])
    print("evidence count:", len(res["evidence"]))
    if res["evidence"]:
        print("first evidence:", res["evidence"][0])
    print("answer:", res["answer"])

asyncio.run(debug())
