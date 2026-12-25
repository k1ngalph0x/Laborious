from sqlalchemy import text
from sqlalchemy.orm import Session
from app.db import get_db, init_db
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="Laboroios", lifespan=lifespan)

@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status":"healthy", "database":"connected"}
    except Exception as exc:
        raise HTTPException(
            status_code=503, 
            detail=f"Database unavailable: {exc}"\
        )

