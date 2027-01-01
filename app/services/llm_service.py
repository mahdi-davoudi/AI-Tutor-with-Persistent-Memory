
import json
import httpx
import logging
import asyncio
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class LLMService:

    # Increased from 768 to reduce premature truncation of tutoring answers.
    # Ensure this does not exceed the selected Groq model's output limit.
    MAX_COMPLETION_TOKENS = 800

    SYSTEM_PROMPT = (
        "You are a helpful AI tutor. "
        "Provide complete, clear, and well-structured educational answers. "
        "Explain concepts step by step when appropriate. "
        "Use examples when helpful. "
        "Avoid unnecessarily short answers. "
        "Be friendly and adapt the explanation to the student's level."
    )

    def __init__(self):
        settings = get_settings()

        self.api_token = settings.groq_api_key
        self.model_id = settings.groq_model_id
        self.api_url = settings.groq_api_url

        if not self.api_token:
            raise ValueError("GROQ_API_KEY is not configured")

    @property
    def headers(self):
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    
    async def _send_request(self, payload: dict, purpose: str) -> dict:
        async with httpx.AsyncClient(timeout=90) as client:
            for attempt in range(3):
                response = await client.post(
                    self.api_url,
                    headers=self.headers,
                    json=payload,
                )

                if response.status_code != 429:
                    break

                try:
                    wait = float(response.headers.get("retry-after", 20))
                except ValueError:
                    wait = 20.0

                logger.warning(
                    "Groq rate limit | purpose=%s | wait=%s | body=%s",
                    purpose,
                    wait,
                    response.text[:500],
                )

                if attempt == 2 or wait > 60 or "Request too large" in response.text:
                    break
            

                await asyncio.sleep(wait)

        if response.is_error:
            logger.error(
                "Groq API error: status=%s body=%s",
                response.status_code,
                response.text[:2000],
            )

        response.raise_for_status()

        # Parse API response
        data = response.json()
        # Log completion status and token usage
        if data.get("choices"):
            choice = data["choices"][0]

            usage = data.get("usage", {})
            message = choice.get("message") or {}
            content = message.get("content") or ""
            tool_calls = message.get("tool_calls") or []

            logger.info(
                "Groq response | purpose=%s | model=%s | reason=%s | "
                "prompt_tokens=%s | completion_tokens=%s | "
                "content_chars=%s | tool_calls=%s",
                purpose,
                payload.get("model"),
                choice.get("finish_reason"),
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
                len(content),
                len(tool_calls),
            )

        return data


    async def generate(
        self,
        messages: list[dict],
        purpose: str = "chat",
    ) -> tuple[str, int]:

        payload = {
            "model": self.model_id,
            "messages": messages,
            "max_completion_tokens": self.MAX_COMPLETION_TOKENS,
            "reasoning_effort": "none", 
            "reasoning_format": "hidden",
        }

        data = await self._send_request(payload, purpose=purpose)

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(
                f"Groq returned no choices for purpose={purpose!r}: "
                f"{str(data)[:1000]}"
            )

        choice = choices[0]
        message = choice.get("message") or {}
        text = (message.get("content") or "").strip()
        tokens = data.get("usage", {}).get("total_tokens", 0)

        logger.info(
            "FINAL ANSWER DEBUG | model=%s | chars=%s | "
            "completion_tokens=%s | finish_reason=%s",
            self.model_id,
            len(text),
            data.get("usage", {}).get("completion_tokens"),
            choice.get("finish_reason"),
        )

        if not text:
            logger.warning(
                "Groq returned an empty text response | purpose=%s | "
                "finish_reason=%s | tool_calls=%s",
                purpose,
                choice.get("finish_reason"),
                len(message.get("tool_calls") or []),
            )

        return text, tokens

    async def generate_structured(
        self,
        messages: list[dict],
        schema: dict,
        schema_name: str = "structured_response",
        max_tokens: int = 400,
        purpose: str = "structured",
    ) -> tuple[dict, int]:

        payload = {
            "model": self.model_id,
            "messages": messages,
            "max_completion_tokens": max_tokens,
            "reasoning_effort": "none",
            "reasoning_format": "hidden",
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "schema": schema,
                    "strict": True,
                },
            },
        }

        data = await self._send_request(payload, purpose=purpose)

        raw_content = (
            data["choices"][0]["message"].get("content") or ""
        ).strip()

        tokens = data.get("usage", {}).get("total_tokens", 0)

        parsed = json.loads(raw_content)

        return parsed, tokens

    async def generate_with_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        purpose: str = "chat_with_tools",
    ) -> dict:

        payload = {
            "model": self.model_id,
            "messages": messages,
            "max_completion_tokens": self.MAX_COMPLETION_TOKENS,
            "reasoning_effort": "none",
            "reasoning_format": "hidden",
            "tools": tools,
            "tool_choice": "auto",
            "parallel_tool_calls": True,
        }

        data = await self._send_request(payload, purpose=purpose)

        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(
                f"Groq returned no choices for purpose={purpose!r}: "
                f"{str(data)[:1000]}"
            )

        choice = choices[0]
        message = choice.get("message") or {}
        content = (message.get("content") or "").strip()
        tool_calls = message.get("tool_calls") or []
        tokens = data.get("usage", {}).get("total_tokens", 0)
        finish_reason = choice.get("finish_reason")

        logger.info(
            "CHAT COMPLETION | model=%s | chars=%s | "
            "prompt_tokens=%s | completion_tokens=%s | "
            "finish_reason=%s | tool_calls=%s",
            self.model_id,
            len(content),
            data.get("usage", {}).get("prompt_tokens"),
            data.get("usage", {}).get("completion_tokens"),
            finish_reason,
            len(tool_calls),
        )

        if finish_reason == "length":
            logger.warning(
                "Chat response reached the output-token limit "
                "(max_completion_tokens=%s).",
                self.MAX_COMPLETION_TOKENS,
            )

        return {
            "content": content,
            "tool_calls": tool_calls,
            "tokens": tokens,
            "finish_reason": finish_reason,
        }
