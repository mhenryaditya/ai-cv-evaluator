# app/tasks.py
import os
import asyncio
import time
import logging
import json
from celery import Celery
from celery.utils.log import get_task_logger
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type
from jsonschema import validate as jsonschema_validate
from sqlalchemy.exc import SQLAlchemyError
from .config import settings
from .db import AsyncSessionLocal
from .models import Job, File
from .services.pdf_parser import extract_text_from_pdf
from .services.rag_service import retrieve
from .services.llm_adapter import llm_adapter, CV_EVAL_SCHEMA, PROJECT_EVAL_SCHEMA, OVERALL_SCHEMA
from datetime import datetime
import nest_asyncio
import re
nest_asyncio.apply()

logger = get_task_logger(__name__)
logger.setLevel(logging.INFO)

celery = Celery('cv_evaluator', broker=settings.REDIS_BROKER_URL, backend=settings.REDIS_BACKEND_URL)
celery.conf.task_routes = {'app.tasks.evaluate_job': {'queue': 'default'}}

llm_retry = retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception_type(Exception)
)

def parse_and_validate_json(raw_text: str, schema: dict):
    import re
    try:
        payload = json.loads(raw_text)
    except Exception:
        start = raw_text.find('{')
        end = raw_text.rfind('}')
        if start != -1 and end != -1 and end > start:
            payload = json.loads(raw_text[start:end + 1])
        else:
            raise ValueError("No JSON object found in LLM output")
    jsonschema_validate(instance=payload, schema=schema)
    return payload


def heuristic_cv_score(cv_text: str):
    keywords = {
        'technical_skills': ['python', 'fastapi', 'sql', 'mysql', 'redis', 'docker', 'kubernetes', 'celery'],
        'achievements': ['published', 'open-source', 'award', 'patent', 'certificate', 'certification'],
    }
    txt = cv_text.lower()
    tech_hits = sum(txt.count(k) for k in keywords['technical_skills'])
    tech_score = min(5, 1 + tech_hits // 2)

    import re
    years = 0
    m = re.search(r'(\d+)\s+years?', txt)
    if m:
        years = int(m.group(1))
    if years >= 8:
        exp_score = 5
    elif years >= 5:
        exp_score = 4
    elif years >= 3:
        exp_score = 3
    elif years >= 1:
        exp_score = 2
    else:
        exp_score = 1

    achievements_score = min(5, 1 + sum(txt.count(k) for k in keywords['achievements']))
    cultural_fit = 3
    feedback = "Fallback heuristics used: keyword & years heuristics applied."
    return {
        "technical_skills": tech_score,
        "experience_level": exp_score,
        "achievements": achievements_score,
        "cultural_fit": cultural_fit,
        "cv_feedback": feedback
    }


def heuristic_project_score(proj_text: str):
    txt = proj_text.lower()
    correctness = 3 if len(txt) > 100 else 2
    code_quality = 3 if 'clean' in txt or 'modular' in txt or 'test' in txt else 2
    resilience = 2 if 'retry' in txt or 'backoff' in txt or 'error' in txt else 2
    documentation = 3 if 'readme' in txt or 'doc' in txt else 2
    creativity = 3 if 'extra' in txt or 'bonus' in txt else 2
    feedback = "Fallback heuristics used for project score."
    return {
        "correctness": correctness,
        "code_quality": code_quality,
        "resilience": resilience,
        "documentation": documentation,
        "creativity": creativity,
        "project_feedback": feedback
    }


def build_prompt_for_cv(context_chunks: list, cv_text: str):
    rubric_guide = """
CV Match Evaluation (1–5 scale per parameter)
- Technical Skills Match
   1 = Irrelevant skills, 2 = Few overlaps, 3 = Partial match, 4 = Strong match, 5 = Excellent match + AI/LLM exposure
- Experience Level
   1 = <1 yr / trivial projects, 2 = 1–2 yrs, 3 =2–3 yrs with mid-scale projects, 4 = 3–4yrs solid track record, 5 = 5+ yrs / highimpact projects
- Relevant Achievements
   1 = No clear achievements, 2 = Minimal improvements, 3 = Some measurable outcomes, 4 = Significant contributions, 5 = Major measurable impact
- Cultural / Collaboration Fit
   1 = Not demonstrated, 2 = Minimal, 3 = Average, 4 = Good, 5 = Excellent and well-demonstrated
"""
    header = (
        "You are an objective hiring assistant. Use the following authoritative context (Job Description + CV Scoring Rubric) "
        "and evaluate the candidate's CV based on the given scoring guide. Return ONLY JSON."
    )
    context = "\n\n---\n\n".join(c['text'] for c in context_chunks) if context_chunks else ""
    prompt = f"{header}\n\nScoring Guide:\n{rubric_guide}\n\nCONTEXT (authoritative):\n{context}\n\nCANDIDATE CV:\n{cv_text[:20000]}\n\nSchema: {CV_EVAL_SCHEMA}"
    return prompt


def build_prompt_for_project(context_chunks: list, proj_text: str):
    rubric_guide = """
Project Deliverable Evaluation (1–5 scale per parameter)
- Correctness
   1 = Not implemented, 2 = Minimal, 3 = Works partially, 4 = Works correctly, 5 = Fully correct + thoughtful
- Code quality
   1 = Poor, 2 = Some structure, 3 = Decent modularity, 4 = Good structure + some tests, 5 = Excellent quality + strong tests
- Resilience & Error Handling
   1 = Missing, 2 = Minimal, 3 = Partial handling, 4 = Solid handling, 5 = Robust, production-ready
- Documentation & Explanation
   1 = Missing, 2 = Minimal, 3 = Adequate, 4 = Clear, 5 = Excellent + insightful
- Creativity
   1 = None, 2 = Very basic, 3 = Useful extras, 4 = Strong enhancements, 5 = Outstanding creativity
"""
    header = (
        "You are an objective technical reviewer. Use the following authoritative context (Case Study Brief + Project Scoring Rubric) "
        "and evaluate the candidate's project report. Return ONLY JSON."
    )
    context = "\n\n---\n\n".join(c['text'] for c in context_chunks) if context_chunks else ""
    prompt = f"{header}\n\nScoring Guide:\n{rubric_guide}\n\nCONTEXT (authoritative):\n{context}\n\nCANDIDATE PROJECT:\n{proj_text[:30000]}\n\nSchema: {PROJECT_EVAL_SCHEMA}"
    return prompt


def build_final_synthesis_prompt(cv_eval: dict, proj_eval: dict, cv_feedback: str, proj_feedback: str):
    header = (
        "Make 3–5 sentence or more for overall_summary which consisted of strengths, gaps, recommendations for the candidate for the CV and project report"
        "Below, stated the CV evaluation, Project evaluation, CV Feedback, and Project Feedback. You should make the overall_summary from those information."
        "Also give the conclusion : Hire, Consider, or Reject."
        "Return ONLY JSON"
    )
    payload = f"CV_EVAL: {cv_eval}\nPROJECT_EVAL: {proj_eval}\nCV_FEEDBACK: {cv_feedback}\nPROJECT_FEEDBACK: {proj_feedback}"
    prompt = f"{header}\n\n{payload}\n\nReturn JSON only."
    return prompt

@llm_retry
def call_llm_with_validation(prompt: str, schema: dict, temperature: float = 0.0, repair_attempts: int = 2):
    raw = llm_adapter.generate_text(prompt=prompt, temperature=temperature)
    try:
        result = parse_and_validate_json(raw, schema)
        return result, raw
    except Exception as e:
        last_raw = raw
        for attempt in range(repair_attempts):
            repair_prompt = (
                "Previous output was invalid JSON. Return ONLY a JSON object conforming exactly to this schema:\n"
                f"{schema}\nPrevious output:\n{last_raw[:2000]}"
            )
            raw = llm_adapter.generate_text(prompt=repair_prompt, temperature=0.0)
            try:
                result = parse_and_validate_json(raw, schema)
                return result, raw
            except Exception:
                time.sleep(0.5 * (attempt + 1))
                continue
        raise RuntimeError(f"LLM failed after {repair_attempts} repair attempts: {e}")


@celery.task(name='app.tasks.evaluate_job', bind=True, acks_late=True)
def evaluate_job(self, job_id: str):
    try:
        loop = None
        try:
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        result = loop.run_until_complete(_evaluate_job_async(job_id))

        return result

    except Exception as e:
        import traceback
        logger.error(f"Celery async task crashed: {e}\n{traceback.format_exc()}")
        raise


async def _evaluate_job_async(job_id: str):
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            logger.error(f"Job not found: {job_id}")
            return {'error': 'job_not_found'}

        job.status = " queued | processing"
        await session.commit()

        cv_file = await session.get(File, job.cv_file_id)
        proj_file = await session.get(File, job.project_file_id)
        if not cv_file or not proj_file:
            job.status = 'failed'
            job.error = 'file metadata missing'
            await session.commit()
            return {'error': 'file_metadata_missing'}

        try:
            cv_text = extract_text_from_pdf(cv_file.path)
        except Exception as e:
            logger.exception(f"CV PDF parse failed: {e}")
            cv_text = ""

        try:
            proj_text = extract_text_from_pdf(proj_file.path)
        except Exception as e:
            logger.exception(f"Project PDF parse failed: {e}")
            proj_text = ""

        try:
            cv_context_chunks = retrieve(cv_text or cv_file.filename, top_k=6)
        except Exception as e:
            logger.warning(f"RAG retrieve failed for CV: {e}")
            cv_context_chunks = []

        try:
            proj_context_chunks = retrieve(proj_text or proj_file.filename, top_k=6)
        except Exception as e:
            logger.warning(f"RAG retrieve failed for Project: {e}")
            proj_context_chunks = []

        try:
            cv_prompt = build_prompt_for_cv(cv_context_chunks, cv_text)
            cv_eval, cv_raw = call_llm_with_validation(cv_prompt, CV_EVAL_SCHEMA, temperature=0.0)
        except Exception as e:
            logger.warning(f"CV LLM evaluation failed, using fallback: {e}")
            cv_eval = heuristic_cv_score(cv_text)
            cv_raw = "heuristic fallback"

        try:
            proj_prompt = build_prompt_for_project(proj_context_chunks, proj_text)
            proj_eval, proj_raw = call_llm_with_validation(proj_prompt, PROJECT_EVAL_SCHEMA, temperature=0.0)
        except Exception as e:
            logger.warning(f"Project LLM evaluation failed, using fallback: {e}")
            proj_eval = heuristic_project_score(proj_text)
            proj_raw = "heuristic fallback"

        overall_eval = {}
        overall_raw = ""
        overall_err = None
        try:
            synth_prompt = build_final_synthesis_prompt(cv_eval, proj_eval, cv_eval.get('cv_feedback', ''), proj_eval.get('project_feedback', ''))
            overall_eval, overall_raw = call_llm_with_validation(synth_prompt, OVERALL_SCHEMA, temperature=0.2)
        except Exception as e:
            logger.warning(f"Synthesis failed: {e}")
            overall_err = f"CV: {cv_eval.get('cv_feedback', '')}. Project: {proj_eval.get('project_feedback', '')}"

        try:
            cv_match_rate = round((
                cv_eval["technical_skills"] * 0.40 +
                cv_eval["experience_level"] * 0.25 +
                cv_eval["achievements"] * 0.20 +
                cv_eval["cultural_fit"] * 0.15
            ) * 0.2, 2)
        except Exception:
            cv_match_rate = None

        try:
            project_score = round(
                proj_eval["correctness"] * 0.30 +
                proj_eval["code_quality"] * 0.25 +
                proj_eval["resilience"] * 0.20 +
                proj_eval["documentation"] * 0.15 +
                proj_eval["creativity"] * 0.10, 2
            )
        except Exception:
            project_score = None

        result = {
            "cv_match_rate": cv_match_rate,
            "cv_breakdown": cv_eval,
            "cv_feedback": cv_eval.get("cv_feedback"),
            "project_score": project_score,
            "project_breakdown": proj_eval,
            "project_feedback": proj_eval.get("project_feedback"),
            "overall_summary": overall_eval.get("overall_summary") or overall_err,
            "raw": {"cv_raw": cv_raw, "proj_raw": proj_raw}
        }

        job.finished_at = datetime.now()
        try:
            job.result = result
            job.status = 'completed'
            await session.commit()
        except SQLAlchemyError as e:
            logger.exception(f"DB commit failed: {e}")
            job.status = 'failed'
            job.error = str(e)
            await session.commit()
            return {'error': 'db_persist_failed'}

        logger.info(f"Job {job_id} completed")
        return {"status": "completed", "result": result}
    
__all__ = ["celery", "evaluate_job"]