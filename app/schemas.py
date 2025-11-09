from pydantic import BaseModel
from typing import Optional, Dict, Any

class UploadResponse(BaseModel):
    cv_id: str
    project_id: str
    status: str = 'uploaded'

class EvaluateRequest(BaseModel):
    job_title: str
    cv_id: str
    project_id: str

class JobStatusResponse(BaseModel):
    id: str
    status: str
    result: Optional[Dict[str, Any]] = None