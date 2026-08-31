from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .database import init_db
from . import engine

@asynccontextmanager
async def lifespan(app): init_db(); yield
app=FastAPI(title="HCL LearnPath AI",version="2.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173","https://pathmind-ai-8g9k.onrender.com"],allow_methods=["*"],allow_headers=["*"])
class Onboard(BaseModel): message:str=Field(min_length=3)
class Learner(BaseModel): name:str="Learner"; background:str=""; goal:str=Field(min_length=3); target_role:str|None=None; experience:str="Beginner"; interests:list[str]=[]; preferences:dict={}; weekly_hours:int=Field(default=8,ge=1,le=80); timeline:str="6 months"; proficiencies:dict[str,float]={}
class Answers(BaseModel): answers:dict={}
class Completion(BaseModel): hours:float=Field(default=0,ge=0)
class Feedback(BaseModel):
    difficulty:str=Field(pattern="^(Easy|Too Easy|Difficult|Too Difficult|Already Known|Need More Practice)$")
    usefulness:str=Field(pattern="^(Helpful|Not Helpful)$")
    note:str=Field(default="",max_length=500)
class Chat(BaseModel): message:str=Field(min_length=1)
def safe(fn):
    try:return fn()
    except KeyError as e: raise HTTPException(404,str(e))
    except ValueError as e: raise HTTPException(400,str(e))
    except Exception: raise HTTPException(500,"The learner state could not be updated. Please try again.")
@app.get("/api/health")
def health(): return {"status":"healthy","engine":"deterministic + optional AI"}
@app.post("/api/onboarding/parse")
def parse(body:Onboard): return engine.profile_from_text(body.message)
@app.post("/api/learners")
def create(body:Learner):
    learner_id=safe(lambda:engine.create_learner(body.model_dump())); return {"learner_id":learner_id,"state":engine.state(learner_id)}
@app.get("/api/learners/{learner_id}")
def get(learner_id:int): return safe(lambda:engine.state(learner_id))
@app.put("/api/learners/{learner_id}")
def update(learner_id:int,body:Learner):
    from .database import connection
    def work():
      conn=connection(); old=conn.execute("SELECT id FROM learners WHERE id=?",(learner_id,)).fetchone()
      if not old: conn.close(); raise KeyError("Learner not found")
      p=body.model_dump(); role=p["target_role"] or engine.role_for(p["goal"]); previous=conn.execute("SELECT target_role FROM learners WHERE id=?",(learner_id,)).fetchone()[0]; conn.execute("UPDATE learners SET name=?,background=?,goal=?,target_role=?,experience=?,interests=?,preferences=?,weekly_hours=?,timeline=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(p["name"],p["background"],p["goal"],role,p["experience"],__import__('json').dumps(p["interests"]),__import__('json').dumps(p["preferences"]),p["weekly_hours"],p["timeline"],learner_id)); engine.seed_proficiencies(conn,learner_id,{**p,"target_role":role},reset=previous!=role); engine.event(conn,learner_id,"GOAL_CHANGED",f"Goal updated from {previous} to {role}; recommendations and roadmap were regenerated."); conn.commit(); conn.close(); engine.regenerate(learner_id); return engine.state(learner_id)
    return safe(work)
@app.post("/api/learners/{learner_id}/roadmap/regenerate")
def replan(learner_id:int): return safe(lambda:(engine.regenerate(learner_id),engine.state(learner_id))[1])
@app.get("/api/learners/{learner_id}/roadmap/items/{item_id}/assessment")
def questions(learner_id:int,item_id:int):
    s=safe(lambda:engine.state(learner_id)); item=next((x for x in s["roadmap"] if x["id"]==item_id),None)
    if not item: raise HTTPException(404,"Roadmap item not found")
    return {"skill":item["skill"],"questions":engine.assessment_questions(item["skill"])}
@app.post("/api/learners/{learner_id}/roadmap/items/{item_id}/assessment")
def assess(learner_id:int,item_id:int,body:Answers): return safe(lambda:engine.submit_assessment(learner_id,item_id,body.answers))
@app.post("/api/learners/{learner_id}/roadmap/items/{item_id}/complete")
def complete(learner_id:int,item_id:int,body:Completion): return safe(lambda:(engine.complete_item(learner_id,item_id,body.hours),engine.state(learner_id))[1])
@app.post("/api/learners/{learner_id}/roadmap/items/{item_id}/feedback")
def feedback(learner_id:int,item_id:int,body:Feedback): return safe(lambda:(engine.save_feedback(learner_id,item_id,body.difficulty,body.usefulness,body.note),engine.state(learner_id))[1])
@app.post("/api/learners/{learner_id}/tutor")
def chat(learner_id:int,body:Chat): return safe(lambda:{"response":engine.tutor(learner_id,body.message)})
