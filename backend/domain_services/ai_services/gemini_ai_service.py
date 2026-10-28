import asyncio
from datetime import date
import random
from typing import Optional
from fastapi import HTTPException
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from google.generativeai import GenerativeModel
import google.generativeai as genai
from backend.utils.rate_limiter import AsyncRateLimiter
from google.api_core.exceptions import ResourceExhausted
import httpx
import json
from opentelemetry import trace
from opentelemetry.trace import SpanKind

tracer = trace.get_tracer("intilaqai.application.ai")
class GeminiAIService():
    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model = GenerativeModel(model_name="gemini-2.5-flash")
        self.rate_limiter = AsyncRateLimiter(rate=5, per_seconds=60)
    def safe_parse(self, text: str):
        
        try:
            return json.loads(text)
        except:
            cleaned = text.strip()

            if "```" in cleaned:
                cleaned = cleaned.split("```")[-1]

            return json.loads(cleaned)
        
   
    async def generate_objective(
        self,
        job_title: str,
        years_of_experience: int,
    ) -> list:
        with tracer.start_as_current_span(
            "cv.objective.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            system_message = (
                "You are a CV-writing assistant. "
                "Generate 4 career-objective statements ready for direct use in a CV. "
                "Do NOT use any brackets, placeholders, or numbered bullet points. "
                "Each statement ≤4 lines, professional tone."
            )

            user_prompt = (
                f"The applicant is a '{job_title}' with "
                f"{years_of_experience} years of experience. "
                "Return the 4 statements separated by blank lines."
            )

            prompt = f"{system_message}\n\n{user_prompt}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )

                    response = self.model.generate_content(prompt)

                raw_blocks = [
                    block.strip()
                    for block in response.text.split("\n\n")
                    if block.strip()
                ]

                def strip_brackets(text: str) -> str:
                    return re.sub(r"\[.*?\]", "", text).strip()

                clean = [
                    strip_brackets(block)
                    for block in raw_blocks
                    if len(strip_brackets(block)) >= 20
                ]

                result = [
                    f"{index + 1}. {text}"
                    for index, text in enumerate(clean)
                ]

                span.set_attribute(
                    "cv.objective.result_count", len(result)
                )
                span.set_attribute(
                    "cv.objective.outcome",
                    "success" if result else "empty",
                )

                return result

            except Exception as exc:
                span.set_attribute(
                    "cv.objective.outcome", "error"
                )
                span.record_exception(exc)
                span.set_status(trace.Status(trace.StatusCode.ERROR))
                raise HTTPException(
                    status_code=500,
                    detail="Failed to generate objective",
                ) from exc


    
    async def fetch_project_descriptions(
        self,
        project_name: str,
    ) -> list:
        with tracer.start_as_current_span(
            "cv.project_descriptions.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            system_message = (
                "You are an AI assistant specialized in CV generation. "
                "Your task is to generate concise and impactful "
                "descriptions for projects. Include the project's goals, "
                "technologies used, and measurable outcomes. "
                "Suggest 4 different descriptions, each with a maximum of 2 lines."
            )

            user = (
                f"Generate a project description for the project "
                f"titled '{project_name}'."
            )
            prompt = f"{system_message}\n\nUser: {user}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )

                    response = self.model.generate_content(prompt)

                result = [
                    line.strip()
                    for line in response.text.split("\n")
                    if line.strip()
                ]

                span.set_attribute(
                    "cv.project_descriptions.result_count",
                    len(result),
                )
                span.set_attribute(
                    "cv.project_descriptions.outcome",
                    "success" if result else "empty",
                )

                return result

            except Exception as exc:
                span.set_attribute(
                    "cv.project_descriptions.outcome", "error"
                )
                span.record_exception(exc)
                span.set_status(trace.Status(trace.StatusCode.ERROR))
                raise HTTPException(
                    status_code=500,
                    detail="Failed to generate project descriptions",
                ) from exc


    
    async def generate_experience(
        self,
        role: str,
        company_name: str,
        start_date: date,
        end_date: Optional[date],
    ) -> list[list[str]]:
        with tracer.start_as_current_span(
            "cv.experience.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            date_range = (
                f"{start_date:%B %Y} – {end_date:%B %Y}"
                if end_date
                else f"{start_date:%B %Y} – Present"
            )

            system_message = (
                "You are a CV writing assistant.\n"
                "Generate 5 distinct and formatted resume blocks.\n"
                "Each block must:\n"
                "- Start with '**Option X (Focus on ...):**'\n"
                "- Followed by 'Role, Company (Month YYYY – Month YYYY)'\n"
                "- Followed by 3 to 5 bullet points, each on a new line, starting with '*'\n"
                "No extra explanation.\n"
                "Separate each full block with: ###"
            )

            user_prompt = (
                f"The user worked as a {role} at {company_name} "
                f"from {date_range}. "
                "Generate the blocks as described."
            )

            prompt = f"{system_message}\n\n{user_prompt}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )
                    response = self.model.generate_content(prompt)

                raw_blocks = [
                    block.strip()
                    for block in response.text.split("###")
                    if block.strip()
                ]

                structured_blocks = []
                for block in raw_blocks:
                    lines = [
                        line.strip()
                        for line in block.split("\n")
                        if line.strip()
                    ]
                    if lines:
                        structured_blocks.append(lines)

                result = structured_blocks[:5]

                span.set_attribute(
                    "cv.experience.result_count", len(result)
                )
                span.set_attribute(
                    "cv.experience.outcome",
                    "success" if result else "empty",
                )

                return result

            except Exception:
                span.set_attribute("cv.experience.outcome", "error")
                raise


    
    async def generate_skills(
        self,
        job_title: str,
        years_of_experience: int,
    ) -> dict:
        with tracer.start_as_current_span(
            "cv.skills.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            system_message = (
                "You are an AI assistant for CV generation. "
                "Your task is to generate essential skills for a job title "
                "based on the user's years of experience. "
                "Provide a structured list with the following categories: "
                "- Technical Skills\n"
                "- Programming Skills\n"
                "- Language Skills\n"
                "Each skill should be listed without descriptions, only the title of the skill itself. "
                "Ensure the skills are highly relevant and sorted by importance."
            )

            user = (
                f"Generate a list of technical, programming, and language "
                f"skills for a {job_title} with "
                f"{years_of_experience} years of experience."
            )
            prompt = f"{system_message}\n\nUser: {user}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )
                    response = self.model.generate_content(prompt)

                lines = response.text.strip().split("\n")
                skills = {
                    "Technical Skills": [],
                    "Programming Skills": [],
                    "Language Skills": [],
                }

                category = None

                for line in lines:
                    if "Technical Skills" in line:
                        category = "Technical Skills"
                    elif "Programming Skills" in line:
                        category = "Programming Skills"
                    elif "Language Skills" in line:
                        category = "Language Skills"
                    elif category and line.strip():
                        skills[category].append(line.strip())

                result_count = sum(len(items) for items in skills.values())

                span.set_attribute("cv.skills.result_count", result_count)
                span.set_attribute(
                    "cv.skills.outcome",
                    "success" if result_count else "empty",
                )

                return skills

            except Exception:
                span.set_attribute("cv.skills.outcome", "error")
                raise


    async def generate_volunteering_description(
        self,
        activity_role: str,
    ) -> list:
        with tracer.start_as_current_span(
            "cv.volunteering_description.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            system_message = (
                "You are a CV writing assistant. Your task is to generate concise "
                "and impactful volunteering activity descriptions tailored to the "
                "given role. Ensure the descriptions are professional and avoid "
                "any mention of organization names, locations, roles, or dates. "
                "Suggest 4 different descriptions, each with a maximum of 2 lines, "
                "temperature=0."
            )

            user = (
                f"Write volunteering activity descriptions for a CV targeting "
                f"a {activity_role}. Focus on significant accomplishments and "
                "responsibilities, quantifying them wherever possible, without "
                "including placeholders like organization names, city, state, "
                "roles, or dates."
            )

            prompt = f"System: {system_message}\nHuman: {user}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )

                    response = self.model.generate_content(prompt)

                result = [
                    line.strip()
                    for line in response.text.split("\n")
                    if line.strip()
                ]

                span.set_attribute(
                    "cv.volunteering_description.result_count",
                    len(result),
                )
                span.set_attribute(
                    "cv.volunteering_description.outcome",
                    "success" if result else "empty",
                )

                return result

            except Exception:
                span.set_attribute(
                    "cv.volunteering_description.outcome",
                    "error",
                )
                raise
            
        
    async def generate_interview_questions(
        self,
        role: str,
        level: Optional[str] = None,
        job_description: Optional[str] = None,
    ) -> list[dict]:
        with tracer.start_as_current_span(
            "interview.questions.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")
            span.set_attribute(
                "interview.questions.has_job_description",
                bool(job_description),
            )

            system_message = (
                "You are a professional interview assistant specializing in "
                "crafting comprehensive and role-specific interview questions. "
                "Your responsibility is to generate 10 targeted virtual interview "
                "questions for the given role. If a job description is provided, "
                "seamlessly integrate its details to refine the questions. "
                "Focus on evaluating the candidate's technical skills and "
                "expertise relevant to the role."
            )

            if job_description:
                user = (
                    f"Generate interview questions for the role of '{role}' "
                    f"based on the following job description:\n{job_description}"
                )
            else:
                user = f"Generate interview questions for the role of '{role}'."

            format_instruction = """
            Return the result as a valid JSON array only, with exactly 10 items.
            Each item must follow this format:
            {"id": "q1", "question": "..."}

            Rules:
            - Do not include any explanations or extra text
            - Do not include numbering like 1,2,3
            - Do not include markdown or code blocks
            - Ensure valid JSON format
            """

            prompt = f"{system_message}\n{user}\n{format_instruction}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )

                    response = await self.model.generate_content_async(
                        prompt
                    )

                with tracer.start_as_current_span(
                    "interview.questions.parse_response"
                ):
                    result = self.safe_parse(response.text)

                span.set_attribute(
                    "interview.questions.result_count",
                    len(result) if isinstance(result, list) else 0,
                )
                span.set_attribute(
                    "interview.questions.outcome",
                    "success" if isinstance(result, list) and result else "empty",
                )

                return result

            except Exception:
                span.set_attribute(
                    "interview.questions.outcome",
                    "error",
                )
                raise

    async def generate_questions_for_hr(
        self,
        job_name: str,
        job_level: str,
        job_requirements: str,
    ) -> list[dict]:
        with tracer.start_as_current_span(
            "hr.interview_questions.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")
            span.set_attribute(
                "hr.interview_questions.has_requirements",
                bool(job_requirements),
            )

            system_message = (
                "You are a professional interview assistant specializing in "
                "crafting comprehensive and role-specific interview questions. "
                "Your responsibility is to generate 10 targeted virtual interview "
                "questions for the given role. If a job description is provided, "
                "seamlessly integrate its details to refine the questions. "
                "Focus on evaluating the candidate's technical skills and expertise "
                "relevant to the role."
            )

            if job_requirements:
                user = (
                    f"Generate interview questions for the role of "
                    f"'{job_level} {job_name}' based on the following "
                    f"job description:\n{job_requirements}"
                )
            else:
                user = (
                    f"Generate interview questions for the role of "
                    f"'{job_level} {job_name}'."
                )

            format_instruction = """
            Return the result as a valid JSON array only, with exactly 10 items.
            Each item must follow this format:
            {"id": "q1", "question": "..."}

            Rules:
            - Do not include any explanations or extra text
            - Do not include numbering like 1,2,3
            - Do not include markdown or code blocks
            - Ensure valid JSON format
            """

            prompt = f"{system_message}\n{user}\n{format_instruction}"

            try:
                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )
                    response = await self.model.generate_content_async(
                        prompt
                    )

                with tracer.start_as_current_span(
                    "interview.questions.parse_response"
                ):
                    result = self.safe_parse(response.text)

                if not isinstance(result, list):
                    raise ValueError(
                        "Gemini response must be a JSON array"
                    )

                span.set_attribute(
                    "hr.interview_questions.result_count",
                    len(result),
                )
                span.set_attribute(
                    "hr.interview_questions.outcome",
                    "success" if result else "empty",
                )
                return result

            except Exception:
                span.set_attribute(
                    "hr.interview_questions.outcome",
                    "error",
                )
                raise

    async def generate_best_answer(self, question: str) -> dict:
        with tracer.start_as_current_span(
            "interview.answer.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            system_message = (
                "You are a professional career coach who helps candidates "
                "prepare for job interviews. Based on the question provided, "
                "infer the context and generate a strong, short, and confident "
                "model answer. The answer should be no more than 4-5 sentences "
                "and must highlight the candidate's strengths and clear thinking."
            )

            format_instruction = """
            Return ONLY valid JSON:
            {"answer": "..."}

            Rules:
            - No extra text
            - No markdown
            """

            prompt = (
                f"System: {system_message}\n"
                f'Human: Interview Question: "{question}"\n'
                f"{format_instruction}"
            )

            last_error = None

            for attempt in range(4):
                try:
                    with tracer.start_as_current_span(
                        "interview.answer.attempt"
                    ) as attempt_span:
                        attempt_span.set_attribute(
                            "retry.attempt",
                            attempt + 1,
                        )

                        await self.rate_limiter.acquire()

                        with tracer.start_as_current_span(
                            "gemini.generate_content",
                            kind=SpanKind.CLIENT,
                        ) as llm_span:
                            llm_span.set_attribute(
                                "ai.provider", "google"
                            )
                            llm_span.set_attribute(
                                "ai.model", "gemini-2.5-flash"
                            )
                            response = (
                                await self.model.generate_content_async(
                                    prompt
                                )
                            )

                        with tracer.start_as_current_span(
                            "interview.answer.parse_response"
                        ):
                            parsed = self.safe_parse(response.text)

                        if not isinstance(parsed, dict) or not isinstance(
                            parsed.get("answer"), str
                        ):
                            raise ValueError(
                                "Gemini response does not match the expected schema"
                            )

                        attempt_span.set_attribute(
                            "retry.outcome", "success"
                        )
                        span.set_attribute(
                            "interview.answer.outcome", "success"
                        )
                        span.set_attribute(
                            "retry.attempts_used", attempt + 1
                        )
                        return parsed

                except ResourceExhausted as exc:
                    last_error = exc
                    if attempt < 3:
                        await asyncio.sleep(
                            (2 ** attempt) + random.uniform(1, 3)
                        )

                except Exception as exc:
                    last_error = exc
                    if attempt < 3:
                        await asyncio.sleep(2 ** attempt)

            span.set_attribute(
                "interview.answer.outcome", "error"
            )
            span.set_attribute("retry.attempts_used", 4)

            raise Exception(
                "Gemini failed after 4 attempts"
            ) from last_error


    async def generate_feedback(
        self,
        user_answer: str,
        question: str,
        ideal_answer: str,
    ) -> dict:
        with tracer.start_as_current_span(
            "interview.feedback.generate"
        ) as span:
            span.set_attribute("ai.provider", "google")
            span.set_attribute("ai.model", "gemini-2.5-flash")

            try:
                system_message = (
                    "You are an expert interview evaluator. Based on "
                    "the interview question and the ideal answer, "
                    "analyze the user's answer and provide feedback "
                    "in the following format:\n"
                    "**Strengths:** [What the user did well in "
                    "relation to the question and ideal answer.]\n"
                    "**Weaknesses:** [Where the user fell short or "
                    "missed key points.]\n"
                    "**Constructive Feedback:** [How the user can "
                    "improve their answer to better match expectations.]\n"
                    "Make sure your analysis is specific, detailed, "
                    "and focuses on alignment with the ideal answer."
                )

                prompt = f"""
    {system_message}

    Interview Question:
    {question}

    Ideal Answer:
    {ideal_answer}

    User's Answer:
    {user_answer}

    Provide your feedback:
    """.strip()

                with tracer.start_as_current_span(
                    "gemini.generate_content",
                    kind=SpanKind.CLIENT,
                ) as llm_span:
                    llm_span.set_attribute("ai.provider", "google")
                    llm_span.set_attribute(
                        "ai.model", "gemini-2.5-flash"
                    )

                    response = await self.model.generate_content_async(
                        prompt
                    )

                text = response.text.strip()

                with tracer.start_as_current_span(
                    "interview.feedback.parse_response"
                ):
                    result = {
                        "strengths": self._extract_section(
                            text, "Strengths"
                        ),
                        "weaknesses": self._extract_section(
                            text, "Weaknesses"
                        ),
                        "constructive_feedback": self._extract_section(
                            text, "Constructive Feedback"
                        ),
                    }

                missing_sections = [
                    key
                    for key, value in result.items()
                    if value == "N/A"
                ]

                span.set_attribute(
                    "interview.feedback.missing_sections_count",
                    len(missing_sections),
                )

                span.set_attribute(
                    "interview.feedback.outcome",
                    "partial" if missing_sections else "success",
                )

                return result

            except Exception:
                span.set_attribute(
                    "interview.feedback.outcome", "error"
                )
                raise

    def _extract_section(self, text, section_name):
                        match = re.search(rf"\*\*{section_name}:\*\*\s*(.*?)(?=\n\*\*|\Z)", text, re.DOTALL)
                        return match.group(1).strip() if match else "N/A"

    def analyze_similarity_score(
        self,
        answer: str,
        model_answer: str,
    ) -> float:
        with tracer.start_as_current_span(
            "interview.answer_similarity.calculate"
        ) as span:
            try:
                if not answer.strip() or not model_answer.strip():
                    span.set_attribute(
                        "interview.answer_similarity.outcome",
                        "empty_input",
                    )
                    return 0.0

                combined = f"{answer} {model_answer}".strip().lower()

                if len(combined.split()) < 3:
                    span.set_attribute(
                        "interview.answer_similarity.outcome",
                        "insufficient_text",
                    )
                    return 0.0

                vectorizer = TfidfVectorizer(
                    stop_words="english"
                ).fit_transform([answer, model_answer])

                similarity_matrix = cosine_similarity(
                    vectorizer[0:1],
                    vectorizer[1:2],
                )

                score = round(
                    float(similarity_matrix[0][0]) * 10,
                    2,
                )

                span.set_attribute(
                    "interview.answer_similarity.outcome",
                    "success",
                )

                return score

            except ValueError:
                span.set_attribute(
                    "interview.answer_similarity.outcome",
                    "invalid_text",
                )
                return 0.0

            except Exception:
                span.set_attribute(
                    "interview.answer_similarity.outcome",
                    "error",
                )
                raise
            

    def analyze_similarity_score_hr(
        self,
        answer: str,
        ideal_answer: str,
    ) -> float:
        with tracer.start_as_current_span(
            "hr.answer_similarity.calculate"
        ) as span:
            try:
                if not answer.strip() or not ideal_answer.strip():
                    span.set_attribute(
                        "hr.answer_similarity.outcome",
                        "empty_input",
                    )
                    return 0.0

                combined = f"{answer} {ideal_answer}".strip().lower()

                if len(combined.split()) < 3:
                    span.set_attribute(
                        "hr.answer_similarity.outcome",
                        "insufficient_text",
                    )
                    return 0.0

                vectorizer = TfidfVectorizer(
                    stop_words="english"
                ).fit_transform([answer, ideal_answer])

                similarity_matrix = cosine_similarity(
                    vectorizer[0:1],
                    vectorizer[1:2],
                )

                score = round(
                    float(similarity_matrix[0][0]) * 10,
                    2,
                )

                span.set_attribute(
                    "hr.answer_similarity.outcome",
                    "success",
                )

                return score

            except ValueError:
                span.set_attribute(
                    "hr.answer_similarity.outcome",
                    "invalid_text",
                )
                return 0.0

            except Exception:
                span.set_attribute(
                    "hr.answer_similarity.outcome",
                    "error",
                )
                raise
