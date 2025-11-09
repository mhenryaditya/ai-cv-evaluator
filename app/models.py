from sqlalchemy import Column, String, Integer, DateTime, Text, JSON, ForeignKey
from sqlalchemy.sql import func
from .db import Base

class File(Base):
    __tablename__ = 'files'
    id = Column(String(64), primary_key=True)
    filename = Column(String(100))
    content_type = Column(String(100))
    path = Column(String(1024), nullable=False)
    size_bytes = Column(Integer)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    
class Job(Base):
    __tablename__ = 'jobs'
    id = Column(String(64), primary_key=True)
    cv_file_id = Column(String(64), ForeignKey('files.id'), nullable=False)
    project_file_id = Column(String(64), ForeignKey('files.id'), nullable=False)
    job_title = Column(String(255))
    status = Column(String(50), default='queued')
    queued_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    attempts = Column(Integer, default=0)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)