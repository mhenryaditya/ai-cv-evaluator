import os
import uuid
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from ..config import settings
from ..db import AsyncSession, AsyncSessionLocal
from ..models import File as FileModel
from sqlalchemy.ext.asyncio import AsyncSession as SAS
from sqlalchemy import insert
from dotenv import load_dotenv

load_dotenv()

router = APIRouter()

@router.post('/upload')
async def upload_files(cv: UploadFile = File(...), project_report: UploadFile = File(...)):
    if cv.content_type != 'application/pdf' or project_report.content_type != 'application/pdf':
        raise HTTPException(status_code=400, detail='cv and project report must be a PDF file')
    
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    async def save(upload: UploadFile):
        content = await upload.read()
        size = len(content)
        max_size = int(os.environ.get("MAX_UPLOAD_SIZE", str(10 * 1024 * 1024)))
        if size > max_size:
            raise HTTPException(status_code=400, detail="cv and project report size must be lower than 10 MB")
        uid = uuid.uuid4().hex
        filename = uid + '_' + upload.filename
        path = os.path.join(settings.UPLOAD_DIR, filename)
        with open(path, 'wb') as f:
            f.write(content)
        return uid, upload.filename, path, size

    cv_uid, cv_filename, cv_path, cv_size = await save(cv)
    proj_uid, proj_filename, proj_path, proj_size = await save(project_report)

    async with AsyncSessionLocal() as session:
        session.add(FileModel(id=cv_uid, filename=cv.filename, content_type=cv.content_type, path=cv_path, size_bytes=cv_size))
        session.add(FileModel(id=proj_uid, filename=project_report.filename, content_type=project_report.content_type, path=proj_path, size_bytes=proj_size))
        await session.commit()
    
    return JSONResponse({'cv_id':cv_uid, 'project_id': proj_uid, 'status': 'uploaded'}) 