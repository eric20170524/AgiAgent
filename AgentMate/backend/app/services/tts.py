import os
import base64
import aiohttp
import asyncio
import io
import edge_tts
from gtts import gTTS
from google import genai
from google.genai import types
from app.utils.text_sanitizer import sanitize_for_tts
from app.database import SessionLocal
from app.models import Voice

class TTSService:
    def __init__(self):
        self.elevenlabs_api_key = os.environ.get("ELEVENLABS_API_KEY")

    async def generate_speech(self, text: str, voice_name: str = "Puck") -> str:
        """
        Generates speech from text using Gemini TTS, ElevenLabs, Edge-TTS, or gTTS.
        Returns base64 encoded audio string.
        """
        text = sanitize_for_tts(text)
        if not text.strip():
            return ""

        gemini_voices = ["Puck", "Charon", "Kore", "Fenrir", "Zephyr"]
        
        actual_voice_id = voice_name
        is_edge = False
        is_gtts = False
        
        if voice_name.startswith("edge-"):
            is_edge = True
            actual_voice_id = voice_name[5:]
        elif voice_name.startswith("gtts-"):
            is_gtts = True
            actual_voice_id = voice_name[5:]
        elif voice_name not in gemini_voices:
            db = SessionLocal()
            try:
                voice_obj = db.query(Voice).filter(Voice.id == voice_name).first()
                if voice_obj:
                    tags = voice_obj.tags or []
                    if "Edge" in tags:
                        is_edge = True
                        actual_voice_id = voice_obj.voice_id_external or actual_voice_id
                    elif "Google" in tags:
                        is_gtts = True
                        actual_voice_id = voice_obj.voice_id_external or actual_voice_id
                    else:
                        actual_voice_id = voice_obj.voice_id_external or actual_voice_id
            except Exception as e:
                print(f"Error resolving voice from DB: {e}")
            finally:
                db.close()

        if is_edge:
            return await self._generate_edge_tts(text, actual_voice_id)
            
        if is_gtts:
            return await self._generate_gtts(text, actual_voice_id)
        
        voice_name = actual_voice_id

        if voice_name not in gemini_voices and self.elevenlabs_api_key:
            return await self._generate_elevenlabs(text, voice_name)
            
        # Fallback to Gemini if it's a Gemini voice or if other services aren't configured
        if voice_name not in gemini_voices:
            voice_name = "Kore" # Default to Kore if not recognized
        
        
        # Resolve Gemini API Key from Provider Settings
        gemini_api_key = None
        db = SessionLocal()
        try:
            from app.models import LLMProvider
            gemini_provider = db.query(LLMProvider).filter(LLMProvider.provider_name == 'gemini').first()
            if gemini_provider and gemini_provider.api_key:
                gemini_api_key = gemini_provider.api_key
        except Exception as e:
            print(f"Error fetching Gemini provider: {e}")
        finally:
            db.close()
            
        client = None
        if gemini_api_key:
            client = genai.Client(api_key=gemini_api_key)

        if not client:
            print("Warning: Gemini provider API Key not configured. TTS (Gemini) skipped.")
            return ""

        try:
            response = await client.aio.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=[
                    types.Content(
                        parts=[
                            types.Part(text=text)
                        ]
                    )
                ],
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=voice_name
                            )
                        )
                    )
                )
            )
            
            if response.candidates and response.candidates[0].content.parts:
                part = response.candidates[0].content.parts[0]
                if part.inline_data:
                    data = part.inline_data.data
                    if isinstance(data, bytes):
                        if not data.startswith(b'RIFF'):
                            import wave
                            import io
                            wav_io = io.BytesIO()
                            with wave.open(wav_io, 'wb') as wav_file:
                                wav_file.setnchannels(1)
                                wav_file.setsampwidth(2)
                                wav_file.setframerate(24000)
                                wav_file.writeframes(data)
                            data = wav_io.getvalue()
                        return base64.b64encode(data).decode('utf-8')
                    return data
            
            return ""
            
        except Exception as e:
            print(f"Error generating speech (Gemini): {e}")
            return ""

    async def _generate_edge_tts(self, text: str, voice_id: str) -> str:
        """Helper to generate speech via Edge TTS"""
        try:
            communicate = edge_tts.Communicate(text, voice_id)
            audio_data = bytearray()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_data.extend(chunk["data"])
            return base64.b64encode(audio_data).decode('utf-8')
        except Exception as e:
            print(f"Error generating speech (Edge TTS): {e}")
            return ""

    async def _generate_gtts(self, text: str, lang: str) -> str:
        """Helper to generate speech via Google TTS"""
        def sync_gtts():
            tts = gTTS(text=text, lang=lang)
            fp = io.BytesIO()
            tts.write_to_fp(fp)
            return fp.getvalue()
        
        try:
            audio_data = await asyncio.to_thread(sync_gtts)
            return base64.b64encode(audio_data).decode('utf-8')
        except Exception as e:
            print(f"Error generating speech (gTTS): {e}")
            return ""

    async def _generate_elevenlabs(self, text: str, voice_id: str) -> str:
        """Helper to generate speech via ElevenLabs"""
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": self.elevenlabs_api_key
        }
        data = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75
            }
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=data, headers=headers) as resp:
                    if resp.status == 200:
                        audio_data = await resp.read()
                        return base64.b64encode(audio_data).decode('utf-8')
                    else:
                        error_text = await resp.text()
                        print(f"ElevenLabs TTS Error: {error_text}")
                        return ""
        except Exception as e:
            print(f"Error generating speech (ElevenLabs): {e}")
            return ""

tts_service = TTSService()
