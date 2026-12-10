"""Hybrid deterministic + RAG + optional AI adaptive learning engine."""
import json
import math
import os
import re
from collections import Counter
from urllib import request as urlrequest

import networkx as nx

from .database import catalog
from . import rag, store

SKILLS = catalog("skills.json")
ROLES = catalog("roles.json")
RESOURCES = catalog("resources.json")
PROJECTS = catalog("projects.json")
QUESTIONS_BANK = catalog("questions.json")

QUESTIONS_PER_ROUND = 5
MASTERY_THRESHOLD = 80

ALIASES = {
    "python": "Python Basics",
    "oop": "OOP",
    "fastapi": "FastAPI & Async Python",
    "machine learning": "Machine Learning Basics",
    "ml": "Machine Learning Basics",
    "supervised": "Supervised Learning",
    "unsupervised": "Unsupervised Learning",
    "deep learning": "Deep Learning",
    "neural network": "Neural Networks",
    "nlp": "Natural Language Processing",
    "computer vision": "Computer Vision",
    "llm": "Large Language Models",
    "large language model": "Large Language Models",
    "genai": "Generative AI Foundations",
    "generative ai": "Generative AI Foundations",
    "rag": "Retrieval Augmented Generation",
    "retrieval augmented generation": "Retrieval Augmented Generation",
    "vector database": "Vector Databases",
    "vector db": "Vector Databases",
    "qdrant": "Vector Databases",
    "chroma": "Vector Databases",
    "ai agent": "AI Agents & Tool Use",
    "agents": "AI Agents & Tool Use",
    "prompt engineering": "Prompt Engineering",
    "lora": "Fine-Tuning & LoRA",
    "fine tuning": "Fine-Tuning & LoRA",
    "mlops": "MLOps & Model Serving",
    "numpy": "NumPy",
    "pandas": "Pandas",
    "statistics": "Statistics",
    "sql": "SQL",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "aws": "AWS Basics",
    "linux": "Linux Basics",
    "git": "Git",
    "react": "React",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "html": "HTML",
    "css": "CSS",
    "rest api": "REST APIs",
    "security": "Security Basics",
}

ROLE_REQUIREMENTS = {
    "AI Engineer": [
        "Python Basics",
        "NumPy",
        "Statistics",
        "Machine Learning Basics",
        "Neural Networks",
        "Deep Learning",
        "Natural Language Processing",
        "Prompt Engineering",
        "Large Language Models",
        "Retrieval Augmented Generation",
        "Vector Databases",
        "AI Agents & Tool Use",
        "Linux Basics",
        "Docker",
        "CI/CD",
    ],
    "Machine Learning Engineer": [
        "Python Basics",
        "NumPy",
        "Pandas",
        "Statistics",
        "Machine Learning Basics",
        "Supervised Learning",
        "Model Evaluation",
        "Neural Networks",
        "Deep Learning",
        "PyTorch",
        "Docker",
    ],
    "Data Scientist": [
        "Python Basics",
        "SQL",
        "NumPy",
        "Pandas",
        "Statistics",
        "Data Visualization",
        "Machine Learning Basics",
        "Supervised Learning",
        "Unsupervised Learning",
    ],
}

ROLE_PREREQUISITES = {
    "AI Engineer": {
        "NumPy": ["Python Basics"],
        "Machine Learning Basics": ["Python Basics", "Statistics"],
        "Neural Networks": ["Machine Learning Basics"],
        "Deep Learning": ["Neural Networks"],
        "Natural Language Processing": ["Deep Learning"],
        "Large Language Models": ["Natural Language Processing"],
        "Retrieval Augmented Generation": ["Large Language Models", "Python Basics"],
        "Vector Databases": ["Retrieval Augmented Generation"],
        "AI Agents & Tool Use": ["Large Language Models", "Prompt Engineering"],
        "Docker": ["Linux Basics"],
        "CI/CD": ["Docker"],
    }
}

DIFFICULTY = {"Beginner": 1, "Intermediate": 2, "Advanced": 3}


def event(l, k, m, d=None):
    store.insert_event(l, k, m, d or {})


def role_for(t: str) -> str:
    low = t.lower()
    for r in ROLES:
        if r.lower() in low:
            return r
    if any(x in low for x in ("rag", "retrieval", "vector")):
        return "GenAI & RAG Engineer"
    if any(x in low for x in ("agent", "agentic", "lora", "fine-tun", "finetun")):
        return "LLM & Agentic AI Engineer"
    if "mlops" in low or "model serving" in low:
        return "MLOps Engineer"
    if "data engineer" in low or "etl" in low:
        return "Data Engineer"
    if "data analyst" in low or "power bi" in low or "tableau" in low:
        return "Data Analyst"
    if "data scientist" in low or "data science" in low:
        return "Data Scientist"
    if "machine learning" in low or "ml engineer" in low:
        return "Machine Learning Engineer"
    if any(x in low for x in ("ai", "artificial intelligence", "llm", "genai", "model")):
        return "AI Engineer"
    if "frontend" in low or "react" in low:
        return "Frontend Developer"
    if "backend" in low or "fastapi" in low or "api" in low:
        return "Backend Developer"
    if "cloud" in low or "devops" in low or "kubernetes" in low:
        return "Cloud Engineer"
    if "cyber" in low or "security" in low:
        return "Cybersecurity Analyst"
    if "mobile" in low or "flutter" in low or "react native" in low:
        return "Mobile Developer"
    return "Full Stack Developer"


def profile_from_text(m: str) -> dict:
    lower = m.lower()
    known = list(
        dict.fromkeys(
            s for t, s in ALIASES.items() if re.search(r"\b" + re.escape(t) + r"\b", lower)
        )
    )
    exp = (
        "Advanced"
        if any(x in lower for x in ("advanced", "professional", "years of experience", "senior"))
        else "Intermediate"
        if any(x in lower for x in ("basic", "intermediate", "3rd year", "college", "student", "familiar"))
        else "Beginner"
    )
    h = re.search(r"(\d+)\s*(?:hours?|hrs?)\s*(?:per|a|/)?\s*week", lower)
    months = re.search(r"(\d+)\s*months?", lower)

    interests = []
    if any(x in lower for x in ("rag", "llm", "genai", "agent", "ai")):
        interests.append("Generative AI & RAG")
    if any(x in lower for x in ("ml", "machine learning", "deep learning", "pytorch")):
        interests.append("Machine Learning")
    if any(x in lower for x in ("docker", "kubernetes", "cloud", "mlops")):
        interests.append("Cloud & MLOps")

    proficiencies = {}
    for s in known:
        if s == "Python Basics":
            proficiencies[s] = 75
        elif s == "Machine Learning Basics" and "basic" in lower:
            proficiencies[s] = 45
        else:
            proficiencies[s] = 60 if exp == "Intermediate" else 75 if exp == "Advanced" else 35

    return {
        "name": "Learner",
        "background": "",
        "goal": m.strip(),
        "target_role": role_for(m),
        "experience": exp,
        "interests": interests,
        "preferences": {
            "resource_type": "Mixed",
            "difficulty": "Adaptive",
            "learning_style": "Project Based",
        },
        "weekly_hours": max(1, int(h.group(1))) if h else 8,
        "timeline": f"{months.group(1)} months" if months else "6 months",
        "proficiencies": proficiencies,
    }


def required_skills(role: str) -> list[str]:
    wanted = ROLE_REQUIREMENTS.get(role, ROLES.get(role, ROLES["AI Engineer"])["required_skills"])
    if role in ROLE_PREREQUISITES:
        return wanted
    g = nx.DiGraph()
    g.add_nodes_from(SKILLS)
    for s, d in SKILLS.items():
        g.add_edges_from((p, s) for p in d["prerequisites"] if p in SKILLS)
    nodes = set(wanted)
    for s in wanted:
        if s in g:
            nodes.update(nx.ancestors(g, s))
    ordered = list(nx.topological_sort(g.subgraph(nodes)))
    return ordered


def prerequisites(s: str, r: str) -> list[str]:
    return ROLE_PREREQUISITES.get(r, {}).get(s, SKILLS.get(s, {}).get("prerequisites", []))


def seed_proficiencies(l, p, reset=False):
    if reset:
        store.reset_proficiencies(l)
    for s in required_skills(p["target_role"]):
        supplied = p.get("proficiencies", {})
        existing = store.get_proficiency(l, s)
        level = float(supplied.get(s, existing["current_level"] if existing and s not in supplied else 0))
        diff = SKILLS.get(s, {}).get("difficulty", "Intermediate")
        target = 80 if diff == "Advanced" else 70 if diff == "Intermediate" else 60
        store.upsert_proficiency(
            l, s, min(100, max(0, level)), target, ["self-reported"] if level else []
        )


def create_learner(payload: dict) -> int:
    p = {**profile_from_text(payload.get("goal", "")), **payload}
    if not p.get("goal", "").strip():
        raise ValueError("A learning goal is required.")
    role = p.get("target_role") or role_for(p["goal"])
    p["target_role"] = role
    l = store.create_learner(p)
    seed_proficiencies(l, p)
    event(l, "PROFILE_CREATED", f"Learning path created for {role}.")
    regenerate(l)
    return l


def update_learner_profile(learner_id: int, p: dict) -> dict:
    old = store.get_learner(learner_id)
    if not old:
        raise KeyError("Learner not found")
    role = p.get("target_role") or role_for(p["goal"])
    previous = old["target_role"]
    store.update_learner(learner_id, {**p, "target_role": role})
    seed_proficiencies(learner_id, {**p, "target_role": role}, reset=previous != role)
    event(
        learner_id,
        "GOAL_CHANGED",
        f"Goal updated from {previous} to {role}; recommendations and roadmap were regenerated.",
    )
    regenerate(learner_id)
    return state(learner_id)


def skill_gaps(l: int) -> list[dict]:
    result = store.get_proficiencies(l)
    for r in result:
        r["gap"] = round(max(0, r["required_level"] - r["current_level"]), 1)
        diff = SKILLS.get(r["skill"], {}).get("difficulty", "Intermediate")
        r["priority"] = round(r["gap"] * (1.2 if diff == "Advanced" else 1), 1)
        r["status"] = "Strong" if not r["gap"] else "Needs Improvement" if r["gap"] < 35 else "Major Gap"
    return sorted(result, key=lambda x: x["priority"], reverse=True)


def toks(x: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", x.lower())


CATALOG = [
    {
        **r,
        "skill": s,
        "resource_key": r.get("url") or f"{s}:{r['title']}",
        "text": f"{s} {r['title']} {r['type']} {r['difficulty']} {r.get('provider', '')} {r.get('summary', '')}",
    }
    for s, rs in RESOURCES.items()
    for r in (rs if isinstance(rs, list) else [rs])
]


def bm25(query: str, candidates: list[dict]):
    q = toks(query)
    docs = [toks(x["text"]) for x in candidates]
    n = len(docs)
    avg = sum(map(len, docs)) / max(n, 1)
    df = Counter(t for d in docs for t in set(d))
    out = []
    for x, d in zip(candidates, docs):
        tf = Counter(d)
        score = sum(
            math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            * ((tf[t] * 2) / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / max(avg, 1))))
            for t in q
            if t in tf
        )
        out.append((x, score))
    return sorted(out, key=lambda x: x[1], reverse=True)


def recommendations(l: int, limit: int = 8, record: bool = False) -> list[dict]:
    learner = store.get_learner(l)
    if not learner:
        raise KeyError("Learner not found")
    prefs = learner["preferences"]
    interests = learner["interests"]
    done, poor = store.get_recommendation_flags(l)
    assessment = {}
    for x in store.list_assessments(l):
        if x["skill"] not in assessment:
            assessment[x["skill"]] = x["score"]

    gaps = {x["skill"]: x for x in skill_gaps(l)}
    required = set(required_skills(learner["target_role"]))
    items = [x for x in CATALOG if x["skill"] in required and x["resource_key"] not in done]

    query_str = " ".join([learner["goal"], learner["target_role"], *gaps, *interests, prefs.get("resource_type", "Mixed")])
    rank = bm25(query_str, items)
    b = {x[0]["resource_key"]: x[1] for x in rank}

    # Semantic TF-IDF vector cosine signal from RAG index
    rag_courses = rag.retrieve(query_str, top_k=max(len(items), 20), doc_type="course", boost_skills=set(gaps))
    vec_map = {r.get("url") or f"{r['skill']}:{r['title']}": r["vector_similarity"] for r in rag_courses}
    vec_rank = sorted(((x["resource_key"], vec_map.get(x["resource_key"], 0.0)) for x in items), key=lambda x: x[1], reverse=True)

    gaprank = sorted(((x["resource_key"], gaps[x["skill"]]["priority"]) for x in items), key=lambda x: x[1], reverse=True)
    rrf = Counter()
    for ranking in ([x[0]["resource_key"] for x in rank], [x[0] for x in vec_rank], [x[0] for x in gaprank]):
        for i, key in enumerate(ranking, 1):
            rrf[key] += 1 / (60 + i)

    mb = max(b.values(), default=1) or 1
    mv = max(vec_map.values(), default=1) or 1
    mr = max(rrf.values(), default=1) or 1
    out = []
    for x in items:
        gap = gaps[x["skill"]]
        ready = all(gaps.get(p, {"gap": 100})["gap"] <= 0 for p in prerequisites(x["skill"], learner["target_role"]))
        diff = 100 - abs(
            DIFFICULTY.get(x["difficulty"], 2)
            - (1 if learner["experience"] == "Beginner" else 2 if learner["experience"] == "Intermediate" else 3)
        ) * 30
        time = (
            100
            if x["estimated_hours"] <= max(2, learner["weekly_hours"] * 1.5)
            else max(10, 100 - (x["estimated_hours"] - learner["weekly_hours"] * 1.5) * 8)
        )
        pref = 100 if prefs.get("resource_type", "Mixed").lower() in ("mixed", x["type"].lower()) else 45
        assess = 100 if assessment.get(x["skill"], 100) < 70 else 70
        v_sim = vec_map.get(x["resource_key"], 0.0)
        score = (
            0.24 * min(100, gap["priority"])
            + 0.14 * 100
            + 0.12 * (100 if ready else 20)
            + 0.11 * 100 * b[x["resource_key"]] / mb
            + 0.06 * 100 * v_sim / mv
            + 0.09 * 100 * rrf[x["resource_key"]] / mr
            + 0.08 * diff
            + 0.07 * time
            + 0.05 * pref
            + 0.04 * assess
            - (35 if x["resource_key"] in poor else 0)
        )
        reason = (
            f"Closes {gap['gap']}% {x['skill']} gap; RAG (BM25 + Vector + RRF) matched it to {learner['target_role']}; "
            f"{x['estimated_hours']}h fits your {learner['weekly_hours']}h/week pace."
        )
        out.append(
            {
                "resource": {k: v for k, v in x.items() if k not in ("text", "resource_key")},
                "resource_key": x["resource_key"],
                "score": round(max(0, score), 1),
                "matched_skills": [x["skill"]],
                "gap_addressed": gap["gap"],
                "prerequisite_status": "ready" if ready else "prerequisites first",
                "estimated_time": x["estimated_hours"],
                "difficulty": x["difficulty"],
                "reason": reason,
                "score_breakdown": {
                    "skill_gap": round(0.24 * min(100, gap["priority"]), 1),
                    "bm25": round(0.11 * 100 * b[x["resource_key"]] / mb, 1),
                    "vector_rag": round(0.06 * 100 * v_sim / mv, 1),
                    "rrf": round(0.09 * 100 * rrf[x["resource_key"]] / mr, 1),
                    "time_fit": round(0.07 * time, 1),
                },
            }
        )

    out = sorted(out, key=lambda x: x["score"], reverse=True)[:limit]
    if record:
        for x in out:
            store.insert_recommendation_history(
                l, x["resource_key"], x["resource"]["title"], x["matched_skills"][0], x["score"], x["reason"]
            )
    return out


def choose_resource(s: str, p: dict, g: float, h: int, l: int) -> dict:
    match = next((x["resource"] for x in recommendations(l, 60) if x["matched_skills"] == [s]), None)
    if match:
        return match
    opts = RESOURCES.get(s, [])
    opts = opts if isinstance(opts, list) else [opts]
    return (
        min(opts, key=lambda x: abs(x["estimated_hours"] - max(2, h)))
        if opts
        else {
            "title": f"Guided {s} practice",
            "type": "Practice",
            "url": "",
            "estimated_hours": 3,
            "difficulty": SKILLS.get(s, {}).get("difficulty", "Intermediate"),
        }
    )


def regenerate(l: int, preserve: bool = True):
    learner = store.get_learner(l)
    if not learner:
        raise KeyError("Learner not found")
    prefs = learner["preferences"]
    gap = {x["skill"]: x for x in skill_gaps(l)}
    old = {x["skill"]: x for x in store.get_roadmap_items(l)} if preserve else {}
    roadid = store.ensure_roadmap_for_update(l)

    for s in required_skills(learner["target_role"]):
        info = gap[s]
        prev = old.get(s, {})
        completed = prev.get("status") == "COMPLETED" or info["current_level"] >= info["required_level"]
        r = choose_resource(s, prefs, info["gap"], learner["weekly_hours"], l)
        estimate = round(
            float(r["estimated_hours"])
            * (1.15 if learner["weekly_hours"] <= 5 else 0.9 if learner["weekly_hours"] >= 15 else 1),
            1,
        )
        ps = prerequisites(s, learner["target_role"])
        reason = f"{s} has a {info['gap']}% proficiency gap for your {learner['target_role']} goal" + (
            f" and depends on {', '.join(ps)}." if ps else "."
        )
        store.insert_roadmap_item(
            roadid,
            {
                "skill": s,
                "title": r["title"],
                "kind": r["type"],
                "resource": r,
                "prerequisites": ps,
                "estimated_hours": estimate,
                "status": "COMPLETED" if completed else "LOCKED",
                "progress": 100 if completed else 0,
                "priority": info["priority"],
                "reason": reason,
            },
        )

    refresh_statuses(l)
    event(
        l,
        "ROADMAP_REPLANNED",
        f"Roadmap recalculated for {learner['target_role']} at {learner['weekly_hours']} hours/week.",
    )
    recommendations(l, record=True)


def refresh_statuses(l: int):
    items = store.get_roadmap_items(l)
    completed = {x["skill"] for x in items if x["status"] == "COMPLETED"}
    available = []
    for x in items:
        if x["status"] in ("COMPLETED", "NEEDS_REVIEW"):
            continue
        prereqs = x["prerequisites"] if isinstance(x["prerequisites"], list) else json.loads(x["prerequisites"])
        ready = all(p in completed for p in prereqs)
        store.update_roadmap_item(x["id"], status="AVAILABLE" if ready else "LOCKED")
        if ready:
            available.append(x)
    active = max(available, key=lambda x: (x["is_remedial"], x["priority"]), default=None)
    if active:
        store.update_roadmap_item(active["id"], status="IN_PROGRESS")


def inject_remedial(item: dict, why: str):
    if not store.has_open_remedial(item["roadmap_id"], item["skill"]):
        store.insert_roadmap_item(
            item["roadmap_id"],
            {
                "skill": item["skill"],
                "title": f"Review {item['skill']} fundamentals",
                "kind": "Practice",
                "resource": {
                    "title": f"Targeted {item['skill']} practice",
                    "type": "Practice",
                    "url": "",
                    "estimated_hours": 3,
                    "difficulty": "Beginner",
                },
                "prerequisites": [],
                "estimated_hours": 3,
                "status": "IN_PROGRESS",
                "progress": 0,
                "priority": 999,
                "reason": f"Adaptive revision: {why}",
                "is_remedial": 1,
            },
        )


def next_action(items: list[dict], gaps: list[dict]) -> dict | None:
    x = next(
        (x for x in items if x["status"] == "IN_PROGRESS"),
        next((x for x in items if x["status"] == "AVAILABLE"), None),
    )
    if not x:
        return None
    why = (
        x["reason"]
        if not x["is_remedial"]
        else f"{x['reason']} It is the fastest safe route before dependent milestones unlock."
    )
    proj_list = PROJECTS.get(x["skill"], [])
    return {
        "item_id": x["id"],
        "action": "Review" if x["is_remedial"] else "Learn",
        "title": x["title"],
        "resource": x["resource"],
        "skill": x["skill"],
        "urgency": "High" if x["is_remedial"] else "Medium",
        "estimated_hours": x["estimated_hours"],
        "why": why,
        "why_now": why,
        "expected_impact": f"Reduce the {x['skill']} gap and unlock dependent work when readiness is demonstrated.",
        "project": proj_list[0] if proj_list else None,
    }


def is_youtube_resource(r: dict) -> bool:
    url = (r.get("url") or "").lower()
    return r.get("type", "").lower() == "youtube" or "youtube.com" in url or "youtu.be" in url


def is_video_resource(r: dict) -> bool:
    return is_youtube_resource(r) or r.get("type", "").lower() == "videos"


def youtube_search_url(skill: str) -> str:
    q = re.sub(r"\s+", "+", f"{skill} full course tutorial".strip())
    return f"https://www.youtube.com/results?search_query={q}"


def issue_certificate(
    learner_id: int,
    skill: str,
    course_title: str,
    score: float,
    assessment_type: str = "skill",
) -> dict | None:
    if score < MASTERY_THRESHOLD:
        return None
    learner = store.get_learner(learner_id)
    learner_name = learner["name"] if learner else "Learner"
    slug = re.sub(r"[^A-Z0-9]+", "", skill.upper())[:8] or "COURSE"
    code = f"PM-{learner_id:03d}-{slug}-{int(round(score))}"

    existing = store.get_certificate_by_skill(learner_id, skill)
    cert = store.upsert_certificate(
        learner_id, code, learner_name, skill, course_title, score, assessment_type
    )
    if not existing:
        event(
            learner_id,
            "CERTIFICATE_EARNED",
            f"Earned Mastery Certificate ({code}) for {skill} with {score}%!",
            {"certificate_code": code, "skill": skill, "score": score},
        )
    elif score > existing["score"]:
        event(
            learner_id,
            "CERTIFICATE_EARNED",
            f"Upgraded Mastery Certificate for {skill} ({course_title}) with {score}%!",
            {"certificate_code": code, "skill": skill, "score": score},
        )
    return cert


def list_certificates(learner_id: int) -> list[dict]:
    return store.list_certificates(learner_id)


def assessment_video_recommendations(
    learner_id: int,
    weak_skills: list[str] | None = None,
    weak_topics: list[str] | None = None,
    focus_skill: str | None = None,
    score: float | None = None,
    limit: int = 6,
) -> list[dict]:
    """Recommend targeted YouTube/video courses driven directly by assessment weaknesses."""
    weak_skills = list(dict.fromkeys([s for s in (weak_skills or []) if s]))
    weak_topics = list(dict.fromkeys([t for t in (weak_topics or []) if t]))
    target_skills = weak_skills or ([focus_skill] if focus_skill else [])

    video_items = [x for x in CATALOG if is_video_resource(x)]
    query_terms = " ".join([*target_skills, *weak_topics]) or "Python Machine Learning AI"
    bm = {x[0]["resource_key"]: x[1] for x in bm25(query_terms, video_items)}
    max_bm = max(bm.values(), default=1) or 1

    out = []
    seen_urls = set()

    # 1. Exact matches for weak/tested skills first
    for sk in target_skills:
        skill_videos = [x for x in video_items if x["skill"] == sk]
        for x in skill_videos:
            if x["url"] in seen_urls:
                continue
            seen_urls.add(x["url"])
            topic_note = f" Focus on: {', '.join(weak_topics[:2])}." if weak_topics and sk == focus_skill else ""
            reason = (
                f"Recommended from your {int(round(score))}% {sk} assessment to master weak areas and reach 80%+."
                if score is not None and score < MASTERY_THRESHOLD
                else f"Recommended video deep-dive for {sk}.{topic_note}"
            )
            out.append(
                {
                    "title": x["title"],
                    "skill": x["skill"],
                    "url": x["url"],
                    "provider": x.get("provider", "YouTube"),
                    "difficulty": x["difficulty"],
                    "estimated_hours": x["estimated_hours"],
                    "summary": x.get("summary", ""),
                    "score": round(80 + 20 * (bm.get(x["resource_key"], 0) / max_bm), 1),
                    "reason": f"{reason}{topic_note}".strip(),
                    "target_topics": weak_topics[:3] if sk == focus_skill else [],
                }
            )
            if len(out) >= limit:
                return out

        # If a weak skill has no curated video in resources.json, provide a targeted YouTube study guide link
        if not skill_videos and len(out) < limit:
            topic_q = f"{sk} {weak_topics[0]}" if weak_topics and sk == focus_skill else sk
            search_url = youtube_search_url(topic_q)
            if search_url not in seen_urls:
                seen_urls.add(search_url)
                out.append(
                    {
                        "title": f"Master {sk}: Targeted Video Tutorial",
                        "skill": sk,
                        "url": search_url,
                        "provider": "YouTube Study Playlist",
                        "difficulty": SKILLS.get(sk, {}).get("difficulty", "Intermediate"),
                        "estimated_hours": 3,
                        "summary": f"Curated YouTube search for {topic_q} to reinforce missed assessment concepts.",
                        "score": 78.0,
                        "reason": (
                            f"Recommended from your {int(round(score))}% assessment to master {sk} and qualify for the 80%+ certificate."
                            if score is not None and score < MASTERY_THRESHOLD
                            else f"Targeted video playlist for {sk}."
                        ),
                        "target_topics": weak_topics[:3] if sk == focus_skill else [],
                    }
                )

    # 2. Fill remaining slots with highest BM25 matching videos for weak_topics/target_skills
    ranked_videos = sorted(
        video_items,
        key=lambda x: (1 if x["skill"] in target_skills else 0, bm.get(x["resource_key"], 0)),
        reverse=True,
    )
    for x in ranked_videos:
        if x["url"] in seen_urls:
            continue
        seen_urls.add(x["url"])
        out.append(
            {
                "title": x["title"],
                "skill": x["skill"],
                "url": x["url"],
                "provider": x.get("provider", "YouTube"),
                "difficulty": x["difficulty"],
                "estimated_hours": x["estimated_hours"],
                "summary": x.get("summary", ""),
                "score": round(60 + 25 * (bm.get(x["resource_key"], 0) / max_bm), 1),
                "reason": f"Strengthens {x['skill']} concepts related to your assessment.",
                "target_topics": [],
            }
        )
        if len(out) >= limit:
            break
    return out


def _latest_assessment_videos(learner_id: int, assess: list[dict], events: list[dict], gaps: list[dict]) -> list[dict]:
    if not assess:
        # Before first assessment, suggest top videos for top unmet gap skills
        top_gaps = [g["skill"] for g in gaps if g["gap"] > 0][:3]
        return assessment_video_recommendations(learner_id, weak_skills=top_gaps, limit=4)

    latest = assess[0]
    weak_skills = []
    weak_topics = []
    for ev in events:
        if ev.get("event_type") in ("ASSESSMENT_ADAPTATION", "ASSESSMENT_SUCCESS"):
            try:
                details = json.loads(ev.get("details") or "{}")
                weak_skills.extend(details.get("weak_skills", []))
                weak_topics.extend(details.get("weak_topics", []))
            except Exception:
                pass
            break

    # Also include any skill whose most recent assessment scored < 80%
    seen_skill = {}
    for a in assess:
        sk = a["skill"]
        if sk not in seen_skill:
            seen_skill[sk] = a["score"]
            if a["score"] < MASTERY_THRESHOLD and sk in SKILLS:
                weak_skills.append(sk)

    focus = latest["skill"] if latest["skill"] in SKILLS else (weak_skills[0] if weak_skills else None)
    return assessment_video_recommendations(
        learner_id,
        weak_skills=weak_skills,
        weak_topics=weak_topics,
        focus_skill=focus,
        score=latest["score"],
        limit=6,
    )


def youtube_recommendations(l: int, limit: int = 6, query: str = "") -> list[dict]:
    learner = store.get_learner(l)
    if not learner:
        raise KeyError("Learner not found")

    gaps = {x["skill"]: x for x in skill_gaps(l)}
    required = set(required_skills(learner["target_role"]))
    yt_items = [x for x in CATALOG if is_youtube_resource(x)]

    q_str = query.strip() or f"{learner['goal']} {learner['target_role']} {' '.join(list(gaps)[:5])}"
    bm_ranks = {x[0]["resource_key"]: x[1] for x in bm25(q_str, yt_items)}
    max_bm = max(bm_ranks.values(), default=1) or 1

    scored = []
    for x in yt_items:
        in_role = x["skill"] in required
        gap_info = gaps.get(x["skill"], {"gap": 15, "priority": 15})
        bm = bm_ranks.get(x["resource_key"], 0.0) / max_bm
        exp_diff = 1 if learner["experience"] == "Beginner" else 2 if learner["experience"] == "Intermediate" else 3
        diff_fit = max(0, 100 - abs(DIFFICULTY.get(x["difficulty"], 2) - exp_diff) * 25)
        score = (
            (35 if in_role else 5)
            + 0.30 * min(100, gap_info["priority"])
            + 25 * bm
            + 0.10 * diff_fit
        )
        scored.append(
            {
                "title": x["title"],
                "skill": x["skill"],
                "url": x["url"],
                "provider": x.get("provider", "YouTube"),
                "difficulty": x["difficulty"],
                "estimated_hours": x["estimated_hours"],
                "summary": x.get("summary", ""),
                "in_roadmap": in_role,
                "gap_addressed": gap_info["gap"] if in_role else 0,
                "score": round(score, 1),
                "reason": (
                    f"Matches your {x['skill']} milestone ({gap_info['gap']}% gap) on {x.get('provider', 'YouTube')}."
                    if in_role
                    else f"Relevant {x['skill']} YouTube course for {learner['target_role']}."
                ),
            }
        )
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:limit]


def _recommended_projects(items: list[dict], limit: int = 4) -> list[dict]:
    active_skills = [x["skill"] for x in items if x["status"] in ("IN_PROGRESS", "AVAILABLE")]
    fallback_skills = [x["skill"] for x in items if x["status"] != "COMPLETED"]
    ordered_skills = list(dict.fromkeys(active_skills + fallback_skills))
    out = []
    for s in ordered_skills:
        for p in PROJECTS.get(s, []):
            out.append({**p, "skill": s})
            if len(out) >= limit:
                return out
    return out


def state(l: int) -> dict:
    learner = store.get_learner(l)
    if not learner:
        raise KeyError("Learner not found")
    items = store.get_roadmap_items(l)
    assess = store.list_assessments(l)
    feedback = store.list_feedback(l)
    events = store.list_events(l, limit=8)
    hours = store.sum_learning_hours(l)

    for x in items:
        x["all_resources"] = RESOURCES.get(x["skill"], []) if isinstance(RESOURCES.get(x["skill"]), list) else [RESOURCES[x["skill"]]]
        x["projects"] = PROJECTS.get(x["skill"], [])

    gaps = skill_gaps(l)
    done = sum(x["status"] == "COMPLETED" for x in items)
    return {
        "learner": learner,
        "gaps": gaps,
        "roadmap": items,
        "recommendations": recommendations(l),
        "youtube_courses": youtube_recommendations(l, limit=6),
        "assessment_videos": _latest_assessment_videos(l, assess, events, gaps),
        "certificates": list_certificates(l),
        "projects": _recommended_projects(items),
        "next_action": next_action(items, gaps),
        "adaptive_insights": events,
        "stats": {
            "overall_progress": round(done / len(items) * 100) if items else 0,
            "completed_items": done,
            "total_items": len(items),
            "learning_hours": hours,
            "assessments": len(assess),
            "estimated_weeks": round(sum(x["estimated_hours"] for x in items) / max(1, learner["weekly_hours"]), 1),
        },
        "assessments": assess,
        "feedback": feedback,
        "chat_history": chat_history(l),
    }


def _synthesize_skill_questions(skill: str) -> list[dict]:
    """Generate 5 concrete, skill-specific questions using catalog + RAG metadata when not in questions.json."""
    meta = SKILLS.get(skill, {"category": "Engineering", "difficulty": "Intermediate", "prerequisites": []})
    prereqs = meta.get("prerequisites", [])
    res_list = RESOURCES.get(skill, [])
    if not isinstance(res_list, list):
        res_list = [res_list]
    proj_list = PROJECTS.get(skill, [])
    rag_hits = rag.retrieve(skill, top_k=2, skill_filter=skill)

    prereq_answer = ", ".join(prereqs) if prereqs else "None — it is an entry-level foundation"
    other_skills = [k for k in SKILLS if k != skill and k not in prereqs][:3]

    q1 = {
        "id": f"dyn-{skill}-1",
        "difficulty": "Beginner",
        "topic": "Prerequisites & Sequencing",
        "question": f"Which prerequisite foundation(s) should be solidified before tackling {skill}?",
        "options": [
            prereq_answer,
            f"Only {other_skills[0]} and {other_skills[1]}",
            "Skip all prior modules and jump straight to production",
            "Only UI visual polish",
        ],
        "answer": prereq_answer,
        "explanation": f"In Pathmind's prerequisite graph, {skill} ({meta['category']}, {meta['difficulty']}) builds directly on: {prereq_answer}.",
    }

    summary_focus = res_list[0].get("summary", f"Core concepts and patterns in {skill}") if res_list else f"Core concepts and workflows in {skill}"
    q2 = {
        "id": f"dyn-{skill}-2",
        "difficulty": "Intermediate",
        "topic": "Core Competency",
        "question": f"Which core focus area directly builds practical mastery in {skill}?",
        "options": [
            summary_focus,
            "Memorizing slide titles without writing code or labs",
            "Disabling validation and error handling",
            "Avoiding version control and tests",
        ],
        "answer": summary_focus,
        "explanation": f"Hands-on mastery in {skill} centers on: {summary_focus}.",
    }

    proj_desc = proj_list[0]["description"] if proj_list else f"Build and test a small end-to-end {skill} deliverable."
    proj_title = proj_list[0]["title"] if proj_list else f"{skill} Mini-Project"
    q3 = {
        "id": f"dyn-{skill}-3",
        "difficulty": "Intermediate",
        "topic": "Applied Practice",
        "question": f"Which deliverable demonstrates applied readiness for '{proj_title}' ({skill})?",
        "options": [
            proj_desc,
            "Copying an empty boilerplate folder without running it",
            "Hardcoding static output without inputs",
            "Skipping documentation and verification",
        ],
        "answer": proj_desc,
        "explanation": f"Applied {skill} proficiency is validated by building: {proj_desc}",
    }

    kb_fact = rag_hits[0]["content"] if rag_hits else f"{skill} requires balancing correctness, edge-case testing, and iterative validation in {meta['category']}."
    q4 = {
        "id": f"dyn-{skill}-4",
        "difficulty": meta["difficulty"],
        "topic": "Engineering Judgement",
        "question": f"When applying {skill} in a real {meta['category']} workflow, which practice is best?",
        "options": [
            "Validate assumptions early on small test cases, inspect outputs, and handle edge cases systematically",
            "Deploy directly to production without verifying inputs or outputs",
            "Mix training/test validation data so metrics look higher",
            "Ignore error logs whenever outputs look plausible",
        ],
        "answer": "Validate assumptions early on small test cases, inspect outputs, and handle edge cases systematically",
        "explanation": kb_fact,
    }

    q5 = {
        "id": f"dyn-{skill}-5",
        "difficulty": "Advanced",
        "topic": "Troubleshooting & Readiness",
        "question": f"If you get stuck implementing a {skill} task, what is the most effective adaptive next step?",
        "options": [
            f"Isolate the failing sub-concept, review {res_list[0]['title'] if res_list else skill + ' fundamentals'}, and verify with a small test",
            "Mark the skill 100% mastered and move on immediately",
            "Delete all error tracebacks",
            "Increase complexity before fixing fundamentals",
        ],
        "answer": f"Isolate the failing sub-concept, review {res_list[0]['title'] if res_list else skill + ' fundamentals'}, and verify with a small test",
        "explanation": "Targeted remediation on the specific failing sub-concept prevents compounding gaps downstream.",
    }
    return [q1, q2, q3, q4, q5]


def _question_pool_for(skill: str, attempt_num: int = 0) -> list[dict]:
    pool = QUESTIONS_BANK.get(skill)
    if not pool:
        pool = _synthesize_skill_questions(skill)
    if len(pool) <= QUESTIONS_PER_ROUND:
        # Rotate deterministically on retakes so repeat attempts feel fresh
        shift = attempt_num % len(pool)
        return pool[shift:] + pool[:shift]
    shift = (attempt_num * 2) % len(pool)
    rotated = pool[shift:] + pool[:shift]
    return rotated[:QUESTIONS_PER_ROUND]


def _find_question_by_id(skill: str, qid: str) -> dict | None:
    for q in QUESTIONS_BANK.get(skill, []):
        if q.get("id") == qid:
            return q
    for q in _synthesize_skill_questions(skill):
        if q.get("id") == qid:
            return q
    return None


def assessment_questions(s: str, attempt_num: int = 0) -> list[dict]:
    selected = _question_pool_for(s, attempt_num=attempt_num)
    return [
        {
            "id": i,
            "question_id": q.get("id", f"q-{i}"),
            "question": q["question"],
            "options": q["options"],
            "difficulty": q.get("difficulty", "Intermediate"),
            "topic": q.get("topic", s),
            "code": q.get("code"),
        }
        for i, q in enumerate(selected)
    ]


def assessment_attempt_count(learner_id: int, item_id: int) -> int:
    return store.count_item_assessments(learner_id, item_id)


def submit_assessment(l: int, item_id: int, answers: dict, question_ids: list[str] | None = None) -> dict:
    item = store.get_roadmap_item(l, item_id)
    if not item:
        raise KeyError("Roadmap item not found")
    if item["status"] == "LOCKED":
        raise ValueError("This assessment is locked until prerequisites are complete.")

    attempt_num = store.count_item_assessments(l, item_id)

    if question_ids:
        questions = [q for qid in question_ids if (q := _find_question_by_id(item["skill"], qid))]
        if not questions:
            questions = _question_pool_for(item["skill"], attempt_num=attempt_num)
    else:
        questions = _question_pool_for(item["skill"], attempt_num=attempt_num)

    correct_count = 0
    question_results = []
    weak_topics = []
    for i, q in enumerate(questions):
        qid = q.get("id", f"q-{i}")
        user_ans = answers.get(qid, answers.get(str(i), answers.get(i)))
        is_correct = user_ans == q["answer"]
        if is_correct:
            correct_count += 1
        else:
            weak_topics.append(q.get("topic", item["skill"]))
        question_results.append(
            {
                "id": i,
                "question_id": qid,
                "question": q["question"],
                "topic": q.get("topic", item["skill"]),
                "difficulty": q.get("difficulty", "Intermediate"),
                "selected_answer": user_ans,
                "correct_answer": q["answer"],
                "is_correct": is_correct,
                "explanation": q.get("explanation", ""),
            }
        )

    score = round(100 * correct_count / max(len(questions), 1))
    prof = store.get_proficiency(l, item["skill"])
    old = prof["current_level"] if prof else 0.0
    req_lvl = prof["required_level"] if prof else 70.0
    delta = 12 if score >= 90 else 7 if score >= 70 else 2 if score >= 55 else -8 if score >= 30 else -15
    new = round(min(100, max(0, old + delta)), 1)
    passed = score >= 70

    store.insert_assessment(l, item_id, item["skill"], score, len(questions), answers)
    store.upsert_proficiency(l, item["skill"], new, req_lvl, [f"assessment:{score}%"])
    store.update_roadmap_item(
        item_id,
        status="COMPLETED" if passed else "NEEDS_REVIEW",
        progress=100 if passed else max(20, score),
    )

    unique_weak = list(dict.fromkeys(weak_topics))
    if not passed:
        focus_note = f"Focus areas: {', '.join(unique_weak[:3])}." if unique_weak else ""
        inject_remedial(
            item,
            f"assessment score {score}% below the 70% readiness threshold. {focus_note}".strip(),
        )
        event(
            l,
            "ASSESSMENT_ADAPTATION",
            f"{item['skill']} proficiency changed from {old}% to {new}% after a {score}% assessment ({correct_count}/{len(questions)}); targeted revision was added.",
            {"before": old, "after": new, "score": score, "weak_topics": unique_weak},
        )
    else:
        event(
            l,
            "ASSESSMENT_SUCCESS",
            f"{item['skill']} proficiency changed from {old}% to {new}% after a {score}% assessment ({correct_count}/{len(questions)}).",
            {"before": old, "after": new, "score": score},
        )

    refresh_statuses(l)
    recommendations(l, record=True)

    rag_query = f"{item['skill']} {' '.join(unique_weak)}".strip()
    rag_tips = rag.retrieve(rag_query, top_k=2, boost_skills={item["skill"]})
    mastered = score >= MASTERY_THRESHOLD
    cert = issue_certificate(l, item["skill"], item["title"], score, "skill") if mastered else None
    rec_videos = assessment_video_recommendations(
        l,
        weak_skills=[item["skill"]] if not mastered else [],
        weak_topics=unique_weak,
        focus_skill=item["skill"],
        score=score,
        limit=4,
    )

    return {
        "skill": item["skill"],
        "course_title": item["title"],
        "score": score,
        "correct": correct_count,
        "total": len(questions),
        "passed": passed,
        "mastered": mastered,
        "certificate": cert,
        "proficiency_before": old,
        "proficiency_after": new,
        "adaptation": (
            f"Mastered ({score}% >= 80%)! Certificate awarded and unlocked the next step."
            if mastered
            else f"Passed ({correct_count}/{len(questions)})! Watch the recommended videos to reach 80%+ for your Mastery Certificate."
            if passed
            else f"Scored {score}% ({correct_count}/{len(questions)}). Added targeted {item['skill']} revision & recommended videos before advancement."
        ),
        "weak_topics": unique_weak,
        "question_results": question_results,
        "rag_study_tips": rag_tips,
        "recommended_videos": rec_videos,
    }


def _all_question_lookup() -> dict[str, tuple[str, dict]]:
    out = {}
    for skill, qs in QUESTIONS_BANK.items():
        for q in qs:
            out[q["id"]] = (skill, q)
    return out


def roadmap_assessment_questions(
    learner_id: int,
    limit: int = 25,
    skill_filter: str | None = None,
    difficulty_filter: str | None = None,
) -> dict:
    s = state(learner_id)
    role = s["learner"]["target_role"]
    role_skills = required_skills(role)
    if skill_filter and skill_filter != "All":
        ordered_skills = [skill_filter]
    else:
        role_cats = {SKILLS.get(sk, {}).get("category") for sk in role_skills}
        extra_skills = [
            sk
            for sk, meta in SKILLS.items()
            if sk not in role_skills and meta.get("category") in role_cats
        ]
        other_skills = [sk for sk in SKILLS if sk not in role_skills and sk not in extra_skills]
        ordered_skills = role_skills + extra_skills + other_skills

    pool = []
    for sk in ordered_skills:
        for q in QUESTIONS_BANK.get(sk, []):
            if difficulty_filter and difficulty_filter != "All" and q.get("difficulty") != difficulty_filter:
                continue
            pool.append(
                {
                    "id": len(pool),
                    "question_id": q["id"],
                    "skill": sk,
                    "in_roadmap": sk in role_skills,
                    "topic": q.get("topic", sk),
                    "difficulty": q.get("difficulty", "Intermediate"),
                    "question": q["question"],
                    "options": q["options"],
                    "code": q.get("code"),
                }
            )
            if len(pool) >= min(100, max(1, limit)):
                break
        if len(pool) >= min(100, max(1, limit)):
            break

    return {
        "target_role": role,
        "roadmap_skills": role_skills,
        "total_bank": sum(len(v) for v in QUESTIONS_BANK.values()),
        "count": len(pool),
        "passing_score": 70,
        "questions": pool,
    }


def submit_roadmap_assessment(learner_id: int, answers: dict, question_ids: list[str] | None = None) -> dict:
    s = state(learner_id)
    lookup = _all_question_lookup()
    if question_ids:
        selected = [lookup[qid] for qid in question_ids if qid in lookup]
    else:
        generated = roadmap_assessment_questions(learner_id, limit=25)
        selected = [lookup[q["question_id"]] for q in generated["questions"] if q["question_id"] in lookup]

    if not selected:
        raise ValueError("No matching assessment questions found.")

    correct = 0
    per_skill: dict[str, dict] = {}
    results = []
    for i, (skill, q) in enumerate(selected):
        qid = q["id"]
        user_ans = answers.get(qid, answers.get(str(i), answers.get(i)))
        ok = user_ans == q["answer"]
        if ok:
            correct += 1
        bucket = per_skill.setdefault(skill, {"skill": skill, "correct": 0, "total": 0})
        bucket["total"] += 1
        if ok:
            bucket["correct"] += 1
        results.append(
            {
                "question_id": qid,
                "skill": skill,
                "topic": q.get("topic", skill),
                "difficulty": q.get("difficulty", "Intermediate"),
                "question": q["question"],
                "selected_answer": user_ans,
                "correct_answer": q["answer"],
                "is_correct": ok,
                "explanation": q.get("explanation", ""),
            }
        )

    overall_score = round(100 * correct / len(selected))
    passed = overall_score >= 70
    weak_skills = []

    roadmap_skill_set = {x["skill"] for x in s["roadmap"]}
    for skill, b in per_skill.items():
        b["score"] = round(100 * b["correct"] / b["total"])
        if b["score"] < 70:
            weak_skills.append(skill)
        if skill in roadmap_skill_set:
            prof = store.get_proficiency(learner_id, skill)
            if prof:
                old = prof["current_level"]
                delta = 8 if b["score"] >= 80 else 4 if b["score"] >= 70 else -4 if b["score"] < 50 else 0
                new = round(min(100, max(0, old + delta)), 1)
                store.upsert_proficiency(
                    learner_id, skill, new, prof["required_level"], [f"roadmap_exam:{b['score']}%"]
                )

    store.insert_assessment(
        learner_id, 0, f"{s['learner']['target_role']} Roadmap", overall_score, len(selected), answers
    )
    event(
        learner_id,
        "ASSESSMENT_SUCCESS" if passed else "ASSESSMENT_ADAPTATION",
        f"Completed {len(selected)}-question {s['learner']['target_role']} roadmap assessment ({overall_score}%; {correct}/{len(selected)}).",
        {"score": overall_score, "weak_skills": weak_skills},
    )

    rag_tips = rag.retrieve(
        f"{s['learner']['target_role']} {' '.join(weak_skills[:4])}".strip(),
        top_k=3,
        boost_skills=set(weak_skills),
    )
    mastered = overall_score >= MASTERY_THRESHOLD
    role_name = s["learner"]["target_role"]
    cert = (
        issue_certificate(
            learner_id,
            f"{role_name} Roadmap",
            f"{role_name} Comprehensive Mastery ({len(selected)} Qs)",
            overall_score,
            "roadmap",
        )
        if mastered
        else None
    )
    earned_skill_certs = []
    for sk, b in per_skill.items():
        if b["score"] >= MASTERY_THRESHOLD and b["total"] >= 3:
            c_obj = issue_certificate(learner_id, sk, f"{sk} Mastery", b["score"], "skill")
            if c_obj:
                earned_skill_certs.append(c_obj)

    sub_80_skills = [b["skill"] for b in per_skill.values() if b["score"] < MASTERY_THRESHOLD]
    rec_videos = assessment_video_recommendations(
        learner_id,
        weak_skills=sub_80_skills or weak_skills,
        focus_skill=(sub_80_skills[0] if sub_80_skills else None),
        score=overall_score,
        limit=6,
    )

    return {
        "target_role": role_name,
        "score": overall_score,
        "correct": correct,
        "total": len(selected),
        "passed": passed,
        "mastered": mastered,
        "certificate": cert,
        "earned_certificates": ([cert] if cert else []) + earned_skill_certs,
        "skill_breakdown": sorted(per_skill.values(), key=lambda x: x["score"]),
        "weak_skills": weak_skills,
        "question_results": results,
        "rag_study_tips": rag_tips,
        "recommended_videos": rec_videos,
    }


def complete_item(l: int, item_id: int, hours: float = 0):
    item = store.get_roadmap_item(l, item_id)
    if not item:
        raise KeyError("Roadmap item not found")
    if item["status"] == "LOCKED":
        raise ValueError("Complete the listed prerequisites first.")
    store.update_roadmap_item(item_id, status="COMPLETED", progress=100)
    store.insert_progress_event(l, item_id, "completed", hours)
    if item["is_remedial"]:
        store.complete_remedial_parent(item["roadmap_id"], item["skill"])
        event(
            l,
            "REMEDIATION_COMPLETED",
            f"Completed {item['skill']} revision; dependent milestones were re-evaluated.",
        )
    else:
        event(l, "STEP_COMPLETED", f"Completed {item['title']}.")
    refresh_statuses(l)


def save_feedback(l: int, item_id: int, difficulty: str, usefulness: str, note: str):
    item = store.get_roadmap_item(l, item_id)
    if not item:
        raise KeyError("Roadmap item not found")
    if item["status"] == "LOCKED":
        raise ValueError("Feedback is available after a roadmap item is unlocked.")
    r = item["resource"]
    store.insert_feedback(l, item_id, difficulty, usefulness, note)
    store.mark_recommendation_feedback(
        l, r.get("url", ""), usefulness if usefulness == "Not Helpful" else difficulty
    )
    if difficulty in ("Difficult", "Too Difficult"):
        prof = store.get_proficiency(l, item["skill"])
        old = prof["current_level"] if prof else 0.0
        new = max(0, old - 5)
        store.upsert_proficiency(l, item["skill"], new, prof["required_level"] if prof else 70.0, prof["evidence"] if prof else [])
        store.update_roadmap_item(item_id, status="NEEDS_REVIEW")
        inject_remedial(item, "learner marked this content too difficult")
        event(
            l,
            "FEEDBACK_ADAPTATION",
            f"You marked {item['skill']} difficult, so confidence changed from {old}% to {new}% and a revision block was added.",
        )
    elif difficulty in ("Easy", "Too Easy", "Already Known"):
        prof = store.get_proficiency(l, item["skill"])
        old = prof["current_level"] if prof else 0.0
        new = min(100, old + (15 if difficulty == "Already Known" else 5))
        store.upsert_proficiency(l, item["skill"], new, prof["required_level"] if prof else 70.0, prof["evidence"] if prof else [])
        event(
            l,
            "FEEDBACK_ADAPTATION",
            f"You marked {item['skill']} {difficulty.lower()}, so confidence changed from {old}% to {new}%.",
        )
    elif difficulty == "Need More Practice":
        inject_remedial(item, "learner requested more practice")
        event(l, "FEEDBACK_ADAPTATION", f"Added a practice block for {item['skill']} based on your feedback.")
    elif usefulness == "Not Helpful":
        event(
            l,
            "FEEDBACK_ADAPTATION",
            f"{item['title']} was deprioritized after you marked it not helpful; alternatives will rank higher.",
        )
    refresh_statuses(l)
    recommendations(l, record=True)


def switch_role(learner_id: int, target_role: str) -> dict:
    if target_role not in ROLES:
        raise ValueError(f"Unknown roadmap role: {target_role}")
    learner = store.get_learner(learner_id)
    if not learner:
        raise KeyError("Learner not found")
    previous = learner["target_role"]
    store.update_learner(learner_id, {**learner, "target_role": target_role})
    seed_proficiencies(learner_id, {"target_role": target_role}, reset=False)
    event(
        learner_id,
        "GOAL_CHANGED",
        f"Switched roadmap from {previous} to {target_role}; preserved overlapping skill proficiencies.",
    )
    regenerate(learner_id, preserve=True)
    return state(learner_id)


def generate_study_plan(learner_id: int) -> dict:
    """AI + RAG weekly study schedule tailored to learner's weekly hours and active milestones."""
    s = state(learner_id)
    learner = s["learner"]
    hrs = max(1, int(learner["weekly_hours"]))
    upcoming = [x for x in s["roadmap"] if x["status"] != "COMPLETED"][:3]
    next_act = s["next_action"]

    rag_ctx = rag.retrieve(
        f"{learner['target_role']} {next_act['skill'] if next_act else ''}",
        top_k=3,
        boost_skills={x["skill"] for x in upcoming},
    )

    sessions = []
    if next_act:
        core_hrs = max(1, round(hrs * 0.5))
        lab_hrs = max(1, round(hrs * 0.3))
        review_hrs = max(1, hrs - core_hrs - lab_hrs) if hrs >= 3 else 1
        sessions = [
            {
                "phase": "Core Concept & Coursework",
                "hours": core_hrs,
                "skill": next_act["skill"],
                "activity": f"Complete {next_act['title']} ({next_act['resource'].get('type', 'Course')})",
            },
            {
                "phase": "Hands-On Project Build",
                "hours": lab_hrs,
                "skill": next_act["skill"],
                "activity": next_act["project"]["title"] if next_act.get("project") else f"Applied {next_act['skill']} mini-lab",
            },
            {
                "phase": "Readiness Assessment & Recall",
                "hours": review_hrs,
                "skill": next_act["skill"],
                "activity": f"Take the 5-question {next_act['skill']} assessment (70%+ unlocks downstream milestones)",
            },
        ]

    ai_summary = None
    if next_act:
        prompt = (
            "Create a concise 3-bullet weekly study coaching note grounded strictly in this plan. "
            f"Learner role: {learner['target_role']}, capacity: {hrs}h/week, "
            f"sessions: {json.dumps(sessions)}, RAG tips: {json.dumps([r['title'] for r in rag_ctx])}"
        )
        ai_summary, _ = rag._call_gemini_rag(prompt)

    if not ai_summary:
        if next_act:
            ai_summary = (
                f"This week's {hrs}h plan focuses on {next_act['skill']} so you can pass its readiness check "
                f"and unlock {len([x for x in s['roadmap'] if x['status'] == 'LOCKED'])} locked downstream milestones."
            )
        else:
            ai_summary = "All roadmap milestones are complete! Switch to an advanced specialization like LLM & Agentic AI Engineer or MLOps Engineer."

    return {
        "target_role": learner["target_role"],
        "weekly_hours": hrs,
        "summary": ai_summary,
        "sessions": sessions,
        "upcoming_milestones": [x["skill"] for x in upcoming],
        "rag_references": rag_ctx,
    }


def chat_history(learner_id: int, limit: int = 40) -> list[dict]:
    return store.list_chat_messages(learner_id, limit=limit)


def clear_chat(learner_id: int) -> list[dict]:
    store.clear_chat_messages(learner_id)
    return []


def _save_chat(learner_id: int, role: str, mode: str, content: str, meta: dict | None = None) -> dict:
    return store.insert_chat_message(learner_id, role, mode, content, meta or {})


def _pick_chat_question(skill: str, practice_idx: int, roadmap_skills: list[str] | None = None) -> dict:
    if skill == "Full Roadmap Courses" and roadmap_skills:
        pool = [
            {**q, "_skill": sk}
            for sk in roadmap_skills
            for q in (QUESTIONS_BANK.get(sk) or _synthesize_skill_questions(sk))
        ]
    else:
        pool = [
            {**q, "_skill": skill}
            for q in (QUESTIONS_BANK.get(skill) or _synthesize_skill_questions(skill))
        ]
    q = pool[practice_idx % len(pool)]
    actual_skill = q.get("_skill", skill)
    return {
        "question_id": q.get("id", f"chat-{practice_idx}"),
        "skill": actual_skill,
        "topic": q.get("topic", actual_skill),
        "difficulty": q.get("difficulty", "Intermediate"),
        "question": q["question"],
        "options": q["options"],
        "code": q.get("code"),
        "answer": q["answer"],
        "explanation": q.get("explanation", ""),
    }


def _grade_chat_answer(user_text: str, question: dict) -> tuple[bool, str]:
    cleaned = user_text.strip()
    low = cleaned.lower()
    options = question.get("options", [])
    correct = question["answer"]

    selected = cleaned
    letter_map = {"a": 0, "b": 1, "c": 2, "d": 3, "1": 0, "2": 1, "3": 2, "4": 3}
    if low in letter_map and letter_map[low] < len(options):
        selected = options[letter_map[low]]
        return selected == correct, selected

    for opt in options:
        if low == opt.lower():
            return opt == correct, opt

    # Fuzzy token match for free-text typed answers
    c_tokens = set(toks(correct))
    u_tokens = set(toks(cleaned))
    if c_tokens and len(u_tokens & c_tokens) / len(c_tokens) >= 0.55:
        return True, cleaned
    return False, cleaned


def chatbot_turn(
    learner_id: int,
    message: str = "",
    mode: str = "qa",
    skill: str | None = None,
    action: str | None = None,
) -> dict:
    s = state(learner_id)
    history = s["chat_history"]
    next_act = s["next_action"]
    default_skill = skill or (next_act["skill"] if next_act else s["roadmap"][0]["skill"] if s["roadmap"] else "Python Basics")

    last_assistant = next((m for m in reversed(history) if m["role"] == "assistant"), None)
    pending_q = (last_assistant or {}).get("meta", {}).get("question")
    prev_score = (last_assistant or {}).get("meta", {}).get("score_summary", {"correct": 0, "total": 0})
    practice_idx = sum(1 for m in history if m["role"] == "assistant" and m.get("meta", {}).get("question"))

    wants_quiz_start = action in ("start_practice", "next_question") or any(
        k in message.lower() for k in ("quiz me", "ask me a question", "test me", "practice question", "next question")
    )

    if mode == "practice" or wants_quiz_start:
        target_skill = skill or (pending_q["skill"] if pending_q and action != "start_practice" and message.strip() and not wants_quiz_start else default_skill)

        # Evaluate user's answer to pending question if they replied with an answer
        if pending_q and message.strip() and not wants_quiz_start:
            _save_chat(learner_id, "user", "practice", message.strip())
            is_correct, interpreted = _grade_chat_answer(message.strip(), pending_q)
            new_score = {
                "correct": prev_score.get("correct", 0) + (1 if is_correct else 0),
                "total": prev_score.get("total", 0) + 1,
            }
            next_q = _pick_chat_question(target_skill, practice_idx, [x["skill"] for x in s["roadmap"]])
            rag_refs = rag.retrieve(f"{target_skill} {pending_q.get('topic', '')}", top_k=2, boost_skills={target_skill})
            yt = youtube_recommendations(learner_id, limit=2, query=target_skill)

            verdict = "Correct!" if is_correct else f"Not quite — the best answer is: {pending_q['answer']}."
            reply_text = (
                f"{verdict} {pending_q.get('explanation', '')}\n\n"
                f"Score so far: {new_score['correct']}/{new_score['total']}. Here is your next {target_skill} question:\n"
                f"{next_q['question']}"
            )
            assistant_msg = _save_chat(
                learner_id,
                "assistant",
                "practice",
                reply_text,
                meta={
                    "evaluation": {
                        "is_correct": is_correct,
                        "user_answer": interpreted,
                        "correct_answer": pending_q["answer"],
                        "explanation": pending_q.get("explanation", ""),
                    },
                    "score_summary": new_score,
                    "question": {k: v for k, v in next_q.items()},
                    "sources": rag_refs,
                    "youtube_courses": yt,
                    "suggestions": ["Skip to next question", "Switch to Study Q&A"],
                },
            )
            return {"messages": chat_history(learner_id), "reply": assistant_msg, "mode": "practice"}

        # Start or advance to a fresh question
        if message.strip():
            _save_chat(learner_id, "user", "practice", message.strip())
        next_q = _pick_chat_question(target_skill, practice_idx, [x["skill"] for x in s["roadmap"]])
        yt = youtube_recommendations(learner_id, limit=2, query=target_skill)
        reply_text = (
            f"Let's practice **{target_skill}** ({next_q['difficulty']} · {next_q['topic']}). "
            f"Reply with an option below or type your own answer:\n\n{next_q['question']}"
        )
        assistant_msg = _save_chat(
            learner_id,
            "assistant",
            "practice",
            reply_text,
            meta={
                "score_summary": prev_score,
                "question": {k: v for k, v in next_q.items()},
                "youtube_courses": yt,
                "suggestions": ["Next question", "Explain this topic"],
            },
        )
        return {"messages": chat_history(learner_id), "reply": assistant_msg, "mode": "practice"}

    # Standard Multi-Turn RAG Q&A Mode
    clean_msg = message.strip()
    if not clean_msg:
        raise ValueError("Please enter a message for the chatbot.")

    _save_chat(learner_id, "user", "qa", clean_msg)
    recent_context = "\n".join(
        f"{m['role']}: {m['content'][:160]}" for m in history[-4:]
    )
    rag_res = rag.rag_answer(clean_msg, s, top_k=4, chat_context=recent_context)
    yt = youtube_recommendations(learner_id, limit=2, query=f"{clean_msg} {default_skill}")

    suggestions = [
        f"Quiz me on {default_skill}",
        f"Best YouTube course for {default_skill}?",
        "What should I study today?",
    ]
    assistant_msg = _save_chat(
        learner_id,
        "assistant",
        "qa",
        rag_res["answer"],
        meta={
            "sources": rag_res["sources"],
            "mode": rag_res["mode"],
            "gemini_error": rag_res.get("gemini_error"),
            "youtube_courses": yt,
            "suggestions": suggestions,
        },
    )
    return {"messages": chat_history(learner_id), "reply": assistant_msg, "mode": "qa"}


def tutor_with_rag(l: int, message: str) -> dict:
    s = state(l)
    return rag.rag_answer(message, s, top_k=4)


def tutor(l: int, message: str) -> str:
    return tutor_with_rag(l, message)["answer"]


def catalog_overview() -> dict:
    courses = []
    for skill, res_list in RESOURCES.items():
        items = res_list if isinstance(res_list, list) else [res_list]
        for r in items:
            courses.append(
                {
                    **r,
                    "skill": skill,
                    "category": SKILLS.get(skill, {}).get("category", "General"),
                    "is_youtube": is_youtube_resource(r),
                }
            )
    roadmaps = [
        {
            "role": name,
            "track": info.get("track", "Career Track"),
            "level": info.get("level", "Intermediate"),
            "description": info.get("description", ""),
            "required_skills": info.get("required_skills", []),
            "total_skills": len(required_skills(name)),
        }
        for name, info in ROLES.items()
    ]
    return {
        "roadmaps": roadmaps,
        "courses": courses,
        "youtube_courses": [c for c in courses if c["is_youtube"]],
        "projects": [
            {**p, "skill": skill}
            for skill, plist in PROJECTS.items()
            for p in (plist if isinstance(plist, list) else [plist])
        ],
        "skills_count": len(SKILLS),
        "questions_count": sum(len(v) for v in QUESTIONS_BANK.values()),
        "rag_chunks": len(rag.get_index().chunks),
    }


def admin_overview() -> dict:
    return store.admin_overview_data()


def admin_list_users() -> list[dict]:
    return store.list_users()


def admin_update_user_role(user_id: int, new_role: str, actor_user_id: int) -> dict:
    if new_role not in ("learner", "admin"):
        raise ValueError("Role must be 'learner' or 'admin'.")
    if user_id == actor_user_id and new_role != "admin":
        raise ValueError("Admins cannot demote their own active account.")
    updated = store.update_user_role(user_id, new_role)
    if not updated:
        raise KeyError("User not found")
    updated.pop("password_hash", None)
    return updated


def admin_list_learners() -> list[dict]:
    return store.admin_learners_data()


def admin_delete_learner(learner_id: int) -> dict:
    if not store.delete_learner(learner_id):
        raise KeyError("Learner not found")
    return {"deleted_learner_id": learner_id}


def admin_list_assessments(limit: int = 50) -> list[dict]:
    return store.admin_assessments_data(limit=limit)


def admin_list_certificates(limit: int = 50) -> list[dict]:
    return store.admin_certificates_data(limit=limit)


def admin_list_events(limit: int = 50) -> list[dict]:
    return store.admin_events_data(limit=limit)
