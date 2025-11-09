from fastapi import APIRouter, HTTPException
from ..db import AsyncSessionLocal
from ..models import Job

router = APIRouter()

@router.get('/result/{job_id}')
async def get_result(job_id: str):
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            raise HTTPException(404, 'job not found')
        return {'id': job.id, 'status': job.status, 'result': job.result}