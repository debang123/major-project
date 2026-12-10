import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Award,
  BookOpen,
  Bot,
  CheckCircle2,
  Compass,
  Database,
  Lock,
  LogIn,
  LogOut,
  MessageSquare,
  PlayCircle,
  Printer,
  Search,
  Send,
  Shield,
  Sparkles,
  Target,
  Trash2,
  UserPlus,
  Users,
  Wrench,
  XCircle,
} from 'lucide-react';
import './style.css';
import './polish.css';

const isLocalHost =
  typeof window !== 'undefined' && ['localhost', '127.0.0.1'].includes(window.location.hostname);
const API = `${import.meta.env.VITE_API_URL || (isLocalHost ? 'http://127.0.0.1:8000' : '')}/api`;
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';

const ALL_ROLES = [
  'AI Engineer',
  'GenAI & RAG Engineer',
  'LLM & Agentic AI Engineer',
  'Machine Learning Engineer',
  'MLOps Engineer',
  'Data Scientist',
  'Data Engineer',
  'Data Analyst',
  'Frontend Developer',
  'Backend Developer',
  'Full Stack Developer',
  'Cloud Engineer',
  'Cybersecurity Analyst',
  'Mobile Developer',
];

const GOAL_PRESETS = [
  {
    label: 'GenAI & RAG Engineer',
    text: 'I know Python and SQL. I want to become a GenAI & RAG Engineer building vector search and LLM apps in 4 months with 12 hours per week.',
  },
  {
    label: 'LLM & Agentic AI',
    text: 'I am an intermediate Python developer interested in PyTorch, LoRA fine-tuning, and AI Agents. I can study 10 hours per week for 6 months.',
  },
  {
    label: 'AI Engineer',
    text: 'I am a 3rd year CSE student. I know Python and basic ML. I want to become an AI Engineer in 6 months and can study 10 hours per week.',
  },
  {
    label: 'MLOps Engineer',
    text: 'I know Python, Git, and Docker basics. I want to become an MLOps Engineer deploying ML models on Kubernetes and AWS in 5 months at 8 hours per week.',
  },
];

async function request(path, method = 'GET', body) {
  const token = localStorage.getItem('pathmind_token');
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const r = await fetch(API + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const d = await r.json();
  if (!r.ok) throw Error(d.detail || 'Request failed');
  return d;
}

function Metric({ label, value, sub }) {
  return (
    <div className="metric">
      <small>{label}</small>
      <strong>{value}</strong>
      <span>{sub}</span>
    </div>
  );
}

function App() {
  const [state, setState] = useState(null);
  const [draft, setDraft] = useState(null);
  const [message, setMessage] = useState(GOAL_PRESETS[2].text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [view, setView] = useState('welcome');
  const [tab, setTab] = useState('overview');

  // Auth & Admin state
  const [user, setUser] = useState(null);
  const [authModal, setAuthModal] = useState(null);
  const [authForm, setAuthForm] = useState({ name: '', email: '', password: '' });
  const [adminData, setAdminData] = useState(null);
  const [adminTab, setAdminTab] = useState('overview');
  const [healthInfo, setHealthInfo] = useState(null);
  const googleBtnRef = useRef(null);

  // AI Copilot + Multi-turn Chatbot + RAG
  const [chat, setChat] = useState('');
  const [chatMode, setChatMode] = useState('qa');
  const [chatMessages, setChatMessages] = useState([]);
  const [chatSkill, setChatSkill] = useState('');
  const [chatOpen, setChatOpen] = useState(false);
  const [studyPlan, setStudyPlan] = useState(null);
  const chatEndRef = useRef(null);

  // Assessment modal & review
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState({});
  const [quizResult, setQuizResult] = useState(null);

  // Catalog & RAG Lab
  const [catalog, setCatalog] = useState(null);
  const [courseFilter, setCourseFilter] = useState('');
  const [courseType, setCourseType] = useState('All');
  const [ragQuery, setRagQuery] = useState('How does hybrid RAG combine BM25 and vector search?');
  const [ragType, setRagType] = useState('');
  const [ragResults, setRagResults] = useState([]);

  // Roadmap Assessment (up to 100 course/roadmap questions)
  const [roadExam, setRoadExam] = useState(null);
  const [roadLimit, setRoadLimit] = useState(25);
  const [roadSkill, setRoadSkill] = useState('All');
  const [roadDiff, setRoadDiff] = useState('All');
  const [roadAnswers, setRoadAnswers] = useState({});
  const [roadResult, setRoadResult] = useState(null);
  const [activeCert, setActiveCert] = useState(null);

  useEffect(() => {
    request('/health').then(setHealthInfo).catch(() => {});
    const token = localStorage.getItem('pathmind_token');
    if (!token) return;
    request('/auth/me')
      .then((res) => {
        setUser(res.user);
        if (res.state) {
          setState(res.state);
          setChatMessages(res.state.chat_history || []);
          setView('dashboard');
        } else if (res.user.role === 'admin') {
          setView('admin');
          loadAdminData();
        }
      })
      .catch(() => {
        localStorage.removeItem('pathmind_token');
      });
  }, []);

  const loadAdminData = async () => {
    try {
      setBusy(true);
      const [overview, usersRes, learnersRes, assessRes, certsRes] = await Promise.all([
        request('/admin/overview'),
        request('/admin/users'),
        request('/admin/learners'),
        request('/admin/assessments?limit=50'),
        request('/admin/certificates?limit=50'),
      ]);
      setAdminData({
        overview,
        users: usersRes.users || [],
        learners: learnersRes.learners || [],
        assessments: assessRes.assessments || [],
        certificates: certsRes.certificates || [],
      });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const submitAuth = async (e) => {
    e.preventDefault();
    try {
      setBusy(true);
      setError('');
      const endpoint = authModal === 'signup' ? '/auth/signup' : '/auth/login';
      const payload =
        authModal === 'signup'
          ? { name: authForm.name, email: authForm.email, password: authForm.password }
          : { email: authForm.email, password: authForm.password };
      const res = await request(endpoint, 'POST', payload);
      localStorage.setItem('pathmind_token', res.token);
      setUser(res.user);
      setAuthModal(null);
      setAuthForm({ name: '', email: '', password: '' });
      if (res.user.role === 'admin' && !res.state) {
        setView('admin');
        await loadAdminData();
      } else if (res.state) {
        setState(res.state);
        setChatMessages(res.state.chat_history || []);
        setView('dashboard');
      }
    } catch (e2) {
      setError(e2.message);
    } finally {
      setBusy(false);
    }
  };

  const handleGoogleCredential = async (response) => {
    try {
      setBusy(true);
      setError('');
      const res = await request('/auth/google', 'POST', { credential: response.credential });
      localStorage.setItem('pathmind_token', res.token);
      setUser(res.user);
      setAuthModal(null);
      if (res.user.role === 'admin' && !res.state) {
        setView('admin');
        await loadAdminData();
      } else if (res.state) {
        setState(res.state);
        setChatMessages(res.state.chat_history || []);
        setView('dashboard');
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const effectiveGoogleClientId = GOOGLE_CLIENT_ID || healthInfo?.google_client_id || '';

  useEffect(() => {
    if (!authModal || !effectiveGoogleClientId) return;
    let cancelled = false;
    const renderBtn = () => {
      if (cancelled || !googleBtnRef.current) return false;
      const g = window.google?.accounts?.id;
      if (!g) return false;
      googleBtnRef.current.innerHTML = '';
      g.initialize({
        client_id: effectiveGoogleClientId,
        callback: handleGoogleCredential,
      });
      g.renderButton(googleBtnRef.current, {
        theme: 'outline',
        size: 'large',
        width: '360',
        text: authModal === 'signup' ? 'signup_with' : 'signin_with',
      });
      return true;
    };
    if (renderBtn()) return undefined;
    const timer = setInterval(() => {
      if (renderBtn()) clearInterval(timer);
    }, 200);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [authModal, effectiveGoogleClientId]);

  const logout = async () => {
    try {
      await request('/auth/logout', 'POST');
    } catch {
      // ignore
    }
    localStorage.removeItem('pathmind_token');
    setUser(null);
    setState(null);
    setAdminData(null);
    setChatMessages([]);
    setView('welcome');
  };

  useEffect(() => {
    if (view === 'dashboard' && !catalog) {
      request('/catalog')
        .then(setCatalog)
        .catch(() => {});
    }
  }, [view, catalog]);

  const loadRoadmapExam = async (limit = roadLimit, skill = roadSkill, diff = roadDiff) => {
    if (!state?.learner?.id) return;
    try {
      setBusy(true);
      setError('');
      setRoadResult(null);
      setRoadAnswers({});
      const qs = new URLSearchParams({ limit: String(limit), skill, difficulty: diff }).toString();
      setRoadExam(await request(`/learners/${state.learner.id}/roadmap/assessment?${qs}`));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (tab === 'assessments' && state?.learner?.id && !roadExam) {
      loadRoadmapExam(roadLimit, roadSkill, roadDiff);
    }
  }, [tab, state?.learner?.id]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages, chatOpen]);

  const load = async (id) => {
    const data = await request('/learners/' + id);
    setState(data);
    setChatMessages(data.chat_history || []);
    setView('dashboard');
  };

  const parse = async () => {
    try {
      setBusy(true);
      setError('');
      setDraft(await request('/onboarding/parse', 'POST', { message }));
      setView('confirm');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const create = async () => {
    try {
      setBusy(true);
      setError('');
      const d = await request('/learners', 'POST', draft);
      if (d.user) setUser(d.user);
      setState(d.state);
      setChatMessages(d.state.chat_history || []);
      setStudyPlan(null);
      setTab('overview');
      setView('dashboard');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const act = async (fn) => {
    try {
      setBusy(true);
      setError('');
      setState(await fn());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const renderAuthModal = () =>
    authModal && (
      <div className="modal">
        <div className="auth-card">
          <button className="close" onClick={() => setAuthModal(null)}>
            ×
          </button>
          <div className="mode-switch" style={{ marginBottom: 18 }}>
            <button
              type="button"
              className={authModal === 'login' ? 'active' : ''}
              onClick={() => {
                setAuthModal('login');
                setError('');
              }}
            >
              Log In
            </button>
            <button
              type="button"
              className={authModal === 'signup' ? 'active' : ''}
              onClick={() => {
                setAuthModal('signup');
                setError('');
              }}
            >
              Sign Up
            </button>
          </div>
          <h2>{authModal === 'signup' ? 'Create your account' : 'Welcome back'}</h2>
          <p className="lede-sm">
            {authModal === 'signup'
              ? 'Save your personalized roadmap, assessments, chat history, and mastery certificates.'
              : 'Sign in to resume your learning path or access the Admin Console.'}
          </p>
          <form onSubmit={submitAuth} className="auth-form">
            {authModal === 'signup' && (
              <label>
                Full Name
                <input
                  required
                  value={authForm.name}
                  onChange={(e) => setAuthForm({ ...authForm, name: e.target.value })}
                  placeholder="Aarav Sharma"
                />
              </label>
            )}
            <label>
              Email
              <input
                type="email"
                required
                value={authForm.email}
                onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })}
                placeholder="you@example.com"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                required
                minLength={6}
                value={authForm.password}
                onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
                placeholder="At least 6 characters"
              />
            </label>
            {error && <p className="error">{error}</p>}
            <button className="primary" type="submit" disabled={busy} style={{ width: '100%', justifyContent: 'center' }}>
              {busy ? 'Please wait…' : authModal === 'signup' ? 'Sign Up & Continue' : 'Log In'}
            </button>
          </form>

          <div className="google-divider"><span>OR</span></div>
          {effectiveGoogleClientId ? (
            <div className="google-btn-wrap" ref={googleBtnRef} />
          ) : (
            <div className="google-setup-note">
              <strong>Google Sign-In ready:</strong> Add <code>VITE_GOOGLE_CLIENT_ID</code> in{' '}
              <code>frontend/.env</code> and <code>GOOGLE_CLIENT_ID</code> in <code>backend/.env</code> to enable the live Google OAuth popup.
            </div>
          )}

          {authModal === 'login' && (
            <div className="demo-admin-hint">
              <small>Demo Admin credentials: <code>admin@pathmind.ai</code> / <code>Admin@12345</code></small>
              <button
                type="button"
                className="chip"
                onClick={() => setAuthForm({ ...authForm, email: 'admin@pathmind.ai', password: 'Admin@12345' })}
              >
                Fill Admin
              </button>
            </div>
          )}
        </div>
      </div>
    );

  if (view === 'admin' && user?.role === 'admin') {
    const ov = adminData?.overview;
    return (
      <main className="app">
        <aside>
          <div className="logo">
            <Sparkles /> Pathmind <em>AI</em>
          </div>
          <nav>
            <button className={adminTab === 'overview' ? 'active' : ''} onClick={() => setAdminTab('overview')}>
              <Shield size={15} /> Admin Overview
            </button>
            <button className={adminTab === 'learners' ? 'active' : ''} onClick={() => setAdminTab('learners')}>
              <Users size={15} /> Learners ({adminData?.learners?.length || 0})
            </button>
            <button className={adminTab === 'users' ? 'active' : ''} onClick={() => setAdminTab('users')}>
              Users ({adminData?.users?.length || 0})
            </button>
            <button className={adminTab === 'records' ? 'active' : ''} onClick={() => setAdminTab('records')}>
              Assessments &amp; Certs
            </button>
            <button onClick={() => setView('welcome')}>Create Learner Path</button>
            <button onClick={logout}>
              <LogOut size={15} /> Log Out
            </button>
          </nav>
          <div className="sidecard">
            <small>SIGNED IN AS ADMIN</small>
            <strong>{user.name}</strong>
            <span>{user.email}</span>
          </div>
        </aside>

        <section className="content">
          <header className="dashhead">
            <div>
              <p className="eyebrow">
                PATHMIND AI · ADMIN DATA CONSOLE · DB: {(healthInfo?.database || 'sqlite').toUpperCase()}
              </p>
              <h1>Platform Analytics &amp; Learner Records</h1>
            </div>
            <button className="outline" onClick={loadAdminData} disabled={busy}>
              Refresh Data
            </button>
          </header>

          {error && <p className="error">{error}</p>}

          {adminTab === 'overview' && ov && (
            <>
              <section className="metrics admin-metrics">
                <Metric label="REGISTERED USERS" value={ov.stats.users_count} sub="learners & admins" />
                <Metric label="ACTIVE LEARNERS" value={ov.stats.learners_count} sub={`${ov.stats.roadmaps_count} generated roadmaps`} />
                <Metric label="ASSESSMENTS" value={ov.stats.assessments_count} sub={`avg score ${ov.stats.avg_assessment_score}%`} />
                <Metric label="CERTIFICATES (80%+)" value={ov.stats.certificates_count} sub="mastery certificates issued" />
                <Metric label="CHATBOT TURNS" value={ov.stats.chat_messages_count} sub="Q&A and practice messages" />
                <Metric label="LEARNING HOURS" value={ov.stats.total_learning_hours + 'h'} sub="logged across learners" />
              </section>

              <section className="grid extra-grid">
                <div className="panel">
                  <p className="eyebrow">POPULAR TARGET ROADMAPS</p>
                  {(ov.role_distribution || []).map((r) => (
                    <div className="admin-row" key={r.target_role}>
                      <strong>{r.target_role}</strong>
                      <span>{r.count} learner(s)</span>
                    </div>
                  ))}
                </div>
                <div className="panel">
                  <p className="eyebrow">TOP SKILL GAPS ACROSS LEARNERS</p>
                  {(ov.weakest_skills || []).map((w) => (
                    <div className="admin-row" key={w.skill}>
                      <strong>{w.skill}</strong>
                      <span>avg gap {w.avg_gap}% · {w.learners} learner(s)</span>
                    </div>
                  ))}
                </div>
              </section>

              <section className="panel" style={{ marginTop: 18 }}>
                <p className="eyebrow">RECENT ADAPTIVE EVENTS (ALL LEARNERS)</p>
                {(ov.recent_events || []).map((ev) => (
                  <div className="admin-row" key={ev.id}>
                    <div>
                      <strong>{ev.learner_name || `Learner #${ev.learner_id}`}</strong> <small>({ev.event_type})</small>
                      <p className="muted" style={{ margin: '2px 0 0' }}>{ev.message}</p>
                    </div>
                    <small>{ev.created_at}</small>
                  </div>
                ))}
              </section>
            </>
          )}

          {adminTab === 'learners' && (
            <section className="panel">
              <p className="eyebrow">ALL LEARNER PROFILES &amp; PROGRESS</p>
              <div className="table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Learner</th>
                      <th>Target Role</th>
                      <th>Progress</th>
                      <th>Assessments</th>
                      <th>Certs</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(adminData?.learners || []).map((lr) => (
                      <tr key={lr.id}>
                        <td>#{lr.id}</td>
                        <td>
                          <b>{lr.name}</b>
                          {lr.user_email && <div className="muted">{lr.user_email}</div>}
                        </td>
                        <td>{lr.target_role}</td>
                        <td>{lr.progress}% ({lr.completed_items}/{lr.total_items})</td>
                        <td>{lr.assessments_count} (avg {lr.avg_score}%)</td>
                        <td>{lr.certificates_count}</td>
                        <td className="table-actions">
                          <button
                            className="outline"
                            onClick={async () => {
                              try {
                                const full = await request(`/admin/learners/${lr.id}`);
                                setState(full);
                                setChatMessages(full.chat_history || []);
                                setTab('overview');
                                setView('dashboard');
                              } catch (err) {
                                setError(err.message);
                              }
                            }}
                          >
                            Inspect
                          </button>
                          <button
                            className="outline danger"
                            onClick={async () => {
                              try {
                                await request(`/admin/learners/${lr.id}`, 'DELETE');
                                await loadAdminData();
                              } catch (err) {
                                setError(err.message);
                              }
                            }}
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {adminTab === 'users' && (
            <section className="panel">
              <p className="eyebrow">REGISTERED ACCOUNTS</p>
              <div className="table-wrap">
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Role</th>
                      <th>Linked Learner</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(adminData?.users || []).map((u) => (
                      <tr key={u.id}>
                        <td>#{u.id}</td>
                        <td>{u.name}</td>
                        <td>{u.email}</td>
                        <td><span className="tag">{u.role}</span></td>
                        <td>{u.learner_id ? `#${u.learner_id}` : '—'}</td>
                        <td>
                          {u.id !== user.id && (
                            <button
                              className="outline"
                              onClick={async () => {
                                try {
                                  await request(`/admin/users/${u.id}/role`, 'PATCH', {
                                    role: u.role === 'admin' ? 'learner' : 'admin',
                                  });
                                  await loadAdminData();
                                } catch (err) {
                                  setError(err.message);
                                }
                              }}
                            >
                              Make {u.role === 'admin' ? 'Learner' : 'Admin'}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {adminTab === 'records' && (
            <section className="grid extra-grid">
              <div className="panel">
                <p className="eyebrow">RECENT ASSESSMENTS</p>
                {(adminData?.assessments || []).map((a) => (
                  <div className="admin-row" key={a.id}>
                    <div>
                      <strong>{a.learner_name || `#${a.learner_id}`}</strong> · {a.skill}
                      <div className="muted">{a.created_at}</div>
                    </div>
                    <b>{a.score}% ({a.total} Qs)</b>
                  </div>
                ))}
              </div>
              <div className="panel">
                <p className="eyebrow">ISSUED MASTERY CERTIFICATES (80%+)</p>
                {(adminData?.certificates || []).map((c) => (
                  <div className="admin-row" key={c.id}>
                    <div>
                      <strong>{c.learner_name}</strong> · {c.skill}
                      <div className="muted">{c.certificate_code} · {c.score}%</div>
                    </div>
                    <button className="outline" onClick={() => setActiveCert(c)}>View</button>
                  </div>
                ))}
              </div>
            </section>
          )}
        </section>

        {activeCert && (
          <div className="modal">
            <div className="cert-modal">
              <button className="close" onClick={() => setActiveCert(null)}>×</button>
              <div className="certificate-sheet">
                <div className="cert-crest">
                  <Award size={32} />
                  <span>PATHMIND AI · CERTIFICATE OF MASTERY</span>
                </div>
                <p className="cert-sub">THIS CERTIFIES THAT</p>
                <h1>{activeCert.learner_name}</h1>
                <p className="cert-sub">HAS SUCCESSFULLY MASTERED THE COURSE &amp; ASSESSMENT FOR</p>
                <h2>{activeCert.skill}</h2>
                <p className="cert-course">{activeCert.course_title}</p>
                <div className="cert-meta-row">
                  <div>
                    <small>ASSESSMENT SCORE</small>
                    <strong>{activeCert.score}% (80%+ Mastery)</strong>
                  </div>
                  <div>
                    <small>CERTIFICATE ID</small>
                    <strong>{activeCert.certificate_code}</strong>
                  </div>
                  <div>
                    <small>ISSUED</small>
                    <strong>{(activeCert.issued_at || '').slice(0, 10) || 'Verified'}</strong>
                  </div>
                </div>
              </div>
              <div className="review-actions" style={{ marginTop: 16 }}>
                <button className="outline" onClick={() => window.print()}>
                  <Printer size={15} /> Print / Save as PDF
                </button>
                <button className="primary" onClick={() => setActiveCert(null)}>Close</button>
              </div>
            </div>
          </div>
        )}
      </main>
    );
  }

  if (view === 'welcome') {
    return (
      <main className="welcome">
        <header>
          <div className="logo">
            <Sparkles /> Pathmind <em>AI</em>
          </div>
          <div className="auth-bar">
            {user ? (
              <>
                <span className="user-pill">Hi, {user.name} ({user.role})</span>
                {user.role === 'admin' && (
                  <button className="outline" onClick={() => { setView('admin'); loadAdminData(); }}>
                    <Shield size={14} /> Admin Console
                  </button>
                )}
                {state && (
                  <button className="outline" onClick={() => setView('dashboard')}>
                    My Dashboard
                  </button>
                )}
                <button className="outline" onClick={logout}>
                  <LogOut size={14} /> Log Out
                </button>
              </>
            ) : (
              <>
                <button className="outline" onClick={() => { setError(''); setAuthModal('login'); }}>
                  <LogIn size={14} /> Log In
                </button>
                <button className="primary" style={{ marginLeft: 0 }} onClick={() => { setError(''); setAuthModal('signup'); }}>
                  <UserPlus size={14} /> Sign Up
                </button>
              </>
            )}
          </div>
        </header>
        <section className="hero">
          <p className="eyebrow">AI PERSONALIZED LEARNING &amp; RAG COPILOT</p>
          <h1>
            Learn with a path that
            <br />
            <i>thinks with you.</i>
          </h1>
          <p className="lede">
            A prerequisite-aware AI learning assistant powered by Hybrid RAG (BM25 + Vector Search + RRF),
            multi-question readiness rounds, and curated courses across 14 career roadmaps.
          </p>
          <div className="preset-row">
            {GOAL_PRESETS.map((p) => (
              <button key={p.label} type="button" className="chip" onClick={() => setMessage(p.text)}>
                {p.label}
              </button>
            ))}
          </div>
          <div className="composer">
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} />
            <button onClick={parse} disabled={busy}>
              {busy ? 'Understanding you…' : 'Build My Learning Path'} <Send size={17} />
            </button>
          </div>
          {error && <p className="error">{error}</p>}
          <div className="proof">
            <span>14 AI &amp; engineering roadmaps</span>
            <span>Hybrid RAG grounded tutor</span>
            <span>80%+ Mastery Certificates</span>
          </div>
        </section>
        {renderAuthModal()}
      </main>
    );
  }

  if (view === 'confirm') {
    return (
      <main className="welcome">
        <header>
          <div className="logo">
            <Sparkles /> Pathmind <em>AI</em>
          </div>
        </header>
        <section className="confirm">
          <p className="eyebrow">PROFILE CONFIRMATION</p>
          <h2>Does this sound like you?</h2>
          <p>We extracted a structured profile; edit any detail before we build your path.</p>
          <div className="formgrid">
            <label>
              Goal
              <textarea value={draft.goal} onChange={(e) => setDraft({ ...draft, goal: e.target.value })} />
            </label>
            <label>
              Target role
              <select
                value={draft.target_role}
                onChange={(e) => setDraft({ ...draft, target_role: e.target.value })}
              >
                {ALL_ROLES.map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <label>
              Experience
              <select
                value={draft.experience}
                onChange={(e) => setDraft({ ...draft, experience: e.target.value })}
              >
                {['Beginner', 'Intermediate', 'Advanced'].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </label>
            <label>
              Hours / week
              <input
                type="number"
                min="1"
                max="80"
                value={draft.weekly_hours}
                onChange={(e) => setDraft({ ...draft, weekly_hours: +e.target.value })}
              />
            </label>
            <label>
              Timeline
              <input value={draft.timeline} onChange={(e) => setDraft({ ...draft, timeline: e.target.value })} />
            </label>
            <label>
              Known skills
              <input
                value={Object.keys(draft.proficiencies || {}).join(', ')}
                onChange={(e) => {
                  const p = {};
                  e.target.value
                    .split(',')
                    .map((x) => x.trim())
                    .filter(Boolean)
                    .forEach((x) => (p[x] = 60));
                  setDraft({ ...draft, proficiencies: p });
                }}
              />
            </label>
          </div>
          <button className="primary" onClick={create} disabled={busy}>
            {busy ? 'Generating roadmap…' : 'Confirm & generate roadmap'} <Target size={17} />
          </button>
          {error && <p className="error">{error}</p>}
        </section>
        {activeCert && (
        <div className="modal">
          <div className="cert-modal">
            <button className="close" onClick={() => setActiveCert(null)}>
              ×
            </button>
            <div className="certificate-sheet">
              <div className="cert-crest">
                <Award size={32} />
                <span>PATHMIND AI · CERTIFICATE OF MASTERY</span>
              </div>
              <p className="cert-sub">THIS CERTIFIES THAT</p>
              <h1>{activeCert.learner_name}</h1>
              <p className="cert-sub">HAS SUCCESSFULLY MASTERED THE COURSE &amp; ASSESSMENT FOR</p>
              <h2>{activeCert.skill}</h2>
              <p className="cert-course">{activeCert.course_title}</p>
              <div className="cert-meta-row">
                <div>
                  <small>ASSESSMENT SCORE</small>
                  <strong>{activeCert.score}% (80%+ Mastery)</strong>
                </div>
                <div>
                  <small>CERTIFICATE ID</small>
                  <strong>{activeCert.certificate_code}</strong>
                </div>
                <div>
                  <small>ISSUED</small>
                  <strong>{(activeCert.issued_at || '').slice(0, 10) || 'Verified'}</strong>
                </div>
              </div>
            </div>
            <div className="review-actions" style={{ marginTop: 16 }}>
              <button className="outline" onClick={() => window.print()}>
                <Printer size={15} /> Print / Save as PDF
              </button>
              <button className="primary" onClick={() => setActiveCert(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
    );
  }

  const items = state.roadmap;
  const next = state.next_action;
  const itemFor = (id) => items.find((x) => x.id === id);

  const openQuiz = async (item) => {
    try {
      setError('');
      setQuizResult(null);
      const d = await request(`/learners/${state.learner.id}/roadmap/items/${item.id}/assessment`);
      setQuiz({ ...d, itemId: item.id });
      setAnswers({});
    } catch (e) {
      setError(e.message);
    }
  };

  const submitQuiz = async () => {
    try {
      setBusy(true);
      setError('');
      const question_ids = quiz.questions.map((q) => q.question_id);
      const r = await request(`/learners/${state.learner.id}/roadmap/items/${quiz.itemId}/assessment`, 'POST', {
        answers,
        question_ids,
      });
      setQuizResult(r);
      await load(state.learner.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const sendChat = async (overrideMsg, opts = {}) => {
    const modeToUse = opts.mode || chatMode;
    const msgToSend = typeof overrideMsg === 'string' ? overrideMsg : chat;
    if (!msgToSend.trim() && !opts.action) return;
    if (typeof overrideMsg !== 'string' && !opts.action) setChat('');
    try {
      setBusy(true);
      setError('');
      const res = await request(`/learners/${state.learner.id}/chatbot`, 'POST', {
        message: msgToSend,
        mode: modeToUse,
        skill: opts.skill !== undefined ? opts.skill : chatSkill || null,
        action: opts.action || null,
      });
      setChatMessages(res.messages || []);
      if (res.mode) setChatMode(res.mode);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const resetChat = async () => {
    try {
      setBusy(true);
      await request(`/learners/${state.learner.id}/chatbot`, 'DELETE');
      setChatMessages([]);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const buildStudyPlan = async () => {
    try {
      setBusy(true);
      setError('');
      setStudyPlan(await request(`/learners/${state.learner.id}/ai/study-plan`, 'POST'));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const runRagSearch = async (e) => {
    if (e) e.preventDefault();
    if (!ragQuery.trim()) return;
    try {
      setBusy(true);
      const res = await request(`/learners/${state.learner.id}/rag/search`, 'POST', {
        query: ragQuery,
        top_k: 6,
        doc_type: ragType || null,
      });
      setRagResults(res.results || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const switchRole = async (roleName) => {
    await act(() => request(`/learners/${state.learner.id}/role`, 'POST', { target_role: roleName }));
    setStudyPlan(null);
    setRoadExam(null);
    setRoadResult(null);
    setTab('roadmap');
  };

  const filteredCourses = (catalog?.courses || []).filter((c) => {
    const matchText =
      !courseFilter ||
      `${c.title} ${c.skill} ${c.category} ${c.summary || ''}`
        .toLowerCase()
        .includes(courseFilter.toLowerCase());
    const matchType =
      courseType === 'All' ||
      (courseType === 'YouTube' ? c.is_youtube || c.type === 'YouTube' : c.type === courseType);
    return matchText && matchType;
  });

  const answeredCount = quiz
    ? quiz.questions.filter((q) => answers[q.question_id] !== undefined || answers[q.id] !== undefined).length
    : 0;

  return (
    <main className="app">
      <aside>
        <div className="logo">
          <Sparkles /> Pathmind <em>AI</em>
        </div>
        <nav>
          <button className={tab === 'overview' ? 'active' : ''} onClick={() => setTab('overview')}>
            Overview
          </button>
          <button className={tab === 'roadmap' ? 'active' : ''} onClick={() => setTab('roadmap')}>
            My Roadmap ({items.length})
          </button>
          <button className={tab === 'explore' ? 'active' : ''} onClick={() => setTab('explore')}>
            Courses &amp; Roadmaps
          </button>
          <button className={tab === 'rag' ? 'active' : ''} onClick={() => setTab('rag')}>
            RAG Knowledge Lab
          </button>
          <button className={tab === 'assessments' ? 'active' : ''} onClick={() => setTab('assessments')}>
            Roadmap Assessment (100 Qs)
          </button>
          {user?.role === 'admin' && (
            <button onClick={() => { setView('admin'); loadAdminData(); }}>
              <Shield size={15} /> Admin Console
            </button>
          )}
          <button onClick={() => setView('welcome')}>New learner</button>
          {user ? (
            <button onClick={logout}>
              <LogOut size={15} /> Log Out
            </button>
          ) : (
            <button onClick={() => { setError(''); setAuthModal('login'); }}>
              <LogIn size={15} /> Log In / Sign Up
            </button>
          )}
        </nav>
        <div className="sidecard">
          <small>YOUR TARGET</small>
          <strong>{state.learner.target_role}</strong>
          <span>
            {state.learner.weekly_hours} hrs/week · {state.learner.timeline}
          </span>
          {catalog && (
            <span className="rag-badge">
              <Database size={12} /> {catalog.rag_chunks} RAG chunks indexed
            </span>
          )}
        </div>
      </aside>

      <section className="content">
        <header className="dashhead">
          <div>
            <p className="eyebrow">AI PERSONALIZED DASHBOARD</p>
            <h1>Make steady progress, {state.learner.name}.</h1>
          </div>
          <div className="head-actions">
            <button className="outline" onClick={buildStudyPlan} disabled={busy}>
              AI Study Plan
            </button>
            <button
              className="outline"
              onClick={() => act(() => request(`/learners/${state.learner.id}/roadmap/regenerate`, 'POST'))}
            >
              Re-plan path
            </button>
          </div>
        </header>

        {error && <p className="error">{error}</p>}

        {tab === 'overview' && (
          <>
            <section className="next">
              <div>
                <p className="eyebrow">NEXT BEST ACTION · {next?.urgency || 'COMPLETE'}</p>
                <h2>{next ? next.title : 'Roadmap complete!'}</h2>
                <p>{next?.why_now}</p>
                <span>
                  {next?.estimated_hours} focused hours · {next?.expected_impact}
                </span>
                {next?.project && (
                  <div className="next-project">
                    <Wrench size={14} /> <b>Paired project:</b> {next.project.title} — {next.project.description}
                  </div>
                )}
              </div>
              {next && (
                <div className="actions">
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      act(() =>
                        request(`/learners/${state.learner.id}/roadmap/items/${next.item_id}/complete`, 'POST', {
                          hours: next.estimated_hours,
                        })
                      )
                    }
                  >
                    Mark complete <CheckCircle2 size={17} />
                  </button>
                  <button className="outline" onClick={() => openQuiz(itemFor(next.item_id))}>
                    Take 5-Q Assessment
                  </button>
                </div>
              )}
            </section>

            <section className="metrics">
              <Metric
                label="PATH PROGRESS"
                value={state.stats.overall_progress + '%'}
                sub={`${state.stats.completed_items} of ${state.stats.total_items} milestones`}
              />
              <Metric
                label="ASSESSMENTS & HOURS"
                value={`${state.stats.assessments} quizzes · ${Math.round(state.stats.learning_hours)}h`}
                sub="verified readiness & logged hours"
              />
              <Metric
                label="PLAN ESTIMATE"
                value={state.stats.estimated_weeks + ' weeks'}
                sub={`${state.learner.weekly_hours} hour weekly capacity`}
              />
            </section>

            {studyPlan && (
              <section className="panel studyplan">
                <p className="eyebrow">AI WEEKLY STUDY PLAN · {studyPlan.weekly_hours}H / WEEK</p>
                <p className="plan-summary">{studyPlan.summary}</p>
                <div className="plan-grid">
                  {studyPlan.sessions.map((s, idx) => (
                    <div className="plan-card" key={idx}>
                      <small>
                        {s.phase} · {s.hours}h
                      </small>
                      <strong>{s.skill}</strong>
                      <p>{s.activity}</p>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {state.adaptive_insights?.length > 0 && (
              <section className="insights">
                <p className="eyebrow">YOUR LEARNING PATH CHANGED</p>
                {state.adaptive_insights.slice(0, 3).map((x) => (
                  <p key={x.id}>{x.message}</p>
                ))}
              </section>
            )}

            <section className="grid">
              <div className="panel">
                <p className="eyebrow">SKILL DEVELOPMENT</p>
                <h2>Close the gaps that matter</h2>
                {state.gaps.slice(0, 8).map((g) => (
                  <div className="skill" key={g.skill}>
                    <div>
                      <strong>{g.skill}</strong>
                      <small>
                        {g.status} · required {g.required_level}%
                      </small>
                    </div>
                    <div className="bar">
                      <i style={{ width: g.current_level + '%' }} />
                    </div>
                    <b>{g.current_level}%</b>
                  </div>
                ))}
              </div>

              <div className="panel tutor chatbot-panel">
                <div className="chatbot-head">
                  <div>
                    <p className="eyebrow">
                      <Bot size={14} /> INTERACTIVE RAG &amp; Q&amp;A CHATBOT
                    </p>
                    <h2>Ask or Answer Back &amp; Forth</h2>
                  </div>
                  {chatMessages.length > 0 && (
                    <button className="icon-btn" type="button" title="Clear conversation" onClick={resetChat}>
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>

                <div className="mode-switch">
                  <button
                    type="button"
                    className={chatMode === 'qa' ? 'active' : ''}
                    onClick={() => setChatMode('qa')}
                  >
                    Study Q&amp;A (RAG)
                  </button>
                  <button
                    type="button"
                    className={chatMode === 'practice' ? 'active' : ''}
                    onClick={() => {
                      setChatMode('practice');
                      sendChat('', { mode: 'practice', action: 'start_practice' });
                    }}
                  >
                    Quiz &amp; Answer Me
                  </button>
                </div>

                {chatMode === 'practice' && (
                  <div className="practice-bar">
                    <select
                      value={chatSkill || next?.skill || ''}
                      onChange={(e) => {
                        setChatSkill(e.target.value);
                        sendChat('', { mode: 'practice', skill: e.target.value, action: 'start_practice' });
                      }}
                    >
                      <option value="Full Roadmap Courses">Full Roadmap Courses</option>
                      {items.map((it) => (
                        <option key={it.id} value={it.skill}>
                          Practice: {it.skill}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="chat-thread">
                  {chatMessages.length === 0 && (
                    <div className="chat-empty">
                      Ask about any concept, request a YouTube course, or click <b>Quiz &amp; Answer Me</b> to practice answering questions back and forth!
                      <div className="tutor-chips" style={{ marginTop: 10 }}>
                        {[
                          'What should I study today?',
                          'Recommend a YouTube course for RAG',
                          'Quiz me!',
                        ].map((q) => (
                          <button
                            key={q}
                            type="button"
                            onClick={() => sendChat(q, { mode: q === 'Quiz me!' ? 'practice' : 'qa' })}
                          >
                            {q}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {chatMessages.map((m) => (
                    <div key={m.id} className={'chat-bubble ' + m.role}>
                      <div className="bubble-text">{m.content}</div>

                      {m.meta?.question?.code && <pre className="code-box">{m.meta.question.code}</pre>}

                      {m.meta?.question?.options && (
                        <div className="chat-options">
                          {m.meta.question.options.map((opt, idx) => (
                            <button
                              key={opt}
                              type="button"
                              disabled={busy}
                              onClick={() => sendChat(opt, { mode: 'practice', skill: m.meta.question.skill })}
                            >
                              <b>{String.fromCharCode(65 + idx)}.</b> {opt}
                            </button>
                          ))}
                        </div>
                      )}

                      {m.meta?.youtube_courses?.length > 0 && (
                        <div className="chat-yt">
                          {m.meta.youtube_courses.map((yt) => (
                            <a key={yt.url} href={yt.url} target="_blank" rel="noreferrer">
                              <PlayCircle size={13} /> {yt.title} ({yt.estimated_hours}h)
                            </a>
                          ))}
                        </div>
                      )}

                      {m.meta?.sources?.length > 0 && (
                        <div className="rag-sources compact">
                          <small>RAG SOURCES</small>
                          {m.meta.sources.slice(0, 2).map((src, i) => (
                            <div className="rag-source-item" key={src.id}>
                              <b>[{i + 1}] {src.title}</b>
                              <span>{src.skill}</span>
                            </div>
                          ))}
                        </div>
                      )}

                      {m.role === 'assistant' && m.meta?.mode && (
                        <div className="chat-mode-row">
                          <span className="chat-mode-pill">
                            {m.meta.mode === 'gemini-rag' ? 'Gemini RAG' : 'Local Hybrid RAG'}
                          </span>
                          {m.meta?.gemini_error && m.meta.gemini_error !== 'GEMINI_API_KEY is empty' && (
                            <span className="gemini-warn" title={m.meta.gemini_error}>
                              Gemini fallback: {m.meta.gemini_error}
                            </span>
                          )}
                        </div>
                      )}

                      {m.meta?.suggestions?.length > 0 && m.id === chatMessages[chatMessages.length - 1]?.id && (
                        <div className="tutor-chips">
                          {m.meta.suggestions.map((sug) => (
                            <button
                              key={sug}
                              type="button"
                              onClick={() =>
                                sendChat(sug, {
                                  mode: sug.toLowerCase().includes('quiz') || sug.toLowerCase().includes('next') ? 'practice' : 'qa',
                                  action: sug.toLowerCase().includes('next') ? 'next_question' : null,
                                })
                              }
                            >
                              {sug}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                  <div ref={chatEndRef} />
                </div>

                <div className="chat">
                  <input
                    placeholder={
                      chatMode === 'practice'
                        ? 'Type A/B/C/D or your own answer…'
                        : 'Ask a question or request a YouTube course…'
                    }
                    value={chat}
                    onChange={(e) => setChat(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && sendChat()}
                  />
                  <button onClick={() => sendChat()} disabled={busy}>
                    <Send size={17} />
                  </button>
                </div>
              </div>
            </section>

            <section className="panel yt-section">
              <div className="yt-head">
                <div>
                  <p className="eyebrow">
                    <PlayCircle size={13} /> RECOMMENDED VIDEOS BASED ON YOUR ASSESSMENT ROUND
                  </p>
                  <h2>Targeted videos to master weak areas &amp; earn 80%+ certificates</h2>
                </div>
              </div>
              <div className="yt-grid">
                {(state.assessment_videos || state.youtube_courses || []).map((yt, idx) => (
                  <a key={idx} className="yt-card" href={yt.url} target="_blank" rel="noreferrer">
                    <div className="yt-card-top">
                      <span className="yt-pill">
                        <PlayCircle size={12} /> YouTube Video
                      </span>
                      <small>
                        {yt.skill} · {yt.estimated_hours}h
                      </small>
                    </div>
                    <strong>{yt.title}</strong>
                    <p>{yt.reason || yt.summary}</p>
                    <span className="yt-provider">{yt.provider}</span>
                  </a>
                ))}
              </div>
            </section>

            <section className="panel cert-section">
              <div className="yt-head">
                <div>
                  <p className="eyebrow">
                    <Award size={13} /> COURSE MASTERY CERTIFICATES (SCORE 80%+ IN ASSESSMENT)
                  </p>
                  <h2>
                    Earned Certificates ({(state.certificates || []).length})
                  </h2>
                </div>
              </div>
              {(state.certificates || []).length > 0 ? (
                <div className="cert-grid">
                  {state.certificates.map((cert) => (
                    <div key={cert.id} className="cert-mini">
                      <div className="cert-mini-top">
                        <span className="cert-pill">
                          <Award size={12} /> {cert.score}% Mastered
                        </span>
                        <small>{cert.certificate_code}</small>
                      </div>
                      <strong>{cert.skill}</strong>
                      <p>{cert.course_title}</p>
                      <button
                        type="button"
                        className="outline"
                        onClick={() => setActiveCert(cert)}
                      >
                        View &amp; Print Certificate
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="muted">
                  Score <b>80% or higher</b> on any course assessment or Roadmap Assessment to unlock your Mastery Certificate. Watch the recommended videos above to boost weak topics!
                </p>
              )}
            </section>

            <section className="grid extra-grid">
              <div className="panel recommendation">
                <p className="eyebrow">HYBRID RAG COURSE RECOMMENDATIONS · BM25 + VECTOR + RRF</p>
                {state.recommendations.slice(0, 4).map((r) => (
                  <div key={r.resource_key}>
                    <strong>
                      <a href={r.resource.url || '#'} target="_blank" rel="noreferrer">
                        {r.resource.title}
                      </a>
                    </strong>
                    <small>
                      {r.matched_skills[0]} · {r.resource.type} · {r.estimated_time}h · score {r.score} ·{' '}
                      {r.prerequisite_status}
                    </small>
                    <p>{r.reason}</p>
                  </div>
                ))}
              </div>

              <div className="panel projects-panel">
                <p className="eyebrow">AI &amp; HANDS-ON PORTFOLIO PROJECTS</p>
                {(state.projects || []).map((p, idx) => (
                  <div className="proj-card" key={idx}>
                    <small>
                      {p.skill} · {p.difficulty} · ~{p.estimated_hours}h
                    </small>
                    <strong>{p.title}</strong>
                    <p>{p.description}</p>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}

        {tab === 'roadmap' && (
          <section className="panel roadmap" id="roadmap">
            <p className="eyebrow">PREREQUISITE-AWARE ROADMAP · {state.learner.target_role}</p>
            <h2>Your ordered learning path</h2>
            {items.map((x, i) => (
              <article key={x.id} className={'road ' + x.status.toLowerCase().replace('_', '')}>
                <div className="node">
                  {x.status === 'COMPLETED' ? <CheckCircle2 /> : x.status === 'LOCKED' ? <Lock /> : i + 1}
                </div>
                <div>
                  <small>
                    {x.status.replace('_', ' ')} · {x.kind} · {x.estimated_hours}h
                    {x.prerequisites?.length > 0 && ` · Prereqs: ${x.prerequisites.join(', ')}`}
                  </small>
                  <h3>
                    {x.skill} — {x.title}
                  </h3>
                  <p>{x.reason}</p>
                  <div className="res-links">
                    <a href={x.resource.url || '#'} target="_blank" rel="noreferrer">
                      Primary: {x.resource.title}
                    </a>
                    {(x.all_resources || [])
                      .filter((alt) => alt.title !== x.resource.title)
                      .slice(0, 2)
                      .map((alt) => (
                        <a key={alt.title} href={alt.url || '#'} target="_blank" rel="noreferrer" className="alt-link">
                          Alt ({alt.type}): {alt.title}
                        </a>
                      ))}
                  </div>
                  {x.projects?.length > 0 && (
                    <p className="proj-inline">
                      <Wrench size={13} /> Project: <b>{x.projects[0].title}</b> — {x.projects[0].description}
                    </p>
                  )}
                  {!['LOCKED', 'COMPLETED'].includes(x.status) && (
                    <div className="inline">
                      <button
                        onClick={() =>
                          act(() =>
                            request(`/learners/${state.learner.id}/roadmap/items/${x.id}/complete`, 'POST', {
                              hours: x.estimated_hours,
                            })
                          )
                        }
                      >
                        Complete
                      </button>
                      <button onClick={() => openQuiz(x)}>Take 5-Q Assessment</button>
                      <button
                        onClick={() =>
                          act(() =>
                            request(`/learners/${state.learner.id}/roadmap/items/${x.id}/feedback`, 'POST', {
                              difficulty: 'Too Difficult',
                              usefulness: 'Helpful',
                              note: 'Need a targeted refresher',
                            })
                          )
                        }
                      >
                        Need revision
                      </button>
                    </div>
                  )}
                </div>
              </article>
            ))}
          </section>
        )}

        {tab === 'explore' && catalog && (
          <div className="explorer">
            <section className="panel">
              <p className="eyebrow">
                <Compass size={13} /> CAREER ROADMAPS ({catalog.roadmaps.length} TRACKS)
              </p>
              <h2>Switch or preview another career roadmap</h2>
              <div className="roadmap-cards">
                {catalog.roadmaps.map((rm) => (
                  <div
                    key={rm.role}
                    className={'rm-card ' + (rm.role === state.learner.target_role ? 'current' : '')}
                  >
                    <small>
                      {rm.track} · {rm.total_skills} milestones
                    </small>
                    <h3>{rm.role}</h3>
                    <p>{rm.description}</p>
                    <div className="skill-tags">
                      {rm.required_skills.slice(0, 5).map((sk) => (
                        <span key={sk}>{sk}</span>
                      ))}
                      {rm.required_skills.length > 5 && <span>+{rm.required_skills.length - 5} more</span>}
                    </div>
                    {rm.role === state.learner.target_role ? (
                      <span className="current-pill">Active Roadmap</span>
                    ) : (
                      <button className="outline" disabled={busy} onClick={() => switchRole(rm.role)}>
                        Switch to Roadmap
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </section>

            <section className="panel" style={{ marginTop: 18 }}>
              <p className="eyebrow">
                <BookOpen size={13} /> CURATED COURSE CATALOG ({catalog.courses.length} COURSES)
              </p>
              <h2>Browse courses across {catalog.skills_count} skills</h2>
              <div className="filter-bar">
                <input
                  placeholder="Search courses, skills (e.g. RAG, PyTorch, Docker, FastAPI)..."
                  value={courseFilter}
                  onChange={(e) => setCourseFilter(e.target.value)}
                />
                <select value={courseType} onChange={(e) => setCourseType(e.target.value)}>
                  {['All', 'YouTube', 'Courses', 'Documentation', 'Tutorial', 'Videos', 'Practice'].map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </div>
              <div className="course-grid">
                {filteredCourses.slice(0, 24).map((c, idx) => (
                  <a key={idx} className="course-card" href={c.url || '#'} target="_blank" rel="noreferrer">
                    <small>
                      {c.skill} · {c.type} · {c.difficulty} · {c.estimated_hours}h
                    </small>
                    <strong>{c.title}</strong>
                    <p>{c.summary || c.provider}</p>
                  </a>
                ))}
              </div>
            </section>
          </div>
        )}

        {tab === 'rag' && (
          <section className="panel rag-lab">
            <p className="eyebrow">
              <Database size={13} /> HYBRID RAG RETRIEVAL LAB (BM25 + TF-IDF VECTOR + RRF)
            </p>
            <h2>Inspect what the AI retrieves before answering</h2>
            <p className="lede-sm">
              Query the {catalog?.rag_chunks || 0}-chunk knowledge index spanning concept notes, courses, projects, and roadmaps.
            </p>
            <form className="filter-bar" onSubmit={runRagSearch}>
              <input
                value={ragQuery}
                onChange={(e) => setRagQuery(e.target.value)}
                placeholder="Ask or search (e.g. LoRA vs RAG, HNSW vector search, PyTorch zero_grad)..."
              />
              <select value={ragType} onChange={(e) => setRagType(e.target.value)}>
                <option value="">All Document Types</option>
                <option value="concept">Concept Notes</option>
                <option value="course">Courses</option>
                <option value="project">Projects</option>
                <option value="roadmap">Roadmaps</option>
              </select>
              <button className="primary" type="submit" disabled={busy}>
                <Search size={16} /> Retrieve
              </button>
            </form>
            <div className="rag-results">
              {ragResults.map((r, i) => (
                <article key={r.id} className="rag-hit">
                  <div className="rag-hit-head">
                    <small>
                      #{i + 1} · {r.doc_type.toUpperCase()} · {r.skill}
                    </small>
                    <span className="rag-scores">
                      RRF {r.score} · BM25 #{r.bm25_rank} ({r.bm25_score}) · Vec #{r.vector_rank} ({r.vector_similarity})
                    </span>
                  </div>
                  <h3>{r.title}</h3>
                  <p>{r.content}</p>
                  {r.url && (
                    <a href={r.url} target="_blank" rel="noreferrer">
                      Open source resource →
                    </a>
                  )}
                </article>
              ))}
              {ragResults.length === 0 && (
                <p className="muted">Click Retrieve to inspect ranked chunks and BM25 vs Vector cosine scores.</p>
              )}
            </div>
          </section>
        )}

        {tab === 'assessments' && (
          <section className="panel examiner-lab">
            <div className="ex-head">
              <div>
                <p className="eyebrow">
                  COURSE &amp; ROADMAP ASSESSMENT · {state.learner.target_role}
                </p>
                <h2>
                  Roadmap Practice &amp; Assessment Round ({roadExam?.count || 0} of {roadExam?.total_bank || 315} course questions)
                </h2>
                <p className="lede-sm">
                  Test your knowledge across your {state.learner.target_role} roadmap courses (10 to 100 questions). Results update your skill proficiencies automatically.
                </p>
              </div>
              <button
                type="button"
                className="outline"
                disabled={busy}
                onClick={() => loadRoadmapExam(roadLimit, roadSkill, roadDiff)}
              >
                Reload Questions
              </button>
            </div>

            <div className="filter-bar">
              <select
                value={roadLimit}
                onChange={(e) => {
                  const val = +e.target.value;
                  setRoadLimit(val);
                  loadRoadmapExam(val, roadSkill, roadDiff);
                }}
              >
                {[10, 25, 50, 100].map((n) => (
                  <option key={n} value={n}>
                    {n} Roadmap Questions
                  </option>
                ))}
              </select>
              <select
                value={roadSkill}
                onChange={(e) => {
                  const val = e.target.value;
                  setRoadSkill(val);
                  loadRoadmapExam(roadLimit, val, roadDiff);
                }}
              >
                <option value="All">All Roadmap Courses &amp; Skills</option>
                {(roadExam?.roadmap_skills || items.map((x) => x.skill)).map((sk) => (
                  <option key={sk} value={sk}>
                    {sk}
                  </option>
                ))}
              </select>
              <select
                value={roadDiff}
                onChange={(e) => {
                  const val = e.target.value;
                  setRoadDiff(val);
                  loadRoadmapExam(roadLimit, roadSkill, val);
                }}
              >
                {['All', 'Beginner', 'Intermediate', 'Advanced'].map((d) => (
                  <option key={d} value={d}>
                    {d === 'All' ? 'All Difficulties' : d}
                  </option>
                ))}
              </select>
            </div>

            {roadResult ? (
              <div className="quiz-review">
                <h3>
                  Roadmap Score: {roadResult.score}% ({roadResult.correct}/{roadResult.total}) —{' '}
                  {roadResult.mastered
                    ? '80%+ MASTERED · CERTIFICATE EARNED!'
                    : roadResult.passed
                    ? 'PASSED · SCORE 80%+ FOR CERTIFICATE'
                    : 'NEEDS REVIEW'}
                </h3>
                {roadResult.certificate && (
                  <div className="cert-banner">
                    <div>
                      <strong>
                        <Award size={16} /> Mastery Certificate Unlocked ({roadResult.certificate.certificate_code})
                      </strong>
                      <p>
                        You mastered {roadResult.certificate.course_title} with {roadResult.score}%!
                      </p>
                    </div>
                    <button
                      type="button"
                      className="primary"
                      onClick={() => setActiveCert(roadResult.certificate)}
                    >
                      View Certificate
                    </button>
                  </div>
                )}
                {roadResult.weak_skills?.length > 0 && (
                  <p className="weak-topics">Skills to reinforce: {roadResult.weak_skills.join(', ')}</p>
                )}
                {roadResult.recommended_videos?.length > 0 && (
                  <div className="assess-videos-box">
                    <small>RECOMMENDED VIDEOS TO MASTER THIS ASSESSMENT</small>
                    <div className="yt-grid">
                      {roadResult.recommended_videos.map((v, idx) => (
                        <a key={idx} className="yt-card" href={v.url} target="_blank" rel="noreferrer">
                          <div className="yt-card-top">
                            <span className="yt-pill">
                              <PlayCircle size={12} /> {v.skill}
                            </span>
                            <small>{v.estimated_hours}h</small>
                          </div>
                          <strong>{v.title}</strong>
                          <p>{v.reason}</p>
                        </a>
                      ))}
                    </div>
                  </div>
                )}
                <div className="plan-grid" style={{ marginBottom: 14 }}>
                  {roadResult.skill_breakdown.slice(0, 6).map((sb) => (
                    <div key={sb.skill} className="plan-card">
                      <small>{sb.skill}</small>
                      <strong>
                        {sb.score}% ({sb.correct}/{sb.total})
                      </strong>
                    </div>
                  ))}
                </div>
                {roadResult.rag_study_tips?.length > 0 && (
                  <div className="rag-tips">
                    <small>RAG RECOMMENDED STUDY NOTES</small>
                    {roadResult.rag_study_tips.map((t) => (
                      <p key={t.id}>
                        <b>{t.title}:</b> {t.snippet}
                      </p>
                    ))}
                  </div>
                )}
                <div className="review-actions" style={{ justifyContent: 'flex-start', marginBottom: 14 }}>
                  <button className="primary" onClick={() => loadRoadmapExam(roadLimit, roadSkill, roadDiff)}>
                    Start Fresh Roadmap Round
                  </button>
                </div>
                <div className="review-list">
                  {roadResult.question_results.map((r, i) => (
                    <div key={r.question_id} className={'review-item ' + (r.is_correct ? 'ok' : 'bad')}>
                      <div className="review-head">
                        {r.is_correct ? <CheckCircle2 size={16} /> : <XCircle size={16} />}
                        <strong>
                          Q{i + 1} ({r.skill}): {r.question}
                        </strong>
                      </div>
                      <small>
                        Your answer: <b>{r.selected_answer || 'Unanswered'}</b>
                        {!r.is_correct && (
                          <>
                            {' '}
                            · Correct: <b>{r.correct_answer}</b>
                          </>
                        )}
                      </small>
                      <p>{r.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="ex-exam">
                <div className="ex-toolbar">
                  <small>
                    Answered{' '}
                    {
                      Object.keys(roadAnswers).filter((k) =>
                        (roadExam?.questions || []).some((q) => q.question_id === k)
                      ).length
                    }{' '}
                    of {roadExam?.questions?.length || 0} questions
                  </small>
                  <button
                    className="primary"
                    disabled={busy || !(roadExam?.questions?.length > 0)}
                    onClick={async () => {
                      try {
                        setBusy(true);
                        const res = await request(`/learners/${state.learner.id}/roadmap/assessment`, 'POST', {
                          answers: roadAnswers,
                          question_ids: roadExam.questions.map((q) => q.question_id),
                        });
                        setRoadResult(res);
                        await load(state.learner.id);
                      } catch (e) {
                        setError(e.message);
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {busy ? 'Grading…' : `Submit ${roadExam?.questions?.length || 0}-Question Assessment`}
                  </button>
                </div>

                {(roadExam?.questions || []).map((q, idx) => (
                  <div key={q.question_id} className="ex-card">
                    <div className="q-meta">
                      <span>
                        Q{idx + 1} of {roadExam.questions.length}
                      </span>
                      <span className="tag">{q.skill}</span>
                      <span className="tag">{q.topic}</span>
                      <span className={'diff ' + q.difficulty.toLowerCase()}>{q.difficulty}</span>
                    </div>
                    <h3>{q.question}</h3>
                    {q.code && <pre className="code-box">{q.code}</pre>}
                    <div className="ex-opts">
                      {q.options.map((opt) => (
                        <label
                          key={opt}
                          className={roadAnswers[q.question_id] === opt ? 'opt selected' : 'opt'}
                        >
                          <input
                            type="radio"
                            name={'road-' + q.question_id}
                            checked={roadAnswers[q.question_id] === opt}
                            onChange={() => setRoadAnswers({ ...roadAnswers, [q.question_id]: opt })}
                          />
                          {opt}
                        </label>
                      ))}
                    </div>
                  </div>
                ))}

                {roadExam?.questions?.length > 0 && (
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={async () => {
                      try {
                        setBusy(true);
                        const res = await request(`/learners/${state.learner.id}/roadmap/assessment`, 'POST', {
                          answers: roadAnswers,
                          question_ids: roadExam.questions.map((q) => q.question_id),
                        });
                        setRoadResult(res);
                        await load(state.learner.id);
                      } catch (e) {
                        setError(e.message);
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {busy ? 'Grading…' : `Submit ${roadExam.questions.length}-Question Assessment`}
                  </button>
                )}
              </div>
            )}
          </section>
        )}
      </section>

      {tab !== 'overview' && (
        <>
          <button
            type="button"
            className="fab-chat"
            onClick={() => setChatOpen(!chatOpen)}
          >
            <MessageSquare size={18} /> {chatOpen ? 'Close Chatbot' : 'AI Q&A Chatbot'}
          </button>

          {chatOpen && (
            <div className="chat-drawer panel tutor chatbot-panel">
              <div className="chatbot-head">
                <div>
                  <p className="eyebrow">
                    <Bot size={14} /> AI Q&amp;A &amp; PRACTICE CHATBOT
                  </p>
                </div>
                <button className="icon-btn" type="button" onClick={() => setChatOpen(false)}>
                  ×
                </button>
              </div>
              <div className="mode-switch">
                <button
                  type="button"
                  className={chatMode === 'qa' ? 'active' : ''}
                  onClick={() => setChatMode('qa')}
                >
                  Study Q&amp;A
                </button>
                <button
                  type="button"
                  className={chatMode === 'practice' ? 'active' : ''}
                  onClick={() => {
                    setChatMode('practice');
                    sendChat('', { mode: 'practice', action: 'start_practice' });
                  }}
                >
                  Quiz &amp; Answer Me
                </button>
              </div>
              <div className="chat-thread">
                {chatMessages.map((m) => (
                  <div key={m.id} className={'chat-bubble ' + m.role}>
                    <div className="bubble-text">{m.content}</div>
                    {m.role === 'assistant' && m.meta?.mode && (
                      <div className="chat-mode-row">
                        <span className="chat-mode-pill">
                          {m.meta.mode === 'gemini-rag' ? 'Gemini RAG' : 'Local Hybrid RAG'}
                        </span>
                        {m.meta?.gemini_error && m.meta.gemini_error !== 'GEMINI_API_KEY is empty' && (
                          <span className="gemini-warn" title={m.meta.gemini_error}>
                            Gemini fallback: {m.meta.gemini_error}
                          </span>
                        )}
                      </div>
                    )}
                    {m.meta?.question?.options && (
                      <div className="chat-options">
                        {m.meta.question.options.map((opt, idx) => (
                          <button
                            key={opt}
                            type="button"
                            disabled={busy}
                            onClick={() => sendChat(opt, { mode: 'practice', skill: m.meta.question.skill })}
                          >
                            <b>{String.fromCharCode(65 + idx)}.</b> {opt}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
              <div className="chat">
                <input
                  placeholder={chatMode === 'practice' ? 'Type your answer…' : 'Ask anything…'}
                  value={chat}
                  onChange={(e) => setChat(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && sendChat()}
                />
                <button onClick={() => sendChat()} disabled={busy}>
                  <Send size={17} />
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {quiz && (
        <div className="modal">
          <div className="quiz">
            <button
              className="close"
              onClick={() => {
                setQuiz(null);
                setQuizResult(null);
              }}
            >
              ×
            </button>

            {!quizResult ? (
              <>
                <p className="eyebrow">
                  READINESS CHECK · {quiz.skill} · ATTEMPT #{quiz.attempt || 1} · PASS {quiz.passing_score || 70}% · CERTIFICATE {quiz.mastery_score || 80}%+
                </p>
                <h2>Demonstrate understanding ({quiz.questions.length} questions)</h2>
                <div className="quiz-progress">
                  <div className="bar">
                    <i style={{ width: `${(answeredCount / Math.max(quiz.questions.length, 1)) * 100}%` }} />
                  </div>
                  <small>
                    {answeredCount} of {quiz.questions.length} answered
                  </small>
                </div>

                {quiz.questions.map((q, idx) => (
                  <div className="question" key={q.question_id || q.id}>
                    <div className="q-meta">
                      <span>Q{idx + 1}</span>
                      <span className="tag">{q.topic}</span>
                      <span className={'diff ' + (q.difficulty || 'Intermediate').toLowerCase()}>{q.difficulty}</span>
                    </div>
                    <strong>{q.question}</strong>
                    {q.code && <pre className="code-box">{q.code}</pre>}
                    {q.options.map((o) => (
                      <label
                        key={o}
                        className={
                          (answers[q.question_id] ?? answers[q.id]) === o ? 'opt selected' : 'opt'
                        }
                      >
                        <input
                          type="radio"
                          name={'q' + q.id}
                          checked={(answers[q.question_id] ?? answers[q.id]) === o}
                          onChange={() =>
                            setAnswers({
                              ...answers,
                              [q.question_id || q.id]: o,
                              [q.id]: o,
                            })
                          }
                        />
                        {o}
                      </label>
                    ))}
                  </div>
                ))}
                <button className="primary" disabled={busy} onClick={submitQuiz}>
                  {busy ? 'Grading…' : 'Submit assessment'}
                </button>
              </>
            ) : (
              <div className="quiz-review">
                <p className="eyebrow">ASSESSMENT DIAGNOSTIC · {quizResult.skill}</p>
                <h2>
                  {quizResult.mastered
                    ? 'Mastery Achieved (80%+)!'
                    : quizResult.passed
                    ? 'Passed — Watch Videos for 80%+ Mastery'
                    : 'Needs Targeted Review'}{' '}
                  — {quizResult.score}% ({quizResult.correct}/{quizResult.total})
                </h2>
                <p className="review-banner">
                  Proficiency updated: <b>{quizResult.proficiency_before}%</b> → <b>{quizResult.proficiency_after}%</b>.{' '}
                  {quizResult.adaptation}
                </p>
                {quizResult.certificate && (
                  <div className="cert-banner">
                    <div>
                      <strong>
                        <Award size={16} /> Course Mastery Certificate Earned!
                      </strong>
                      <p>
                        Certificate ID: <b>{quizResult.certificate.certificate_code}</b> · {quizResult.skill} ({quizResult.score}%)
                      </p>
                    </div>
                    <button
                      type="button"
                      className="primary"
                      onClick={() => {
                        setQuiz(null);
                        setQuizResult(null);
                        setActiveCert(quizResult.certificate);
                      }}
                    >
                      View Certificate
                    </button>
                  </div>
                )}
                {quizResult.recommended_videos?.length > 0 && (
                  <div className="assess-videos-box">
                    <small>RECOMMENDED VIDEOS BASED ON YOUR ASSESSMENT RESULT</small>
                    <div className="yt-grid">
                      {quizResult.recommended_videos.map((v, idx) => (
                        <a key={idx} className="yt-card" href={v.url} target="_blank" rel="noreferrer">
                          <div className="yt-card-top">
                            <span className="yt-pill">
                              <PlayCircle size={12} /> Video
                            </span>
                            <small>{v.estimated_hours}h</small>
                          </div>
                          <strong>{v.title}</strong>
                          <p>{v.reason}</p>
                        </a>
                      ))}
                    </div>
                  </div>
                )}
                {quizResult.weak_topics?.length > 0 && (
                  <p className="weak-topics">Focus topics: {quizResult.weak_topics.join(', ')}</p>
                )}

                <div className="review-list">
                  {quizResult.question_results.map((qr, i) => (
                    <div key={qr.question_id} className={'review-item ' + (qr.is_correct ? 'ok' : 'bad')}>
                      <div className="review-head">
                        {qr.is_correct ? <CheckCircle2 size={16} /> : <XCircle size={16} />}
                        <strong>
                          Q{i + 1}: {qr.question}
                        </strong>
                      </div>
                      <small>
                        Your answer: <b>{qr.selected_answer || 'No answer selected'}</b>
                        {!qr.is_correct && (
                          <>
                            {' '}
                            · Correct: <b>{qr.correct_answer}</b>
                          </>
                        )}
                      </small>
                      <p>{qr.explanation}</p>
                    </div>
                  ))}
                </div>

                {quizResult.rag_study_tips?.length > 0 && (
                  <div className="rag-tips">
                    <small>RAG RECOMMENDED STUDY NOTES</small>
                    {quizResult.rag_study_tips.map((t) => (
                      <p key={t.id}>
                        <b>{t.title}:</b> {t.snippet}
                      </p>
                    ))}
                  </div>
                )}

                <div className="review-actions">
                  <button
                    className="outline"
                    onClick={() => openQuiz(itemFor(quiz.itemId))}
                  >
                    Retake with rotated questions
                  </button>
                  <button
                    className="primary"
                    onClick={() => {
                      setQuiz(null);
                      setQuizResult(null);
                    }}
                  >
                    Back to Dashboard
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      {activeCert && (
        <div className="modal">
          <div className="cert-modal">
            <button className="close" onClick={() => setActiveCert(null)}>
              ×
            </button>
            <div className="certificate-sheet">
              <div className="cert-crest">
                <Award size={32} />
                <span>PATHMIND AI · CERTIFICATE OF MASTERY</span>
              </div>
              <p className="cert-sub">THIS CERTIFIES THAT</p>
              <h1>{activeCert.learner_name}</h1>
              <p className="cert-sub">HAS SUCCESSFULLY MASTERED THE COURSE &amp; ASSESSMENT FOR</p>
              <h2>{activeCert.skill}</h2>
              <p className="cert-course">{activeCert.course_title}</p>
              <div className="cert-meta-row">
                <div>
                  <small>ASSESSMENT SCORE</small>
                  <strong>{activeCert.score}% (80%+ Mastery)</strong>
                </div>
                <div>
                  <small>CERTIFICATE ID</small>
                  <strong>{activeCert.certificate_code}</strong>
                </div>
                <div>
                  <small>ISSUED</small>
                  <strong>{(activeCert.issued_at || '').slice(0, 10) || 'Verified'}</strong>
                </div>
              </div>
            </div>
            <div className="review-actions" style={{ marginTop: 16 }}>
              <button className="outline" onClick={() => window.print()}>
                <Printer size={15} /> Print / Save as PDF
              </button>
              <button className="primary" onClick={() => setActiveCert(null)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
      {renderAuthModal()}
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
