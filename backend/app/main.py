from contextlib import asynccontextmanager
import os
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .database import init_db
from . import auth, engine, rag, store


@asynccontextmanager
async def lifespan(app):
    init_db()
    auth.ensure_default_admin()
    rag.get_index()
    yield


_extra_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
]

app = FastAPI(title="HCL LearnPath AI", version="2.2", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://pathmind-ai-8g9k.onrender.com",
        *_extra_origins,
    ],
    allow_origin_regex=r"https://.*\.(vercel\.app|onrender\.com)",
    allow_methods=["*"],
    allow_headers=["*"],
)


class SignupBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=180)
    password: str = Field(min_length=6, max_length=128)
    admin_invite_code: str = ""


class LoginBody(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class GoogleAuthBody(BaseModel):
    credential: str = Field(min_length=10)


class RoleUpdate(BaseModel):
    role: str = Field(pattern="^(learner|admin)$")


class Onboard(BaseModel):
    message: str = Field(min_length=3)


class Learner(BaseModel):
    name: str = "Learner"
    background: str = ""
    goal: str = Field(min_length=3)
    target_role: str | None = None
    experience: str = "Beginner"
    interests: list[str] = []
    preferences: dict = {}
    weekly_hours: int = Field(default=8, ge=1, le=80)
    timeline: str = "6 months"
    proficiencies: dict[str, float] = {}


class Answers(BaseModel):
    answers: dict = {}
    question_ids: list[str] | None = None


class Completion(BaseModel):
    hours: float = Field(default=0, ge=0)


class Feedback(BaseModel):
    difficulty: str = Field(
        pattern="^(Easy|Too Easy|Difficult|Too Difficult|Already Known|Need More Practice)$"
    )
    usefulness: str = Field(pattern="^(Helpful|Not Helpful)$")
    note: str = Field(default="", max_length=500)


class Chat(BaseModel):
    message: str = Field(min_length=1)


class RagQuery(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=15)
    doc_type: str | None = None
    skill: str | None = None


class RoleSwitch(BaseModel):
    target_role: str = Field(min_length=2)


class ChatbotTurn(BaseModel):
    message: str = Field(default="")
    mode: str = Field(default="qa", pattern="^(qa|practice)$")
    skill: str | None = None
    action: str | None = None


def safe(fn):
    try:
        return fn()
    except HTTPException:
        raise
    except KeyError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(500, "The learner state could not be updated. Please try again.")


@app.get("/api/health")
def health():
    gid = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    gem_key = os.getenv("GEMINI_API_KEY", "").strip()
    gem_model = (os.getenv("GEMINI_MODEL") or "gemini-3.8-flash").strip()
    return {
        "status": "healthy",
        "engine": "deterministic + hybrid RAG + optional AI",
        "database": store.db_backend_name(),
        "google_signin_configured": bool(gid),
        "google_client_id": gid,
        "gemini_configured": bool(gem_key),
        "gemini_model": gem_model,
        "rag_chunks": len(rag.get_index().chunks),
    }


@app.post("/api/auth/signup")
def api_signup(body: SignupBody):
    auth.ensure_default_admin()
    return safe(lambda: auth.signup(body.name, body.email, body.password, body.admin_invite_code))


@app.post("/api/auth/login")
def api_login(body: LoginBody):
    auth.ensure_default_admin()
    def work():
        res = auth.login(body.email, body.password)
        lid = res["user"].get("learner_id")
        res["state"] = engine.state(lid) if lid else None
        return res
    return safe(work)


@app.post("/api/auth/google")
def api_google_login(body: GoogleAuthBody):
    auth.ensure_default_admin()
    def work():
        res = auth.google_login(body.credential)
        lid = res["user"].get("learner_id")
        res["state"] = engine.state(lid) if lid else None
        return res
    return safe(work)


@app.get("/api/auth/me")
def api_me(user: dict = Depends(auth.require_user)):
    lid = user.get("learner_id")
    learner_state = safe(lambda: engine.state(lid)) if lid else None
    return {"user": user, "state": learner_state}


@app.post("/api/auth/logout")
def api_logout(authorization: str | None = Header(default=None)):
    token = auth._extract_bearer(authorization)
    if token:
        auth.revoke_session(token)
    return {"status": "logged_out"}


@app.get("/api/catalog")
def get_catalog():
    return engine.catalog_overview()


@app.post("/api/rag/search")
def search_rag_global(body: RagQuery):
    return {
        "query": body.query,
        "results": rag.retrieve(
            body.query,
            top_k=body.top_k,
            skill_filter=body.skill,
            doc_type=body.doc_type,
        ),
    }


@app.post("/api/onboarding/parse")
def parse(body: Onboard):
    return engine.profile_from_text(body.message)


@app.post("/api/learners")
def create(body: Learner, user: dict | None = Depends(auth.optional_user)):
    def work():
        payload = body.model_dump()
        if user and (not payload.get("name") or payload["name"] == "Learner"):
            payload["name"] = user["name"]
        learner_id = engine.create_learner(payload)
        updated_user = auth.link_learner_to_user(user["id"], learner_id) if user else None
        return {"learner_id": learner_id, "state": engine.state(learner_id), "user": updated_user}

    return safe(work)


@app.get("/api/learners/{learner_id}")
def get(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: engine.state(learner_id))


@app.put("/api/learners/{learner_id}")
def update(learner_id: int, body: Learner, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: engine.update_learner_profile(learner_id, body.model_dump()))


@app.post("/api/learners/{learner_id}/role")
def switch_role(learner_id: int, body: RoleSwitch, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: engine.switch_role(learner_id, body.target_role))


@app.post("/api/learners/{learner_id}/roadmap/regenerate")
def replan(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: (engine.regenerate(learner_id), engine.state(learner_id))[1])


@app.get("/api/learners/{learner_id}/roadmap/items/{item_id}/assessment")
def questions(learner_id: int, item_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    s = safe(lambda: engine.state(learner_id))
    item = next((x for x in s["roadmap"] if x["id"] == item_id), None)
    if not item:
        raise HTTPException(404, "Roadmap item not found")
    attempts = engine.assessment_attempt_count(learner_id, item_id)
    return {
        "skill": item["skill"],
        "attempt": attempts + 1,
        "passing_score": 70,
        "mastery_score": 80,
        "questions": engine.assessment_questions(item["skill"], attempt_num=attempts),
    }


@app.post("/api/learners/{learner_id}/roadmap/items/{item_id}/assessment")
def assess(learner_id: int, item_id: int, body: Answers, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: engine.submit_assessment(learner_id, item_id, body.answers, body.question_ids))


@app.get("/api/learners/{learner_id}/roadmap/assessment")
def roadmap_assess_questions(
    learner_id: int,
    limit: int = 25,
    skill: str = "All",
    difficulty: str = "All",
    user: dict | None = Depends(auth.optional_user),
):
    auth.check_learner_access(user, learner_id)
    capped = max(1, min(100, limit))
    return safe(
        lambda: engine.roadmap_assessment_questions(
            learner_id, limit=capped, skill_filter=skill, difficulty_filter=difficulty
        )
    )


@app.post("/api/learners/{learner_id}/roadmap/assessment")
def roadmap_assess_submit(learner_id: int, body: Answers, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: engine.submit_roadmap_assessment(learner_id, body.answers, body.question_ids))


@app.post("/api/learners/{learner_id}/roadmap/items/{item_id}/complete")
def complete(learner_id: int, item_id: int, body: Completion, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: (engine.complete_item(learner_id, item_id, body.hours), engine.state(learner_id))[1])


@app.post("/api/learners/{learner_id}/roadmap/items/{item_id}/feedback")
def feedback(learner_id: int, item_id: int, body: Feedback, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(
        lambda: (
            engine.save_feedback(learner_id, item_id, body.difficulty, body.usefulness, body.note),
            engine.state(learner_id),
        )[1]
    )


@app.post("/api/learners/{learner_id}/tutor")
def chat(learner_id: int, body: Chat, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)

    def work():
        res = engine.tutor_with_rag(learner_id, body.message)
        return {
            "response": res["answer"],
            "sources": res["sources"],
            "mode": res["mode"],
            "retrieved_count": res["retrieved_count"],
        }

    return safe(work)


@app.post("/api/learners/{learner_id}/rag/search")
def learner_rag_search(learner_id: int, body: RagQuery, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)

    def work():
        s = engine.state(learner_id)
        boost = {g["skill"] for g in s["gaps"][:5] if g["gap"] > 0}
        return {
            "query": body.query,
            "results": rag.retrieve(
                body.query,
                top_k=body.top_k,
                skill_filter=body.skill,
                doc_type=body.doc_type,
                boost_skills=boost,
            ),
        }

    return safe(work)


@app.post("/api/learners/{learner_id}/ai/study-plan")
def study_plan(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: engine.generate_study_plan(learner_id))


@app.get("/api/learners/{learner_id}/youtube")
def youtube_courses(learner_id: int, q: str = "", limit: int = 8, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: {"youtube_courses": engine.youtube_recommendations(learner_id, limit=limit, query=q)})


@app.get("/api/learners/{learner_id}/assessment-videos")
def assessment_videos(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: {"videos": engine.state(learner_id)["assessment_videos"]})


@app.get("/api/learners/{learner_id}/certificates")
def learner_certificates(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: {"certificates": engine.list_certificates(learner_id)})


@app.get("/api/learners/{learner_id}/chatbot")
def get_chatbot(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: {"messages": engine.chat_history(learner_id)})


@app.post("/api/learners/{learner_id}/chatbot")
def post_chatbot(learner_id: int, body: ChatbotTurn, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(
        lambda: engine.chatbot_turn(
            learner_id,
            message=body.message,
            mode=body.mode,
            skill=body.skill,
            action=body.action,
        )
    )


@app.delete("/api/learners/{learner_id}/chatbot")
def delete_chatbot(learner_id: int, user: dict | None = Depends(auth.optional_user)):
    auth.check_learner_access(user, learner_id)
    return safe(lambda: {"messages": engine.clear_chat(learner_id)})


# ---------------- ADMIN APIs (Admin Role Required) ----------------

@app.get("/api/admin/overview")
def admin_overview(admin: dict = Depends(auth.require_admin)):
    return safe(lambda: engine.admin_overview())


@app.get("/api/admin/users")
def admin_users(admin: dict = Depends(auth.require_admin)):
    return safe(lambda: {"users": engine.admin_list_users()})


@app.patch("/api/admin/users/{user_id}/role")
def admin_user_role(user_id: int, body: RoleUpdate, admin: dict = Depends(auth.require_admin)):
    return safe(lambda: engine.admin_update_user_role(user_id, body.role, admin["id"]))


@app.get("/api/admin/learners")
def admin_learners(admin: dict = Depends(auth.require_admin)):
    return safe(lambda: {"learners": engine.admin_list_learners()})


@app.get("/api/admin/learners/{learner_id}")
def admin_learner_detail(learner_id: int, admin: dict = Depends(auth.require_admin)):
    return safe(lambda: engine.state(learner_id))


@app.delete("/api/admin/learners/{learner_id}")
def admin_learner_delete(learner_id: int, admin: dict = Depends(auth.require_admin)):
    return safe(lambda: engine.admin_delete_learner(learner_id))


@app.get("/api/admin/assessments")
def admin_assessments(limit: int = 50, admin: dict = Depends(auth.require_admin)):
    return safe(lambda: {"assessments": engine.admin_list_assessments(limit=min(200, max(1, limit)))})


@app.get("/api/admin/certificates")
def admin_certificates(limit: int = 50, admin: dict = Depends(auth.require_admin)):
    return safe(lambda: {"certificates": engine.admin_list_certificates(limit=min(200, max(1, limit)))})


@app.get("/api/admin/events")
def admin_events(limit: int = 50, admin: dict = Depends(auth.require_admin)):
    return safe(lambda: {"events": engine.admin_list_events(limit=min(200, max(1, limit)))})
