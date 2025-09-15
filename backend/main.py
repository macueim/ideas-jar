from fastapi import FastAPI, HTTPException, Depends, Query, status, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, Enum, LargeBinary, func, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.sql import text
from sqlalchemy.dialects.postgresql import BYTEA
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import enum
import os
import logging
import json
import random
import requests
from io import BytesIO
import base64
import speech_recognition as sr

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ideas.db")
logger.info(f"Using database: {DATABASE_URL}")

# Speech recognition API key (if using a cloud service)
SPEECH_API_KEY = os.getenv("SPEECH_API_KEY", "")

# Database setup
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Define Enum for priority
class PriorityEnum(enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"

# Define database models
class IdeaDB(Base):
    __tablename__ = "ideas"

    id = Column(Integer, primary_key=True, index=True)
    content = Column(String, nullable=False)
    is_voice = Column(Boolean, default=False)
    priority = Column(
        Enum(PriorityEnum),
        default=PriorityEnum.medium,
    )
    improved_text = Column(String, nullable=True)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
    # New fields for voice functionality
    voice_data = Column(LargeBinary, nullable=True)
    voice_duration = Column(Integer, nullable=True)
    transcription_source = Column(String(50), nullable=True)

# Create database tables
try:
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables created successfully")
except Exception as e:
    logger.error(f"Error creating database tables: {e}")

# Pydantic models for API
class IdeaCreate(BaseModel):
    content: str
    is_voice: bool = False
    priority: PriorityEnum = PriorityEnum.medium
    voice_data: Optional[str] = None  # Base64 encoded audio data
    voice_duration: Optional[int] = None
    transcription_source: Optional[str] = None

class IdeaUpdate(BaseModel):
    content: Optional[str] = None
    is_voice: Optional[bool] = None
    priority: Optional[PriorityEnum] = None
    voice_data: Optional[str] = None
    voice_duration: Optional[int] = None
    transcription_source: Optional[str] = None

class IdeaResponse(BaseModel):
    id: int
    content: str
    is_voice: bool
    priority: PriorityEnum
    improved_text: Optional[str]
    voice_duration: Optional[int]
    transcription_source: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class VoiceUploadResponse(BaseModel):
    success: bool
    content: str
    voice_duration: Optional[int] = None
    message: str

# Initialize FastAPI app
app = FastAPI(
    title="Ideas Jar API",
    description="API for managing ideas with voice input support",
    version="1.0.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dependency to get database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/")
def root():
    return {
        "message": "Welcome to Ideas Jar API",
        "docs": "/docs",
    }

@app.get("/health")
def health_check():
    # Check database connection
    db_status = "healthy"
    db_error = None

    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception as e:
        db_status = "unhealthy"
        db_error = str(e)

    status = "healthy" if db_status == "healthy" else "unhealthy"

    return {
        "status": status,
        "timestamp": datetime.utcnow(),
        "services": {
            "database": {
                "status": db_status,
                "error": db_error,
            }
        }
    }

@app.get("/ideas/search/{query}", response_model=List[IdeaResponse])
def search_ideas(
        query: str,
        db: Session = Depends(get_db),
        limit: int = Query(10, ge=1, le=100),
        skip: int = Query(0, ge=0),
):
    """
    Search for ideas by content.
    Uses PostgreSQL full-text search if available, otherwise falls back to LIKE.
    """
    try:
        # Check if using PostgreSQL (for full-text search)
        if "postgresql" in DATABASE_URL:
            search_query = f"%{query}%"
            ideas = db.query(IdeaDB).filter(
                IdeaDB.content.ilike(search_query)
            ).order_by(IdeaDB.created_at.desc()).offset(skip).limit(limit).all()
        else:
            # SQLite or other database
            search_query = f"%{query}%"
            ideas = db.query(IdeaDB).filter(
                IdeaDB.content.like(search_query)
            ).order_by(IdeaDB.created_at.desc()).offset(skip).limit(limit).all()

        return ideas
    except Exception as e:
        logger.error(f"Error searching ideas: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error searching ideas: {str(e)}",
        )

@app.get("/ideas", response_model=List[IdeaResponse])
def get_ideas(
        db: Session = Depends(get_db),
        skip: int = Query(0, ge=0),
        limit: int = Query(10, ge=1, le=100),
        priority: Optional[PriorityEnum] = None,
        is_voice: Optional[bool] = None,
):
    """
    Get all ideas with optional filtering by priority and voice input type.
    """
    try:
        query = db.query(IdeaDB)

        # Apply filters if provided
        if priority:
            query = query.filter(IdeaDB.priority == priority)

        if is_voice is not None:
            query = query.filter(IdeaDB.is_voice == is_voice)

        # Execute query with pagination
        ideas = query.order_by(IdeaDB.created_at.desc()).offset(skip).limit(limit).all()

        return ideas
    except Exception as e:
        logger.error(f"Error retrieving ideas: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error retrieving ideas: {str(e)}",
        )

@app.get("/ideas/{idea_id}", response_model=IdeaResponse)
def get_idea(idea_id: int, db: Session = Depends(get_db)):
    """
    Get a specific idea by ID.
    """
    idea = db.query(IdeaDB).filter(IdeaDB.id == idea_id).first()
    if not idea:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Idea with ID {idea_id} not found",
        )
    return idea

@app.post("/ideas/{idea_id}/improve", response_model=IdeaResponse)
def improve_idea(idea_id: int, db: Session = Depends(get_db)):
    """
    Improve an idea using simulated AI processing.
    In a real application, this would call an AI service.
    """
    idea = db.query(IdeaDB).filter(IdeaDB.id == idea_id).first()
    if not idea:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Idea with ID {idea_id} not found",
        )

    # Simulated AI improvement (in production, you would call an actual AI service)
    improvements = [
        f"Enhanced version: {idea.content} with additional context and details.",
        f"Refined concept: {idea.content} with improved clarity and structure.",
        f"Expanded idea: {idea.content} with practical implementation steps.",
    ]

    idea.improved_text = random.choice(improvements)
    db.commit()

    return idea

@app.post("/transcribe-voice", response_model=VoiceUploadResponse)
async def transcribe_voice(
        file: UploadFile = File(...),
        db: Session = Depends(get_db)
):
    """
    Transcribe voice recording to text using speech recognition.
    """
    try:
        # Read audio file
        contents = await file.read()
        audio_data = BytesIO(contents)

        # Determine audio file format (from file extension or content type)
        file_extension = file.filename.split('.')[-1].lower()

        # Use speech recognition to transcribe
        recognizer = sr.Recognizer()

        if file_extension in ['wav', 'wave']:
            with sr.AudioFile(audio_data) as source:
                audio = recognizer.record(source)
                # Calculate duration in seconds (approximate)
                duration = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)

                # Use Google's speech recognition
                text = recognizer.recognize_google(audio)

                return VoiceUploadResponse(
                    success=True,
                    content=text,
                    voice_duration=int(duration),
                    message="Voice transcribed successfully"
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported audio format: {file_extension}. Please use WAV format."
            )

    except sr.UnknownValueError:
        return VoiceUploadResponse(
            success=False,
            content="",
            message="Speech recognition could not understand audio"
        )
    except sr.RequestError as e:
        logger.error(f"Speech recognition service error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Speech recognition service unavailable: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Error processing voice recording: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing voice recording: {str(e)}"
        )

@app.post("/ideas", response_model=IdeaResponse, status_code=status.HTTP_201_CREATED)
def create_idea(idea: IdeaCreate, db: Session = Depends(get_db)):
    """
    Create a new idea.
    """
    if not idea.content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idea content cannot be empty",
        )

    # Process voice data if provided
    voice_data_binary = None
    if idea.voice_data:
        try:
            # Convert base64 to binary
            voice_data_binary = base64.b64decode(idea.voice_data)
        except Exception as e:
            logger.error(f"Error decoding voice data: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid voice data format"
            )

    # Create new idea
    db_idea = IdeaDB(
        content=idea.content,
        is_voice=idea.is_voice,
        priority=idea.priority,
        voice_data=voice_data_binary,
        voice_duration=idea.voice_duration,
        transcription_source=idea.transcription_source
    )

    db.add(db_idea)
    db.commit()
    db.refresh(db_idea)

    return db_idea

@app.put("/ideas/{idea_id}", response_model=IdeaResponse)
def update_idea(idea_id: int, idea: IdeaUpdate, db: Session = Depends(get_db)):
    """
    Update an existing idea.
    """
    db_idea = db.query(IdeaDB).filter(IdeaDB.id == idea_id).first()
    if not db_idea:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Idea with ID {idea_id} not found",
        )

    # Update fields if provided
    update_data = idea.dict(exclude_unset=True)

    # Handle voice data separately
    if "voice_data" in update_data and update_data["voice_data"]:
        try:
            # Convert base64 to binary
            update_data["voice_data"] = base64.b64decode(update_data["voice_data"])
        except Exception as e:
            logger.error(f"Error decoding voice data: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid voice data format"
            )

    # Update the idea object
    for key, value in update_data.items():
        setattr(db_idea, key, value)

    db.commit()
    db.refresh(db_idea)

    return db_idea

@app.delete("/ideas/{idea_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_idea(idea_id: int, db: Session = Depends(get_db)):
    """
    Delete an idea.
    """
    db_idea = db.query(IdeaDB).filter(IdeaDB.id == idea_id).first()
    if not db_idea:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Idea with ID {idea_id} not found",
        )

    db.delete(db_idea)
    db.commit()

    return None

@app.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """
    Get statistics about the ideas.
    """
    try:
        # Get total ideas count
        total_ideas = db.query(func.count(IdeaDB.id)).scalar()

        # Get count by priority
        priority_counts = db.query(
            IdeaDB.priority,
            func.count(IdeaDB.id)
        ).group_by(IdeaDB.priority).all()

        priority_stats = {
            str(priority.name): count
            for priority, count in priority_counts
        }

        # Get count by input type (voice vs text)
        voice_count = db.query(func.count(IdeaDB.id)).filter(IdeaDB.is_voice == True).scalar()
        text_count = db.query(func.count(IdeaDB.id)).filter(IdeaDB.is_voice == False).scalar()

        # Get count by creation date (last 7 days)
        today = datetime.utcnow().date()
        date_counts = []

        for i in range(6, -1, -1):
            date = today - timedelta(days=i)
            next_date = date + timedelta(days=1)

            # Convert dates to datetime for comparison
            start_datetime = datetime.combine(date, datetime.min.time())
            end_datetime = datetime.combine(next_date, datetime.min.time())

            count = db.query(func.count(IdeaDB.id)).filter(
                IdeaDB.created_at >= start_datetime,
                IdeaDB.created_at < end_datetime
            ).scalar()

            date_counts.append({
                "date": date.strftime("%Y-%m-%d"),
                "count": count
            })

        # Get most recent ideas
        recent_ideas = db.query(IdeaDB).order_by(
            IdeaDB.created_at.desc()
        ).limit(5).all()

        recent_ideas_data = [
            {
                "id": idea.id,
                "content": idea.content,
                "is_voice": idea.is_voice,
                "priority": str(idea.priority.name),
                "created_at": idea.created_at
            }
            for idea in recent_ideas
        ]

        # Return all statistics
        return {
            "total_ideas": total_ideas,
            "by_priority": priority_stats,
            "by_input_type": {
                "voice": voice_count,
                "text": text_count
            },
            "by_date": date_counts,
            "recent_ideas": recent_ideas_data
        }

    except Exception as e:
        logger.error(f"Error generating stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating stats: {str(e)}",
        )

# Start.
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)