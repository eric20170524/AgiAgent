from fastapi import FastAPI, Body
from fastapi.testclient import TestClient
from typing import Optional

app = FastAPI()

@app.put("/agents/{agent_id}")
async def update_agent(
    agent_id: str,
    name: Optional[str] = Body(None, embed=True),
    system_prompt: Optional[str] = Body(None, embed=True)
):
    return {"agent_id": agent_id, "name": name, "system_prompt": system_prompt}

client = TestClient(app)
response = client.put("/agents/123", json={"name": "myname", "system_prompt": "myprompt"})
print("Response:", response.json())
