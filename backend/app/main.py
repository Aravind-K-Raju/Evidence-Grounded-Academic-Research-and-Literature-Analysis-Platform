import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.dashboard import router as dashboard_router
from app.api.search import router as search_router
from app.api.papers import router as papers_router
from app.api.auth import router as auth_router
from app.database.connection import engine, Base
import app.models  # Register models for metadata

# Load environment
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="Research Paper Discovery API",
    description="Backend service providing keyword retrieval, paper discovery, and metadata querying.",
    version="0.1.0",
    lifespan=lifespan
)

# CORS configuration for Flutter client (web, desktop, and mobile)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(dashboard_router)
app.include_router(search_router)
app.include_router(papers_router)
app.include_router(auth_router)

@app.get("/", tags=["Health"])
def root():
    return {
        "status": "online",
        "service": "Research Paper Discovery System API",
        "version": "0.1.0"
    }

@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "healthy"}
