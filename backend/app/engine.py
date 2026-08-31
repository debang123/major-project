"""Hybrid deterministic retrieval/ranking with optional AI-ready explanations."""
import json, math, os, re
from urllib import request as urlrequest
from collections import Counter
import networkx as nx
from .database import connection, catalog

SKILLS=catalog("skills.json"); ROLES=catalog("roles.json"); RESOURCES=catalog("resources.json")
ALIASES={"python":"Python Basics","machine learning":"Machine Learning Basics","ml":"Machine Learning Basics","deep learning":"Deep Learning","llm":"Large Language Models","rag":"Retrieval Augmented Generation","numpy":"NumPy","pandas":"Pandas","statistics":"Statistics","sql":"SQL","pytorch":"PyTorch"}
ROLE_REQUIREMENTS={"AI Engineer":["Python Basics","NumPy","Statistics","Machine Learning Basics","Neural Networks","Deep Learning","Natural Language Processing","Large Language Models","Retrieval Augmented Generation","Prompt Engineering","Linux Basics","Docker","CI/CD"],"Machine Learning Engineer":["Python Basics","NumPy","Pandas","Statistics","Machine Learning Basics","Supervised Learning","Model Evaluation","Neural Networks","Deep Learning","PyTorch","Docker"],"Data Scientist":["Python Basics","SQL","NumPy","Pandas","Statistics","Data Visualization","Machine Learning Basics","Supervised Learning","Unsupervised Learning"]}
ROLE_PREREQUISITES={"AI Engineer":{"NumPy":["Python Basics"],"Machine Learning Basics":["Python Basics","Statistics"],"Neural Networks":["Machine Learning Basics"],"Deep Learning":["Neural Networks"],"Natural Language Processing":["Deep Learning"],"Large Language Models":["Natural Language Processing"],"Retrieval Augmented Generation":["Large Language Models","Python Basics"],"Docker":["Linux Basics"],"CI/CD":["Docker"]}}
DIFFICULTY={"Beginner":1,"Intermediate":2,"Advanced":3}
def rows(c,q,p=()): return [dict(r) for r in c.execute(q,p).fetchall()]
def event(c,l,k,m,d=None): c.execute("INSERT INTO adaptive_events(learner_id,event_type,message,details) VALUES(?,?,?,?)",(l,k,m,json.dumps(d or {})))
def role_for(t):
 t=t.lower()
 for r in ROLES:
  if r.lower() in t:return r
 return "Data Scientist" if "data scientist" in t else "Machine Learning Engineer" if "machine learning" in t else "AI Engineer" if any(x in t for x in("ai","artificial intelligence","model")) else "Full Stack Developer"
def profile_from_text(m):
 lower=m.lower(); known=[s for t,s in ALIASES.items() if re.search(r"\b"+re.escape(t)+r"\b",lower)]; exp="Advanced" if any(x in lower for x in("advanced","professional","years of experience")) else "Intermediate" if any(x in lower for x in("basic","intermediate","3rd year","college")) else "Beginner"; h=re.search(r"(\d+)\s*hours?\s*(?:per|a)?\s*week",lower); months=re.search(r"(\d+)\s*months?",lower)
 return {"name":"Learner","background":"","goal":m.strip(),"target_role":role_for(m),"experience":exp,"interests":[],"preferences":{"resource_type":"Mixed","difficulty":"Adaptive","learning_style":"Project Based"},"weekly_hours":max(1,int(h.group(1))) if h else 8,"timeline":f"{months.group(1)} months" if months else "6 months","proficiencies":{s:(75 if s=="Python Basics" else 45 if s=="Machine Learning Basics" and "basic" in lower else 60 if exp=="Intermediate" else 35) for s in known}}
def required_skills(role):
 wanted=ROLE_REQUIREMENTS.get(role,ROLES.get(role,ROLES["AI Engineer"])["required_skills"])
 if role in ROLE_PREREQUISITES:return wanted
 g=nx.DiGraph();g.add_nodes_from(SKILLS)
 for s,d in SKILLS.items():g.add_edges_from((p,s) for p in d["prerequisites"] if p in SKILLS)
 nodes=set(wanted)
 for s in wanted:nodes.update(nx.ancestors(g,s))
 return list(nx.topological_sort(g.subgraph(nodes)))
def prerequisites(s,r):return ROLE_PREREQUISITES.get(r,{}).get(s,SKILLS[s]["prerequisites"])
def seed_proficiencies(c,l,p,reset=False):
 if reset:c.execute("DELETE FROM proficiencies WHERE learner_id=?",(l,))
 for s in required_skills(p["target_role"]):
  supplied=p.get("proficiencies",{}); existing=c.execute("SELECT current_level FROM proficiencies WHERE learner_id=? AND skill=?",(l,s)).fetchone(); level=float(supplied.get(s,existing[0] if existing and s not in supplied else 0)); target=80 if SKILLS[s]["difficulty"]=="Advanced" else 70 if SKILLS[s]["difficulty"]=="Intermediate" else 60
  c.execute("INSERT OR REPLACE INTO proficiencies(learner_id,skill,current_level,required_level,evidence) VALUES(?,?,?,?,?)",(l,s,min(100,max(0,level)),target,json.dumps(["self-reported"] if level else [])))
def create_learner(payload):
 p={**profile_from_text(payload.get("goal","")),**payload}
 if not p.get("goal","").strip():raise ValueError("A learning goal is required.")
 c=connection(); l=c.execute("INSERT INTO learners(name,background,goal,target_role,experience,interests,preferences,weekly_hours,timeline) VALUES(?,?,?,?,?,?,?,?,?)",(p.get("name","Learner"),p.get("background",""),p["goal"],p.get("target_role") or role_for(p["goal"]),p.get("experience","Beginner"),json.dumps(p.get("interests",[])),json.dumps(p.get("preferences",{})),int(p.get("weekly_hours",8)),p.get("timeline","6 months"))).lastrowid; seed_proficiencies(c,l,p);event(c,l,"PROFILE_CREATED",f"Learning path created for {p.get('target_role') or role_for(p['goal'])}.");c.commit();c.close();regenerate(l);return l
def skill_gaps(l):
 c=connection();result=rows(c,"SELECT skill,current_level,required_level,evidence FROM proficiencies WHERE learner_id=?",(l,));c.close()
 for r in result:r["evidence"]=json.loads(r["evidence"]);r["gap"]=round(max(0,r["required_level"]-r["current_level"]),1);r["priority"]=round(r["gap"]*(1.2 if SKILLS[r["skill"]]["difficulty"]=="Advanced" else 1),1);r["status"]="Strong" if not r["gap"] else "Needs Improvement" if r["gap"]<35 else "Major Gap"
 return sorted(result,key=lambda x:x["priority"],reverse=True)
def toks(x):return re.findall(r"[a-z0-9]+",x.lower())
CATALOG=[{**r,"skill":s,"resource_key":r.get("url") or s+":"+r["title"],"text":f"{s} {r['title']} {r['type']} {r['difficulty']}"} for s,rs in RESOURCES.items() for r in (rs if isinstance(rs,list) else [rs])]
def bm25(query,candidates):
 q=toks(query);docs=[toks(x["text"]) for x in candidates];n=len(docs);avg=sum(map(len,docs))/max(n,1);df=Counter(t for d in docs for t in set(d));out=[]
 for x,d in zip(candidates,docs):
  tf=Counter(d);score=sum(math.log(1+(n-df[t]+.5)/(df[t]+.5))*((tf[t]*2)/(tf[t]+1.2*(.25+.75*len(d)/max(avg,1)))) for t in q if t in tf);out.append((x,score))
 return sorted(out,key=lambda x:x[1],reverse=True)
def recommendations(l,limit=8,record=False):
 c=connection();learner=dict(c.execute("SELECT * FROM learners WHERE id=?",(l,)).fetchone());prefs=json.loads(learner["preferences"]);interests=json.loads(learner["interests"]);done={x[0] for x in c.execute("SELECT resource_key FROM recommendation_history WHERE learner_id=? AND completed=1",(l,))};poor={x[0] for x in c.execute("SELECT resource_key FROM recommendation_history WHERE learner_id=? AND feedback IN ('Not Helpful','Difficult','Too Difficult')",(l,))};assessment={x["skill"]:x["score"] for x in rows(c,"SELECT skill,score FROM assessments WHERE learner_id=? ORDER BY id DESC",(l,))};c.close();gaps={x["skill"]:x for x in skill_gaps(l)};required=set(required_skills(learner["target_role"]));items=[x for x in CATALOG if x["skill"] in required and x["resource_key"] not in done];rank=bm25(" ".join([learner["goal"],learner["target_role"],*gaps,*interests,prefs.get("resource_type","Mixed")]),items);b={x[0]["resource_key"]:x[1] for x in rank};gaprank=sorted(((x["resource_key"],gaps[x["skill"]]["priority"]) for x in items),key=lambda x:x[1],reverse=True);rrf=Counter()
 for ranking in ([[x[0]["resource_key"] for x in rank],[x[0] for x in gaprank]]):
  for i,key in enumerate(ranking,1):rrf[key]+=1/(60+i)
 mb=max(b.values(),default=1) or 1;mr=max(rrf.values(),default=1);out=[]
 for x in items:
  gap=gaps[x["skill"]];ready=all(gaps.get(p,{"gap":100})["gap"]<=0 for p in prerequisites(x["skill"],learner["target_role"]));diff=100-abs(DIFFICULTY[x["difficulty"]]-(1 if learner["experience"]=="Beginner" else 2 if learner["experience"]=="Intermediate" else 3))*30;time=100 if x["estimated_hours"]<=max(2,learner["weekly_hours"]*1.5) else max(10,100-(x["estimated_hours"]-learner["weekly_hours"]*1.5)*8);pref=100 if prefs.get("resource_type","Mixed").lower() in("mixed",x["type"].lower()) else 45;assess=100 if assessment.get(x["skill"],100)<70 else 70;score=.25*min(100,gap["priority"])+.15*100+.12*(100 if ready else 20)+.14*100*b[x["resource_key"]]/mb+.08*100*rrf[x["resource_key"]]/mr+.08*diff+.07*time+.05*pref+.04*assess-(35 if x["resource_key"] in poor else 0);reason=f"Addresses your {gap['gap']}% {x['skill']} gap; BM25/RRF found it relevant to {learner['target_role']}; {x['estimated_hours']}h fits your {learner['weekly_hours']}h/week plan.";out.append({"resource":{k:v for k,v in x.items() if k not in("text","resource_key")},"resource_key":x["resource_key"],"score":round(max(0,score),1),"matched_skills":[x["skill"]],"gap_addressed":gap["gap"],"prerequisite_status":"ready" if ready else "prerequisites first","estimated_time":x["estimated_hours"],"difficulty":x["difficulty"],"reason":reason,"score_breakdown":{"skill_gap":round(.25*min(100,gap["priority"]),1),"bm25":round(.14*100*b[x["resource_key"]]/mb,1),"rrf":round(.08*100*rrf[x["resource_key"]]/mr,1),"time_fit":round(.07*time,1)}})
 out=sorted(out,key=lambda x:x["score"],reverse=True)[:limit]
 if record:
  c=connection()
  for x in out:c.execute("INSERT INTO recommendation_history(learner_id,resource_key,resource_title,skill,score,reason) VALUES(?,?,?,?,?,?)",(l,x["resource_key"],x["resource"]["title"],x["matched_skills"][0],x["score"],x["reason"]))
  c.commit();c.close()
 return out
def choose_resource(s,p,g,h,l):
 match=next((x["resource"] for x in recommendations(l,50) if x["matched_skills"]==[s]),None)
 if match:return match
 opts=RESOURCES.get(s,[]);opts=opts if isinstance(opts,list) else [opts];return min(opts,key=lambda x:abs(x["estimated_hours"]-max(2,h))) if opts else {"title":f"Guided {s} practice","type":"Practice","url":"","estimated_hours":3,"difficulty":SKILLS[s]["difficulty"]}
def regenerate(l,preserve=True):
 c=connection();learner=dict(c.execute("SELECT * FROM learners WHERE id=?",(l,)).fetchone());prefs=json.loads(learner["preferences"]);gap={x["skill"]:x for x in skill_gaps(l)};old={x["skill"]:x for x in rows(c,"SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE r.learner_id=?",(l,))} if preserve else {};road=c.execute("SELECT id,version FROM roadmaps WHERE learner_id=?",(l,)).fetchone();roadid=road["id"] if road else c.execute("INSERT INTO roadmaps(learner_id) VALUES(?)",(l,)).lastrowid
 if road:c.execute("DELETE FROM roadmap_items WHERE roadmap_id=?",(roadid,));c.execute("UPDATE roadmaps SET version=?,generated_at=CURRENT_TIMESTAMP WHERE id=?",(road["version"]+1,roadid))
 for s in required_skills(learner["target_role"]):
  info=gap[s];prev=old.get(s,{});completed=prev.get("status")=="COMPLETED" or info["current_level"]>=info["required_level"];r=choose_resource(s,prefs,info["gap"],learner["weekly_hours"],l);estimate=round(float(r["estimated_hours"])*(1.15 if learner["weekly_hours"]<=5 else .9 if learner["weekly_hours"]>=15 else 1),1);ps=prerequisites(s,learner["target_role"]);reason=f"{s} has a {info['gap']}% proficiency gap for your {learner['target_role']} goal"+(f" and depends on {', '.join(ps)}." if ps else ".");c.execute("INSERT INTO roadmap_items(roadmap_id,skill,title,kind,resource,prerequisites,estimated_hours,status,progress,priority,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(roadid,s,r["title"],r["type"],json.dumps(r),json.dumps(ps),estimate,"COMPLETED" if completed else "LOCKED",100 if completed else 0,info["priority"],reason))
 refresh_statuses(c,l);event(c,l,"ROADMAP_REPLANNED",f"Roadmap recalculated for {learner['target_role']} at {learner['weekly_hours']} hours/week.");c.commit();c.close();recommendations(l,record=True)
def refresh_statuses(c,l):
 items=rows(c,"SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE r.learner_id=? ORDER BY ri.id",(l,));completed={x["skill"] for x in items if x["status"]=="COMPLETED"};available=[]
 for x in items:
  if x["status"] in("COMPLETED","NEEDS_REVIEW"):continue
  ready=all(p in completed for p in json.loads(x["prerequisites"]));c.execute("UPDATE roadmap_items SET status=? WHERE id=?",("AVAILABLE" if ready else "LOCKED",x["id"]));
  if ready:available.append(x)
 active=max(available,key=lambda x:(x["is_remedial"],x["priority"]),default=None)
 if active:c.execute("UPDATE roadmap_items SET status='IN_PROGRESS' WHERE id=?",(active["id"],))
def inject_remedial(c,item,why):
 if not c.execute("SELECT 1 FROM roadmap_items WHERE roadmap_id=? AND skill=? AND is_remedial=1 AND status!='COMPLETED'",(item["roadmap_id"],item["skill"])).fetchone():c.execute("INSERT INTO roadmap_items(roadmap_id,skill,title,kind,resource,prerequisites,estimated_hours,status,progress,priority,reason,is_remedial) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",(item["roadmap_id"],item["skill"],f"Review {item['skill']} fundamentals","Practice",json.dumps({"title":f"Targeted {item['skill']} practice","type":"Practice","url":"","estimated_hours":3,"difficulty":"Beginner"}),"[]",3,"IN_PROGRESS",0,999,f"Adaptive revision: {why}"))
def next_action(items,gaps):
 x=next((x for x in items if x["status"]=="IN_PROGRESS"),next((x for x in items if x["status"]=="AVAILABLE"),None))
 if not x:return None
 why=x["reason"] if not x["is_remedial"] else f"{x['reason']} It is the fastest safe route before dependent milestones unlock.";return {"item_id":x["id"],"action":"Review" if x["is_remedial"] else "Learn","title":x["title"],"resource":x["resource"],"skill":x["skill"],"urgency":"High" if x["is_remedial"] else "Medium","estimated_hours":x["estimated_hours"],"why":why,"why_now":why,"expected_impact":f"Reduce the {x['skill']} gap and unlock dependent work when readiness is demonstrated."}
def state(l):
 c=connection();lr=rows(c,"SELECT * FROM learners WHERE id=?",(l,))
 if not lr:c.close();raise KeyError("Learner not found")
 learner=lr[0];learner["interests"]=json.loads(learner["interests"]);learner["preferences"]=json.loads(learner["preferences"]);items=rows(c,"SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE r.learner_id=? ORDER BY ri.id",(l,));assess=rows(c,"SELECT * FROM assessments WHERE learner_id=? ORDER BY id DESC",(l,));feedback=rows(c,"SELECT * FROM feedback WHERE learner_id=? ORDER BY id DESC",(l,));events=rows(c,"SELECT * FROM adaptive_events WHERE learner_id=? ORDER BY id DESC LIMIT 8",(l,));hours=c.execute("SELECT COALESCE(SUM(hours),0) FROM progress_events WHERE learner_id=?",(l,)).fetchone()[0];c.close()
 for x in items:x["resource"]=json.loads(x["resource"]);x["prerequisites"]=json.loads(x["prerequisites"])
 gaps=skill_gaps(l);done=sum(x["status"]=="COMPLETED" for x in items);return {"learner":learner,"gaps":gaps,"roadmap":items,"recommendations":recommendations(l),"next_action":next_action(items,gaps),"adaptive_insights":events,"stats":{"overall_progress":round(done/len(items)*100) if items else 0,"completed_items":done,"total_items":len(items),"learning_hours":hours,"assessments":len(assess),"estimated_weeks":round(sum(x["estimated_hours"] for x in items)/max(1,learner["weekly_hours"]),1)},"assessments":assess,"feedback":feedback}
QUESTIONS={"Python Basics":[("Which collection is mutable?",["tuple","list","string","frozenset"],"list"),("What does len([1,2,3]) return?",["2","3","4","error"],"3")],"Machine Learning Basics":[("Why split training and test data?",["To evaluate generalization","To remove labels","To avoid features","To make data bigger"],"To evaluate generalization"),("Overfitting means a model",["memorizes training data","has no parameters","cannot train","uses too little data"],"memorizes training data")]}
def assessment_questions(s):
 base=QUESTIONS.get(s,[(f"Which statement best supports learning {s}?",["Practice its core concepts","Skip prerequisites","Avoid feedback","Only memorize terms"],"Practice its core concepts"),(f"Before advancing from {s}, you should",["demonstrate understanding","ignore assessment","delete notes","skip practice"],"demonstrate understanding")]);return [{"id":i,"question":q,"options":o} for i,(q,o,a) in enumerate(base)]
def submit_assessment(l,item_id,answers):
 c=connection();row=c.execute("SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE ri.id=? AND r.learner_id=?",(item_id,l)).fetchone()
 if not row:c.close();raise KeyError("Roadmap item not found")
 item=dict(row)
 if item["status"]=="LOCKED":c.close();raise ValueError("This assessment is locked until prerequisites are complete.")
 base=QUESTIONS.get(item["skill"],[(None,None,"Practice its core concepts"),(None,None,"demonstrate understanding")]);score=round(100*sum(answers.get(str(i),answers.get(i))==q[2] for i,q in enumerate(base))/len(base));old=c.execute("SELECT current_level FROM proficiencies WHERE learner_id=? AND skill=?",(l,item["skill"])).fetchone()[0];delta=12 if score>=90 else 7 if score>=70 else 2 if score>=55 else -8 if score>=30 else -15;new=round(min(100,max(0,old+delta)),1);passed=score>=70;c.execute("INSERT INTO assessments(learner_id,roadmap_item_id,skill,score,total,answers) VALUES(?,?,?,?,?,?)",(l,item_id,item["skill"],score,len(base),json.dumps(answers)));c.execute("UPDATE proficiencies SET current_level=?,evidence=?,updated_at=CURRENT_TIMESTAMP WHERE learner_id=? AND skill=?",(new,json.dumps([f"assessment:{score}%"]),l,item["skill"]));c.execute("UPDATE roadmap_items SET status=?,progress=? WHERE id=?",("COMPLETED" if passed else "NEEDS_REVIEW",100 if passed else max(20,score),item_id))
 if not passed:inject_remedial(c,item,f"assessment score {score}% below the 70% readiness threshold");event(c,l,"ASSESSMENT_ADAPTATION",f"{item['skill']} proficiency changed from {old}% to {new}% after a {score}% assessment; targeted revision was added.",{"before":old,"after":new,"score":score})
 else:event(c,l,"ASSESSMENT_SUCCESS",f"{item['skill']} proficiency changed from {old}% to {new}% after a {score}% assessment.")
 refresh_statuses(c,l);c.commit();c.close();recommendations(l,record=True);return {"score":score,"passed":passed,"proficiency_before":old,"proficiency_after":new,"adaptation":"Advanced to the next unlocked step." if passed else f"Added targeted {item['skill']} revision before advancement."}
def complete_item(l,item_id,hours=0):
 c=connection();row=c.execute("SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE ri.id=? AND r.learner_id=?",(item_id,l)).fetchone()
 if not row:c.close();raise KeyError("Roadmap item not found")
 item=dict(row)
 if item["status"]=="LOCKED":c.close();raise ValueError("Complete the listed prerequisites first.")
 c.execute("UPDATE roadmap_items SET status='COMPLETED',progress=100 WHERE id=?",(item_id,));c.execute("INSERT INTO progress_events(learner_id,roadmap_item_id,event,hours) VALUES(?,?,?,?)",(l,item_id,"completed",hours));
 if item["is_remedial"]:c.execute("UPDATE roadmap_items SET status='COMPLETED',progress=100 WHERE roadmap_id=? AND skill=? AND status='NEEDS_REVIEW'",(item["roadmap_id"],item["skill"]));event(c,l,"REMEDIATION_COMPLETED",f"Completed {item['skill']} revision; dependent milestones were re-evaluated.")
 else:event(c,l,"STEP_COMPLETED",f"Completed {item['title']}.")
 refresh_statuses(c,l);c.commit();c.close()
def save_feedback(l,item_id,difficulty,usefulness,note):
 c=connection();row=c.execute("SELECT ri.* FROM roadmap_items ri JOIN roadmaps r ON r.id=ri.roadmap_id WHERE ri.id=? AND r.learner_id=?",(item_id,l)).fetchone()
 if not row:c.close();raise KeyError("Roadmap item not found")
 item=dict(row)
 if item["status"]=="LOCKED":c.close();raise ValueError("Feedback is available after a roadmap item is unlocked.")
 r=json.loads(item["resource"]);c.execute("INSERT INTO feedback(learner_id,roadmap_item_id,difficulty,usefulness,note) VALUES(?,?,?,?,?)",(l,item_id,difficulty,usefulness,note));c.execute("UPDATE recommendation_history SET feedback=? WHERE learner_id=? AND resource_key=?",(usefulness if usefulness=="Not Helpful" else difficulty,l,r.get("url","")))
 if difficulty in("Difficult","Too Difficult"):
  old=c.execute("SELECT current_level FROM proficiencies WHERE learner_id=? AND skill=?",(l,item["skill"])).fetchone()[0];new=max(0,old-5);c.execute("UPDATE proficiencies SET current_level=? WHERE learner_id=? AND skill=?",(new,l,item["skill"]));c.execute("UPDATE roadmap_items SET status='NEEDS_REVIEW' WHERE id=?",(item_id,));inject_remedial(c,item,"learner marked this content too difficult");event(c,l,"FEEDBACK_ADAPTATION",f"You marked {item['skill']} difficult, so confidence changed from {old}% to {new}% and a revision block was added.")
 elif difficulty in("Easy","Too Easy","Already Known"):
  old=c.execute("SELECT current_level FROM proficiencies WHERE learner_id=? AND skill=?",(l,item["skill"])).fetchone()[0];new=min(100,old+(15 if difficulty=="Already Known" else 5));c.execute("UPDATE proficiencies SET current_level=? WHERE learner_id=? AND skill=?",(new,l,item["skill"]));event(c,l,"FEEDBACK_ADAPTATION",f"You marked {item['skill']} {difficulty.lower()}, so confidence changed from {old}% to {new}%.")
 elif difficulty=="Need More Practice":inject_remedial(c,item,"learner requested more practice");event(c,l,"FEEDBACK_ADAPTATION",f"Added a practice block for {item['skill']} based on your feedback.")
 elif usefulness=="Not Helpful":event(c,l,"FEEDBACK_ADAPTATION",f"{item['title']} was deprioritized after you marked it not helpful; alternatives will rank higher.")
 refresh_statuses(c,l);c.commit();c.close();recommendations(l,record=True)
def gemini_explanation(context, message):
 """Optional natural-language layer; malformed/slow responses fall back safely."""
 key=os.getenv("GEMINI_API_KEY")
 if not key:return None
 try:
  prompt=("You are a concise learning coach. Explain only the deterministic learning context below; do not change rankings or invent progress. "
          f"Learner context: {json.dumps(context)}\nQuestion: {message}")
  payload=json.dumps({"contents":[{"parts":[{"text":prompt}]}]}).encode()
  req=urlrequest.Request(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}",data=payload,headers={"Content-Type":"application/json"})
  data=json.loads(urlrequest.urlopen(req,timeout=5).read().decode())
  return data["candidates"][0]["content"]["parts"][0]["text"].strip()
 except Exception:return None
def tutor(l,message):
 s=state(l);x=s["next_action"];t=message.lower()
 if not x:return "You have completed every current roadmap item. Update your goal to generate the next challenge."
 ai=gemini_explanation({"goal":s["learner"]["goal"],"role":s["learner"]["target_role"],"gaps":s["gaps"][:4],"next_action":x,"assessments":s["assessments"][:3],"feedback":s["feedback"][:3]},message)
 if ai:return ai
 if "today" in t or "what should" in t:return f"Today, {x['action'].lower()} {x['title']} ({x['estimated_hours']}h). Why now: {x['why_now']} Expected impact: {x['expected_impact']}"
 if "skip" in t:return f"I would not skip {x['skill']} yet. {x['why_now']} Complete the revision or pass its assessment to unlock dependent work."
 if "struggl" in t:return f"Your path responds to that: {x['title']} is the safe next step. Work in short sessions, then use the assessment result to update proficiency and the next action."
 return f"For your {s['learner']['target_role']} goal, the best next action is {x['title']}. {x['why_now']}"
