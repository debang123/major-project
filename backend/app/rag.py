"""Hybrid RAG (BM25 + TF-IDF Vector Cosine + RRF) knowledge base and grounded answering."""
import json
import math
import os
import re
from collections import Counter
from urllib import error as urlerror
from urllib import request as urlrequest

from .database import catalog


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def char_trigrams(text: str) -> list[str]:
    clean = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if len(clean) < 3:
        return [clean] if clean else []
    return [clean[i : i + 3] for i in range(len(clean) - 2)]


class HybridRAGIndex:
    """In-memory dual sparse (BM25) + dense-style TF-IDF vector index fused with RRF."""

    def __init__(self):
        self.chunks: list[dict] = []
        self.word_docs: list[list[str]] = []
        self.word_df: Counter = Counter()
        self.avg_len: float = 1.0
        self.vec_norms: list[float] = []
        self.tfidf_vecs: list[dict[str, float]] = []
        self.trigram_df: Counter = Counter()
        self._build()

    def _load_chunks(self) -> list[dict]:
        chunks: list[dict] = []

        # 1. Domain knowledge base concepts
        for entry in catalog("knowledge_base.json"):
            takeaways = " ".join(entry.get("key_takeaways", []))
            chunks.append(
                {
                    "id": entry["id"],
                    "skill": entry["skill"],
                    "topic": entry.get("topic", entry["skill"]),
                    "doc_type": entry.get("doc_type", "concept"),
                    "title": entry["title"],
                    "content": entry["content"],
                    "key_takeaways": entry.get("key_takeaways", []),
                    "url": "",
                    "search_text": f"{entry['skill']} {entry.get('topic','')} {entry['title']} {entry['content']} {takeaways}",
                }
            )

        # 2. Curated skills & prerequisite structure
        skills = catalog("skills.json")
        for skill_name, meta in skills.items():
            prereqs = meta.get("prerequisites", [])
            prereq_text = ", ".join(prereqs) if prereqs else "none (entry-level)"
            content = (
                f"{skill_name} is a {meta['difficulty']} skill in {meta['category']}. "
                f"Prerequisites: {prereq_text}."
            )
            chunks.append(
                {
                    "id": f"skill-{re.sub(r'[^a-z0-9]+', '-', skill_name.lower()).strip('-')}",
                    "skill": skill_name,
                    "topic": meta["category"],
                    "doc_type": "skill",
                    "title": f"Skill Overview: {skill_name}",
                    "content": content,
                    "key_takeaways": [f"Difficulty: {meta['difficulty']}", f"Prerequisites: {prereq_text}"],
                    "url": "",
                    "search_text": f"{skill_name} {meta['category']} {meta['difficulty']} {prereq_text} {content}",
                }
            )

        # 3. Curated courses & learning resources
        resources = catalog("resources.json")
        for skill_name, items in resources.items():
            res_list = items if isinstance(items, list) else [items]
            for idx, r in enumerate(res_list):
                summary = r.get("summary", "")
                provider = r.get("provider", r.get("type", "Course"))
                content = (
                    f"{r['title']} ({r['type']}, {r['difficulty']}, {r['estimated_hours']}h, by {provider}) "
                    f"for {skill_name}. {summary}"
                ).strip()
                chunks.append(
                    {
                        "id": f"course-{re.sub(r'[^a-z0-9]+', '-', skill_name.lower()).strip('-')}-{idx}",
                        "skill": skill_name,
                        "topic": r["type"],
                        "doc_type": "course",
                        "title": r["title"],
                        "content": content,
                        "key_takeaways": [
                            f"Type: {r['type']}",
                            f"Level: {r['difficulty']}",
                            f"Estimated: {r['estimated_hours']} hours",
                        ],
                        "url": r.get("url", ""),
                        "meta": r,
                        "search_text": f"{skill_name} {r['title']} {r['type']} {r['difficulty']} {provider} {summary}",
                    }
                )

        # 4. Hands-on projects
        projects = catalog("projects.json")
        for skill_name, items in projects.items():
            proj_list = items if isinstance(items, list) else [items]
            for idx, p in enumerate(proj_list):
                content = (
                    f"Hands-on project '{p['title']}' for {skill_name} "
                    f"({p['difficulty']}, ~{p['estimated_hours']}h): {p['description']}"
                )
                chunks.append(
                    {
                        "id": f"proj-{re.sub(r'[^a-z0-9]+', '-', skill_name.lower()).strip('-')}-{idx}",
                        "skill": skill_name,
                        "topic": "Hands-on Project",
                        "doc_type": "project",
                        "title": f"Project: {p['title']}",
                        "content": content,
                        "key_takeaways": [f"Difficulty: {p['difficulty']}", f"Estimated: {p['estimated_hours']} hours"],
                        "url": "",
                        "meta": p,
                        "search_text": f"{skill_name} project {p['title']} {p['description']} {p['difficulty']}",
                    }
                )

        # 5. Career roadmaps
        roles = catalog("roles.json")
        for role_name, info in roles.items():
            req = info.get("required_skills", [])
            desc = info.get("description", "")
            track = info.get("track", "Career Track")
            content = (
                f"{role_name} roadmap ({track}): {desc} "
                f"Core skills in sequence: {', '.join(req)}."
            )
            chunks.append(
                {
                    "id": f"role-{re.sub(r'[^a-z0-9]+', '-', role_name.lower()).strip('-')}",
                    "skill": req[0] if req else role_name,
                    "topic": track,
                    "doc_type": "roadmap",
                    "title": f"Roadmap: {role_name}",
                    "content": content,
                    "key_takeaways": [f"Track: {track}", f"{len(req)} core milestones"],
                    "url": "",
                    "search_text": f"{role_name} roadmap {track} {desc} {' '.join(req)}",
                }
            )
        return chunks

    def _build(self):
        self.chunks = self._load_chunks()
        n = max(len(self.chunks), 1)
        self.word_docs = [tokenize(c["search_text"]) for c in self.chunks]
        self.word_df = Counter(t for d in self.word_docs for t in set(d))
        self.avg_len = sum(len(d) for d in self.word_docs) / n

        # Combined word + character trigram TF-IDF vectors for semantic/fuzzy similarity
        combined_docs = [
            tokenize(c["search_text"]) + [f"__tri_{g}" for g in char_trigrams(c["search_text"])]
            for c in self.chunks
        ]
        self.trigram_df = Counter(t for d in combined_docs for t in set(d))
        self.tfidf_vecs = []
        self.vec_norms = []
        for doc in combined_docs:
            tf = Counter(doc)
            vec = {}
            for term, count in tf.items():
                idf = math.log((n + 1) / (self.trigram_df[term] + 1)) + 1.0
                vec[term] = (1.0 + math.log(count)) * idf
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.tfidf_vecs.append(vec)
            self.vec_norms.append(norm)

    def _query_vec(self, query: str) -> tuple[dict[str, float], float]:
        n = max(len(self.chunks), 1)
        terms = tokenize(query) + [f"__tri_{g}" for g in char_trigrams(query)]
        tf = Counter(terms)
        vec = {}
        for term, count in tf.items():
            if term in self.trigram_df:
                idf = math.log((n + 1) / (self.trigram_df[term] + 1)) + 1.0
                vec[term] = (1.0 + math.log(count)) * idf
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return vec, norm

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        skill_filter: str | None = None,
        doc_type: str | None = None,
        boost_skills: set[str] | list[str] | None = None,
    ) -> list[dict]:
        q_words = tokenize(query)
        q_vec, q_norm = self._query_vec(query)
        n = max(len(self.chunks), 1)
        boost_set = set(boost_skills or [])

        candidates = []
        for idx, chunk in enumerate(self.chunks):
            if skill_filter and chunk["skill"].lower() != skill_filter.lower():
                continue
            if doc_type and chunk["doc_type"].lower() != doc_type.lower():
                continue

            doc = self.word_docs[idx]
            tf = Counter(doc)
            bm25_score = 0.0
            for t in q_words:
                if t in tf:
                    idf = math.log(1.0 + (n - self.word_df[t] + 0.5) / (self.word_df[t] + 0.5))
                    bm25_score += idf * ((tf[t] * 2.0) / (tf[t] + 1.2 * (0.25 + 0.75 * len(doc) / max(self.avg_len, 1.0))))

            d_vec = self.tfidf_vecs[idx]
            dot = sum(val * d_vec.get(term, 0.0) for term, val in q_vec.items())
            cos_sim = dot / (q_norm * self.vec_norms[idx]) if q_vec else 0.0

            candidates.append((idx, chunk, bm25_score, cos_sim))

        if not candidates:
            return []

        bm25_sorted = sorted(candidates, key=lambda x: x[2], reverse=True)
        vec_sorted = sorted(candidates, key=lambda x: x[3], reverse=True)
        bm25_ranks = {item[0]: rank for rank, item in enumerate(bm25_sorted, 1)}
        vec_ranks = {item[0]: rank for rank, item in enumerate(vec_sorted, 1)}

        scored = []
        for idx, chunk, bm25_s, cos_s in candidates:
            rrf = (1.0 / (60 + bm25_ranks[idx])) + (1.0 / (60 + vec_ranks[idx]))
            type_bonus = 0.004 if chunk["doc_type"] == "concept" else 0.002 if chunk["doc_type"] in ("course", "project") else 0.0
            skill_bonus = 0.004 if chunk["skill"] in boost_set else 0.0
            total = rrf + type_bonus + skill_bonus
            scored.append((total, bm25_s, cos_s, bm25_ranks[idx], vec_ranks[idx], chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for total, bm25_s, cos_s, b_rank, v_rank, chunk in scored[:top_k]:
            snippet = chunk["content"][:220] + ("..." if len(chunk["content"]) > 220 else "")
            results.append(
                {
                    "id": chunk["id"],
                    "title": chunk["title"],
                    "skill": chunk["skill"],
                    "topic": chunk["topic"],
                    "doc_type": chunk["doc_type"],
                    "content": chunk["content"],
                    "snippet": snippet,
                    "key_takeaways": chunk.get("key_takeaways", []),
                    "url": chunk.get("url", ""),
                    "score": round(total * 1000, 2),
                    "bm25_score": round(bm25_s, 3),
                    "vector_similarity": round(cos_s, 3),
                    "bm25_rank": b_rank,
                    "vector_rank": v_rank,
                }
            )
        return results


_INDEX: HybridRAGIndex | None = None


def get_index() -> HybridRAGIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = HybridRAGIndex()
    return _INDEX


def retrieve(
    query: str,
    top_k: int = 5,
    skill_filter: str | None = None,
    doc_type: str | None = None,
    boost_skills: set[str] | list[str] | None = None,
) -> list[dict]:
    return get_index().retrieve(
        query,
        top_k=top_k,
        skill_filter=skill_filter,
        doc_type=doc_type,
        boost_skills=boost_skills,
    )


def _discover_gemini_models(key: str) -> list[str]:
    """Query Google AI Studio ListModels to find live generateContent-capable models."""
    try:
        req = urlrequest.Request(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}")
        data = json.loads(urlrequest.urlopen(req, timeout=5).read().decode("utf-8"))
        flash_models, other_models = [], []
        for item in data.get("models", []):
            if "generateContent" not in (item.get("supportedGenerationMethods") or []):
                continue
            name = (item.get("name") or "").replace("models/", "").strip()
            if not name or any(bad in name for bad in ("embedding", "tts", "image", "robotics", "computer-use")):
                continue
            (flash_models if "flash" in name else other_models).append(name)
        flash_models.sort(reverse=True)
        return (flash_models + other_models)[:4]
    except Exception:
        return []


def _call_gemini_rag(prompt: str) -> tuple[str | None, str | None]:
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not key:
        return None, "GEMINI_API_KEY is empty"
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.8-flash").strip()
    if model.startswith("models/"):
        model = model[len("models/") :]

    candidates = []
    for m in (model, "gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-flash-latest"):
        if m and m not in candidates:
            candidates.append(m)

    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    errors = []
    tried = set()
    idx = 0
    discovered = False

    while idx < len(candidates):
        m = candidates[idx]
        idx += 1
        if m in tried:
            continue
        tried.add(m)
        try:
            req = urlrequest.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={key}",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            data = json.loads(urlrequest.urlopen(req, timeout=10).read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            return text, None
        except urlerror.HTTPError as exc:
            body = ""
            try:
                raw = exc.read().decode("utf-8", errors="ignore")
                parsed = json.loads(raw)
                body = parsed.get("error", {}).get("message") or raw[:200]
            except Exception:
                body = str(exc)
            errors.append(f"HTTP {exc.code} ({m}): {body}")
            if exc.code in (400, 401, 403) and "api key" in body.lower():
                break
        except Exception as exc:
            errors.append(f"{m}: {exc}")

        if idx >= len(candidates) and not discovered:
            discovered = True
            for dm in _discover_gemini_models(key):
                if dm not in tried and dm not in candidates:
                    candidates.append(dm)

    return None, " | ".join(errors) if errors else "Gemini call failed"


def rag_answer(
    query: str,
    learner_state: dict,
    top_k: int = 4,
    chat_context: str = "",
) -> dict:
    """Grounded RAG tutor response using retrieved KB/course/project chunks + learner state."""
    learner = learner_state["learner"]
    next_act = learner_state.get("next_action")
    top_gaps = [g["skill"] for g in learner_state.get("gaps", [])[:4] if g.get("gap", 0) > 0]
    boost = set(top_gaps)
    if next_act:
        boost.add(next_act["skill"])

    # Enrich query lightly with active skill when user asks generic path questions
    lower = query.lower()
    enriched_query = query
    if next_act and any(w in lower for w in ("today", "next", "skip", "struggl", "this", "study", "plan", "project")):
        enriched_query = f"{query} {next_act['skill']} {learner['target_role']}"

    sources = retrieve(enriched_query, top_k=top_k, boost_skills=boost)

    context_blocks = "\n".join(
        f"[{i}] ({s['doc_type'].upper()} · {s['skill']}) {s['title']}: {s['content']}"
        for i, s in enumerate(sources, 1)
    )

    learner_summary = {
        "target_role": learner["target_role"],
        "experience": learner["experience"],
        "weekly_hours": learner["weekly_hours"],
        "timeline": learner["timeline"],
        "top_gaps": [
            {"skill": g["skill"], "current": g["current_level"], "required": g["required_level"]}
            for g in learner_state.get("gaps", [])[:4]
        ],
        "next_action": next_act,
        "recent_assessments": learner_state.get("assessments", [])[:3],
    }

    conv_block = f"Recent Chat History:\n{chat_context}\n\n" if chat_context else ""
    prompt = (
        "You are Pathmind AI, a concise, encouraging RAG-grounded learning copilot. "
        "Answer using ONLY the retrieved knowledge chunks, recent chat history, and learner state below. "
        "Cite sources inline using [1], [2], etc. Do not invent progress or scores.\n\n"
        f"Learner State:\n{json.dumps(learner_summary)}\n\n"
        f"{conv_block}"
        f"Retrieved Knowledge Context (BM25 + Vector RRF):\n{context_blocks}\n\n"
        f"Learner Question: {query}"
    )

    ai_text, gemini_err = _call_gemini_rag(prompt)
    if ai_text:
        return {
            "answer": ai_text,
            "sources": sources,
            "mode": "gemini-rag",
            "retrieved_count": len(sources),
            "gemini_error": None,
        }

    # Deterministic grounded synthesis with explicit citations
    if not next_act and not sources:
        return {
            "answer": "You have completed every current roadmap item. Update your target role or ask about any AI/engineering topic in the knowledge base!",
            "sources": [],
            "mode": "hybrid-local-rag",
            "retrieved_count": 0,
            "gemini_error": gemini_err,
        }

    parts = []
    if "today" in lower or "what should" in lower:
        if next_act:
            parts.append(
                f"Today, {next_act['action'].lower()} **{next_act['title']}** ({next_act['estimated_hours']}h) for **{next_act['skill']}**. "
                f"Why now: {next_act['why_now']}"
            )
    elif "skip" in lower and next_act:
        parts.append(
            f"I would not skip **{next_act['skill']}** yet. {next_act['why_now']} "
            "Pass its readiness assessment (70%+) or complete the milestone to safely unlock downstream skills."
        )
    elif "struggl" in lower and next_act:
        parts.append(
            f"Break **{next_act['title']}** into 45-minute focused blocks and use 'Need revision' or retake the assessment to trigger a targeted refresher."
        )
    elif ("schedule" in lower or "week" in lower or "plan" in lower) and next_act:
        hrs = learner["weekly_hours"]
        parts.append(
            f"With {hrs}h/week for your **{learner['target_role']}** goal, allocate ~{min(hrs, max(2, round(hrs * 0.6)))}h to **{next_act['skill']}** "
            f"and {max(1, hrs - min(hrs, max(2, round(hrs * 0.6))))}h to hands-on practice + assessment."
        )

    if sources:
        top = sources[0]
        parts.append(f"From retrieved knowledge [{1}] ({top['title']}): {top['content']}")
        if len(sources) > 1:
            also = "; ".join(f"[{i}] {s['title']}" for i, s in enumerate(sources[1:], 2))
            parts.append(f"Related grounded references: {also}.")
    elif next_act:
        parts.append(f"For your {learner['target_role']} goal, the best next action is {next_act['title']}. {next_act['why_now']}")

    return {
        "answer": " ".join(parts),
        "sources": sources,
        "mode": "hybrid-local-rag",
        "retrieved_count": len(sources),
        "gemini_error": gemini_err,
    }
