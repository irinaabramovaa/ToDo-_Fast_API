import os
import uvicorn
from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from sqlalchemy import String, Boolean, Column, select, delete
from pydantic import BaseModel
from typing import List
import uuid

# PostgreSQL
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./tasks.db")
engine = create_async_engine(DATABASE_URL, echo=True)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
templates = Jinja2Templates(directory="templates")

class Base(DeclarativeBase):
    pass

class TaskDB(Base):
    __tablename__ = "tasks"
    id = Column(String, primary_key=True)
    title = Column(String, index=True)
    completed = Column(Boolean, default=False)

# Создаём таблицы
import asyncio
from sqlalchemy.exc import OperationalError

async def init_db():
    retries = 5
    while retries > 0:
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            print("✅ Tables created successfully")
            break
        except OperationalError:
            retries -= 1
            print("Postgres not ready, retrying in 2s...")
            await asyncio.sleep(2)
    else:
        raise RuntimeError("Cannot connect to Postgres after several retries")

app = FastAPI(title="FastAPI ToDo + PostgreSQL")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Dependency
async def get_db():
    async with async_session() as session:
        yield session

# Pydantic
class Task(BaseModel):
    id: str
    title: str
    completed: bool = False

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(TaskDB))
    tasks = result.scalars().all()
    task_list = [{"id": t.id, "title": t.title, "completed": t.completed} for t in tasks]
    return templates.TemplateResponse(
        request=request,           # Первый: Request
        name="index.html",         # Второй: имя шаблона
        context={"tasks": task_list}  # Третий: контекст (request добавится сам)
    )

@app.post("/task/add")
async def add_task(title: str = Form(...), db: AsyncSession = Depends(get_db)):
    task = TaskDB(id=str(uuid.uuid4()), title=title)
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return {"success": True}

@app.post("/task/{task_id}/toggle")
async def toggle_task(task_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(TaskDB).where(TaskDB.id == task_id))
    task = result.scalar_one_or_none()
    if task:
        task.completed = not task.completed
        await db.commit()
        return {"success": True}
    return {"success": False}

@app.post("/task/{task_id}/delete")
async def delete_task(task_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(delete(TaskDB).where(TaskDB.id == task_id))
    await db.commit()
    return {"success": True}

@app.get("/api/tasks")
async def api_tasks(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(TaskDB))
    tasks = result.scalars().all()
    return [{"id": t.id, "title": t.title, "completed": t.completed} for t in tasks]

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
