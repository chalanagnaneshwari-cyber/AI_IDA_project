import React, { useEffect, useMemo, useRef, useState } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Legend } from 'recharts'
import { api } from './api'

const PAGES = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'monitoring', label: 'Live Monitoring' },
  { id: 'prediction', label: 'AI Prediction' },
  { id: 'diagnosis', label: 'Manual Diagnosis' },
  { id: 'alerts', label: 'Alerts' },
  { id: 'history', label: 'History' },
  { id: 'admin', label: 'Admin' },
]

const SENSORS = [
  ['engine_temperature_c','Engine Temp','°C'],
  ['coolant_temperature_c','Coolant Temp','°C'],
  ['engine_rpm','Engine RPM','rpm'],
  ['vehicle_speed_kmh','Speed','km/h'],
  ['battery_voltage_v','Battery','V'],
  ['oil_pressure','Oil Pressure','psi'],
  ['fuel_level_pct','Fuel Level','%'],
  ['vibration_level','Vibration','mm/s'],
]

function fmt(v, digits=1){ if(v===null||v===undefined||Number.isNaN(Number(v))) return '—'; return Number(v).toFixed(digits) }
function sevPill(level){ const l=(level||'').toUpperCase(); if(l==='CRITICAL'||l==='HIGH') return 'bad'; if(l==='WARNING'||l==='MEDIUM') return 'warn'; if(l==='HEALTHY'||l==='LOW'||l==='INFO'||l==='NORMAL') return 'good'; return 'info' }
function statusFor(field, value, specs){
  const s = specs?.[field]; if(!s || value===null||value===undefined) return 'UNKNOWN';
  const v = Number(value);
  if(s.direction==='high'){ if(v>=s.critical) return 'CRITICAL'; if(v>=s.warning) return 'WARNING'; return 'HEALTHY'; }
  if(v<=s.critical) return 'CRITICAL'; if(v<=s.warning) return 'WARNING'; if(s.high_warning && v>=s.high_warning) return 'WARNING'; return 'HEALTHY';
}

function useLocalStorage(key, initial){
  const [v,setV]=useState(()=>{ try{ const s=localStorage.getItem(key); return s?JSON.parse(s):initial }catch{ return initial } });
  useEffect(()=>{ try{ localStorage.setItem(key, JSON.stringify(v)) }catch{} },[key,v]);
  return [v,setV];
}

function Stat({label, value, sub, tone}){
  return <div className="kpi"><div className="label">{label}</div><div className="big" style={tone?{color:tone}:undefined}>{value}</div>{sub?<div className="sub">{sub}</div>:null}</div>
}

function SensorCard({label, value, unit, status}){
  return <div className="sensor-card">
    <div className="name">{label}</div>
    <div className="value">{value}<span style={{fontSize:14,color:'#64748b',marginLeft:6}}>{unit}</span></div>
    <div className={`status ${status}`}>{status}</div>
  </div>
}

export default function App(){
  const [page, setPage] = useState('dashboard');
  const [health, setHealth] = useState(null);
  const [scenarios, setScenarios] = useState([]);
  const [profiles, setProfiles] = useState([]);
  const [scenario, setScenario] = useState('normal');
  const [profileId, setProfileId] = useState('default');
  const [mode, setMode] = useState('simulation'); // simulation | real
  const [running, setRunning] = useState(false);
  const [reading, setReading] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [historyRows, setHistoryRows] = useState([]);
  const [predRows, setPredRows] = useState([]);
  const [activeAlerts, setActiveAlerts] = useState([]);
  const [allAlerts, setAllAlerts] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [user, setUser] = useLocalStorage('ecbs_user', null);
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState('login'); // login register recover reset
  const [adminTab, setAdminTab] = useState('overview');
  const [adminUsers, setAdminUsers] = useState([]);
  const [adminStats, setAdminStats] = useState(null);
  const timerRef = useRef(null);
  const [obd, setObd] = useState({connected:false,status:'NOT CONNECTED'});
  const [diagResult, setDiagResult] = useState(null);
  const [symptoms, setSymptoms] = useState({});

  const specs = health?.sensor_specs || {};
  const selectedProfile = profiles.find(p=>p.id===profileId) || profiles[0] || {id:'default',label:'Demo Vehicle',vehicle_id: health?.vehicle_id || 'KA01-DEMO-2026', image:'/assets/toyota.jpg'};
  const vehicleId = selectedProfile?.vehicle_id || health?.vehicle_id || 'KA01-DEMO-2026';

  async function refreshBasics(){
    try {
      const [h, sc, v] = await Promise.all([api.health(), api.scenarios(), api.vehicles()]);
      setHealth(h); setScenarios(sc); setProfiles([{id:'default',label:`Demo (${h.vehicle_id})`,vehicle_id:h.vehicle_id, image:'/assets/toyota.jpg'}, ...(v.profiles||[])]);
      setActiveAlerts(await api.activeAlerts().catch(()=>[]));
    } catch(e){ setError(e.message); }
  }
  useEffect(()=>{ refreshBasics(); }, []);
  useEffect(()=>{ if(page==='alerts') loadAlerts(); if(page==='history') loadHistory(); if(page==='admin') loadAdmin(); }, [page]);

  async function loadAlerts(){ try{ setAllAlerts(await api.alerts(200)); setActiveAlerts(await api.activeAlerts()); }catch(e){ setError(e.message); } }
  async function loadHistory(){ try{ const [r,p]=await Promise.all([api.readings(120), api.predictions(120)]); setHistoryRows(r); setPredRows(p);}catch(e){ setError(e.message);} }
  async function loadAdmin(){
    if(!user?.is_admin){ return; }
    try{ setAdminStats(await api.adminStats()); setAdminUsers(await api.adminUsers()); setActiveAlerts(await api.activeAlerts()); setAllAlerts(await api.alerts(200)); setPredRows(await api.predictions(100)); }catch(e){ setError(e.message); }
  }

  async function tickOnce(persist=false){
    try {
      setError('');
      let r;
      if(mode==='real'){
        r = await api.obdRead({});
      } else {
        r = await api.simRead({ key:'main', scenario, vehicle_id: vehicleId });
      }
      setReading(r);
      const a = await api.analyze({ reading: r, persist, persist_alerts: persist });
      setAnalysis(a);
      setHistoryRows(prev => {
        const next = [{...r, _ts: r.timestamp}, ...prev];
        return next.slice(0, 60);
      });
      if(persist) { api.activeAlerts().then(setActiveAlerts).catch(()=>{}); }
    } catch(e){ setError(e.message); setRunning(false); }
  }

  useEffect(()=>{
    if(running){
      tickOnce(false);
      timerRef.current = setInterval(()=>tickOnce(false), 2000);
    } else {
      if(timerRef.current) clearInterval(timerRef.current);
      timerRef.current = null;
    }
    return ()=>{ if(timerRef.current) clearInterval(timerRef.current); };
  }, [running, mode, scenario, vehicleId]);

  async function handleConnect(){
    setError('');
    if(mode==='real'){
      setBusy('Connecting OBD...');
      try { const s = await api.obdConnect({}); setObd(s); if(!s.connected) setError(s.last_error || s.status || 'Could not connect to OBD adapter. No fake data will be shown.'); }
      catch(e){ setError(e.message); }
      finally{ setBusy(''); }
    } else {
      await api.simReset({key:'main', scenario, vehicle_id: vehicleId});
      setObd({connected:true, status:'SIMULATED DATA - NOT A REAL VEHICLE'});
    }
  }
  async function handleDisconnect(){
    if(mode==='real') await api.obdDisconnect().catch(()=>{});
    setObd({connected:false, status:'NOT CONNECTED'});
    setRunning(false);
  }

  async function doAnalyzeSnapshot(){
    setBusy('Analyzing...');
    try { await tickOnce(true); setPage('prediction'); }
    finally{ setBusy(''); }
  }

  function openAdminGate(){
    if(user?.is_admin){ setPage('admin'); loadAdmin(); }
    else { setAuthMode('login'); setAuthOpen(true); setError('Admin access requires an admin account. Sign in as admin, then double-click the logo.'); }
  }

  async function onLoginSubmit(e){
    e.preventDefault(); setError(''); setBusy('Signing in...');
    const f = new FormData(e.target);
    try {
      const u = await api.login({ identifier: f.get('identifier'), password: f.get('password') });
      setUser(u); setAuthOpen(false);
    } catch(err){ setError(err.message); } finally { setBusy(''); }
  }
  async function onRegisterSubmit(e){
    e.preventDefault(); setError(''); setBusy('Creating account...');
    const f = new FormData(e.target);
    try {
      const u = await api.register({ name:f.get('name'), email:f.get('email'), password:f.get('password') });
      setUser(u); setAuthOpen(false);
      if (u?.username) alert(`Account created. Your username is: ${u.username}`);
    } catch(err){ setError(err.message); } finally { setBusy(''); }
  }
  async function onRecover(e){
    e.preventDefault(); setError(''); setBusy('Working...');
    const f = new FormData(e.target);
    try { const r = await api.recoverUsername({ email:f.get('email') }); alert(`Username: ${r.username}`); }
    catch(err){ setError(err.message); } finally { setBusy(''); }
  }
  async function onReset(e){
    e.preventDefault(); setError(''); setBusy('Working...');
    const f = new FormData(e.target);
    try { await api.resetPassword({ email:f.get('email'), username:f.get('username'), new_password:f.get('new_password') }); alert('Password reset. You can now sign in.'); setAuthMode('login'); }
    catch(err){ setError(err.message); } finally { setBusy(''); }
  }

  const chartData = useMemo(()=> historyRows.slice().reverse().map((r,i)=>({
    name: (r.timestamp||'').slice(11,19) || i,
    temp: num(r.engine_temperature_c),
    coolant: num(r.coolant_temperature_c),
    rpm: num(r.engine_rpm) ? Number(r.engine_rpm)/100 : null,
    battery: num(r.battery_voltage_v),
    speed: num(r.vehicle_speed_kmh),
  })), [historyRows]);
  function num(v){ const n=Number(v); return Number.isFinite(n)?n:null; }

  const risk = analysis?.risk_level || (analysis?.prediction?.breakdown_probability >= 60 ? 'CRITICAL' : analysis?.prediction?.breakdown_probability >= 30 ? 'WARNING' : 'HEALTHY');
  const overall = analysis?.health?.overall_health ?? analysis?.health?.sensor_health;
  const bp = analysis?.prediction?.breakdown_probability;
  const primaryFault = analysis?.explanation?.primary_fault || analysis?.prediction?.model_fault || 'No Fault Detected';

  const symptomOptions = [
    'engine overheating','temperature warning light','coolant leak','engine cranks slowly','dim headlights',
    'battery warning light','low oil pressure warning','burning oil smell','hard starting','loss of power',
    'rough idle','excessive vibration','poor fuel economy','stalling','check engine light'
  ];

  async function runSymptomDiagnosis(){
    const selected = Object.keys(symptoms).filter(k=>symptoms[k]);
    if(selected.length===0){ setError('Select at least one symptom.'); return; }
    setBusy('Diagnosing...');
    try { const r = await api.diagnoseSymptoms({ symptoms: selected, persist: true }); setDiagResult(r); }
    catch(e){ setError(e.message); }
    finally{ setBusy(''); }
  }

  // Login-first: show auth screen before app when not signed in
  if (!user) {
    return (
      <div style={{minHeight:'100vh', display:'flex', alignItems:'center', justifyContent:'center', padding:24, background:'linear-gradient(135deg,#cfd8df 0%,#eef2f5 45%,#c9d3db 100%)'}}>
        <div className="modal" style={{maxWidth:560, width:'100%'}}>
          <div className="brand-wrap" style={{marginBottom:16}}>
            <div className="brand-icon">XAI</div>
            <div>
              <div className="brand-title">Explainable Car Breakdown System</div>
              <div className="brand-sub"><span className="pill-badge pill-ida">Live Monitoring</span><span className="pill-badge pill-ai">Explainable AI</span></div>
            </div>
          </div>
          {error ? <div className="banner bad" style={{marginBottom:12}}>{error}</div> : null}
          <div className="spread"><h3 style={{margin:0}}>{authMode==='login'?'Sign in':authMode==='register'?'Create account':authMode==='recover'?'Recover username':'Reset password'}</h3></div>
          <p className="muted">Sign in to continue. Accounts are stored locally. Double-click the XAI logo (after admin sign-in) to open the admin portal.</p>
          {authMode==='login' && (
            <form onSubmit={onLoginSubmit} className="list">
              <div className="field"><label>Email or username</label><input name="identifier" required /></div>
              <div className="field"><label>Password</label><input name="password" type="password" required /></div>
              <div className="row"><button className="btn primary" disabled={!!busy} type="submit">{busy==='Signing in...'?'Signing in...':'Sign in'}</button><button type="button" className="btn" onClick={()=>{setError(''); setAuthMode('register');}}>Create account</button></div>
              <div className="row small"><button type="button" className="btn" onClick={()=>{setError(''); setAuthMode('recover');}}>Forgot username</button><button type="button" className="btn" onClick={()=>{setError(''); setAuthMode('reset');}}>Reset password</button></div>
            </form>
          )}
          {authMode==='register' && (
            <form onSubmit={onRegisterSubmit} className="list">
              <div className="field"><label>Full name</label><input name="name" required /></div>
              <div className="field"><label>Email</label><input name="email" type="email" required /></div>
              <div className="field"><label>Password</label><input name="password" type="password" required /></div>
              <div className="muted small">A username will be generated for you.</div>
              <div className="row"><button className="btn primary" disabled={!!busy} type="submit">{busy==='Creating account...'?'Creating account...':'Create account'}</button><button type="button" className="btn" onClick={()=>{setError(''); setAuthMode('login');}}>Back to sign in</button></div>
            </form>
          )}
          {authMode==='recover' && (
            <form onSubmit={onRecover} className="list">
              <div className="field"><label>Registered email</label><input name="email" type="email" required /></div>
              <div className="row"><button className="btn primary" disabled={!!busy} type="submit">Recover username</button><button type="button" className="btn" onClick={()=>{setError(''); setAuthMode('login');}}>Back</button></div>
            </form>
          )}
          {authMode==='reset' && (
            <form onSubmit={onReset} className="list">
              <div className="field"><label>Registered email</label><input name="email" type="email" required /></div>
              <div className="field"><label>Username</label><input name="username" required /></div>
              <div className="field"><label>New password</label><input name="new_password" type="password" required /></div>
              <div className="row"><button className="btn primary" disabled={!!busy} type="submit">Reset password</button><button type="button" className="btn" onClick={()=>{setError(''); setAuthMode('login');}}>Back</button></div>
            </form>
          )}
          <div className="footer-note">Academic prototype. Real sensor readings require an OBD-II adapter.</div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="app-shell" style={{paddingBottom:0}}>
        <header className="topbar">
          <div className="brand-wrap">
            <div className="brand-icon" title="Double-click for admin portal" onDoubleClick={openAdminGate} style={{cursor:'pointer', userSelect:'none'}}>XAI</div>
            <div>
              <div className="brand-title">Explainable Car Breakdown System</div>
              <div className="brand-sub">
                <span className="pill-badge pill-ida">Live Monitoring</span>
                <span className="pill-badge pill-ai">Explainable AI</span>
                <span className="pill-badge" style={{background:'#f1f5f9',color:'#475569'}}>One-car focus</span>
              </div>
            </div>
          </div>
          <div className="topbar-actions row">
            <span className={`pill ${mode==='real'?'warn':'info'}`}>{mode==='real' ? 'REAL OBD MODE' : 'SIMULATED DATA'}</span>
            {user ? (
              <>
                <span className="pill good">{user.name}{user.is_admin?' (Admin)':''}</span>
                <button className="btn" onClick={()=>{setUser(null);}}>Sign out</button>
              </>
            ) : (
              <button className="btn primary" onClick={()=>{setAuthMode('login'); setAuthOpen(true);}}>Sign in</button>
            )}
          </div>
        </header>

        <div className="nav card" style={{marginTop:12, padding:10}}>
          {PAGES.filter(p=>p.id!=='admin').map(p=>(
            <button key={p.id} className={page===p.id?'active':''} onClick={()=>setPage(p.id)}>{p.label}</button>
          ))}
          {user?.is_admin && <button className={page==='admin'?'active':''} onClick={()=>{setPage('admin'); loadAdmin();}}>Admin</button>}
        </div>
      </div>

      <div className="page">
        {error ? <div className="banner bad" style={{marginBottom:12}}>{error}</div> : null}
        <div className="hero">
          <div>
            <h1>{PAGES.find(p=>p.id===page)?.label || 'Dashboard'}</h1>
            <p>
              {page==='dashboard' && 'Monitor one vehicle, review health/risk, and keep decisions explainable. Simulated data is labelled; real OBD values appear only when an adapter is connected.'}
              {page==='monitoring' && 'Run live simulated monitoring or connect a real OBD-II adapter. Unavailable real sensors remain unavailable (no fake values).'}
              {page==='prediction' && 'AI model + rule engine + explainable reasoning. Outputs are evidence-based hypotheses, not certified mechanical diagnoses.'}
              {page==='diagnosis' && 'Symptom-based diagnosis using the rule/forward-chaining engine.'}
              {page==='alerts' && 'Threshold alerts with severity and timestamps. Acknowledge alerts when handled.'}
              {page==='history' && 'Stored readings and prediction history from the local database.'}
              {page==='admin' && 'Admin portal: users, stored data, and system status. Opened by double-clicking the logo (admin only).'}
            </p>
          </div>
          <div className="row">
            <div className="field">
              <label>Vehicle profile</label>
              <select value={profileId} onChange={e=>setProfileId(e.target.value)}>
                {profiles.map(p=><option key={p.id} value={p.id}>{p.label}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Data source</label>
              <select value={mode} onChange={e=>{setRunning(false); setMode(e.target.value);}}>
                <option value="simulation">Simulation (safe demo)</option>
                <option value="real">Real OBD-II (hardware)</option>
              </select>
            </div>
          </div>
        </div>

        {page==='dashboard' && (
          <>
            <div className="grid-4" style={{marginBottom:16}}>
              <Stat label="Vehicle" value={(selectedProfile.label||'Demo').split('(')[0]} sub={`ID: ${vehicleId}`} />
              <Stat label="Overall health" value={overall!=null ? `${fmt(overall,1)}%` : '—'} sub={risk} tone={risk==='CRITICAL'?'#dc2626':risk==='WARNING'?'#d97706':'#059669'} />
              <Stat label="Breakdown probability" value={bp!=null ? `${fmt(bp,1)}%` : '—'} sub="Model estimate (synthetic-trained)" tone={bp>=60?'#dc2626':bp>=30?'#d97706':'#059669'} />
              <Stat label="Active alerts" value={activeAlerts.length} sub={activeAlerts.filter(a=>a.severity==='CRITICAL').length + ' critical'} tone={activeAlerts.length? '#d97706':'#059669'} />
            </div>

            <div className="grid-2">
              <div className="card">
                <div className="spread">
                  <h3>Vehicle snapshot</h3>
                  <span className={`pill ${sevPill(risk)}`}>{risk}</span>
                </div>
                <div className="row" style={{alignItems:'flex-start'}}>
                  <img src={selectedProfile.image || '/assets/toyota.jpg'} alt="vehicle" style={{width:280,maxWidth:'100%',borderRadius:12,border:'1px solid var(--line)',background:'#fff'}} />
                  <div style={{flex:1, minWidth:220}}>
                    <div className="list">
                      <div className="list-item"><div className="muted">Primary assessment</div><div style={{fontWeight:800,fontSize:20}}>{primaryFault}</div></div>
                      <div className="list-item"><div className="muted">Reason (summary)</div><div>{analysis?.explanation?.reason || 'Run monitoring or analyze a reading to generate an explanation.'}</div></div>
                      <div className="list-item"><div className="muted">Data source</div><div>{mode==='real' ? (obd.status || 'Real OBD-II') : 'Simulated data (demo). Not a real vehicle reading.'}</div></div>
                    </div>
                    <div className="row" style={{marginTop:12}}>
                      <button className="btn primary" onClick={()=>{setPage('monitoring');}}>Open Live Monitoring</button>
                      <button className="btn" onClick={doAnalyzeSnapshot} disabled={!!busy}>{busy==='Analyzing...'?'Analyzing...':'Analyze snapshot'}</button>
                    </div>
                  </div>
                </div>
                <div className="footer-note">Real exact car data is only possible with an OBD-II adapter. Oil pressure & vibration are not standard OBD-II PIDs and remain unavailable in real mode.</div>
              </div>

              <div className="card">
                <div className="spread"><h3>Latest sensor readings</h3><span className="muted">{reading?.timestamp || 'No reading yet'}</span></div>
                <div className="grid-4" style={{gridTemplateColumns:'repeat(2,minmax(0,1fr))'}}>
                  {SENSORS.slice(0,6).map(([k,label,unit])=>{
                    const v = reading?.[k]; const st = statusFor(k, v, specs);
                    const digits = (k==='engine_rpm'||k==='vehicle_speed_kmh')?0:(k==='battery_voltage_v'?2:1);
                    return <SensorCard key={k} label={label} value={fmt(v,digits)} unit={unit} status={v==null?'UNKNOWN':st} />
                  })}
                </div>
              </div>
            </div>
          </>
        )}

        {page==='monitoring' && (
          <div className="grid-2">
            <div className="card">
              <div className="spread">
                <h3>Live monitoring controls</h3>
                <span className={`pill ${running?'good':'info'}`}>{running?'RUNNING':'STOPPED'}</span>
              </div>
              <div className="row" style={{marginBottom:12}}>
                <div className="field">
                  <label>Scenario (simulation)</label>
                  <select value={scenario} onChange={e=>setScenario(e.target.value)} disabled={mode==='real'}>
                    {scenarios.map(s=><option key={s.id} value={s.id}>{s.label}</option>)}
                  </select>
                </div>
                <div className="field">
                  <label>Mode</label>
                  <select value={mode} onChange={e=>{setRunning(false); setMode(e.target.value);}}>
                    <option value="simulation">Simulation</option>
                    <option value="real">Real OBD-II</option>
                  </select>
                </div>
              </div>
              <div className="row" style={{marginBottom:12}}>
                <button className="btn" onClick={handleConnect} disabled={!!busy}>{busy||'Connect source'}</button>
                <button className="btn primary" onClick={()=>setRunning(true)} disabled={running || (mode==='real' && !obd.connected)}>Start</button>
                <button className="btn" onClick={()=>setRunning(false)} disabled={!running}>Pause</button>
                <button className="btn" onClick={()=>tickOnce(false)} disabled={running || (mode==='real' && !obd.connected)}>Step once</button>
                <button className="btn danger" onClick={handleDisconnect}>Disconnect</button>
                <button className="btn" onClick={doAnalyzeSnapshot} disabled={!!busy}>Analyze & save</button>
              </div>
              <div className={`banner ${mode==='real' && !obd.connected ? 'warn':' '}`} style={{marginBottom:12}}>
                <b>Source status:</b> {mode==='real' ? (obd.status || 'Not connected') : 'Simulated data - not a real vehicle. Generated locally for demo/testing.'}
              </div>
              {mode==='real' && (
                <div className="banner warn" style={{marginBottom:12}}>
                  Real mode shows only values actually read from the OBD adapter. Oil pressure and vibration are usually unavailable via standard OBD-II and will remain unavailable.
                </div>
              )}
              <div className="grid-4">
                {SENSORS.map(([k,label,unit])=>{
                  const v = reading?.[k]; const st = statusFor(k, v, specs);
                  const digits = (k==='engine_rpm'||k==='vehicle_speed_kmh')?0:(k==='battery_voltage_v'?2:1);
                  return <SensorCard key={k} label={label} value={fmt(v,digits)} unit={unit} status={v==null?'UNKNOWN':st} />
                })}
              </div>
            </div>

            <div className="card">
              <div className="spread"><h3>Live trend (recent)</h3><span className="muted">RPM shown /100 for scale</span></div>
              <div style={{width:'100%', height:320}}>
                <ResponsiveContainer>
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="name" minTickGap={20} />
                    <YAxis />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey="temp" name="Engine C" stroke="#dc2626" dot={false} />
                    <Line type="monotone" dataKey="coolant" name="Coolant C" stroke="#ea580c" dot={false} />
                    <Line type="monotone" dataKey="battery" name="Battery V" stroke="#2563eb" dot={false} />
                    <Line type="monotone" dataKey="speed" name="Speed km/h" stroke="#059669" dot={false} />
                    <Line type="monotone" dataKey="rpm" name="RPM/100" stroke="#7c3aed" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div style={{marginTop:12}} className="list">
                <div className="list-item"><div className="muted">Current assessment</div><div style={{fontWeight:800}}>{primaryFault} <span className={`pill ${sevPill(risk)}`} style={{marginLeft:8}}>{risk}</span></div></div>
                <div className="list-item"><div className="muted">Explanation</div><div>{analysis?.explanation?.reason || 'No analysis yet. Start monitoring or click Analyze & save.'}</div></div>
              </div>
            </div>
          </div>
        )}
        {page==='prediction' && (
          <div className="grid-2">
            <div className="card">
              <div className="spread"><h3>AI prediction (model + rules)</h3><span className={`pill ${sevPill(risk)}`}>{risk}</span></div>
              <div className="grid-3" style={{marginBottom:12}}>
                <Stat label="Predicted fault" value={primaryFault} sub={analysis?.explanation?.agreement || '—'} />
                <Stat label="Confidence" value={analysis?.explanation?.confidence!=null ? `${Math.round(analysis.explanation.confidence*100)}%` : '—'} sub="Combined/confidence heuristic" />
                <Stat label="Breakdown probability" value={bp!=null ? `${fmt(bp,1)}%` : '—'} sub="Random Forest (synthetic-trained)" />
              </div>
              <div className="list">
                <div className="list-item"><div className="section-title">Detected symptoms / evidence</div><ul>{(analysis?.explanation?.symptoms||['No analysis yet.']).map((s,i)=><li key={i}>{s}</li>)}</ul></div>
                <div className="list-item"><div className="section-title">Possible causes</div><ul>{(analysis?.explanation?.causes||[]).length ? analysis.explanation.causes.map((s,i)=><li key={i}>{s}</li>) : <li>No fault causes identified.</li>}</ul></div>
                <div className="list-item"><div className="section-title">Recommended actions</div><ul>{(analysis?.explanation?.actions||[]).length ? (analysis.explanation.actions).map((s,i)=><li key={i}>{s}</li>) : <li>Continue routine monitoring.</li>}</ul></div>
              </div>
              <div className="footer-note">Note: evidence-based hypothesis, not a certified mechanical diagnosis. Contribution shares are heuristic (model importance x threshold status), not SHAP.</div>
            </div>
            <div className="card">
              <h3>Why this result (XAI)</h3>
              <div className="list-item" style={{marginBottom:10}}><div className="section-title">Reasoning summary</div><div>{analysis?.explanation?.reason || 'Run an analysis to see reasoning.'}</div></div>
              <div className="list-item" style={{marginBottom:10}}>
                <div className="section-title">Important sensor readings</div>
                <div className="scroll"><table><thead><tr><th>Sensor</th><th>Value</th><th>Status</th><th>Model importance</th></tr></thead><tbody>
                  {(analysis?.explanation?.important_sensors||[]).map((s,i)=>(<tr key={i}><td>{s.label}</td><td>{s.value}</td><td className={`status ${s.status}`}>{s.status}</td><td>{fmt(s.importance,3)}</td></tr>))}
                  {!analysis?.explanation?.important_sensors?.length && <tr><td colSpan="4" className="muted">No analysis yet.</td></tr>}
                </tbody></table></div>
              </div>
              <div className="list-item"><div className="section-title">Triggered rules</div><ul>{(analysis?.rule_engine?.triggered_rules||[]).length ? analysis.rule_engine.triggered_rules.map((r,i)=><li key={i}><span className="mono">{r.rule_id}</span>: {r.reason}</li>) : <li>No rules triggered.</li>}</ul></div>
            </div>
          </div>
        )}

        {page==='diagnosis' && (
          <div className="grid-2">
            <div className="card">
              <h3>Manual symptom diagnosis</h3>
              <p className="muted">Select observed symptoms. The rule/forward-chaining engine will infer the most likely fault (explainable, not a certified diagnosis).</p>
              <div className="grid-3" style={{gridTemplateColumns:'repeat(2,minmax(0,1fr))'}}>
                {symptomOptions.map(s=>(
                  <label key={s} style={{display:'flex',gap:8,alignItems:'center', padding:'6px 0', color:'var(--text)'}}>
                    <input type="checkbox" checked={!!symptoms[s]} onChange={e=>setSymptoms(p=>({...p,[s]:e.target.checked}))} />
                    <span style={{fontWeight:500}}>{s}</span>
                  </label>
                ))}
              </div>
              <div className="row" style={{marginTop:12}}>
                <button className="btn primary" onClick={runSymptomDiagnosis} disabled={!!busy}>{busy||'Diagnose'}</button>
                <button className="btn" onClick={()=>{setSymptoms({}); setDiagResult(null);}}>Clear</button>
              </div>
            </div>
            <div className="card">
              <h3>Diagnosis result</h3>
              {!diagResult ? <div className="muted">No diagnosis yet.</div> : (
                <div className="list">
                  <div className="list-item"><div className="muted">Primary fault</div><div style={{fontWeight:800,fontSize:20}}>{diagResult.diagnosis?.primary_fault?.fault || 'No fault detected'}</div></div>
                  <div className="list-item"><div className="muted">Risk / confidence</div><div><span className={`pill ${sevPill(diagResult.diagnosis?.risk_level)}`}>{diagResult.diagnosis?.risk_level || '—'}</span> <span className="pill info">{Math.round((diagResult.diagnosis?.primary_fault?.confidence||0)*100)}% confidence</span></div></div>
                  <div className="list-item"><div className="muted">Why</div><div>{diagResult.diagnosis?.primary_fault?.reason || 'No strong match.'}</div></div>
                  <div className="list-item"><div className="muted">Recommended actions</div><ul>{(diagResult.diagnosis?.primary_fault?.actions||['Monitor and gather more evidence.']).map((a,i)=><li key={i}>{a}</li>)}</ul></div>
                  <div className="list-item"><div className="muted">Matched rules (trace)</div><ul>{(diagResult.diagnosis?.matched_rules||[]).slice(0,6).map((r,i)=><li key={i}><span className="mono">{r.rule_id}</span> — {r.fault} ({r.matched_conditions}/{r.total_conditions} conditions)</li>)}</ul></div>
                </div>
              )}
            </div>
          </div>
        )}

        {page==='alerts' && (
          <div className="card">
            <div className="spread">
              <h3>Alerts</h3>
              <div className="row">
                <button className="btn" onClick={loadAlerts}>Refresh</button>
                <button className="btn" onClick={async()=>{await api.ackAllAlerts(); loadAlerts();}}>Acknowledge all</button>
              </div>
            </div>
            <div className="banner warn" style={{margin:'10px 0'}}>Alerts are generated from rule thresholds on the latest readings. They indicate risk, not a confirmed failure.</div>
            <div className="grid-2">
              <div>
                <div className="section-title">Active alerts</div>
                <div className="list">
                  {activeAlerts.length===0 && <div className="muted">No active alerts.</div>}
                  {activeAlerts.map(a=>(
                    <div className="list-item" key={a.id}>
                      <div className="spread"><div style={{fontWeight:700}}>{a.message}</div><span className={`pill ${sevPill(a.severity)}`}>{a.severity}</span></div>
                      <div className="muted small" style={{marginTop:6}}>Sensor: {a.sensor} | Value: {a.value || '—'} | Time: {a.timestamp} | Occurrences: {a.occurrences}</div>
                      <div style={{marginTop:8}}><button className="btn" onClick={async()=>{await api.ackAlert(a.id); loadAlerts();}}>Acknowledge</button></div>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <div className="section-title">Recent alert history</div>
                <div className="scroll" style={{maxHeight:520}}>
                  <table><thead><tr><th>Time</th><th>Severity</th><th>Sensor</th><th>Message</th><th>Ack</th></tr></thead><tbody>
                    {allAlerts.map(a=>(<tr key={a.id}><td className="mono">{(a.timestamp||'').slice(0,19)}</td><td><span className={`pill ${sevPill(a.severity)}`}>{a.severity}</span></td><td>{a.sensor}</td><td>{a.message}</td><td>{a.acknowledged? 'Yes':'No'}</td></tr>))}
                    {allAlerts.length===0 && <tr><td colSpan="5" className="muted">No alerts.</td></tr>}
                  </tbody></table>
                </div>
              </div>
            </div>
          </div>
        )}

        {page==='history' && (
          <div className="grid-2">
            <div className="card">
              <div className="spread"><h3>Prediction history</h3><button className="btn" onClick={loadHistory}>Refresh</button></div>
              <div className="scroll" style={{maxHeight:520}}>
                <table><thead><tr><th>Time</th><th>Vehicle</th><th>Fault</th><th>Risk</th><th>Prob.</th><th>Source</th></tr></thead><tbody>
                  {predRows.map(p=>(<tr key={p.id}><td className="mono">{(p.timestamp||'').slice(0,19)}</td><td>{p.vehicle_id}</td><td>{p.primary_fault || p.model_fault}</td><td><span className={`pill ${sevPill(p.risk_level)}`}>{p.risk_level}</span></td><td>{p.breakdown_probability!=null? `${fmt(p.breakdown_probability,1)}%`:'—'}</td><td>{p.source_mode}</td></tr>))}
                  {predRows.length===0 && <tr><td colSpan="6" className="muted">No predictions stored yet.</td></tr>}
                </tbody></table>
              </div>
            </div>
            <div className="card">
              <h3>Recent sensor readings</h3>
              <div className="scroll" style={{maxHeight:520}}>
                <table><thead><tr><th>Time</th><th>Temp</th><th>RPM</th><th>Battery</th><th>Oil</th><th>Speed</th><th>Source</th></tr></thead><tbody>
                  {historyRows.map((r,i)=>(<tr key={r.id || i}><td className="mono">{(r.timestamp||'').slice(0,19)}</td><td>{fmt(r.engine_temperature_c,1)}</td><td>{fmt(r.engine_rpm,0)}</td><td>{fmt(r.battery_voltage_v,2)}</td><td>{fmt(r.oil_pressure,1)}</td><td>{fmt(r.vehicle_speed_kmh,0)}</td><td>{r.source_mode}</td></tr>))}
                  {historyRows.length===0 && <tr><td colSpan="7" className="muted">No readings stored yet.</td></tr>}
                </tbody></table>
              </div>
            </div>
          </div>
        )}

        {page==='admin' && (
          <div className="card">
            <div className="spread">
              <h3>Admin portal</h3>
              <div className="row"><span className="muted">Opened by double-clicking the logo (admin only).</span><button className="btn" onClick={loadAdmin}>Refresh</button></div>
            </div>
            {!user?.is_admin ? (
              <div className="banner warn">Admin access required. Sign in as an admin account, then double-click the logo.</div>
            ) : (
              <>
                <div className="row" style={{margin:'10px 0 16px'}}>
                  {['overview','users','alerts','predictions','system'].map(t=>(<button key={t} className={`btn ${adminTab===t?'primary':''}`} onClick={()=>setAdminTab(t)}>{t[0].toUpperCase()+t.slice(1)}</button>))}
                </div>
                {adminTab==='overview' && (
                  <div className="grid-4">
                    <Stat label="Accounts" value={adminStats?.users ?? adminUsers.length} sub="Registered users" />
                    <Stat label="Readings" value={adminStats?.readings ?? '—'} sub="Sensor rows" />
                    <Stat label="Predictions" value={adminStats?.predictions ?? '—'} sub="Stored predictions" />
                    <Stat label="Alerts" value={adminStats?.alerts ?? '—'} sub={`${adminStats?.sessions ?? 0} sessions`} />
                  </div>
                )}
                {adminTab==='users' && (
                  <div className="scroll"><table><thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Username</th><th>Role</th><th>Created</th><th>Last login</th><th></th></tr></thead><tbody>
                    {adminUsers.map(u=>(<tr key={u.id}><td>{u.id}</td><td>{u.name}</td><td>{u.email}</td><td className="mono">{u.username}</td><td>{u.is_admin ? <span className="pill good">admin</span> : <span className="pill">user</span>}</td><td className="mono">{(u.created_at||'').slice(0,19)}</td><td className="mono">{(u.last_login||'').slice(0,19) || '—'}</td><td>{!u.is_admin && <button className="btn danger" onClick={async()=>{ if(confirm('Delete this user?')){ await api.adminDeleteUser(u.id); loadAdmin(); } }}>Delete</button>}</td></tr>))}
                    {adminUsers.length===0 && <tr><td colSpan="8" className="muted">No users.</td></tr>}
                  </tbody></table></div>
                )}
                {adminTab==='alerts' && (
                  <div className="scroll" style={{maxHeight:520}}><table><thead><tr><th>Time</th><th>Severity</th><th>Sensor</th><th>Message</th><th>Ack</th></tr></thead><tbody>{allAlerts.map(a=>(<tr key={a.id}><td className="mono">{(a.timestamp||'').slice(0,19)}</td><td><span className={`pill ${sevPill(a.severity)}`}>{a.severity}</span></td><td>{a.sensor}</td><td>{a.message}</td><td>{a.acknowledged?'Yes':'No'}</td></tr>))}</tbody></table></div>
                )}
                {adminTab==='predictions' && (
                  <div className="scroll" style={{maxHeight:520}}><table><thead><tr><th>Time</th><th>Vehicle</th><th>Fault</th><th>Risk</th><th>Prob.</th></tr></thead><tbody>{predRows.map(p=>(<tr key={p.id}><td className="mono">{(p.timestamp||'').slice(0,19)}</td><td>{p.vehicle_id}</td><td>{p.primary_fault||p.model_fault}</td><td><span className={`pill ${sevPill(p.risk_level)}`}>{p.risk_level}</span></td><td>{p.breakdown_probability!=null?`${fmt(p.breakdown_probability,1)}%`:'—'}</td></tr>))}</tbody></table></div>
                )}
                {adminTab==='system' && (
                  <div className="list">
                    <div className="list-item"><b>Fault model:</b> {health?.fault_model_available ? 'Available' : 'Missing'} <span className="muted">({health?.model_metadata?.model_type || 'n/a'})</span></div>
                    <div className="list-item"><b>Binary risk model:</b> {health?.binary_model_available ? 'Available' : 'Missing'}</div>
                    <div className="list-item"><b>Data source mode:</b> {mode === 'real' ? 'Real OBD-II (only when connected)' : 'Simulation (labelled)'}.</div>
                    <div className="list-item"><b>DB stats:</b> <span className="mono">{JSON.stringify(adminStats || {})}</span></div>
                    <div className="list-item"><b>Model caveat:</b> {health?.model_metadata?.caveat}</div>
                  </div>
                )}
              </>
            )}
          </div>
        )}

        <div className="footer-note">
          Academic prototype. Real sensor readings require an OBD-II adapter; unavailable sensors remain unavailable. Predictions are evidence-based, not certified diagnoses.
        </div>
      </div>

      {authOpen && (
        <div className="modal-backdrop" onClick={(e)=>{ if(e.target.className==='modal-backdrop') setAuthOpen(false); }}>
          <div className="modal">
            <div className="spread"><h3 style={{margin:0}}>{authMode==='login'?'Sign in':authMode==='register'?'Create account':authMode==='recover'?'Recover username':'Reset password'}</h3><button className="btn" onClick={()=>setAuthOpen(false)}>Close</button></div>
            <p className="muted">Accounts are stored locally in the project database. Admin portal opens on logo double-click (admin account).</p>
            {authMode==='login' && (
              <form onSubmit={onLoginSubmit} className="list">
                <div className="field"><label>Email or username</label><input name="identifier" required /></div>
                <div className="field"><label>Password</label><input name="password" type="password" required /></div>
                <div className="row"><button className="btn primary" disabled={!!busy} type="submit">Sign in</button><button type="button" className="btn" onClick={()=>setAuthMode('register')}>Create account</button></div>
                <div className="row small"><button type="button" className="btn" onClick={()=>setAuthMode('recover')}>Forgot username</button><button type="button" className="btn" onClick={()=>setAuthMode('reset')}>Reset password</button></div>
              </form>
            )}
            {authMode==='register' && (
              <form onSubmit={onRegisterSubmit} className="list">
                <div className="field"><label>Full name</label><input name="name" required /></div>
                <div className="field"><label>Email</label><input name="email" type="email" required /></div>
                <div className="field"><label>Password</label><input name="password" type="password" required /></div>
                <div className="muted small">A username will be generated for you.</div>
                <div className="row"><button className="btn primary" disabled={!!busy} type="submit">Create account</button><button type="button" className="btn" onClick={()=>setAuthMode('login')}>Back to sign in</button></div>
              </form>
            )}
            {authMode==='recover' && (
              <form onSubmit={onRecover} className="list">
                <div className="field"><label>Registered email</label><input name="email" type="email" required /></div>
                <div className="row"><button className="btn primary" disabled={!!busy} type="submit">Recover username</button><button type="button" className="btn" onClick={()=>setAuthMode('login')}>Back</button></div>
              </form>
            )}
            {authMode==='reset' && (
              <form onSubmit={onReset} className="list">
                <div className="field"><label>Registered email</label><input name="email" type="email" required /></div>
                <div className="field"><label>Username</label><input name="username" required /></div>
                <div className="field"><label>New password</label><input name="new_password" type="password" required /></div>
                <div className="row"><button className="btn primary" disabled={!!busy} type="submit">Reset password</button><button type="button" className="btn" onClick={()=>setAuthMode('login')}>Back</button></div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
