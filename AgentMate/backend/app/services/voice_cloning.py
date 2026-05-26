import os
import uuid
import asyncio
import aiohttp
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from app.models import VoiceCloneTask, Voice
from app.repositories.base import VoiceCloneTaskRepository, VoiceRepository

class VoiceCloningService(ABC):
    @abstractmethod
    async def start_cloning_task(self, task: VoiceCloneTask, file_content: bytes, metadata: Dict[str, Any]) -> VoiceCloneTask:
        pass

    @abstractmethod
    async def check_task_status(self, task: VoiceCloneTask, voice_repo: VoiceRepository) -> VoiceCloneTask:
        pass

class MockVoiceCloningService(VoiceCloningService):
    async def start_cloning_task(self, task: VoiceCloneTask, file_content: bytes, metadata: Dict[str, Any]) -> VoiceCloneTask:
        # Mock implementation: just set status to pending
        task.status = "pending"
        task.progress = 0
        return task

    async def check_task_status(self, task: VoiceCloneTask, voice_repo: VoiceRepository) -> VoiceCloneTask:
        # Simulate progress
        if task.status == "pending":
            task.status = "processing"
            task.progress = 10
        elif task.status == "processing":
            task.progress += 20
            if task.progress >= 100:
                task.status = "completed"
                task.progress = 100
                
                # Create the voice if not already created
                if not task.generated_voice_id:
                    voice_id = f"cloned_{uuid.uuid4().hex[:8]}"
                    new_voice = Voice(
                        id=voice_id,
                        name=task.name,
                        sample_url="https://www2.cs.uic.edu/~i101/SoundFiles/Fanfare60.wav", # Mock URL
                        voice_id_external=f"cloned-{voice_id}",
                        is_cloned=True
                    )
                    
                    await voice_repo.create(new_voice)
                    task.generated_voice_id = voice_id
        
        return task

class ElevenLabsVoiceCloningService(VoiceCloningService):
    def __init__(self):
        self.api_key = os.environ.get("ELEVENLABS_API_KEY")
        self.api_url = "https://api.elevenlabs.io/v1"

    async def start_cloning_task(self, task: VoiceCloneTask, file_content: bytes, metadata: Dict[str, Any]) -> VoiceCloneTask:
        if not self.api_key:
            raise Exception("ELEVENLABS_API_KEY not found")
            
        try:
            async with aiohttp.ClientSession() as session:
                data = aiohttp.FormData()
                data.add_field('name', task.name)
                # Ensure the filename has a valid audio extension
                data.add_field('files', file_content, filename='sample.wav', content_type='audio/wav')
                
                headers = {
                    'xi-api-key': self.api_key
                }
                
                async with session.post(f"{self.api_url}/voices/add", data=data, headers=headers) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        raise Exception(f"ElevenLabs API Error: {error_text}")
                    
                    result_data = await resp.json()
                    task.generated_voice_id = result_data.get('voice_id')
                    task.status = "completed" # ElevenLabs instant cloning is immediate
                    task.progress = 100
                    return task
        except Exception as e:
            task.status = "failed"
            task.error_message = str(e)
            return task

    async def check_task_status(self, task: VoiceCloneTask, voice_repo: VoiceRepository) -> VoiceCloneTask:
        # For instant cloning, if it was successful it's already marked completed.
        # We just need to save the Voice record if it hasn't been created yet.
        if task.status == "completed" and task.generated_voice_id:
            # Check if voice already exists in our DB
            existing_voice = await voice_repo.get_by_id(task.generated_voice_id)
            if not existing_voice:
                # We reuse the ElevenLabs voice_id as our own ID or external ID
                new_voice = Voice(
                    id=task.generated_voice_id,
                    name=task.name,
                    sample_url="", # ElevenLabs doesn't return a sample URL by default on create
                    voice_id_external=task.generated_voice_id,
                    is_cloned=True
                )
                await voice_repo.create(new_voice)
                
        return task

def get_voice_cloning_service() -> VoiceCloningService:
    if os.environ.get("ELEVENLABS_API_KEY"):
        return ElevenLabsVoiceCloningService()
    return MockVoiceCloningService()
