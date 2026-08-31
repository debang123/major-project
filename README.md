# Pathmind AI

### AI-Powered Personalized Learning Path Recommender

![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Persistent_State-003B57?logo=sqlite&logoColor=white)
![NetworkX](https://img.shields.io/badge/NetworkX-Prerequisites-333333)
![BM25](https://img.shields.io/badge/Retrieval-BM25-5C2D91)
![RRF](https://img.shields.io/badge/Ranking-RRF-5C2D91)

Pathmind AI turns a learner's natural-language career goal, current skills, proficiency, preferences, learning history, and progress into a persistent, prerequisite-aware learning path. It ranks curated resources, tracks evidence, and changes the next action when assessments or feedback indicate the path should adapt.

> **We don't just recommend what to learn. We continuously determine what the learner should learn next, why they should learn it, and how their path should change as they learn.**

## Contents

- [Problem and solution](#problem-and-solution)
- [Why Pathmind AI](#why-pathmind-ai)
- [Features](#key-features)
- [Personalization and ranking](#personalization-engine)
- [Prerequisites and adaptation](#prerequisite-graph-and-adaptive-learning)
- [Architecture and data](#architecture-and-data-flow)
- [API and demo](#api-and-demo)
- [Setup and testing](#setup-testing-and-fallbacks)
- [HCL mapping](#hcl-problem-statement--implementation-mapping)
- [Limitations and future work](#limitations-and-future-work)

## Problem and solution

### The problem

Learners face thousands of resources but still struggle with the harder question: **what should I learn first, next, and why?** Most recommenders return isolated courses. They rarely account for a learner's starting level, target role, prerequisites, available time, assessment performance, or feedback. A static list is especially weak when a learner progresses faster than expected or gets stuck.

### The solution

Pathmind AI is a full learning-path prototype, not an LLM-only recommender. It stores learner state in SQLite, derives required skills for a target role, calculates proficiency gaps, protects prerequisite order, retrieves and ranks resources, then adapts the roadmap after new evidence.

~~~text
Learner Goal
      ↓
Learner Profile
      ↓
Skill Proficiency → Skill Gaps
      ↓
Prerequisite Rules / Graph
      ↓
Hybrid Recommendation (BM25 + RRF + learner signals)
      ↓
Personalized Roadmap
      ↓
Learning Activity + Assessment + Feedback
      ↓
Adaptive Events, Updated State, Next Best Action
~~~

| Stage | What the implementation does |
| --- | --- |
| Profile | Parses role, known-skill aliases, experience, timeline, and weekly hours from an onboarding message; the learner confirms the profile in the UI. |
| Skill model | Stores current and required skill levels, then ranks gaps by priority. |
| Sequencing | Builds roadmap items with prerequisite lists and states such as LOCKED, IN_PROGRESS, COMPLETED, and NEEDS_REVIEW. |
| Retrieval and ranking | Retrieves resources from the curated catalog with BM25, fuses BM25 and skill-gap ranks with RRF, then applies learner-specific scoring. |
| Adaptation | Records assessments and feedback, changes proficiency/state, inserts remedial practice when warranted, and updates the next action. |

## Why Pathmind AI?

| Traditional recommender | Pathmind AI |
| --- | --- |
| Recommends individual resources | Builds an ordered roadmap of learning resources |
| Primarily content similarity | Combines goal, skill gaps, prerequisites, time, difficulty, preferences, feedback, and assessment evidence |
| Static results | Recomputes recommendations after relevant learning signals |
| Minimal learner memory | Persists profiles, proficiencies, roadmaps, events, attempts, feedback, and recommendation history |
| No meaningful assessment loop | Assessment results update proficiency and can create remediation |
| Generic “recommended for you” | Returns an explicit reason and score-breakdown fields |
| No clear immediate action | Produces one dynamic **Next Best Action** |

## Key features

### Conversational goal understanding

The onboarding message accepts natural language such as:

> “I am a 3rd year CSE student. I know Python and basic ML. I want to become an AI Engineer in 6 months and can study 10 hours per week.”

The deterministic parser identifies a target role, experience level, mentioned skills, weekly capacity, and timeline. Role inference and alias handling are deliberately transparent rather than delegated to an LLM.

### Learner profile, proficiency, and gaps

Persisted profile fields include name, background, goal, target role, experience, interests, preferences, weekly hours, timeline, and self-reported proficiencies. Each role skill stores a current level, required level, evidence, and update time. Gap priority gives additional weight to advanced skills.

### Prerequisite-aware roadmap

Each roadmap item carries its skill, selected resource, prerequisites, estimated hours, priority, reason, and status. A locked item cannot be completed, assessed, or given feedback until it becomes available. The engine selects a single active item; remedial items take priority over ordinary available work.

### Hybrid recommendation engine

The catalog is curated JSON metadata: skill, title, type, difficulty, URL, and estimated hours. Ranking combines:

- BM25 lexical relevance to the learner goal, role, skills, interests, and preferred resource type
- Reciprocal Rank Fusion (RRF) of BM25 and skill-gap rankings
- required-role relevance and current skill-gap priority
- prerequisite readiness
- difficulty and weekly-time fit
- resource-type preference
- latest assessment signal
- completed-resource exclusion and negative-feedback penalty

The returned recommendation includes resource metadata, score, matched skill, gap addressed, prerequisite status, estimated time, difficulty, reason, and an inspectable partial score breakdown.

### Assessment and evidence-backed adaptation

The assessment endpoint serves two questions per roadmap skill: skill-specific questions for Python Basics and Machine Learning Basics, and a generic readiness check for other skills. Scores update proficiency using bounded evidence rules:

| Assessment score | Proficiency change | Item outcome |
| --- | --- | --- |
| 90%+ | +12 | Completed |
| 70–89% | +7 | Completed |
| 55–69% | +2 | Needs review |
| 30–54% | −8 | Needs review |
| Below 30% | −15 | Needs review |

A score below 70% sets the item to NEEDS_REVIEW, records an adaptive event, and inserts one high-priority remedial practice block for that skill.

### Feedback-driven adaptation

| Signal | Actual state change |
| --- | --- |
| Easy / Too Easy | Increases skill confidence by 5. |
| Already Known | Increases skill confidence by 15, capped at 100. |
| Difficult / Too Difficult | Decreases confidence by 5, marks the item NEEDS_REVIEW, and inserts remedial practice. |
| Need More Practice | Inserts a remedial practice block. |
| Not Helpful | Records an adaptive event and penalizes that resource in later ranking. |

All feedback and resulting adaptation messages are persisted. Completing a remedial block completes the matching review item and reevaluates downstream availability.

### Next Best Action, explanations, and dashboard

The engine chooses the active IN_PROGRESS item, or the best available item, and returns its action, resource, skill, urgency, estimated hours, why-now explanation, and expected impact. The React dashboard makes this the most prominent section, alongside progress, capacity-based plan estimate, skill gaps, recommendation explanations, roadmap state, adaptive-event trail, and tutor.

### Context-aware tutor with optional Gemini

The tutor receives the persisted goal, target role, top gaps, next action, recent assessments, and recent feedback. Without an API key it gives deterministic learner-specific answers for prompts such as “What should I study today?”, “Can I skip this?”, and “I’m struggling.”

When GEMINI_API_KEY is configured, the backend calls Gemini 2.0 Flash for a concise explanation using that same deterministic context. A five-second timeout, malformed-response handling, or provider failure falls back to the deterministic tutor; Gemini does **not** determine ranking or state transitions.

## Personalization engine

~~~text
Goal + Current Skills + Proficiency + Skill Gaps
     + Preferences + Weekly Hours + Interests
     + Assessments + Feedback + Completed History
     + Prerequisites
                         ↓
             Personalized Recommendation
~~~

- **Goal and role:** select the required role-skill path.
- **Current skill/proficiency:** determine whether the learner is already ready or still has a gap.
- **Gap priority:** targets the most important unmet skills first.
- **Prerequisites:** prevents unsafe sequencing and labels candidate readiness.
- **Time and difficulty:** favors resources closer to the learner's capacity and experience.
- **Preferences/interests:** participate in the lexical query and resource-type fit.
- **Assessment and feedback:** carry learning evidence into later scores.
- **Completion history:** completed resource keys are excluded from candidate recommendations.

## Hybrid recommendation engine

BM25 retrieves catalog entries from lexical overlap between the generated learner query and resource metadata. In this implementation that metadata contains skill, title, resource type, and difficulty.

RRF then merges two ordered lists: the BM25 list and the skill-gap-priority list. It adds 1 / (60 + rank) for each source rank, providing a stable way to reward resources that rank well across both retrieval signals.

~~~text
Learner Query
      │
      ├── BM25 Retrieval
      ├── Skill-Gap Ranking
      │          │
      └──── RRF Fusion ────┐
                            ↓
  Prerequisite Fit • Difficulty • Time • Preferences
  Assessment Evidence • Feedback Penalty • Completion Exclusion
                            ↓
                 Hybrid Score and Reason
                            ↓
             Personalized Recommendations
~~~

This is deterministic information retrieval and scoring, not a trained machine-learning recommender. That separation is intentional: constraints and ranking remain reliable even when Gemini is unavailable.

## Prerequisite graph and adaptive learning

### Prerequisite graph

NetworkX is used to build the general skills dependency graph from backend/data/skills.json. For AI Engineer, a focused role-specific prerequisite map supplies the core sequence. Non-special-cased roles include all required skills and their graph ancestors, then receive a topological order.

~~~text
Python Basics → NumPy
      │
      └───────────────┐
Statistics ───────────┴→ Machine Learning Basics → Neural Networks → Deep Learning
                                                                    ↓
                                                       Natural Language Processing
                                                                    ↓
                                             Large Language Models → RAG
~~~

An item is LOCKED until every listed prerequisite skill is completed. When prerequisites are satisfied it becomes AVAILABLE; the highest-priority available item is IN_PROGRESS. Weak evidence produces NEEDS_REVIEW, while remediation protects downstream work until it is complete.

### Adaptive learning loop

~~~text
Learning activity
      ↓
Assessment or feedback
      ↓
Persisted evidence and proficiency update
      ↓
Review/remediation and state refresh
      ↓
Recommendation reranking
      ↓
Updated Next Best Action + dashboard insight
~~~

For example, if a learner takes a Machine Learning Basics assessment with no correct answers, the current proficiency decreases by 15 points, never below 0. The item becomes NEEDS_REVIEW and “Review Machine Learning Basics fundamentals” is inserted as an active remedial block. Completing that block completes the matching review and makes downstream prerequisite checks run again. Exact levels depend on the learner's state; the UI's adaptive insight is generated from stored before/after values.

## Architecture and data flow

~~~mermaid
flowchart TD
    A[Learner] --> B[React + Vite frontend]
    B --> C[FastAPI API]
    C --> D[Profile / role parser]
    D --> E[Proficiency and skill-gap engine]
    E --> F[NetworkX prerequisite logic]
    F --> G[BM25 + RRF hybrid ranking]
    G --> H[Roadmap and Next Best Action]
    H --> I[Learning actions, assessments, feedback]
    I --> J[Adaptive state transitions]
    J --> E
    J --> G
    C <--> K[(SQLite learner state)]
    C --> L[Optional Gemini tutor explanation]
~~~

### Data flow

1. The learner submits a natural-language goal.
2. The frontend shows the parsed profile for confirmation.
3. FastAPI creates the learner and stores proficiencies in SQLite.
4. Required role skills and gaps are calculated.
5. Prerequisite logic creates valid roadmap states.
6. BM25 retrieves catalog candidates; RRF and learner signals rank them.
7. The engine stores recommendation history and produces the roadmap.
8. Progress, assessment, and feedback create persisted evidence.
9. The engine refreshes states, reranks recommendations where applicable, records adaptive events, and returns the revised dashboard state.

### Persistence

backend/learnpath.db is the source of truth. init_db() creates these tables:

| Table | Purpose |
| --- | --- |
| learners | Profile, goal, role, preferences, timeline, capacity |
| proficiencies | Current/required level and evidence per learner skill |
| roadmaps, roadmap_items | Roadmap version and item status/resource/prerequisites |
| assessments | Scores, answers, and assessment timestamps |
| feedback | Difficulty/usefulness/note signals |
| progress_events | Completion events and recorded hours |
| recommendation_history | Scored recommendations plus selected/completed/feedback fields |
| adaptive_events | Data-backed explanations of path changes |

## Project structure and technology stack

~~~text
merge/
├── README.md
├── .gitignore
├── backend/
│   ├── app/
│   │   ├── database.py       # SQLite schema, connections, catalog loading
│   │   ├── engine.py         # profiling, gaps, BM25/RRF, roadmap, adaptation, tutor
│   │   └── main.py           # FastAPI routes and Pydantic validation
│   ├── data/
│   │   ├── roles.json
│   │   ├── skills.json
│   │   ├── resources.json
│   │   └── projects.json     # curated data; not yet in roadmap ranking
│   ├── tests/
│   │   └── test_adaptive_flow.py
│   ├── requirements.txt
│   └── learnpath.db
└── frontend/
    ├── src/
    │   ├── main.jsx          # React application and dashboard
    │   ├── style.css
    │   └── polish.css
    ├── package.json
    └── index.html
~~~

| Layer | Technology | Purpose |
| --- | --- | --- |
| Frontend | React, Vite, lucide-react | Interactive onboarding and learning dashboard |
| Backend | Python, FastAPI, Pydantic | API layer, validation, and application logic |
| Persistence | SQLite | Durable learner state and adaptive history |
| Graph | NetworkX | Dependency closure and topological ordering for general role paths |
| Retrieval | In-process BM25 | Lexical matching of learner query to resource metadata |
| Ranking | RRF + deterministic hybrid score | Fuses retrieval lists and learner-specific signals |
| Optional AI | Gemini 2.0 Flash via REST | Contextual tutor/explanation wording only |

## API and demo

### Key API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /api/onboarding/parse | Parse an onboarding message into a draft profile. |
| POST | /api/learners | Create learner, persist state, and generate a roadmap. |
| GET | /api/learners/{learner_id} | Return complete dashboard state: learner, gaps, roadmap, recommendations, events, stats, feedback, and assessments. |
| PUT | /api/learners/{learner_id} | Update profile/goal and re-plan; a role change resets role proficiencies. |
| POST | /api/learners/{learner_id}/roadmap/regenerate | Regenerate the roadmap while preserving completed skills. |
| GET/POST | /api/learners/{learner_id}/roadmap/items/{item_id}/assessment | Get questions or submit answers. |
| POST | /api/learners/{learner_id}/roadmap/items/{item_id}/complete | Complete an unlocked item with optional hours. |
| POST | /api/learners/{learner_id}/roadmap/items/{item_id}/feedback | Submit validated difficulty/usefulness feedback. |
| POST | /api/learners/{learner_id}/tutor | Ask the context-aware tutor. |

Example requests:

~~~json
POST /api/onboarding/parse
{ "message": "I know Python and basic ML. I want to become an AI Engineer in 6 months and can study 10 hours per week." }
~~~

~~~json
POST /api/learners/1/roadmap/items/3/feedback
{ "difficulty": "Too Difficult", "usefulness": "Helpful", "note": "Need a targeted refresher" }
~~~

### Judge demo walkthrough

1. Start both servers and open http://localhost:5173.
2. Use the default onboarding text shown on the landing page.
3. Confirm the extracted role, known skills, timeline, and 10 weekly hours.
4. Inspect **Skill Development**, **Hybrid Recommendations**, and the locked/active roadmap.
5. Open the active item's assessment and intentionally select incorrect answers.
6. Submit it. Observe the score, reduced proficiency, NEEDS_REVIEW state, remedial block, and **Your learning path changed** event.
7. Notice **Next Best Action** now points to the remedial item with high urgency.
8. Submit Need revision / Too Difficult feedback from an unlocked roadmap item to see the feedback adaptation event.
9. Complete the remedial item and observe downstream availability being reevaluated.
10. Ask the tutor: “What should I study today?” The response cites the learner-specific active action and reason.

## Setup, testing, and fallbacks

### Prerequisites

- Python 3.10+ (the project uses FastAPI, Pydantic, NetworkX, and standard Python)
- Node.js and npm

### Run locally

~~~bash
git clone <your-repository-url>
cd merge
~~~

Terminal 1 — backend:

~~~bash
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
~~~

Terminal 2 — frontend:

~~~bash
cd frontend
npm install
npm run dev
~~~

Open http://localhost:5173. FastAPI serves on http://127.0.0.1:8000; CORS is configured for local Vite origins.

### Optional environment variable

| Variable | Required? | Effect |
| --- | --- | --- |
| GEMINI_API_KEY | No | Enables Gemini Flash tutor explanations. Core profile parsing, ranking, roadmap, assessment, feedback, and deterministic tutor replies work without it. |

Export the key through the backend process environment; .gitignore excludes .env files if your local environment tooling uses one. No key is sent to the frontend.

### Testing

The repository contains an end-to-end engine test:

~~~bash
cd backend
python -m unittest discover -s tests -v
~~~

test_adaptive_flow.py asserts actual state changes: a poor Machine Learning Basics assessment lowers proficiency, creates and prioritizes remediation, feedback creates an adaptive event, remediation completion reevaluates Neural Networks availability, recommendations remain available, and the tutor responds with contextual “Today” guidance.

Build the frontend with:

~~~bash
cd frontend
npm run build
~~~

### Product preview

No screenshots are currently stored in the repository. Add a small set of onboarding, dashboard, adaptation-event, and tutor screenshots here before a public submission if desired.

## HCL Problem Statement → Implementation Mapping

| HCL requirement | Implementation |
| --- | --- |
| Conversational interface | React onboarding accepts natural-language goals; profile_from_text() parses a draft. |
| Learner profiling | learners table plus confirmation form stores role, experience, time, timeline, preferences, interests, and known skills. |
| Interests and goals | Persisted profile fields are used in the retrieval query and role-skill selection. |
| Previous learning history | Completion, assessments, feedback, recommendation history, and adaptive events persist in SQLite. |
| Skill-gap identification | skill_gaps() compares current and required proficiency. |
| Course/resource recommendations | Curated resource catalog is retrieved with BM25 and ranked with RRF/hybrid score. |
| Project recommendations | backend/data/projects.json is included as a curated catalog, but is not yet wired into roadmap/ranking flow. |
| Assessments | Roadmap-item question and submission endpoints persist scores and update proficiency. |
| Personalized roadmap | regenerate() chooses resource blocks by role, gaps, preference, capacity, and prerequisites. |
| Prerequisites | NetworkX general graph, AI-role prerequisite map, and enforced item states. |
| Milestones | Ordered roadmap items with progress, estimated hours, priority, and status. |
| Recommendation explanations | Each recommendation contains a reason, readiness, gap addressed, and score breakdown. |
| Adaptive feedback | Validated feedback changes confidence, remediation, or ranking penalty and writes adaptive events. |
| Progress adaptation | Completion and assessment outcomes refresh roadmap availability and next action. |
| AI assistant | Context-aware deterministic tutor with optional Gemini explanation provider. |
| Dashboard | React dashboard presents goal, progress, gaps, roadmap, recommendations, adaptive insights, and tutor. |

## What makes this technically interesting?

1. A compact but real **BM25 + RRF hybrid ranking** layer, rather than an opaque static list.
2. **Prerequisite-aware sequencing** backed by NetworkX and enforced roadmap states.
3. **Persistent learner state** that makes adaptation reproducible.
4. **Evidence-weighted proficiency** rather than a fixed completion bonus.
5. **Assessment- and feedback-driven remediation** that visibly changes the path.
6. Explainable ranking and a single, dynamic **Next Best Action**.
7. An optional AI explanation layer that cannot break deterministic learning constraints.

## Limitations and future work

### Current limitations

- The resource catalog is curated and intentionally small; it is not live course search.
- The projects catalog is present but not integrated into ranking/roadmap creation.
- Assessments currently use two questions per skill and are primarily readiness checks.
- SQLite and local CORS configuration target a prototype/local deployment.
- Gemini only enhances tutor wording; without a valid key/network it falls back by design.
- There is one engine-level adaptive-flow test, not a full browser or load-test suite.

### Future work

- Integrate projects as ranked roadmap activities.
- Add a larger, versioned catalog with provider metadata and deduplication.
- Add richer skill assessments, repeated evidence aggregation, and spaced practice.
- Add authenticated multi-learner deployment with a managed database.
- Add recommendation-quality evaluation datasets and analytics.
- Add multilingual tutoring and accessibility-focused UI testing.

---

Built as an HCL hackathon prototype for **adaptive, explainable, prerequisite-aware learning paths**.
