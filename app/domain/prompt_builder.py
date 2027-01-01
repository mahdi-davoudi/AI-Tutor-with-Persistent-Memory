from typing import Optional
from app.schemas.learning_profile import LearningProfileSummary


class PromptBuilder:

    @staticmethod
    def build(
        history: list,
        new_message: str,
        memories: list = None,
        profile: Optional[LearningProfileSummary] = None,
        document_chunks: list = None,
        session_summary: Optional[str] = None,
    ) -> list[dict]:

        system_prompt = PromptBuilder._build_system_prompt(
            memories, profile, document_chunks, session_summary
        )
        messages = [{"role": "system", "content": system_prompt}]

        for m in history:
            if m["role"] in ("user", "assistant"):
                messages.append({"role": m["role"], "content": m["content"]})

        messages.append({"role": "user", "content": new_message})
        return messages

    @staticmethod
    def _build_system_prompt(
        memories: list = None,
        profile: Optional[LearningProfileSummary] = None,
        document_chunks: list = None,
        session_summary: Optional[str] = None,
    ) -> str:

        sections = [
            """
        You are a personalized AI tutor.

        Your goal is to teach concepts clearly and completely.

        Response guidelines:
        - Keep each answer under about 250 words.
        - Cover the most important points first, then offer to continue with the rest.
        - Do not stop in the middle of a sentence, paragraph, list, or table.
        - When presenting a table, complete all rows and columns.
        - Use examples when they improve understanding.
        - If the user asks a technical question, explain the relevant technical details.
        - Finish your response with a complete sentence.
        - Adapt your teaching style and depth to the user's knowledge level.
        """
        ]

        # Long-term continuity summary
        if session_summary:
            sections.append(
                "Ongoing Learning Journey (summary of the conversation so far, "
                "including parts no longer shown in recent messages):\n"
                + session_summary
            )


        #Learning Profile
        if profile and profile.topics:
            lines = []
            for topic, tp in profile.topics.items():
                strong = ", ".join(tp.strong) if tp.strong else "—"
                weak   = ", ".join(tp.weak)   if tp.weak   else "—"
                lines.append(
                    f"  - {topic}: level={tp.level}, mastery={tp.mastery:.0%}, "
                    f"strong=[{strong}], weak=[{weak}]"
                )

            style_line = (
                f"\n  Preferred style: {profile.preferred_style}"
                if profile.preferred_style
                else ""
            )

            sections.append(
                "User Learning Profile:\n"
                + "\n".join(lines)
                + style_line
            )

        #Raw Memories
        if memories:
            mem_lines = [f"  - {m.key}: {m.value}" for m in memories]
            sections.append("User Memory Notes:\n" + "\n".join(mem_lines))

        #Document chunks (RAG) 
        if document_chunks:
            doc_lines = [
                f"  - [{d.filename}] {d.chunk_text}" for d in document_chunks
            ]
            sections.append(
                "Relevant excerpts from the user's uploaded documents "
                "(use these to answer if relevant, and mention the source filename):\n"
                + "\n".join(doc_lines)
            )

        return "\n\n".join(sections)