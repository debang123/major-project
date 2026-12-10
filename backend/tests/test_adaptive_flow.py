"""End-to-end engine, RAG, catalog, assessment, Auth, Google Sign-In, MongoDB, and API tests."""
import io
import json
import unittest
from unittest.mock import patch
from urllib import error as urlerror
from fastapi.testclient import TestClient

from app.database import connection, init_db
from app import auth, engine, rag, store
from app.main import app


class _FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, field, direction=1):
        self._docs.sort(key=lambda d: d.get(field) or 0, reverse=(direction == -1))
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class _FakeCollection:
    def __init__(self):
        self._docs = []

    def create_index(self, *args, **kwargs):
        return None

    def _match(self, doc, filt):
        for k, v in (filt or {}).items():
            val = doc.get(k)
            if isinstance(v, dict):
                if "$ne" in v and val == v["$ne"]:
                    return False
                if "$in" in v and val not in v["$in"]:
                    return False
            elif val != v:
                return False
        return True

    def find_one(self, filt=None):
        for d in self._docs:
            if self._match(d, filt):
                return dict(d)
        return None

    def find(self, filt=None, projection=None):
        matched = [dict(d) for d in self._docs if self._match(d, filt)]
        return _FakeCursor(matched)

    def insert_one(self, doc):
        self._docs.append(dict(doc))

    def update_one(self, filt, upd, upsert=False):
        class _Res:
            matched_count = 0

        res = _Res()
        for d in self._docs:
            if self._match(d, filt):
                res.matched_count = 1
                if "$set" in upd:
                    d.update(upd["$set"])
                return res
        if upsert:
            new_doc = dict(filt)
            if "$set" in upd:
                new_doc.update(upd["$set"])
            self._docs.append(new_doc)
        return res

    def update_many(self, filt, upd):
        for d in self._docs:
            if self._match(d, filt) and "$set" in upd:
                d.update(upd["$set"])

    def delete_one(self, filt):
        for i, d in enumerate(self._docs):
            if self._match(d, filt):
                self._docs.pop(i)
                return

    def delete_many(self, filt):
        self._docs = [d for d in self._docs if not self._match(d, filt)]

    def count_documents(self, filt=None):
        return sum(1 for d in self._docs if self._match(d, filt))

    def find_one_and_update(self, filt, upd, upsert=False, return_document=None):
        target = None
        for d in self._docs:
            if self._match(d, filt):
                target = d
                break
        if target is None and upsert:
            target = dict(filt)
            target["seq"] = 0
            self._docs.append(target)
        if target is not None and "$inc" in upd:
            for k, inc in upd["$inc"].items():
                target[k] = target.get(k, 0) + inc
        return dict(target) if target else None


class _FakeMongoDB:
    def __init__(self):
        self.counters = _FakeCollection()
        self.users = _FakeCollection()
        self.user_sessions = _FakeCollection()
        self.learners = _FakeCollection()
        self.proficiencies = _FakeCollection()
        self.roadmaps = _FakeCollection()
        self.roadmap_items = _FakeCollection()
        self.assessments = _FakeCollection()
        self.feedback = _FakeCollection()
        self.progress_events = _FakeCollection()
        self.recommendation_history = _FakeCollection()
        self.adaptive_events = _FakeCollection()
        self.chat_messages = _FakeCollection()
        self.certificates = _FakeCollection()


class AdaptiveFlowTest(unittest.TestCase):
    def setUp(self):
        init_db()
        self.learner = engine.create_learner({
            "name": "Demo learner",
            "goal": "Become an AI Engineer",
            "target_role": "AI Engineer",
            "experience": "Intermediate",
            "weekly_hours": 10,
            "timeline": "6 months",
            "preferences": {"resource_type": "Mixed"},
            "proficiencies": {"Python Basics": 80, "NumPy": 70, "Statistics": 70, "Machine Learning Basics": 45},
        })

    def tearDown(self):
        c = connection()
        for table in (
            "certificates",
            "chat_messages",
            "recommendation_history",
            "adaptive_events",
            "progress_events",
            "feedback",
            "assessments",
            "roadmap_items",
            "roadmaps",
            "proficiencies",
        ):
            c.execute(
                f"DELETE FROM {table} WHERE learner_id=?"
                if table != "roadmap_items"
                else "DELETE FROM roadmap_items WHERE roadmap_id IN (SELECT id FROM roadmaps WHERE learner_id=?)",
                (self.learner,),
            )
        c.execute("DELETE FROM learners WHERE id=?", (self.learner,))
        c.commit()
        c.close()

    def test_poor_assessment_inserts_remediation_and_replans(self):
        before = engine.state(self.learner)
        ml = next(x for x in before["roadmap"] if x["skill"] == "Machine Learning Basics")
        self.assertIn(ml["status"], ("AVAILABLE", "IN_PROGRESS"))
        old = next(x["current_level"] for x in before["gaps"] if x["skill"] == "Machine Learning Basics")
        result = engine.submit_assessment(self.learner, ml["id"], {})
        after = engine.state(self.learner)
        new = next(x["current_level"] for x in after["gaps"] if x["skill"] == "Machine Learning Basics")
        remedial = next(x for x in after["roadmap"] if x["skill"] == "Machine Learning Basics" and x["is_remedial"])
        self.assertFalse(result["passed"])
        self.assertEqual(result["total"], engine.QUESTIONS_PER_ROUND)
        self.assertEqual(len(result["question_results"]), engine.QUESTIONS_PER_ROUND)
        self.assertTrue(result["weak_topics"])
        self.assertLess(new, old)
        self.assertEqual(remedial["status"], "IN_PROGRESS")
        self.assertEqual(after["next_action"]["item_id"], remedial["id"])
        engine.save_feedback(self.learner, remedial["id"], "Too Difficult", "Helpful", "Need smaller practice blocks")
        self.assertTrue(
            any(x["event_type"] == "FEEDBACK_ADAPTATION" for x in engine.state(self.learner)["adaptive_insights"])
        )
        engine.complete_item(self.learner, remedial["id"], 3)
        final = engine.state(self.learner)
        downstream = next(x for x in final["roadmap"] if x["skill"] == "Neural Networks")
        self.assertIn(downstream["status"], ("AVAILABLE", "IN_PROGRESS"))
        self.assertTrue(final["recommendations"])
        self.assertIn("Today", engine.tutor(self.learner, "What should I study today?"))

    def test_passing_5q_assessment_advances_and_gives_review(self):
        s = engine.state(self.learner)
        ml = next(x for x in s["roadmap"] if x["skill"] == "Machine Learning Basics")
        qs = engine.assessment_questions("Machine Learning Basics")
        self.assertEqual(len(qs), 5)
        pool = engine.QUESTIONS_BANK["Machine Learning Basics"]
        answers = {q["id"]: q["answer"] for q in pool[:5]}
        res = engine.submit_assessment(self.learner, ml["id"], answers, question_ids=[q["question_id"] for q in qs])
        self.assertTrue(res["passed"])
        self.assertEqual(res["score"], 100)
        self.assertEqual(res["correct"], 5)
        self.assertGreater(res["proficiency_after"], res["proficiency_before"])
        self.assertTrue(all(x["is_correct"] for x in res["question_results"]))

    def test_all_skills_have_resources_and_all_roadmaps_are_acyclic(self):
        missing = [skill for skill in engine.SKILLS if skill not in engine.RESOURCES]
        self.assertEqual(missing, [], f"Skills missing resources: {missing}")
        self.assertGreaterEqual(len(engine.ROLES), 14)
        for role in engine.ROLES:
            ordered = engine.required_skills(role)
            self.assertGreaterEqual(len(ordered), 7, f"Roadmap too short for {role}")

    def test_rag_retrieval_and_grounded_tutor(self):
        hits = rag.retrieve("How does Reciprocal Rank Fusion combine BM25 and vector search?", top_k=4)
        self.assertEqual(len(hits), 4)
        self.assertTrue(any("RRF" in h["title"] or "RAG" in h["title"] for h in hits))
        self.assertIn("vector_similarity", hits[0])
        self.assertIn("bm25_score", hits[0])

        tutor_res = engine.tutor_with_rag(self.learner, "Explain hybrid RAG and chunking")
        self.assertTrue(tutor_res["sources"])
        self.assertGreater(tutor_res["retrieved_count"], 0)
        self.assertIn("[1]", tutor_res["answer"])

    def test_role_switch_and_ai_study_plan(self):
        switched = engine.switch_role(self.learner, "GenAI & RAG Engineer")
        self.assertEqual(switched["learner"]["target_role"], "GenAI & RAG Engineer")
        skills_in_roadmap = {x["skill"] for x in switched["roadmap"]}
        self.assertIn("Vector Databases", skills_in_roadmap)
        self.assertIn("Retrieval Augmented Generation", skills_in_roadmap)

        plan = engine.generate_study_plan(self.learner)
        self.assertEqual(plan["weekly_hours"], 10)
        self.assertTrue(plan["sessions"])
        self.assertTrue(plan["rag_references"])

    def test_api_endpoints_end_to_end(self):
        client = TestClient(app)
        h = client.get("/api/health")
        self.assertEqual(h.status_code, 200)
        self.assertGreater(h.json()["rag_chunks"], 80)

        cat = client.get("/api/catalog")
        self.assertEqual(cat.status_code, 200)
        self.assertGreaterEqual(len(cat.json()["roadmaps"]), 14)
        self.assertGreaterEqual(len(cat.json()["courses"]), 100)

        rsearch = client.post(
            f"/api/learners/{self.learner}/rag/search",
            json={"query": "LoRA fine-tuning vs RAG", "top_k": 3},
        )
        self.assertEqual(rsearch.status_code, 200)
        self.assertEqual(len(rsearch.json()["results"]), 3)

        plan = client.post(f"/api/learners/{self.learner}/ai/study-plan")
        self.assertEqual(plan.status_code, 200)
        self.assertTrue(plan.json()["sessions"])

        t = client.post(
            f"/api/learners/{self.learner}/tutor",
            json={"message": "What should I study today?"},
        )
        self.assertEqual(t.status_code, 200)
        self.assertIn("sources", t.json())

        yt = client.get(f"/api/learners/{self.learner}/youtube")
        self.assertEqual(yt.status_code, 200)
        yt_list = yt.json()["youtube_courses"]
        self.assertGreaterEqual(len(yt_list), 4)
        self.assertTrue(all("youtube.com" in c["url"] for c in yt_list))

        # Multi-turn RAG Study Q&A
        c1 = client.post(
            f"/api/learners/{self.learner}/chatbot",
            json={"message": "Recommend a YouTube course for RAG", "mode": "qa"},
        )
        self.assertEqual(c1.status_code, 200)
        self.assertEqual(len(c1.json()["messages"]), 2)
        self.assertTrue(c1.json()["reply"]["meta"]["youtube_courses"])

        # Interactive Practice ("Answer & Answer") mode
        c2 = client.post(
            f"/api/learners/{self.learner}/chatbot",
            json={"message": "", "mode": "practice", "skill": "Machine Learning Basics", "action": "start_practice"},
        )
        self.assertEqual(c2.status_code, 200)
        q1 = c2.json()["reply"]["meta"]["question"]
        self.assertEqual(q1["skill"], "Machine Learning Basics")
        self.assertEqual(len(q1["options"]), 4)

        # User answers the chatbot's question and gets feedback + next question
        c3 = client.post(
            f"/api/learners/{self.learner}/chatbot",
            json={"message": q1["answer"], "mode": "practice", "skill": "Machine Learning Basics"},
        )
        self.assertEqual(c3.status_code, 200)
        reply3 = c3.json()["reply"]
        self.assertTrue(reply3["meta"]["evaluation"]["is_correct"])
        self.assertEqual(reply3["meta"]["score_summary"]["correct"], 1)
        self.assertEqual(reply3["meta"]["score_summary"]["total"], 1)
        self.assertIn("question", reply3["meta"])

        hist = client.get(f"/api/learners/{self.learner}/chatbot")
        self.assertEqual(hist.status_code, 200)
        self.assertGreaterEqual(len(hist.json()["messages"]), 4)

        cleared = client.delete(f"/api/learners/{self.learner}/chatbot")
        self.assertEqual(cleared.status_code, 200)
        self.assertEqual(cleared.json()["messages"], [])

    def test_all_63_skills_have_questions_and_100q_roadmap_assessment(self):
        # Every skill across all roadmaps has curated questions in questions.json
        missing = [s for s in engine.SKILLS if s not in engine.QUESTIONS_BANK]
        self.assertEqual(missing, [], f"Skills missing assessment questions: {missing}")
        total_qs = sum(len(v) for v in engine.QUESTIONS_BANK.values())
        self.assertGreaterEqual(total_qs, 300)

        client = TestClient(app)
        res = client.get(f"/api/learners/{self.learner}/roadmap/assessment?limit=100")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["count"], 100)
        self.assertEqual(len(data["questions"]), 100)

        # Answer all 100 roadmap/course questions correctly
        lookup = engine._all_question_lookup()
        answers = {
            q["question_id"]: lookup[q["question_id"]][1]["answer"]
            for q in data["questions"]
        }
        graded = client.post(
            f"/api/learners/{self.learner}/roadmap/assessment",
            json={"answers": answers, "question_ids": [q["question_id"] for q in data["questions"]]},
        )
        self.assertEqual(graded.status_code, 200)
        g = graded.json()
        self.assertEqual(g["score"], 100)
        self.assertEqual(g["correct"], 100)
        self.assertEqual(g["total"], 100)
        self.assertTrue(g["passed"])
        self.assertTrue(g["mastered"])
        self.assertIsNotNone(g["certificate"])
        self.assertTrue(g["skill_breakdown"])

        # Chatbot practice across Full Roadmap Courses
        chat_rm = client.post(
            f"/api/learners/{self.learner}/chatbot",
            json={"message": "", "mode": "practice", "skill": "Full Roadmap Courses", "action": "start_practice"},
        )
        self.assertEqual(chat_rm.status_code, 200)
        self.assertIn("question", chat_rm.json()["reply"]["meta"])

    def test_assessment_videos_and_80_percent_certificate_threshold(self):
        client = TestClient(app)
        s = engine.state(self.learner)
        ml = next(x for x in s["roadmap"] if x["skill"] == "Machine Learning Basics")
        qs = engine.assessment_questions("Machine Learning Basics")
        pool = engine.QUESTIONS_BANK["Machine Learning Basics"]

        # Score 60% (3/5) -> below 70% pass and below 80% certificate; videos recommended for ML
        partial_answers = {q["id"]: q["answer"] for q in pool[:3]}
        fail_res = engine.submit_assessment(
            self.learner, ml["id"], partial_answers, question_ids=[q["question_id"] for q in qs]
        )
        self.assertEqual(fail_res["score"], 60)
        self.assertFalse(fail_res["mastered"])
        self.assertIsNone(fail_res["certificate"])
        self.assertTrue(fail_res["recommended_videos"])
        self.assertEqual(fail_res["recommended_videos"][0]["skill"], "Machine Learning Basics")

        # Dashboard assessment-videos endpoint reflects weak assessment skill
        v_resp = client.get(f"/api/learners/{self.learner}/assessment-videos")
        self.assertEqual(v_resp.status_code, 200)
        self.assertTrue(any(v["skill"] == "Machine Learning Basics" for v in v_resp.json()["videos"]))

        # Score 80% (4/5) -> earns Mastery Certificate!
        qs_retry = engine.assessment_questions("Machine Learning Basics", attempt_num=1)
        by_id = {q["id"]: q["answer"] for q in pool}
        pass_80 = {q["question_id"]: by_id[q["question_id"]] for q in qs_retry[:4]}
        master_res = engine.submit_assessment(
            self.learner, ml["id"], pass_80, question_ids=[q["question_id"] for q in qs_retry]
        )
        self.assertEqual(master_res["score"], 80)
        self.assertTrue(master_res["passed"])
        self.assertTrue(master_res["mastered"])
        self.assertIsNotNone(master_res["certificate"])
        self.assertEqual(master_res["certificate"]["skill"], "Machine Learning Basics")

        certs_resp = client.get(f"/api/learners/{self.learner}/certificates")
        self.assertEqual(certs_resp.status_code, 200)
        self.assertEqual(len(certs_resp.json()["certificates"]), 1)

    def test_signup_login_idor_and_admin_apis(self):
        client = TestClient(app)
        email = f"learner_{self.learner}@example.com"
        created_learner_id = None

        try:
            # 1. Sign Up as a learner
            su = client.post(
                "/api/auth/signup",
                json={"name": "Aarav Test", "email": email, "password": "Password123"},
            )
            self.assertEqual(su.status_code, 200)
            token = su.json()["token"]
            self.assertEqual(su.json()["user"]["role"], "learner")
            headers = {"Authorization": f"Bearer {token}"}

            # 2. Creating a learner while authenticated links learner_id to user
            cr = client.post(
                "/api/learners",
                headers=headers,
                json={"goal": "Become a GenAI & RAG Engineer in 4 months at 10 hours per week"},
            )
            self.assertEqual(cr.status_code, 200)
            created_learner_id = cr.json()["learner_id"]
            self.assertEqual(cr.json()["user"]["learner_id"], created_learner_id)

            # 3. IDOR protection: cannot access another learner's data
            other = client.get(f"/api/learners/{self.learner}", headers=headers)
            self.assertEqual(other.status_code, 403)

            # Own learner data succeeds
            own = client.get(f"/api/learners/{created_learner_id}", headers=headers)
            self.assertEqual(own.status_code, 200)

            # 4. Learner cannot call Admin APIs (403); unauthenticated gets 401
            self.assertEqual(client.get("/api/admin/overview").status_code, 401)
            self.assertEqual(client.get("/api/admin/overview", headers=headers).status_code, 403)

            # 5. Log In as Learner returns saved state
            li = client.post("/api/auth/login", json={"email": email, "password": "Password123"})
            self.assertEqual(li.status_code, 200)
            self.assertEqual(li.json()["state"]["learner"]["id"], created_learner_id)

            # 6. Log In as Admin & inspect all data via Admin APIs
            adm = client.post(
                "/api/auth/login",
                json={"email": "admin@pathmind.ai", "password": "Admin@12345"},
            )
            self.assertEqual(adm.status_code, 200)
            adm_headers = {"Authorization": f"Bearer {adm.json()['token']}"}

            ov = client.get("/api/admin/overview", headers=adm_headers)
            self.assertEqual(ov.status_code, 200)
            self.assertGreaterEqual(ov.json()["stats"]["users_count"], 2)
            self.assertGreaterEqual(ov.json()["stats"]["learners_count"], 2)

            users_res = client.get("/api/admin/users", headers=adm_headers)
            self.assertEqual(users_res.status_code, 200)
            self.assertTrue(any(u["email"] == email for u in users_res.json()["users"]))

            learners_res = client.get("/api/admin/learners", headers=adm_headers)
            self.assertEqual(learners_res.status_code, 200)
            self.assertTrue(any(lr["id"] == created_learner_id for lr in learners_res.json()["learners"]))

            assess_res = client.get("/api/admin/assessments", headers=adm_headers)
            self.assertEqual(assess_res.status_code, 200)

            certs_res = client.get("/api/admin/certificates", headers=adm_headers)
            self.assertEqual(certs_res.status_code, 200)

            events_res = client.get("/api/admin/events", headers=adm_headers)
            self.assertEqual(events_res.status_code, 200)

            # Admin can inspect and delete a learner cleanly
            insp = client.get(f"/api/admin/learners/{created_learner_id}", headers=adm_headers)
            self.assertEqual(insp.status_code, 200)
            deleted = client.delete(f"/api/admin/learners/{created_learner_id}", headers=adm_headers)
            self.assertEqual(deleted.status_code, 200)
            created_learner_id = None

            # Logout revokes session
            client.post("/api/auth/logout", headers=headers)
            self.assertEqual(client.get("/api/auth/me", headers=headers).status_code, 401)
        finally:
            c = connection()
            if created_learner_id:
                c.execute("DELETE FROM learners WHERE id=?", (created_learner_id,))
            c.execute("DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM users WHERE email=?)", (email,))
            c.execute("DELETE FROM users WHERE email=?", (email,))
            c.commit()
            c.close()

    def test_google_signin_and_mongodb_store(self):
        fake_db = _FakeMongoDB()
        store.set_mongo_db_for_tests(fake_db)
        try:
            init_db()
            auth.ensure_default_admin()
            client = TestClient(app)

            health = client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json()["database"], "mongodb")

            # Google Sign-In flow (mocking external Google tokeninfo call)
            with patch.object(
                auth,
                "verify_google_id_token",
                return_value={
                    "email": "priya.google@gmail.com",
                    "name": "Priya Nair",
                    "sub": "google-sub-999",
                    "picture": "https://example.com/avatar.png",
                },
            ):
                g1 = client.post("/api/auth/google", json={"credential": "fake.google.jwt.token"})
                self.assertEqual(g1.status_code, 200)
                token = g1.json()["token"]
                self.assertEqual(g1.json()["user"]["auth_provider"], "google")
                self.assertEqual(g1.json()["user"]["email"], "priya.google@gmail.com")
                headers = {"Authorization": f"Bearer {token}"}

                # Create learner profile stored in MongoDB and linked to Google user
                cr = client.post(
                    "/api/learners",
                    headers=headers,
                    json={"goal": "Become an AI Engineer in 6 months at 10 hours per week"},
                )
                self.assertEqual(cr.status_code, 200)
                lid = cr.json()["learner_id"]
                self.assertEqual(cr.json()["user"]["learner_id"], lid)
                self.assertEqual(fake_db.learners.count_documents({}), 1)
                self.assertGreater(fake_db.roadmap_items.count_documents({}), 5)

                # Pass a 5-Q assessment in MongoDB & earn an 80%+ Certificate
                st = cr.json()["state"]
                py_item = next(x for x in st["roadmap"] if x["skill"] == "Python Basics")
                qs = engine.assessment_questions("Python Basics")
                ans = {q["id"]: q["answer"] for q in engine.QUESTIONS_BANK["Python Basics"][:5]}
                assess_res = client.post(
                    f"/api/learners/{lid}/roadmap/items/{py_item['id']}/assessment",
                    headers=headers,
                    json={"answers": ans, "question_ids": [q["question_id"] for q in qs]},
                )
                self.assertEqual(assess_res.status_code, 200)
                self.assertTrue(assess_res.json()["mastered"])
                self.assertEqual(fake_db.certificates.count_documents({}), 1)

                # Admin logs into MongoDB backend and inspects overview + learners
                adm = client.post(
                    "/api/auth/login",
                    json={"email": "admin@pathmind.ai", "password": "Admin@12345"},
                )
                self.assertEqual(adm.status_code, 200)
                adm_h = {"Authorization": f"Bearer {adm.json()['token']}"}
                ov = client.get("/api/admin/overview", headers=adm_h)
                self.assertEqual(ov.status_code, 200)
                self.assertEqual(ov.json()["stats"]["learners_count"], 1)
                self.assertEqual(ov.json()["stats"]["certificates_count"], 1)

                # Second Google login restores saved learner state
                g2 = client.post("/api/auth/google", json={"credential": "fake.google.jwt.token"})
                self.assertEqual(g2.status_code, 200)
                self.assertEqual(g2.json()["state"]["learner"]["id"], lid)
        finally:
            store.set_mongo_db_for_tests(None)

    def test_gemini_model_env_chat_context_and_error_fallback(self):
        client = TestClient(app)
        seen_urls = []
        seen_prompts = []

        class _FakeHTTPResp:
            def __init__(self, body: dict):
                self._raw = json.dumps(body).encode("utf-8")

            def read(self):
                return self._raw

        def fake_urlopen(req, timeout=10):
            seen_urls.append(req.full_url)
            payload = json.loads(req.data.decode("utf-8"))
            seen_prompts.append(payload["contents"][0]["parts"][0]["text"])
            return _FakeHTTPResp({"candidates": [{"content": {"parts": [{"text": "Grounded Gemini reply [1]."}]}}]})

        with patch.dict(
            "os.environ",
            {"GEMINI_API_KEY": "AIzaFakeTestKey123", "GEMINI_MODEL": "models/gemini-flash-latest"},
        ):
            h = client.get("/api/health")
            self.assertEqual(h.status_code, 200)
            self.assertTrue(h.json()["gemini_configured"])
            self.assertEqual(h.json()["gemini_model"], "models/gemini-flash-latest")

            with patch.object(rag.urlrequest, "urlopen", side_effect=fake_urlopen):
                r1 = client.post(
                    f"/api/learners/{self.learner}/chatbot",
                    json={"message": "What is Python?", "mode": "qa"},
                )
                self.assertEqual(r1.status_code, 200)
                self.assertEqual(r1.json()["reply"]["meta"]["mode"], "gemini-rag")
                self.assertIsNone(r1.json()["reply"]["meta"]["gemini_error"])
                self.assertIn("models/gemini-flash-latest:generateContent", seen_urls[0])

                r2 = client.post(
                    f"/api/learners/{self.learner}/chatbot",
                    json={"message": "Give a follow-up example", "mode": "qa"},
                )
                self.assertEqual(r2.status_code, 200)
                self.assertIn("What is Python?", seen_prompts[-1])

            def fake_http_err(req, timeout=10):
                err_body = io.BytesIO(json.dumps({"error": {"message": "API key not valid."}}).encode("utf-8"))
                raise urlerror.HTTPError(
                    req.full_url,
                    400,
                    "Bad Request",
                    {},
                    err_body,
                )

            with patch.object(rag.urlrequest, "urlopen", side_effect=fake_http_err):
                r3 = client.post(
                    f"/api/learners/{self.learner}/chatbot",
                    json={"message": "Still works offline?", "mode": "qa"},
                )
                self.assertEqual(r3.status_code, 200)
                meta3 = r3.json()["reply"]["meta"]
                self.assertEqual(meta3["mode"], "hybrid-local-rag")
                self.assertIn("API key not valid.", meta3["gemini_error"])

            # Verify HTTP 503 on primary model transparently fails over to fallback model
            def fake_503_then_ok(req, timeout=10):
                if "gemini-flash-latest:generateContent" in req.full_url:
                    err_body = io.BytesIO(json.dumps({"error": {"message": "High demand."}}).encode("utf-8"))
                    raise urlerror.HTTPError(req.full_url, 503, "Service Unavailable", {}, err_body)
                return _FakeHTTPResp({"candidates": [{"content": {"parts": [{"text": "Recovered on fallback model [1]."}]}}]})

            with patch.object(rag.urlrequest, "urlopen", side_effect=fake_503_then_ok):
                r4 = client.post(
                    f"/api/learners/{self.learner}/chatbot",
                    json={"message": "Retry on demand spike?", "mode": "qa"},
                )
                self.assertEqual(r4.status_code, 200)
                self.assertEqual(r4.json()["reply"]["meta"]["mode"], "gemini-rag")
                self.assertIn("Recovered on fallback model", r4.json()["reply"]["content"])


if __name__ == "__main__":
    unittest.main()
