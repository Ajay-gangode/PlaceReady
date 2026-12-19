// PlaceReady frontend: plain JavaScript, no libraries. One file, five pages:
// login, dashboard (#/), test (#/test/ID), result (#/result/ID), history (#/history).

const app = document.getElementById('app');
const nav = document.getElementById('nav');

// ---- small helpers ----------------------------------------------------------
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const token = () => localStorage.getItem('token');
// Code in a neat box with line numbers. Everything is escaped first, so it is safe.
const codeBlock = (code) => `<pre class="code">${String(code).split('\n').map((l) => `<span class="line">${esc(l) || ' '}</span>`).join('')}</pre>`;
// Plain text, but if a ``` code block slipped into it, show that part as a proper code box.
const richText = (text) => String(text ?? '').split(/```[a-zA-Z0-9+#]*\n?([\s\S]*?)(?:```|$)/g)
  .map((part, i) => (i % 2 ? codeBlock(part.replace(/\n$/, '')) : esc(part).replace(/\n/g, '<br>'))).join('');
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '-');

async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (token()) headers.Authorization = 'Bearer ' + token();
  const res = await fetch('/api' + path, { ...options, headers, body: options.body ? JSON.stringify(options.body) : undefined });
  if (res.status === 401 && token()) { localStorage.removeItem('token'); location.hash = '#/login'; }
  if (!res.ok) {
    let msg = 'Something went wrong';
    try { const d = await res.json(); msg = typeof d.detail === 'string' ? d.detail : 'Please check your input'; } catch (e) { /* not JSON */ }
    throw new Error(msg);
  }
  return res.json();
}

function drawNav() {
  nav.innerHTML = token()
    ? `<a class="brand" href="#/"><img src="logo.png" alt="">PlaceReady</a><a href="#/">Dashboard</a><a href="#/history">My History</a><a href="#" id="logout">Log out</a>`
    : `<a class="brand" href="#/login"><img src="logo.png" alt="">PlaceReady</a>`;
  const out = document.getElementById('logout');
  if (out) out.onclick = (e) => { e.preventDefault(); localStorage.removeItem('token'); location.hash = '#/login'; };
}

// ---- login / register -------------------------------------------------------
function loginPage() {
  let mode = 'login';
  const draw = (error = '') => {
    app.innerHTML = `<div class="card" style="max-width:420px;margin:40px auto">
      <img src="logo.png" alt="PlaceReady" class="login-logo">
      <h2>${mode === 'login' ? 'Log in' : 'Create account'}</h2>
      <p class="muted">Practice placement tests with AI-written questions, then get a report and a 15-day roadmap.</p>
      ${mode === 'register' ? '<label>Name</label><input id="name">' : ''}
      <label>Email</label><input id="email" type="email">
      <label>Password</label><input id="password" type="password">
      <div class="error">${esc(error)}</div>
      <button id="go">${mode === 'login' ? 'Log in' : 'Register'}</button>
      <button class="light" id="switch">${mode === 'login' ? 'New here? Register' : 'Have an account? Log in'}</button></div>`;
    document.getElementById('switch').onclick = () => { mode = mode === 'login' ? 'register' : 'login'; draw(); };
    document.getElementById('go').onclick = async () => {
      const body = { email: document.getElementById('email').value, password: document.getElementById('password').value };
      if (mode === 'register') body.name = document.getElementById('name').value;
      try {
        const data = await api('/auth/' + mode, { method: 'POST', body });
        localStorage.setItem('token', data.token);
        location.hash = '#/';
      } catch (e) { draw(e.message); }
    };
  };
  draw();
}

// ---- dashboard --------------------------------------------------------------
async function dashboardPage() {
  app.innerHTML = '<p class="muted">Loading...</p>';
  const [topics, history] = await Promise.all([api('/topics'), api('/history')]);
  const open = history.find((h) => h.status === 'in_progress');
  app.innerHTML = `<h2>Choose a topic</h2>
    ${open ? `<div class="banner">You have an unfinished test: <b>${esc(open.title)}</b>.
      <a class="btn" href="#/test/${open.id}">Resume</a> <button class="danger" id="discard">Discard</button></div>` : ''}
    <div class="grid">${topics.map((t) => `<button class="topic" data-id="${t.id}"><b>${t.icon} ${esc(t.name)}</b><span class="muted">${esc(t.desc)}</span></button>`).join('')}</div>
    <div id="picker"></div>`;
  if (open) document.getElementById('discard').onclick = async () => {
    if (confirm('Discard this unfinished test?')) { await api('/tests/' + open.id, { method: 'DELETE' }); dashboardPage(); }
  };
  document.querySelectorAll('.topic').forEach((b) => {
    b.onclick = () => {
      const topic = topics.find((t) => t.id === b.dataset.id);
      document.getElementById('picker').innerHTML = `<div class="card" style="margin-top:16px"><h3>${esc(topic.name)}</h3>
        <p>20 questions. Choose the question type:</p>
        <button data-f="mcq">MCQ</button> <button data-f="descriptive">Descriptive</button>
        <div class="error" id="err"></div></div>`;
      document.getElementById('picker').scrollIntoView({ behavior: 'smooth' });
      document.querySelectorAll('[data-f]').forEach((x) => {
        x.onclick = async () => {
          document.querySelectorAll('[data-f]').forEach((y) => { y.disabled = true; });
          x.textContent = 'Writing your first question...';
          try { const st = await api('/tests', { method: 'POST', body: { topic: topic.id, format: x.dataset.f } }); location.hash = '#/test/' + st.id; }
          catch (e) { document.getElementById('err').textContent = e.message; document.querySelectorAll('[data-f]').forEach((y) => { y.disabled = false; }); }
        };
      });
    };
  });
}

// ---- test page --------------------------------------------------------------
async function testPage(id) {
  app.innerHTML = '<p class="muted">Loading your test...</p>';
  let st = await api('/tests/' + id);
  if (st.status === 'completed') { location.hash = '#/result/' + id; return; }
  let selected = null;

  function showQuestion() {
    const q = st.current;
    selected = null;
    app.innerHTML = `<div class="card">
      <span class="badge">${esc(st.topic_name)}</span><span class="badge">${esc(q.level)}</span><span class="muted">${esc(q.concept)}</span>
      <div class="bar"><div style="width:${(100 * st.answered) / st.total}%"></div></div>
      <div class="muted">Question ${q.number} of ${st.total}</div>
      <div class="question">${richText(q.question)}</div>
      ${q.code ? codeBlock(q.code) : ''}
      ${q.qtype === 'mcq'
        ? q.options.map((o, i) => `<button class="option" data-i="${i}">${'ABCD'[i]}. ${esc(o)}</button>`).join('')
        : '<textarea id="answer" placeholder="Write your answer in 3-4 sentences..."></textarea>'}
      <div class="error" id="err"></div>
      <button id="submit" ${q.qtype === 'mcq' ? 'disabled' : ''}>Submit answer</button>
      <div id="feedback"></div></div>`;
    document.querySelectorAll('.option').forEach((b) => {
      b.onclick = () => {
        selected = +b.dataset.i;
        document.querySelectorAll('.option').forEach((x) => x.classList.toggle('selected', x === b));
        document.getElementById('submit').disabled = false;
      };
    });
    document.getElementById('submit').onclick = () => submit(q);
  }

  async function submit(q) {
    const btn = document.getElementById('submit');
    btn.disabled = true;
    btn.textContent = q.qtype === 'mcq' ? 'Checking...' : 'AI is checking your answer...';
    try {
      const body = q.qtype === 'mcq' ? { selected_index: selected } : { answer: document.getElementById('answer').value };
      const res = await api('/tests/' + id + '/answer', { method: 'POST', body });
      showFeedback(q, res);
    } catch (e) {
      document.getElementById('err').textContent = e.message;
      btn.disabled = false; btn.textContent = 'Submit answer';
    }
  }

  function showFeedback(q, res) {
    const ev = res.evaluation;
    btnDone();
    if (q.qtype === 'mcq') {
      document.querySelectorAll('.option').forEach((b, i) => {
        b.disabled = true;
        if (i === ev.correct_index) b.classList.add('right'); else if (i === ev.selected_index) b.classList.add('wrong');
      });
    } else document.getElementById('answer').disabled = true;
    const list = (title, items) => (items && items.length ? `<p><b>${title}</b></p><ul>${items.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '');
    document.getElementById('feedback').innerHTML = `<div class="feedback ${ev.correct ? 'good' : 'bad'}">
      <b>${q.qtype === 'mcq' ? (ev.correct ? 'Correct!' : 'Incorrect') : `Score: ${ev.score_out_of_10} / 10`}</b>
      ${ev.feedback ? `<p>${esc(ev.feedback)}</p>` : ''}${list('You covered', ev.covered)}${list('Missing', ev.missing)}
      ${ev.model_answer ? `<p><b>Model answer</b></p><p>${esc(ev.model_answer)}</p>` : ''}
      <button id="next">${res.is_last ? 'See my report' : 'Next question'}</button></div>`;
    document.getElementById('next').onclick = () => (res.is_last ? finishTest() : nextQuestion());
  }
  function btnDone() { const b = document.getElementById('submit'); if (b) b.style.display = 'none'; }

  async function nextQuestion() {
    app.innerHTML = '<div class="card"><p>The Question Generator agent is writing your next question...</p></div>';
    try { st = await api('/tests/' + id); showQuestion(); }
    catch (e) { app.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p><button id="retry">Try again</button></div>`; document.getElementById('retry').onclick = nextQuestion; }
  }

  async function finishTest() {
    app.innerHTML = '<div class="card"><p>The Report and Roadmap agents are analysing your answers. This takes 10-20 seconds...</p></div>';
    try { await api('/tests/' + id + '/finish', { method: 'POST' }); location.hash = '#/result/' + id; }
    catch (e) { app.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p><button id="retry">Try again</button></div>`; document.getElementById('retry').onclick = finishTest; }
  }

  if (st.current) showQuestion(); else if (st.answered >= st.total) finishTest(); else nextQuestion();
}

// ---- result page (also used to open old reports from History) ----------------
async function resultPage(id) {
  app.innerHTML = '<p class="muted">Loading report...</p>';
  const d = await api('/tests/' + id + '/report');
  const r = d.report, fb = r.feedback;
  const ul = (items) => `<ul>${(items || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>`;
  app.innerHTML = `<div class="card"><h2>${esc(d.title)}</h2><p class="muted">${fmtDate(d.date)}</p>
      <div class="score">${r.marks} / ${r.total} (${r.percent}%)</div><p><b>${esc(r.label)}</b></p><p>${esc(fb.summary)}</p>
      <button id="pdf">Download PDF report</button> <a class="btn light" href="#/history">History</a></div>
    <div class="two"><div class="card"><h3>Strong points</h3>${ul(fb.strengths)}</div>
      <div class="card"><h3>Weak points</h3>${ul(fb.weaknesses)}</div></div>
    <div class="card"><h3>How to improve</h3>${ul(fb.improvements)}</div>
    <div class="card"><h3>Concept-wise score</h3><table><tr><th>Concept</th><th>Questions</th><th>Score</th></tr>
      ${r.concepts.map((c) => `<tr><td>${esc(c.concept)}</td><td>${c.attempts}</td><td>${c.percent}%</td></tr>`).join('')}</table></div>
    <div class="card"><h3>Your ${r.roadmap.length}-day roadmap</h3><div class="days">
      ${r.roadmap.map((x) => `<div class="day"><b>Day ${x.day}: ${esc(x.focus)}</b> <span class="muted">${x.hours} h</span>${ul(x.tasks)}</div>`).join('')}</div></div>
    <div class="card"><h3>Question review</h3>${d.review.map((q) => `<details><summary>Q${q.number}. ${esc(q.concept)} - ${q.marks} / 1</summary>
      <p>${richText(q.question)}</p>${q.code ? codeBlock(q.code) : ''}
      ${q.options ? `<ul>${q.options.map((o, i) => `<li>${i === q.correct_index ? '<b>' : ''}${'ABCD'[i]}. ${esc(o)}${i === q.correct_index ? ' (correct)</b>' : ''}${i === q.selected_index ? ' - your answer' : ''}</li>`).join('')}</ul>`
        : `<p><b>Your answer:</b> ${esc(q.answer) || '-'}</p><p><b>Model answer:</b> ${esc(q.model_answer)}</p>`}
      ${q.feedback ? `<p class="muted">${esc(q.feedback)}</p>` : ''}</details>`).join('')}</div>`;
  document.getElementById('pdf').onclick = async (e) => {   // the PDF needs the login token, so fetch it and save it
    e.target.disabled = true;
    const res = await fetch(`/api/tests/${id}/report.pdf`, { headers: { Authorization: 'Bearer ' + token() } });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await res.blob());
    a.download = 'PlaceReady-report.pdf';
    a.click();
    e.target.disabled = false;
  };
}

// ---- history ----------------------------------------------------------------
async function historyPage() {
  app.innerHTML = '<p class="muted">Loading...</p>';
  const rows = await api('/history');
  app.innerHTML = `<h2>My history</h2><div class="card">${rows.length ? `<table>
    <tr><th>Test</th><th>Date</th><th>Score</th><th></th></tr>
    ${rows.map((h) => `<tr><td>${esc(h.title)}</td><td>${fmtDate(h.created_at)}</td>
      <td>${h.status === 'completed' ? h.percent + '% - ' + esc(h.label) : 'Unfinished'}</td>
      <td>${h.status === 'completed' ? `<a href="#/result/${h.id}">Report</a>` : `<a href="#/test/${h.id}">Resume</a>`}</td></tr>`).join('')}</table>`
    : '<p>No tests yet. Take your first test from the dashboard.</p>'}</div>`;
}

// ---- router -----------------------------------------------------------------
async function route() {
  drawNav();
  const [, page, id] = (location.hash || '#/').split('/');
  if (!token() && page !== 'login') { location.hash = '#/login'; return; }
  try {
    if (page === 'login') return loginPage();
    if (page === 'test') return await testPage(id);
    if (page === 'result') return await resultPage(id);
    if (page === 'history') return await historyPage();
    return await dashboardPage();
  } catch (e) {
    app.innerHTML = `<div class="card"><p class="error">${esc(e.message)}</p><a class="btn" href="#/">Back to dashboard</a></div>`;
  }
}
window.addEventListener('hashchange', route);
route();
