import httpx
from app.llm.base import BaseLLM, LLMResponse

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqLLM(BaseLLM):
    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model

    async def chat(self, system_prompt: str, user_message: str) -> LLMResponse:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(GROQ_API_URL, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return LLMResponse(content=data["choices"][0]["message"]["content"], raw=data)
