import React, { useState, useEffect } from 'react';
import { BarChart, Bar, LineChart, Line, ScatterChart, Scatter,
         XAxis, YAxis, CartesianGrid, Tooltip, Legend,
         ResponsiveContainer, Cell, AreaChart, Area, RadialBarChart, RadialBar } from 'recharts';
import { useAuthStore } from '../../store/authStore';
import { studentsAPI } from '../../services/api';

const RISK_LEVELS = {
  safe:     { color:'#10b981', bg:'bg-emerald-100 dark:bg-emerald-900/30', text:'text-emerald-700 dark:text-emerald-400', range:'0–30%' },
  moderate: { color:'#f59e0b', bg:'bg-amber-100 dark:bg-amber-900/30',   text:'text-amber-700 dark:text-amber-400',   range:'31–60%' },
  high:     { color:'#ef4444', bg:'bg-red-100 dark:bg-red-900/30',       text:'text-red-700 dark:text-red-400',       range:'61–80%' },
  critical: { color:'#7c3aed', bg:'bg-purple-100 dark:bg-purple-900/30', text:'text-purple-700 dark:text-purple-400', range:'81–100%' },
};

export default function RiskAnalytics() {
  const { role } = useAuthStore();
  const [tab, setTab] = useState('overview');
  const [filterRisk, setFilterRisk] = useState('');
  const [studentsList, setStudentsList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    const fetchStudents = async () => {
      setLoading(true);
      setErrorMsg('');
      try {
        const res = await studentsAPI.list({ page_size: 500 });
        const rawItems = res.data?.items || res.data || [];
        const formatted = (Array.isArray(rawItems) ? rawItems : []).map(s => {
          let r = String(s.risk_level || 'medium').toLowerCase();
          if (r === 'low') r = 'safe';
          if (r === 'medium') r = 'moderate';
          const cgpa = s.cgpa != null ? parseFloat(s.cgpa) : null;
          const att = s.attendance_pct != null ? parseFloat(s.attendance_pct) : null;
          const studyHrs = s.study_hours != null ? parseFloat(s.study_hours) : null;
          const assignRate = s.assignment_submission_rate != null ? parseFloat(s.assignment_submission_rate) / 100 : null;
          return {
            id: s.id,
            name: `${s.first_name || ''} ${s.last_name || ''}`.trim() || s.student_id,
            dept: s.department_name || 'CSE',
            cgpa: cgpa ?? 0,
            att: att ?? 0,
            backlogs: s.backlog_count ?? 0,
            study_hrs: studyHrs ?? 0,
            risk: r,
            study: studyHrs != null ? `${studyHrs}h/wk` : 'N/A',
            submit: assignRate ?? 0,
            lms: s.lms_logins ?? 0,
          };
        });
        setStudentsList(formatted);
      } catch (err) {
        setErrorMsg(err?.response?.data?.detail || 'Failed to load students from PostgreSQL.');
        setStudentsList([]);
      } finally {
        setLoading(false);
      }
    };
    fetchStudents();
  }, []);

  const total = studentsList.length;
  const safeCount = studentsList.filter(s => s.risk === 'safe' || s.risk === 'low').length;
  const modCount = studentsList.filter(s => s.risk === 'moderate' || s.risk === 'medium').length;
  const highCount = studentsList.filter(s => s.risk === 'high').length;
  const critCount = studentsList.filter(s => s.risk === 'critical').length;

  const riskDist = [
    { name: 'Safe',     value: safeCount, pct: total ? Math.round((safeCount / total) * 100) : 0, color: '#10b981' },
    { name: 'Moderate', value: modCount,  pct: total ? Math.round((modCount / total) * 100) : 0,  color: '#f59e0b' },
    { name: 'High',     value: highCount, pct: total ? Math.round((highCount / total) * 100) : 0, color: '#ef4444' },
    { name: 'Critical', value: critCount, pct: total ? Math.round((critCount / total) * 100) : 0, color: '#7c3aed' },
  ];

  const avgForTier = (tier, key, mult = 1) => {
    const group = studentsList.filter(s => s.risk === tier);
    if (!group.length) return 0;
    return Number(((group.reduce((a, b) => a + Number(b[key] || 0), 0) / group.length) * mult).toFixed(1));
  };

  const factorCorrelation = [
    { factor: 'Attendance %', safe: avgForTier('safe', 'att'), moderate: avgForTier('moderate', 'att'), high: avgForTier('high', 'att'), critical: avgForTier('critical', 'att') },
    { factor: 'CGPA (x10)', safe: avgForTier('safe', 'cgpa', 10), moderate: avgForTier('moderate', 'cgpa', 10), high: avgForTier('high', 'cgpa', 10), critical: avgForTier('critical', 'cgpa', 10) },
    { factor: 'Study Hrs', safe: avgForTier('safe', 'study_hrs'), moderate: avgForTier('moderate', 'study_hrs'), high: avgForTier('high', 'study_hrs'), critical: avgForTier('critical', 'study_hrs') },
    { factor: 'Assign %', safe: avgForTier('safe', 'submit', 100), moderate: avgForTier('moderate', 'submit', 100), high: avgForTier('high', 'submit', 100), critical: avgForTier('critical', 'submit', 100) },
  ];

  const demoStudents = role === 'student'
    ? studentsList.slice(0, 1)
    : studentsList;

  const scatterData = demoStudents.slice(0, 300).map(s => ({
    att: s.att, cgpa: s.cgpa, risk: s.risk, name: s.name,
    color: RISK_LEVELS[s.risk]?.color || '#94a3b8',
  }));

  const filtered = filterRisk ? demoStudents.filter(s => s.risk === filterRisk) : demoStudents;

  const RISK_COLORS_MAP = { safe:'#10b981', moderate:'#f59e0b', high:'#ef4444', critical:'#7c3aed' };


  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Risk Analytics & Early Warning</h1>
        <p className="text-slate-500 text-sm mt-1">Isolation Forest + XGBoost Classifier · 4-tier risk system · Real-time alerts</p>
      </div>

      {/* Risk summary cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {Object.entries(RISK_LEVELS).map(([level, cfg]) => {
          const d = riskDist.find(r => r.name.toLowerCase() === level);
          return (
            <div key={level} onClick={() => setFilterRisk(filterRisk === level ? '' : level)}
              className={`bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border-2 cursor-pointer transition-all ${filterRisk===level ? 'border-current' : 'border-transparent border-slate-100 dark:border-slate-700'}`}
              style={filterRisk===level ? {borderColor: cfg.color} : {}}>
              <div className="flex items-center justify-between mb-2">
                <span className={`text-xs font-bold uppercase px-2 py-0.5 rounded-full ${cfg.bg} ${cfg.text}`}>{level}</span>
                <span className="text-xs text-slate-400">{cfg.range}</span>
              </div>
              <p className="text-3xl font-black mt-2" style={{color: cfg.color}}>{d?.value || 0}</p>
              <p className="text-xs text-slate-500 mt-1">{d?.pct || 0}% of students</p>
              <div className="w-full h-1.5 bg-slate-100 dark:bg-slate-700 rounded-full mt-3 overflow-hidden">
                <div className="h-full rounded-full" style={{width:`${d?.pct || 0}%`, background: cfg.color}}/>
              </div>
            </div>
          );
        })}
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 bg-white dark:bg-slate-800 rounded-2xl p-1.5 w-fit shadow-sm border border-slate-100 dark:border-slate-700">
        {[['overview','📊 Overview'],['students','👥 Students'],['factors','🔗 Risk Factors']].map(([id,lbl]) => (
          <button key={id} onClick={() => setTab(id)}
            className={`px-4 py-2 rounded-xl text-sm font-medium transition-all ${tab===id?'bg-blue-600 text-white':'text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-700'}`}>{lbl}</button>
        ))}
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {tab === 'overview' && (
        <div className="grid lg:grid-cols-1 gap-6">
          {/* Scatter: Attendance vs CGPA */}
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
            <h3 className="font-bold text-slate-800 dark:text-white mb-1">Attendance vs CGPA — Risk Scatter ({studentsList.length} Students)</h3>
            <p className="text-xs text-slate-500 mb-4">Each point = one PostgreSQL student; colour = DB risk tier</p>
            {loading ? (
              <div className="h-[260px] flex items-center justify-center text-xs text-slate-400">Loading students...</div>
            ) : scatterData.length === 0 ? (
              <div className="h-[260px] flex items-center justify-center text-xs text-slate-400">No students found in PostgreSQL.</div>
            ) : (
              <ResponsiveContainer width="100%" height={260}>
                <ScatterChart margin={{top:10,right:20,bottom:20,left:20}}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9"/>
                  <XAxis dataKey="att" name="Attendance %" type="number" domain={[0,100]} tick={{fontSize:10}} label={{value:'Attendance %',position:'insideBottom',offset:-5,fontSize:11}}/>
                  <YAxis dataKey="cgpa" name="CGPA" domain={[0,10]} tick={{fontSize:10}} label={{value:'CGPA',angle:-90,position:'insideLeft',fontSize:11}}/>
                  <Tooltip cursor={{strokeDasharray:'3 3'}} contentStyle={{borderRadius:'12px',border:'none'}}
                    content={({active,payload}) => active && payload?.length ? (
                      <div className="bg-white dark:bg-slate-800 p-3 rounded-xl shadow-lg border border-slate-100 text-xs">
                        <p className="font-bold">{payload[0]?.payload?.name}</p>
                        <p>Attendance: {payload[0]?.payload?.att}%</p>
                        <p>CGPA: {payload[0]?.payload?.cgpa}</p>
                        <p style={{color: RISK_COLORS_MAP[payload[0]?.payload?.risk]}}>Risk: {payload[0]?.payload?.risk?.toUpperCase()}</p>
                      </div>
                    ) : null}/>
                  <Scatter data={scatterData} shape={(props) => {
                    const {cx,cy,payload} = props;
                    return <circle cx={cx} cy={cy} r={8} fill={payload.color} opacity={0.8} stroke="white" strokeWidth={1.5}/>;
                  }}/>
                </ScatterChart>
              </ResponsiveContainer>
            )}
            <div className="flex gap-4 mt-2 flex-wrap">
              {Object.entries(RISK_LEVELS).map(([l,c]) => (
                <div key={l} className="flex items-center gap-1.5 text-xs">
                  <div className="w-3 h-3 rounded-full" style={{background:c.color}}/>
                  <span className="text-slate-500 capitalize">{l}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'students' && (
        <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 overflow-hidden">
          <div className="p-4 border-b border-slate-100 dark:border-slate-700 flex items-center justify-between">
            <h3 className="font-bold text-slate-800 dark:text-white">Student Risk Register</h3>
            <div className="flex gap-2">
              {['','safe','moderate','high','critical'].map(r => (
                <button key={r} onClick={() => setFilterRisk(r)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-medium transition-all ${filterRisk===r?'bg-blue-600 text-white':'border border-slate-200 dark:border-slate-600 text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-700'}`}>
                  {r || 'All'}
                </button>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-700/50">
                  {['Student','Dept','CGPA','Attendance','Study Hrs','LMS Logins','Submit Rate','Risk Level','Alert'].map(h => (
                    <th key={h} className="text-left px-3 py-3 text-xs font-semibold text-slate-500 uppercase whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map(s => {
                  const rc = RISK_LEVELS[s.risk];
                  return (
                    <tr key={s.id || s.name} className="border-t border-slate-50 dark:border-slate-700/50 hover:bg-slate-50 dark:hover:bg-slate-700/30 transition-colors">
                      <td className="px-3 py-3 text-sm font-medium text-slate-800 dark:text-white whitespace-nowrap">{s.name}</td>
                      <td className="px-3 py-3 text-xs text-slate-500">{s.dept}</td>
                      <td className="px-3 py-3 text-sm font-bold" style={{color: s.cgpa >= 8 ? '#10b981' : s.cgpa >= 7 ? '#3b82f6' : s.cgpa >= 6 ? '#f59e0b' : '#ef4444'}}>{s.cgpa}</td>
                      <td className="px-3 py-3">
                        <div className="flex items-center gap-2">
                          <div className="w-12 h-1.5 bg-slate-100 dark:bg-slate-700 rounded-full overflow-hidden">
                            <div className="h-full rounded-full" style={{width:`${s.att}%`,background: s.att>=75?'#10b981':'#ef4444'}}/>
                          </div>
                          <span className="text-xs font-medium" style={{color: s.att>=75?'#10b981':'#ef4444'}}>{s.att}%</span>
                        </div>
                      </td>
                      <td className="px-3 py-3 text-xs text-slate-600 dark:text-slate-400">{s.study}</td>
                      <td className="px-3 py-3 text-xs text-center text-slate-600 dark:text-slate-400">{s.lms}</td>
                      <td className="px-3 py-3 text-xs">{(s.submit*100).toFixed(0)}%</td>
                      <td className="px-3 py-3">
                        <span className={`text-xs px-2.5 py-1 rounded-full font-bold ${rc?.bg} ${rc?.text}`}>{s.risk.toUpperCase()}</span>
                      </td>
                      <td className="px-3 py-3">
                        {s.risk !== 'safe' && (
                          <span className="text-xs px-2 py-1 rounded-lg bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-400">
                            {s.risk==='critical'?'🔴 HOD Alert':s.risk==='high'?'🚨 Faculty Alert':'⚠️ Advisor'}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'factors' && (
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
          <h3 className="font-bold text-slate-800 dark:text-white mb-1">Risk Factor Averages by Database Risk Tier</h3>
          <p className="text-xs text-slate-500 mb-5">Computed dynamically from current PostgreSQL students</p>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={factorCorrelation} margin={{bottom:30}}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9"/>
              <XAxis dataKey="factor" tick={{fontSize:11}} angle={-20} textAnchor="end"/>
              <YAxis tick={{fontSize:10}}/>
              <Tooltip contentStyle={{borderRadius:'12px',border:'none'}}/>
              <Legend wrapperStyle={{fontSize:'11px'}}/>
              <Bar dataKey="safe"     fill="#10b981" name="Safe"     radius={[4,4,0,0]}/>
              <Bar dataKey="moderate" fill="#f59e0b" name="Moderate" radius={[4,4,0,0]}/>
              <Bar dataKey="high"     fill="#ef4444" name="High"     radius={[4,4,0,0]}/>
              <Bar dataKey="critical" fill="#7c3aed" name="Critical" radius={[4,4,0,0]}/>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
