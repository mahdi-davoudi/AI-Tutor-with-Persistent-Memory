
from app.services.llm_service import LLMService


SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
    },
    "required": ["summary"],
    "additionalProperties": False,
}


class SessionSummarizer:
    """
    Maintains a rolling narrative summary of a tutoring conversation
    so the tutor retains long-term context beyond the raw message window.
    """

    SUMMARIZE_EVERY_N_MESSAGES = 10

    def __init__(self, llm: LLMService):
        self.llm = llm

    def should_summarize(
        self,
        message_count: int,
        last_summarized_count: int,
    ) -> bool:
        return (
            message_count - last_summarized_count
        ) >= self.SUMMARIZE_EVERY_N_MESSAGES

    async def summarize(
        self,
        previous_summary: str | None,
        recent_messages: list[dict],
    ) -> tuple[str, int]:

        history_text = "\n".join(
            f"{m['role']}: {m['content']}"
            for m in recent_messages
        )

        instruction = (
            "You are an AI tutor conversation summarizer.\n\n"

            "Your task is to maintain a concise, accurate summary "
            "of the student's learning journey.\n\n"

            f"Previous summary:\n"
            f"{previous_summary or '(none yet)'}\n\n"

            f"New messages since the previous summary:\n"
            f"{history_text}\n\n"

            "Create an updated summary with a maximum of approximately "
            "150 words.\n\n"

            "Capture:\n"
            "1. Topics covered.\n"
            "2. Important concepts already explained.\n"
            "3. Unresolved questions and difficulties.\n"
            "4. The student's current learning focus.\n"
            "5. Overall learning progress.\n\n"

            "Instructions:\n"
            "- Merge new information with the previous summary.\n"
            "- Remove outdated or irrelevant details.\n"
            "- Do not invent information about the student.\n"
            "- Preserve important learning context.\n"
            "- Return the result using the required JSON schema."
        )

        # Groq Qwen requires a user query.
        messages = [
            {
                "role": "user",
                "content": instruction,
            }
        ]

        result, tokens = await self.llm.generate_structured(
            messages=messages,
            schema=SUMMARY_SCHEMA,
            schema_name="session_summary",
            max_tokens=400,
            purpose="session_summary",
        )

        return result["summary"], tokens
