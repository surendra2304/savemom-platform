import React, { useEffect, useState } from 'react'
import { api, setToken, getToken, BASE } from './api'

const useLoad = (fn, deps = []) => {
  const [data, setData] = useState(null); const [err, setErr] = useState('')
  const reload = () => { fn().then(setData).catch(e => setErr(e.message)) }
  useEffect(reload, deps)
  return { data, err, reload, setData }
}
const Badge = ({ v }) => <span className={`badge ${v}`}>{v}</span>
const Err = ({ e }) => e ? <div className="err">{e}</div> : null
function Ring({ label, value, target, percent, unit }) {
  const p = percent ?? 0, r = 50, c = 2 * Math.PI * r
  return <div className="ring"><svg width="118" height="118">
    <circle cx="59" cy="59" r={r} fill="none" stroke="#ccfbf1" strokeWidth="10" />
    <circle cx="59" cy="59" r={r} fill="none" stroke="#0d9488" strokeWidth="10" strokeLinecap="round"
      strokeDasharray={c} strokeDashoffset={c - c * Math.min(p, 100) / 100} /></svg>
    <div className="val"><b>{value}{unit}</b><span>{label}{target ? ` / ${target}` : ''}</span><span>{p}%</span></div></div>
}

function Login({ onLogin }) {
  const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [err, setErr] = useState('')
  const submit = async (e, em, pw) => {
    e?.preventDefault(); setErr('')
    try {
      const r = await api('/auth/login', { method: 'POST', body: { email: em || email, password: pw || password } })
      setToken(r.access_token); localStorage.setItem('refresh_token', r.refresh_token); onLogin(r.user)
    } catch (ex) { setErr(ex.message) }
  }
  const demo = [
    ['Super Admin', 'superadmin@savemom.example', 'SuperAdmin@123'],
    ['Company Admin', 'admin@acme.example', 'Admin@12345'],
    ['HR', 'hr@acme.example', 'Hr@12345678'],
    ['Manager', 'manager@acme.example', 'Manager@123'],
    ['Employee', 'employee@acme.example', 'Employee@123'],
  ]
  return <div className="login-wrap"><div className="login-card">
    <h2 style={{ marginBottom: 4 }}>🌿 Savemom Portal</h2>
    <p style={{ color: '#64748b', marginTop: 0 }}>Employee Management &amp; Wellness Platform</p>
    <Err e={err} />
    <form onSubmit={submit}>
      <label className="f">Email</label><input value={email} onChange={e => setEmail(e.target.value)} required />
      <label className="f">Password</label><input type="password" value={password} onChange={e => setPassword(e.target.value)} required />
      <button className="btn" style={{ width: '100%', marginTop: 16 }}>Sign in</button>
    </form>
    <div className="demo-creds"><b>Seeded test accounts</b> (click to sign in):<br />
      {demo.map(([label, em, pw]) => <div key={em}>{label}: <button onClick={e => submit(e, em, pw)}>{em}</button></div>)}
    </div>
    <p style={{ fontSize: 12, color: '#94a3b8' }}>API: {BASE} · Swagger: {BASE}/docs</p>
  </div></div>
}

function Dashboard({ user }) {
  const { data, err, reload } = useLoad(() => api('/dashboard'))
  const [msg, setMsg] = useState('')
  const act = async path => { try { await api(path, { method: 'POST' }); setMsg('Done.'); reload() } catch (e) { setMsg(e.message) } }
  if (!data) return <><Err e={err} /><p>Loading…</p></>
  const att = data.today_attendance
  return <><h2>Welcome, {user.full_name}</h2><Err e={err} />{msg && <div className="ok">{msg}</div>}
    <div className="grid">
      <div className="card"><div className="label">Today's attendance</div>
        <div className="stat" style={{ fontSize: 20 }}>{att ? att.status : 'Not checked in'}</div>
        <p>{att?.check_in ? `In: ${new Date(att.check_in).toLocaleTimeString()}` : ''} {att?.check_out ? `· Out: ${new Date(att.check_out).toLocaleTimeString()} · ${att.hours}h` : ''}</p>
        {!att?.check_in && <button className="btn" onClick={() => act('/attendance/check-in')}>Check in</button>}
        {att?.check_in && !att?.check_out && <button className="btn" onClick={() => act('/attendance/check-out')}>Check out</button>}
      </div>
      <div className="card"><div className="label">Wellness points</div><div className="stat">{user.points}</div>
        <p>🔥 {user.streak_days}-day streak</p></div>
      <div className="card"><div className="label">Unread notifications</div><div className="stat">{data.unread_notifications}</div>
        <p>Pending: {data.pending_my_requests.leave} leave · {data.pending_my_requests.permissions} permission</p></div>
      {data.team && <div className="card"><div className="label">Team present today</div>
        <div className="stat">{data.team.present_today}/{data.team.size}</div>
        <p>Awaiting approval: {data.team.pending_approvals.leave} leave · {data.team.pending_approvals.permissions} permission</p></div>}
    </div>
    <div className="card"><h3>Leave balances</h3><table><thead><tr><th>Type</th><th>Annual</th><th>Used</th><th>Pending</th><th>Available</th></tr></thead>
      <tbody>{data.leave_balances.map(b => <tr key={b.leave_type}><td>{b.leave_type}</td><td>{b.annual_days}</td><td>{b.used}</td><td>{b.pending}</td><td><b>{b.available}</b></td></tr>)}</tbody></table></div>
    <div className="grid">
      <div className="card"><h3>Announcements</h3>{data.announcements.map((a, i) => <p key={i}><b>{a.title}</b><br />{a.body}</p>)}</div>
      <div className="card"><h3>Upcoming holidays</h3>{data.upcoming_holidays.map((h, i) => <p key={i}>{h.date} — {h.name}</p>)}</div>
    </div></>
}

function Employees({ user }) {
  const [search, setSearch] = useState('')
  const { data, err, reload } = useLoad(() => api(`/employees?size=50&search=${encodeURIComponent(search)}`), [search])
  const [form, setForm] = useState({ email: '', full_name: '', password: '', role: 'employee', department: 'Engineering', designation: '' })
  const [msg, setMsg] = useState('')
  const create = async e => { e.preventDefault(); try { await api('/employees', { method: 'POST', body: form }); setMsg('Employee created.'); reload() } catch (ex) { setMsg(ex.message) } }
  return <><h2>Employees</h2><Err e={err} />{msg && <div className="ok">{msg}</div>}
    <div className="card"><input placeholder="Search name or email…" value={search} onChange={e => setSearch(e.target.value)} />
      <table><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Department</th><th>Designation</th><th>Points</th></tr></thead>
        <tbody>{(data?.items || []).map(u => <tr key={u.id}><td>{u.full_name}</td><td>{u.email}</td><td><Badge v={u.role} /></td><td>{u.department}</td><td>{u.designation}</td><td>{u.points}</td></tr>)}</tbody></table></div>
    {['company_admin', 'hr'].includes(user.role) && <form className="card" onSubmit={create}><h3>Add employee</h3>
      <div className="row">
        <div><label className="f">Full name</label><input required value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} /></div>
        <div><label className="f">Email</label><input required value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} /></div>
        <div><label className="f">Password</label><input required type="password" minLength="8" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} /></div>
        <div><label className="f">Role</label><select value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}>
          {['employee', 'manager', 'hr', 'company_admin'].map(r => <option key={r}>{r}</option>)}</select></div>
        <div><label className="f">Department</label><input value={form.department} onChange={e => setForm({ ...form, department: e.target.value })} /></div>
        <div><label className="f">Designation</label><input value={form.designation} onChange={e => setForm({ ...form, designation: e.target.value })} /></div>
      </div><button className="btn" style={{ marginTop: 14 }}>Create employee</button></form>}</>
}

function Attendance() {
  const { data, err } = useLoad(() => api('/attendance?size=100'))
  const sum = useLoad(() => api('/attendance/summary'))
  return <><h2>Attendance</h2><Err e={err} />
    {sum.data && <div className="card">Today: <b>{sum.data.present}</b> present · <b>{sum.data.checked_out}</b> checked out
      {sum.data.missing_checkin_user_ids?.length > 0 && <> · missing check-in user IDs: {sum.data.missing_checkin_user_ids.join(', ')}</>}</div>}
    <div className="card"><table><thead><tr><th>Date</th><th>User</th><th>Check-in</th><th>Check-out</th><th>Status</th><th>Hours</th></tr></thead>
      <tbody>{(data?.items || []).map(a => <tr key={a.id}><td>{a.work_date}</td><td>{a.user_id}</td>
        <td>{a.check_in ? new Date(a.check_in).toLocaleTimeString() : '—'}</td>
        <td>{a.check_out ? new Date(a.check_out).toLocaleTimeString() : '—'}</td>
        <td><Badge v={a.status} /></td><td>{a.hours ?? '—'}</td></tr>)}</tbody></table>
      <p>Total hours (this page): <b>{data?.total_hours}</b></p></div></>
}

function Requests({ user }) {
  const leave = useLoad(() => api('/leave?size=100'))
  const perm = useLoad(() => api('/permissions?size=100'))
  const bal = useLoad(() => api('/leave/balances'))
  const [msg, setMsg] = useState('')
  const [lf, setLf] = useState({ leave_type: 'casual', start_date: '', end_date: '', reason: '' })
  const [pf, setPf] = useState({ kind: 'late_arrival', req_date: '', start_time: '09:00', end_time: '10:00', reason: '' })
  const post = async (path, body) => { try { await api(path, { method: 'POST', body }); setMsg('Saved.'); leave.reload(); perm.reload(); bal.reload() } catch (e) { setMsg(e.message) } }
  const canApprove = ['manager', 'hr', 'company_admin'].includes(user.role)
  const table = (items, kind) => <table><thead><tr><th>ID</th><th>User</th><th>Details</th><th>Status</th><th>Actions</th></tr></thead>
    <tbody>{(items || []).map(r => <tr key={r.id}><td>{r.id}</td><td>{r.user_id}</td>
      <td>{kind === 'leave' ? `${r.leave_type} ${r.start_date} → ${r.end_date} (${r.days}d)` : `${r.kind} ${r.req_date} ${r.start_time}–${r.end_time}`}<br /><small>{r.reason}</small></td>
      <td><Badge v={r.status} /></td><td>
        {canApprove && r.status === 'pending' && r.user_id !== user.id && <>
          <button className="btn small" onClick={() => post(`/${kind}/${r.id}/decision`, { approve: true })}>Approve</button>{' '}
          <button className="btn small danger" onClick={() => post(`/${kind}/${r.id}/decision`, { approve: false })}>Reject</button></>}
        {r.user_id === user.id && r.status === 'pending' &&
          <button className="btn small ghost" onClick={() => post(`/${kind}/${r.id}/cancel`)}>Cancel</button>}
      </td></tr>)}</tbody></table>
  return <><h2>Leave &amp; Permissions</h2>{msg && <div className="ok">{msg}</div>}
    <div className="card"><h3>My leave balances</h3>
      {(bal.data?.balances || []).map(b => <span key={b.leave_type} style={{ marginRight: 18 }}><b>{b.leave_type}</b>: {b.available}/{b.annual_days} available</span>)}</div>
    <div className="grid">
      <form className="card" onSubmit={e => { e.preventDefault(); post('/leave', lf) }}><h3>Apply for leave</h3>
        <label className="f">Type</label><select value={lf.leave_type} onChange={e => setLf({ ...lf, leave_type: e.target.value })}>
          {['casual', 'sick', 'earned'].map(t => <option key={t}>{t}</option>)}</select>
        <label className="f">Start</label><input type="date" required value={lf.start_date} onChange={e => setLf({ ...lf, start_date: e.target.value })} />
        <label className="f">End</label><input type="date" required value={lf.end_date} onChange={e => setLf({ ...lf, end_date: e.target.value })} />
        <label className="f">Reason</label><input value={lf.reason} onChange={e => setLf({ ...lf, reason: e.target.value })} />
        <button className="btn" style={{ marginTop: 12 }}>Apply</button></form>
      <form className="card" onSubmit={e => { e.preventDefault(); post('/permissions', pf) }}><h3>Permission request</h3>
        <label className="f">Kind</label><select value={pf.kind} onChange={e => setPf({ ...pf, kind: e.target.value })}>
          <option value="late_arrival">Late arrival</option><option value="early_departure">Early departure</option>
          <option value="short_absence">Short absence</option></select>
        <label className="f">Date</label><input type="date" required value={pf.req_date} onChange={e => setPf({ ...pf, req_date: e.target.value })} />
        <div className="row"><div><label className="f">From</label><input type="time" value={pf.start_time} onChange={e => setPf({ ...pf, start_time: e.target.value })} /></div>
          <div><label className="f">To</label><input type="time" value={pf.end_time} onChange={e => setPf({ ...pf, end_time: e.target.value })} /></div></div>
        <label className="f">Reason</label><input value={pf.reason} onChange={e => setPf({ ...pf, reason: e.target.value })} />
        <button className="btn" style={{ marginTop: 12 }}>Request</button></form>
    </div>
    <div className="card"><h3>Leave requests</h3>{table(leave.data?.items, 'leave')}</div>
    <div className="card"><h3>Permission requests</h3>{table(perm.data?.items, 'permissions')}</div></>
}

function Wellness({ user }) {
  const dash = useLoad(() => api('/wellness/dashboard'))
  const goals = useLoad(() => api('/wellness/goals'))
  const challenges = useLoad(() => api('/challenges'))
  const board = useLoad(() => api('/leaderboard'))
  const analytics = useLoad(() => ['manager', 'hr', 'company_admin'].includes(user.role) ? api('/wellness/analytics') : Promise.resolve(null))
  const [log, setLog] = useState({ steps: 6000, sleep_hours: 7, water_ml: 2500, workout_kcal: 100, breakfast: true, lunch: true, dinner: false, source: 'manual' })
  const [goal, setGoal] = useState({ metric: 'steps', target: 6000, scope: 'company', department: '', period: 'daily' })
  const [msg, setMsg] = useState('')
  const post = async (path, body) => { try { const r = await api(path, { method: 'POST', body }); setMsg(JSON.stringify(r).slice(0, 220)); dash.reload(); goals.reload(); challenges.reload(); board.reload() } catch (e) { setMsg(e.message) } }
  const d = dash.data
  return <><h2>Wellness</h2>{msg && <div className="ok">{msg}</div>}
    {d && <div className="card"><h3>Today · wellness score {d.wellness_score}/100</h3>
      <div className="rings">
        <Ring label="Steps" unit="" {...d.rings.steps} /><Ring label="Sleep h" unit="h" {...d.rings.sleep_hours} />
        <Ring label="Water ml" unit="" {...d.rings.water_ml} /><Ring label="Workout kcal" unit="" {...d.rings.workout_kcal} />
      </div>
      <p>Meals: breakfast {d.meals.breakfast ? '✅' : '⬜'} · lunch {d.meals.lunch ? '✅' : '⬜'} · dinner {d.meals.dinner ? '✅' : '⬜'}
        {d.meals.reminder_window && <> · reminders {d.meals.reminder_window}</>}</p>
      <p><small>{d.data_source_note}</small></p>
      <p>Last {d.history.length} days: {d.history.map(h => `${h.date.slice(5)}: ${h.score} (${h.source})`).join(' · ')}</p></div>}
    <div className="grid">
      <form className="card" onSubmit={e => { e.preventDefault(); post('/wellness/logs', log) }}><h3>Log today</h3>
        {[['steps', 'Steps'], ['sleep_hours', 'Sleep (hours)'], ['water_ml', 'Water (ml)'], ['workout_kcal', 'Workout (kcal)']].map(([k, label]) =>
          <div key={k}><label className="f">{label}</label>
            <input type="number" step="any" value={log[k]} onChange={e => setLog({ ...log, [k]: Number(e.target.value) })} /></div>)}
        <label className="f">Data source</label><select value={log.source} onChange={e => setLog({ ...log, source: e.target.value })}>
          <option value="manual">Manual entry</option><option value="auto">Automatic (wearable / health app)</option></select>
        <div style={{ margin: '10px 0' }}>{['breakfast', 'lunch', 'dinner'].map(m =>
          <label key={m} style={{ marginRight: 14 }}><input type="checkbox" style={{ width: 'auto' }} checked={log[m]}
            onChange={e => setLog({ ...log, [m]: e.target.checked })} /> {m}</label>)}</div>
        <button className="btn">Save log</button></form>
      <div className="card"><h3>Challenges</h3>
        {(challenges.data?.items || []).map(ch => <p key={ch.id}><b>{ch.title}</b> — {ch.metric} target {ch.target} over {ch.duration_days} days · {ch.participants} participants
          {ch.joined ? <> · my progress {ch.my_progress}</> : <> <button className="btn small" onClick={() => post(`/challenges/${ch.id}/join`)}>Join</button></>}</p>)}
        <h3>Leaderboard (points)</h3>
        <table><tbody>{(board.data?.items || []).map(r => <tr key={r.user_id}><td>#{r.rank}</td><td>{r.full_name}</td><td>{r.department}</td><td><b>{r.points}</b></td></tr>)}</tbody></table></div>
    </div>
    {analytics.data && <div className="card"><h3>Wellness analytics (30 days)</h3>
      <p>Participation {analytics.data.participation_rate}% ({analytics.data.participants}/{analytics.data.total_employees}) ·
        avg steps {analytics.data.avg_steps} · avg sleep {analytics.data.avg_sleep_hours}h · avg water {analytics.data.avg_water_ml}ml ·
        auto logs {analytics.data.auto_logs} · manual logs {analytics.data.manual_logs}</p>
      <p>Avg steps by department: {Object.entries(analytics.data.avg_steps_by_department).map(([k, v]) => `${k}: ${v}`).join(' · ')}</p></div>}
    <div className="card"><h3>Wellness goals {['company_admin', 'hr'].includes(user.role) ? '(dynamic configuration — applies instantly, no app release)' : ''}</h3>
      <table><thead><tr><th>Metric</th><th>Target</th><th>Scope</th><th>Department</th><th>Period</th><th>Reminder</th></tr></thead>
        <tbody>{(goals.data?.items || []).map(g => <tr key={g.id}><td>{g.metric}</td><td>{g.target}</td><td>{g.scope}</td><td>{g.department || '—'}</td><td>{g.period}</td><td>{g.reminder_window || '—'}</td></tr>)}</tbody></table>
      {['company_admin', 'hr'].includes(user.role) && <form onSubmit={e => { e.preventDefault(); post('/wellness/goals', { ...goal, department: goal.department || null }) }}>
        <div className="row">
          <div><label className="f">Metric</label><select value={goal.metric} onChange={e => setGoal({ ...goal, metric: e.target.value })}>
            {['steps', 'sleep_hours', 'water_ml', 'workout_kcal', 'meal_reminder'].map(m => <option key={m}>{m}</option>)}</select></div>
          <div><label className="f">Target</label><input type="number" step="any" value={goal.target} onChange={e => setGoal({ ...goal, target: Number(e.target.value) })} /></div>
          <div><label className="f">Scope</label><select value={goal.scope} onChange={e => setGoal({ ...goal, scope: e.target.value })}>
            {['company', 'department', 'individual'].map(s => <option key={s}>{s}</option>)}</select></div>
          <div><label className="f">Department</label><input value={goal.department} onChange={e => setGoal({ ...goal, department: e.target.value })} /></div>
          <div><label className="f">Period</label><select value={goal.period} onChange={e => setGoal({ ...goal, period: e.target.value })}>
            <option>daily</option><option>weekly</option></select></div>
        </div><button className="btn" style={{ marginTop: 12 }}>Create goal</button></form>}</div></>
}

function Awards({ user }) {
  const mine = useLoad(() => api('/awards/mine'))
  const rules = useLoad(() => api('/awards/rules'))
  const history = useLoad(() => ['manager', 'hr', 'company_admin'].includes(user.role) ? api('/awards/history') : Promise.resolve(null))
  const [rule, setRule] = useState({ name: '', tier: 'silver', metric: 'wellness_score', threshold: 50, points: 100, scope: 'company', auto_distribute: true, reward: '' })
  const [msg, setMsg] = useState('')
  const post = async (path, body) => { try { const r = await api(path, { method: 'POST', body }); setMsg(JSON.stringify(r).slice(0, 260)); mine.reload(); rules.reload(); history.reload() } catch (e) { setMsg(e.message) } }
  const medal = { silver: '🥈', gold: '🥇', diamond: '💎', custom: '🏅' }
  return <><h2>Awards &amp; Recognition</h2>{msg && <div className="ok">{msg}</div>}
    <div className="card"><h3>My awards · {mine.data?.points} points · 🔥 {mine.data?.streak_days}-day streak</h3>
      {(mine.data?.awards || []).length === 0 && <p>No awards yet — log wellness activity to earn Silver, Gold and Diamond.</p>}
      <div className="grid">{(mine.data?.awards || []).map(a => <div className="card" key={a.id} style={{ textAlign: 'center' }}>
        <div style={{ fontSize: 40 }}>{medal[a.tier]}</div><Badge v={a.tier} /><p><b>{a.rule}</b><br />+{a.points} pts · {a.period_key} · {a.issued_by}</p></div>)}</div>
      <h3>Progress toward tiers</h3>
      {(mine.data?.progress_to_next || []).map((p, i) => <p key={i}>{medal[p.tier]} {p.rule}: {p.current}/{p.threshold} {p.metric} ({p.percent}%)</p>)}</div>
    <div className="card"><h3>Award rules (configurable from portal — no app update needed)</h3>
      <table><thead><tr><th>Name</th><th>Tier</th><th>Metric</th><th>Threshold</th><th>Points</th><th>Scope</th><th>Auto</th><th>Reward</th></tr></thead>
        <tbody>{(rules.data?.items || []).map(r => <tr key={r.id}><td>{r.name}</td><td><Badge v={r.tier} /></td><td>{r.metric}</td><td>{r.threshold}</td><td>{r.points}</td><td>{r.scope}</td><td>{r.auto_distribute ? 'yes' : 'manual'}</td><td>{r.reward || '—'}</td></tr>)}</tbody></table>
      {['company_admin', 'hr'].includes(user.role) && <>
        <form onSubmit={e => { e.preventDefault(); post('/awards/rules', { ...rule, reward: rule.reward || null }) }}>
          <div className="row">
            <div><label className="f">Name</label><input required value={rule.name} onChange={e => setRule({ ...rule, name: e.target.value })} /></div>
            <div><label className="f">Tier</label><select value={rule.tier} onChange={e => setRule({ ...rule, tier: e.target.value })}>
              {['silver', 'gold', 'diamond', 'custom'].map(t => <option key={t}>{t}</option>)}</select></div>
            <div><label className="f">Metric</label><select value={rule.metric} onChange={e => setRule({ ...rule, metric: e.target.value })}>
              {['wellness_score', 'steps_total', 'attendance_days', 'challenge_progress', 'points'].map(m => <option key={m}>{m}</option>)}</select></div>
            <div><label className="f">Threshold</label><input type="number" step="any" value={rule.threshold} onChange={e => setRule({ ...rule, threshold: Number(e.target.value) })} /></div>
            <div><label className="f">Points</label><input type="number" value={rule.points} onChange={e => setRule({ ...rule, points: Number(e.target.value) })} /></div>
            <div><label className="f">Reward (optional)</label><input value={rule.reward} onChange={e => setRule({ ...rule, reward: e.target.value })} /></div>
          </div><button className="btn" style={{ marginTop: 12 }}>Create rule</button></form>
        <button className="btn ghost" style={{ marginTop: 12 }} onClick={() => post('/awards/evaluate')}>Run auto-distribution now</button></>}
    </div>
    {history.data && <div className="card"><h3>Distribution history</h3>
      <table><thead><tr><th>User</th><th>Tier</th><th>Points</th><th>Period</th><th>Issued by</th><th>At</th></tr></thead>
        <tbody>{history.data.items.map(a => <tr key={a.id}><td>{a.user_id}</td><td><Badge v={a.tier} /></td><td>{a.points}</td><td>{a.period_key}</td><td>{a.issued_by}</td><td>{new Date(a.issued_at).toLocaleString()}</td></tr>)}</tbody></table></div>}</>
}

function Notifications({ user }) {
  const notes = useLoad(() => api('/notifications?size=100'))
  const [ann, setAnn] = useState({ title: '', body: '' }); const [msg, setMsg] = useState('')
  const post = async (path, body) => { try { await api(path, { method: 'POST', body }); setMsg('Saved.'); notes.reload() } catch (e) { setMsg(e.message) } }
  return <><h2>Notifications &amp; Announcements</h2>{msg && <div className="ok">{msg}</div>}
    {['company_admin', 'hr'].includes(user.role) && <form className="card" onSubmit={e => { e.preventDefault(); post('/announcements', ann) }}>
      <h3>New announcement</h3><label className="f">Title</label><input required value={ann.title} onChange={e => setAnn({ ...ann, title: e.target.value })} />
      <label className="f">Body</label><textarea value={ann.body} onChange={e => setAnn({ ...ann, body: e.target.value })} />
      <button className="btn" style={{ marginTop: 10 }}>Publish to all employees</button></form>}
    <div className="card">{(notes.data?.items || []).map(n => <p key={n.id} style={{ opacity: n.is_read ? .6 : 1 }}>
      <Badge v={n.kind} /> <b>{n.title}</b> — {n.body} <small>{new Date(n.created_at).toLocaleString()}</small>
      {!n.is_read && <> <button className="btn small ghost" onClick={() => post(`/notifications/${n.id}/read`)}>Mark read</button></>}</p>)}</div></>
}

function Reports() {
  const audit = useLoad(() => api('/audit-logs?size=50'))
  const download = async kind => {
    const r = await fetch(`${BASE}/reports/${kind}.csv`, { headers: { Authorization: `Bearer ${getToken()}` } })
    const blob = await r.blob(); const a = document.createElement('a')
    a.href = URL.createObjectURL(blob); a.download = `${kind}-report.csv`; a.click()
  }
  return <><h2>Reports &amp; Audit</h2>
    <div className="card"><h3>Export CSV reports</h3>
      {['attendance', 'leave', 'wellness', 'awards'].map(k =>
        <button key={k} className="btn ghost" style={{ marginRight: 10 }} onClick={() => download(k)}>{k}.csv</button>)}</div>
    <div className="card"><h3>Audit log</h3>
      <table><thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Detail</th></tr></thead>
        <tbody>{(audit.data?.items || []).map(a => <tr key={a.id}><td>{new Date(a.created_at).toLocaleString()}</td><td>{a.actor_id}</td><td>{a.action}</td><td>{a.detail}</td></tr>)}</tbody></table></div></>
}

function SuperAdmin() {
  const stats = useLoad(() => api('/super/stats'))
  const companies = useLoad(() => api('/super/companies?size=100'))
  const plans = useLoad(() => api('/super/plans'))
  const audit = useLoad(() => api('/super/audit-logs?size=50'))
  const [form, setForm] = useState({ name: '', slug: '', plan: 'starter', admin_email: '', admin_name: '', admin_password: '' })
  const [msg, setMsg] = useState('')
  const post = async (path, body, method = 'POST') => { try { const r = await api(path, { method, body }); setMsg(JSON.stringify(r).slice(0, 300)); companies.reload(); stats.reload() } catch (e) { setMsg(e.message) } }
  return <><h2>Super Admin — Platform</h2>{msg && <div className="ok">{msg}</div>}
    <div className="grid">
      {[['Companies', stats.data?.companies], ['Active companies', stats.data?.active_companies],
        ['Employees (all tenants)', stats.data?.employees], ['Awards issued', stats.data?.awards_issued]].map(([l, v]) =>
        <div className="card" key={l}><div className="label">{l}</div><div className="stat">{v ?? '…'}</div></div>)}
    </div>
    <div className="card"><h3>Companies</h3>
      <table><thead><tr><th>Name</th><th>Slug</th><th>Plan</th><th>Status</th><th>Employees</th><th>Onboarded</th><th>Actions</th></tr></thead>
        <tbody>{(companies.data?.items || []).map(c => <tr key={c.id}><td>{c.name}</td><td>{c.slug}</td><td>{c.plan}</td>
          <td><Badge v={c.status} /></td><td>{c.employee_count}</td><td>{c.onboarded_at?.slice(0, 10)}</td>
          <td>{c.status !== 'active' && <button className="btn small" onClick={() => post(`/super/companies/${c.id}`, { status: 'active' }, 'PATCH')}>Activate</button>}
            {c.status === 'active' && <button className="btn small danger" onClick={() => post(`/super/companies/${c.id}`, { status: 'suspended' }, 'PATCH')}>Suspend</button>}</td></tr>)}</tbody></table></div>
    <form className="card" onSubmit={e => { e.preventDefault(); post('/super/companies', form) }}><h3>Onboard company</h3>
      <p><small>Creates the company, its first company admin, default leave policies, wellness goals (6000 steps / 7h sleep / 2500ml water / 100 kcal) and Silver/Gold/Diamond award rules.</small></p>
      <div className="row">
        <div><label className="f">Company name</label><input required value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></div>
        <div><label className="f">Slug</label><input required value={form.slug} onChange={e => setForm({ ...form, slug: e.target.value })} /></div>
        <div><label className="f">Plan</label><select value={form.plan} onChange={e => setForm({ ...form, plan: e.target.value })}>
          {(plans.data || [{ name: 'starter' }]).map(p => <option key={p.name}>{p.name}</option>)}</select></div>
        <div><label className="f">Admin name</label><input required value={form.admin_name} onChange={e => setForm({ ...form, admin_name: e.target.value })} /></div>
        <div><label className="f">Admin email</label><input required value={form.admin_email} onChange={e => setForm({ ...form, admin_email: e.target.value })} /></div>
        <div><label className="f">Admin password</label><input required type="password" minLength="8" value={form.admin_password} onChange={e => setForm({ ...form, admin_password: e.target.value })} /></div>
      </div><button className="btn" style={{ marginTop: 14 }}>Onboard company</button></form>
    <div className="grid">
      <div className="card"><h3>Subscription plans</h3>{(plans.data || []).map(p =>
        <p key={p.id}><b>{p.name}</b> — up to {p.max_employees} employees · {Object.keys(p.features || {}).join(', ')}</p>)}</div>
      <div className="card"><h3>Platform audit log</h3>
        {(audit.data?.items || []).slice(0, 12).map(a => <p key={a.id}><small>{new Date(a.created_at).toLocaleString()}</small> <b>{a.action}</b> {a.detail}</p>)}</div>
    </div></>
}

export default function App() {
  const [user, setUser] = useState(null); const [page, setPage] = useState('dashboard')
  useEffect(() => { if (getToken()) api('/auth/me').then(setUser).catch(() => setToken(null)) }, [])
  if (!user) return <Login onLogin={u => { setUser(u); setPage(u.role === 'super_admin' ? 'super' : 'dashboard') }} />
  const isSuper = user.role === 'super_admin'
  const nav = isSuper
    ? [['super', '🏢 Companies & Platform']]
    : [['dashboard', '🏠 Dashboard'], ['employees', '👥 Employees'], ['attendance', '🕘 Attendance'],
       ['requests', '🌴 Leave & Permissions'], ['wellness', '🌿 Wellness'], ['awards', '🏆 Awards'],
       ['notifications', '🔔 Notifications'],
       ...(['manager', 'hr', 'company_admin'].includes(user.role) ? [['reports', '📊 Reports & Audit']] : [])]
  const pages = { dashboard: <Dashboard user={user} />, employees: <Employees user={user} />, attendance: <Attendance />,
    requests: <Requests user={user} />, wellness: <Wellness user={user} />, awards: <Awards user={user} />,
    notifications: <Notifications user={user} />, reports: <Reports />, super: <SuperAdmin /> }
  return <div className="layout">
    <aside className="sidebar"><h1>🌿 Savemom</h1><p className="sub">{isSuper ? 'Super Admin Portal' : 'Employee Portal'}<br />
      {user.full_name} · {user.role.replace('_', ' ')}</p>
      {nav.map(([key, label]) => <button key={key} className={`navbtn ${page === key ? 'active' : ''}`}
        onClick={() => setPage(key)}>{label}</button>)}
      <div style={{ flex: 1 }} />
      <button className="navbtn" onClick={() => { setToken(null); localStorage.removeItem('refresh_token'); setUser(null) }}>🚪 Sign out</button>
    </aside>
    <main className="main">{pages[page] || pages[nav[0][0]]}</main>
  </div>
}
