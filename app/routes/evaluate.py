import uuid
from fastapi import APIRouter, BackgroundTasks, HTTPException
from ..schemas import EvaluateRequest
from ..db import AsyncSessionLocal
from ..models import Job, File
from ..tasks import evaluate_job
from datetime import datetime

router = APIRouter()

@router.post('/evaluate')
async def evaluate(req: EvaluateRequest):
    job_id = uuid.uuid4().hex
    async with AsyncSessionLocal() as session:
        cv_file = await session.get(File, req.cv_id)
        proj_file = await session.get(File, req.project_id)
        if not cv_file or not proj_file:
            raise HTTPException(status_code=400, detail="CV or Project Report not found")
        job = Job(
            id=job_id, 
            cv_file_id=req.cv_id, 
            project_file_id=req.project_id, 
            job_title=req.job_title or "General Job Title", 
            status='queued',
            started_at=datetime.now(),
            attempts=1,
        )
        session.add(job)
        await session.commit()
    evaluate_job.delay(job_id)
    return {
        "id": job_id,
        "status": "queued"
    }