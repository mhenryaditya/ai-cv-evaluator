import os
import json
from typing import Any, Dict
from jsonschema import validate as jsonschema_validate, ValidationError
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type
import logging
import time
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

API_KEY = os.environ.get("GOOGLE_API_KEY")
LLM_MODEL = os.environ.get("GENAI_LLM_MODEL", "gemini-2.0-pro")

client = genai.Client(api_key=API_KEY)

CV_EVAL_SCHEMA = {
    "type": "object",
    "properties": {
        "technical_skills": {"type": "integer", "minimum": 1, "maximum": 5},
        "experience_level": {"type": "integer", "minimum": 1, "maximum": 5},
        "achievements": {"type": "integer", "minimum": 1, "maximum": 5},
        "cultural_fit": {"type": "integer", "minimum": 1, "maximum": 5},
        "cv_feedback": {"type": "string"}
    },
    "required": ["technical_skills", "experience_level", "achievements", "cultural_fit", "cv_feedback"]
}

PROJECT_EVAL_SCHEMA = {
    "type": "object",
    "properties": {
        "correctness": {"type": "integer", "minimum": 1, "maximum": 5},
        "code_quality": {"type": "integer", "minimum": 1, "maximum": 5},
        "resilience": {"type": "integer", "minimum": 1, "maximum": 5},
        "documentation": {"type": "integer", "minimum": 1, "maximum": 5},
        "creativity": {"type": "integer", "minimum": 1, "maximum": 5},
        "project_feedback": {"type": "string"}
    },
    "required": ["correctness", "code_quality", "resilience", "documentation", "creativity", "project_feedback"]
}

OVERALL_SCHEMA = {
    "type": "object",
    "properties": {
        "overal_summary": {"type": "string"}
    }
}


def construct_system_user_prompts(system_intructions: str, context: str, candidate_text: str, output_schema_name: str) -> str:
    prompt = f"""
SYSTEM INSTRUCTIONS:
{system_intructions}

CONTEXT (authoritative):
{context}

CANDIDATE TEXT:
{candidate_text[:8000]}

TASK:
Evaluate the candidate text using the context and the scoring rubric. 
Return ONLY JSON following the schema named "{output_schema_name}".
"""
    return prompt.strip()

def is_retryable_exception(e):
    if hasattr(e, "status_code"):
        return e.status_code in (429, 500, 503)
    if isinstance(e, (ConnectionError, TimeoutError)):
        return True
    return "RESOURCE_EXHAUSTED" in str(e) or "Too Many Requests" in str(e)

# Retry logic for transient model issues
retry_policy = retry(
    reraise=True,
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, min=5, max=60),
    retry=retry_if_exception_type(is_retryable_exception)
)


class LLMAdapter:
    def __init__(self, model: str = LLM_MODEL):
        self.model = model
        self.client = client

    @retry_policy
    def generate_text(self, prompt: str, temperature: float = 0.0) -> str:
        logger.debug("Calling Gemini model %s (temp=%s, tokens=%s)", self.model, temperature)
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=None,
                    response_mime_type="text/plain"
                )
            )

            text = None

            if getattr(response, "text", None):
                text = response.text

            elif hasattr(response, "candidates") and response.candidates:
                first_candidate = response.candidates[0]
                if hasattr(first_candidate, "content") and getattr(first_candidate.content, "parts", None):
                    parts = first_candidate.content.parts
                    if len(parts) > 0:
                        if isinstance(parts[0], dict) and "text" in parts[0]:
                            text = parts[0]["text"]
                        elif hasattr(parts[0], "text"):
                            text = parts[0].text

            if not text:
                print(f"Empty text from model. Response summary: finish_reason={getattr(response.candidates[0], 'finish_reason', 'N/A')}")
                print(f"Full raw response: {response}")
                raise ValueError("Empty response or incomplete model output (MAX_TOKENS or no content).")

            return text.strip()

        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise

    def validate_json(self, text: str, schema: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure the model output is valid JSON according to schema."""
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    data = json.loads(text[start:end+1])
                except Exception as e:
                    raise ValueError(f"Could not parse JSON from LLM output: {e}\nRaw output: {text[:500]}")
            else:
                raise ValueError("No JSON object found in LLM output.")

        jsonschema_validate(instance=data, schema=schema)
        return data

    def call_and_validate(self, prompt: str, schema: Dict[str, Any], temperature: float = 0.0, repair_attempts: int = 2) -> Dict[str, Any]:
        last_exception = None
        for attempt in range(1 + repair_attempts):
            raw = self.generate_text(prompt, temperature=temperature)
            logger.debug("LLM raw output (truncated): %s", raw[:800])

            try:
                parsed = self.validate_json(raw, schema)
                return parsed
            except (ValidationError, ValueError) as e:
                last_exception = e
                logger.warning("LLM output validation failed (attempt %d): %s", attempt + 1, e)
                if attempt < repair_attempts:
                    prompt = f"""
The previous response did not follow the JSON schema. 
Please return ONLY valid JSON that follows this schema exactly.

Schema:
{json.dumps(schema)}

Previous output:
{raw[:2000]}

Return JSON only.
"""
                    time.sleep(0.5 * (attempt + 1))
                    continue
                else:
                    break
        raise last_exception or RuntimeError("Unknown LLM output validation error")

    def evaluate_cv(self, context: str, cv_text: str) -> Dict[str, Any]:
        system_instructions = "You are an objective, conservative hiring assistant. Use the context. Output JSON only."
        prompt = construct_system_user_prompts(system_instructions, context, cv_text, "cv_eval")
        return self.call_and_validate(prompt, CV_EVAL_SCHEMA, temperature=0.0, max_output_tokens=512)

    def evaluate_project(self, context: str, project_text: str) -> Dict[str, Any]:
        system_instructions = "You are an objective, conservative hiring assistant. Use the context. Output JSON only."
        prompt = construct_system_user_prompts(system_instructions, context, project_text, "project_eval")
        return self.call_and_validate(prompt, PROJECT_EVAL_SCHEMA, temperature=0.0, max_output_tokens=1200)


llm_adapter = LLMAdapter()
