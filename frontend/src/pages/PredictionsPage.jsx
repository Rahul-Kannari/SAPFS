import React, { useState, useEffect, useCallback } from 'react';
import { BarChart, Bar, Cell, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import api, { predictionsAPI, studentsAPI } from '../services/api';
import toast from 'react-hot-toast';
import { useAuthStore } from '../store/authStore';

const RISK_CONFIG = {
  low: { color: '#10b981', bg: 'bg-emerald-100 dark:bg-emerald-900/30', text: 'text-emerald-700 dark:text-emerald-400', label: '✅ LOW RISK', desc: 'On track for good performance' },
  medium: { color: '#f59e0b', bg: 'bg-amber-100 dark:bg-amber-900/30', text: 'text-amber-700 dark:text-amber-400', label: '⚠️ MEDIUM RISK', desc: 'Needs attention in some areas' },
  high: { color: '#ef4444', bg: 'bg-red-100 dark:bg-red-900/30', text: 'text-red-700 dark:text-red-400', label: '🚨 HIGH RISK', desc: 'Immediate intervention required' },
  critical: { color: '#7c3aed', bg: 'bg-purple-100 dark:bg-purple-900/30', text: 'text-purple-700 dark:text-purple-400', label: '🔴 CRITICAL', desc: 'Academic counseling needed urgently' },
};



function WhatIfSimulator({ currentGpa, onSimulate, loading }) {
  const [attendance, setAttendance] = useState(85);
  const [assignmentRate, setAssignmentRate] = useState(90);
  const [backlogs, setBacklogs] = useState(0);

  const handleRun = () => {
    onSimulate({
      current_gpa: currentGpa || 7.5,
      target_attendance: attendance,
      target_assignment_rate: assignmentRate / 100,
      target_backlogs: backlogs,
    });
  };

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700 space-y-5">
      <div>
        <h3 className="font-bold text-slate-800 dark:text-white text-base">🔮 What-If Scenario Simulator</h3>
        <p className="text-xs text-slate-500">Test how target attendance, assignments, and backlogs impact predicted GPA in real time.</p>
      </div>

      <div className="space-y-4">
        {/* Attendance Slider */}
        <div>
          <div className="flex justify-between text-xs font-semibold mb-1">
            <span className="text-slate-600 dark:text-slate-400">Target Attendance %</span>
            <span className="text-blue-600 dark:text-blue-400 font-bold">{attendance}%</span>
          </div>
          <input type="range" min="50" max="100" value={attendance} onChange={e => setAttendance(Number(e.target.value))}
            className="w-full h-2 bg-slate-200 dark:bg-slate-700 rounded-lg appearance-none cursor-pointer accent-blue-600" />
        </div>

        {/* Assignment Completion Slider */}
        <div>
          <div className="flex justify-between text-xs font-semibold mb-1">
            <span className="text-slate-600 dark:text-slate-400">Target Assignment Completion %</span>
            <span className="text-indigo-600 dark:text-indigo-400 font-bold">{assignmentRate}%</span>
          </div>
          <input type="range" min="40" max="100" value={assignmentRate} onChange={e => setAssignmentRate(Number(e.target.value))}
            className="w-full h-2 bg-slate-200 dark:bg-slate-700 rounded-lg appearance-none cursor-pointer accent-indigo-600" />
        </div>

        {/* Backlog Count */}
        <div>
          <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400 mb-1">Target Backlogs Cleared</label>
          <div className="grid grid-cols-4 gap-2">
            {[0, 1, 2, 3].map(b => (
              <button key={b} onClick={() => setBacklogs(b)}
                className={`py-2 text-xs font-bold rounded-xl border transition-all ${backlogs === b ? 'bg-blue-600 text-white border-blue-600' : 'bg-slate-50 dark:bg-slate-700 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-600'}`}>
                {b === 0 ? '0 (Cleared)' : `${b} Backlog${b > 1 ? 's' : ''}`}
              </button>
            ))}
          </div>
        </div>

        <button onClick={handleRun} disabled={loading}
          className="w-full py-3 bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-700 hover:to-teal-700 text-white font-bold text-xs rounded-xl shadow-lg shadow-emerald-500/20 transition-all">
          {loading ? 'Simulating...' : '⚡ Run Scenario Simulation'}
        </button>
      </div>
    </div>
  );
}

function BaseModelsBreakdown({ baseModels }) {
  if (!baseModels) return null;
  const modelsList = [
    { name: 'XGBoost', key: 'xgboost', icon: '🌲', color: 'text-emerald-600' },
    { name: 'LightGBM', key: 'lightgbm', icon: '⚡', color: 'text-lime-600' },
    { name: 'CatBoost', key: 'catboost', icon: '🐱', color: 'text-amber-600' },
    { name: 'Random Forest', key: 'random_forest', icon: '🌳', color: 'text-orange-600' },
    { name: 'BiLSTM + Attention', key: 'bilstm_attention', icon: '🧠', color: 'text-purple-600' },
  ];

  return (
    <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
      <h3 className="font-bold text-slate-800 dark:text-white mb-3 text-sm">Base Learners Output Breakdown</h3>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {modelsList.map(m => (
          <div key={m.key} className="p-3 bg-slate-50 dark:bg-slate-700/50 rounded-xl border border-slate-100 dark:border-slate-600 text-center">
            <span className="text-lg">{m.icon}</span>
            <p className="text-xs font-semibold text-slate-500 mt-1">{m.name}</p>
            <p className={`text-base font-extrabold mt-0.5 ${m.color}`}>
              {baseModels[m.key] != null ? Number(baseModels[m.key]).toFixed(2) : 'N/A'}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}

function PredictionResult({ result, studentName, simResult }) {
  const rawRisk = (simResult?.simulated_risk_level || result?.predicted_risk_level || 'medium').toLowerCase();
  const normalizedRisk = rawRisk === 'safe' ? 'low' : rawRisk === 'moderate' ? 'medium' : rawRisk;
  const rc = RISK_CONFIG[normalizedRisk] || RISK_CONFIG['medium'];
  const rawConf = simResult?.confidence_score ?? result?.confidence_score;
  const conf = rawConf != null ? (parseFloat(rawConf) * 100).toFixed(1) : null;
  const rawGpa = simResult ? simResult.simulated_gpa : result?.predicted_gpa;
  const gpa = rawGpa != null ? parseFloat(rawGpa).toFixed(2) : 'N/A';
  const gpa4pt = simResult?.simulated_gpa_4pt ?? result?.predicted_gpa_4pt;
  const inputScale = simResult?.input_gpa_scale ?? result?.compatibility?.input_gpa_scale;
  const interval90 = simResult?.interval_90 || result?.interval_90;
  const riskProb = simResult?.risk_probability ?? result?.calibrated_risk_prob;
  const gpaDelta = simResult?.gpa_delta;

  const rawShap = simResult?.shap_values || result?.shap_values;
  const shapData = rawShap && Object.keys(rawShap).length > 0
    ? Object.entries(rawShap).map(([k, v]) => {
        let name = k;
        if (k === 'performance_momentum') name = 'momentum';
        if (k === 'attendance_pct') name = 'attendance';
        if (k === 'credit_completion_rate') name = 'credit_completion';
        return { feature: name, value: parseFloat(v), abs: Math.abs(parseFloat(v)) };
      }).sort((a, b) => b.abs - a.abs).slice(0, 8)
    : [];

  const recommendations = simResult?.recommendations || result?.recommendations || {
    priority: [],
    study_tips: [],
    attendance: [],
    assignments: [],
  };

  return (
    <div className="space-y-6 animate-slide-up">
      {/* Header Result */}
      <div className={`${rc.bg} rounded-2xl p-6 border border-current/10`}>
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mb-1">
              {simResult
                ? `What-If Scenario Forecast for ${studentName}${simResult.target_semester ? ` (Target Sem ${simResult.target_semester})` : ''}`
                : `Next-Semester SGPA Forecast for ${studentName}`}
            </p>
            <div className="flex items-center gap-3 flex-wrap">
              <h2 className="text-3xl font-black text-slate-800 dark:text-white">
                Predicted Future SGPA: <span style={{ color: rc.color }}>{gpa}</span>
                {gpa4pt != null && (
                  <span className="ml-2 text-sm font-semibold text-slate-500 dark:text-slate-300">
                    ({Number(gpa4pt).toFixed(2)} / 4.0)
                  </span>
                )}
              </h2>
              {inputScale === '4.0' && (
                <span className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-blue-100/80 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300">
                  DB 4.0 -&gt; v3 10.0 Scale
                </span>
              )}
              {Array.isArray(interval90) && interval90.length === 2 && (
                <span className="px-2.5 py-1 text-xs font-semibold rounded-lg bg-white/70 dark:bg-slate-800/70 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-600">
                  90% Conformal PI: [{Number(interval90[0]).toFixed(2)}, {Number(interval90[1]).toFixed(2)}]
                </span>
              )}
              {gpaDelta !== undefined && (
                <span className={`px-2.5 py-1 text-xs font-bold rounded-lg ${gpaDelta >= 0 ? 'bg-emerald-500 text-white' : 'bg-red-500 text-white'}`}>
                  {gpaDelta >= 0 ? `+${Number(gpaDelta).toFixed(2)}` : Number(gpaDelta).toFixed(2)} vs Baseline Forecast
                </span>
              )}
            </div>
            {simResult && (
              <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-600 dark:text-slate-300">
                <span className="px-2 py-0.5 rounded bg-white/60 dark:bg-slate-800/60">
                  Current CGPA: <b>{simResult.current_cgpa ?? simResult.current_gpa ?? 'N/A'}</b>
                </span>
                <span className="px-2 py-0.5 rounded bg-white/60 dark:bg-slate-800/60">
                  Baseline Forecast SGPA: <b>{simResult.baseline_predicted_sgpa ?? 'N/A'}</b>
                </span>
                <span className="px-2 py-0.5 rounded bg-white/60 dark:bg-slate-800/60">
                  Scenario Forecast SGPA: <b>{simResult.simulated_gpa ?? 'N/A'}</b>
                </span>
              </div>
            )}
            <p className={`text-sm font-bold mt-1 ${rc.text}`}>
              {rc.label} — {rc.desc}
              {riskProb != null ? ` (${Math.max(0.1, Number(riskProb) * 100).toFixed(1)}% calibrated risk score)` : ''}
            </p>
            <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
              {simResult?.simulation_disclaimer || `Advisory decision-support forecast from trained models (${result?.model_version || 'v3.0-Stacking'}), not a guaranteed outcome. Confidence index (1 − PI width/10) reflects interval tightness, not accuracy.`}
            </p>
            {!simResult && result?.model_version && !String(result.model_version).startsWith('v3') && (
              <p className="text-[11px] text-amber-700 dark:text-amber-300 font-semibold mt-1">
                ⚠️ Legacy pre-v3 estimate ({result.model_version}) saved prior to 4.0→10.0 scale normalization. Ask faculty/admin to run updated v3.0-Stacking prediction.
              </p>
            )}
          </div>
          {conf !== null && (
            <div className="text-center">
              <div className="relative w-24 h-24">
                <svg viewBox="0 0 36 36" className="w-24 h-24 -rotate-90">
                  <path d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831" fill="none" stroke="#e2e8f0" strokeWidth="3" />
                  <path d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831" fill="none"
                    stroke={rc.color} strokeWidth="3" strokeDasharray={`${conf}, 100`} strokeLinecap="round" />
                </svg>
                <div className="absolute inset-0 flex flex-col items-center justify-center">
                  <span className="text-lg font-black text-slate-800 dark:text-white">{conf}%</span>
                  <span className="text-xs text-slate-400">conf. index</span>
                </div>
              </div>
            </div>
          )}
        </div>
        <div className="mt-4 flex gap-3 flex-wrap">
          {[
            { label: 'Architecture', value: 'Figure 3.3 Stacking Ensemble' },
            { label: 'Base Models', value: 'XGBoost, LightGBM, CatBoost, RF, BiLSTM+Attn' },
            { label: 'Meta Learner', value: 'Logistic Reg / Ridge' },
          ].map(b => (
            <span key={b.label} className="text-xs px-3 py-1.5 bg-white/60 dark:bg-slate-800/60 rounded-lg text-slate-700 dark:text-slate-300">
              <span className="font-semibold">{b.label}:</span> {b.value}
            </span>
          ))}
        </div>
      </div>

      {/* Base Models Breakdown */}
      <BaseModelsBreakdown baseModels={simResult?.base_models || result?.base_models} />

      <div className="grid lg:grid-cols-2 gap-6">
        {/* SHAP Feature Importance */}
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
          <h3 className="font-bold text-slate-800 dark:text-white mb-1 text-sm">SHAP Feature Attribution</h3>
          <p className="text-xs text-slate-500 mb-4">Positive & negative drivers (Explainable AI)</p>
          <ResponsiveContainer width="100%" height={220}>
            {shapData.length > 0 ? (
              <BarChart data={shapData} layout="vertical" margin={{ left: 20, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis type="number" tick={{ fontSize: 10 }} />
                <YAxis type="category" dataKey="feature" tick={{ fontSize: 11 }} width={125} />
                <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                  {shapData.map((entry, i) => (
                    <Cell key={`shap-${i}`} fill={entry.value >= 0 ? '#10b981' : '#ef4444'} />
                  ))}
                </Bar>
              </BarChart>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                No SHAP attribution data available for this record.
              </div>
            )}
          </ResponsiveContainer>
        </div>

        {/* Recommendations */}
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
          <h3 className="font-bold text-slate-800 dark:text-white mb-1 text-sm">Personalized Recommendations</h3>
          <p className="text-xs text-slate-500 mb-4">AI-generated academic intervention plan</p>
          <div className="space-y-3 max-h-52 overflow-y-auto pr-1">
            {recommendations.priority?.map((r, i) => (
              <div key={i} className="flex gap-2 p-2.5 bg-red-50 dark:bg-red-900/20 rounded-lg text-xs text-red-800 dark:text-red-300 font-semibold">{r}</div>
            ))}
            {recommendations.study_tips?.slice(0, 2).map((r, i) => (
              <div key={i} className="flex gap-2 p-2.5 bg-blue-50 dark:bg-blue-900/20 rounded-lg text-xs text-blue-800 dark:text-blue-300">📖 {r}</div>
            ))}
            {recommendations.attendance?.slice(0, 1).map((r, i) => (
              <div key={i} className="flex gap-2 p-2.5 bg-emerald-50 dark:bg-emerald-900/20 rounded-lg text-xs text-emerald-800 dark:text-emerald-300">📅 {r}</div>
            ))}
            {recommendations.assignments?.slice(0, 1).map((r, i) => (
              <div key={i} className="flex gap-2 p-2.5 bg-amber-50 dark:bg-amber-900/20 rounded-lg text-xs text-amber-800 dark:text-amber-300">📝 {r}</div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function mapV2Response(v2) {
  const pred = v2?.prediction || {};
  const risk = v2?.risk || {};
  const expl = v2?.explanation || {};
  const rec = v2?.recommendations || {};
  const rLevel = (risk.risk_level || 'moderate').toLowerCase();
  const mappedRisk = rLevel === 'safe' ? 'low' : rLevel === 'moderate' ? 'medium' : rLevel;
  const studyRoutine = Array.isArray(rec.study_plan?.daily_routine)
    ? rec.study_plan.daily_routine.map(String)
    : [];
  return {
    id: v2?.prediction_id,
    student_id: v2?.student_id,
    predicted_gpa: pred.predicted_gpa,
    predicted_gpa_4pt: pred.predicted_gpa_4pt,
    compatibility: v2?.compatibility,
    predicted_risk_level: mappedRisk,
    confidence_score: pred.confidence_score,
    interval_90: pred.interval_90,
    calibrated_risk_prob: risk.risk_probability ?? pred.calibrated_risk_prob,
    base_models: pred.base_predictions,
    shap_values: expl.shap_values,
    recommendations: rec.priority_actions || rec.study_plan
      ? {
          priority: rec.priority_actions || [],
          study_tips: studyRoutine,
          attendance: [],
          assignments: [],
        }
      : rec,
    model_version: v2?.pipeline_summary?.model_version || 'v3.0-Stacking',
  };
}

export default function PredictionsPage() {
  const { role } = useAuthStore();
  const [studentsList, setStudentsList] = useState([]);
  const [selectedStudent, setSelectedStudent] = useState('');
  const [loading, setLoading] = useState(false);
  const [simLoading, setSimLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [simResult, setSimResult] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);
  const [predType, setPredType] = useState('comprehensive');

  const fetchSavedPrediction = useCallback(async (sid) => {
    if (!sid) return;
    try {
      const histRes = await predictionsAPI.getByStudent(sid);
      const items = Array.isArray(histRes.data) ? histRes.data : [];
      if (items.length > 0) {
        setResult(items[0]);
      } else {
        setResult(null);
      }
    } catch {
      setResult(null);
    }
  }, []);

  useEffect(() => {
    const fetchStudents = async () => {
      try {
        const res = await studentsAPI.list({ page_size: 3000 });
        const rawItems = res.data?.items || res.data || [];
        if (Array.isArray(rawItems) && rawItems.length > 0) {
          const formatted = rawItems.map(s => ({
            id: s.id,
            name: `${s.first_name || ''} ${s.last_name || ''}`.trim() || s.student_id,
            student_id: s.student_id,
            cgpa: s.cgpa != null ? parseFloat(s.cgpa) : null,
            risk: s.risk_level || 'medium',
            semester: s.current_semester || 5
          }));
          setStudentsList(formatted);
          if (formatted.length > 0) {
            setSelectedStudent(formatted[0].id);
            if (role === 'student') {
              fetchSavedPrediction(formatted[0].id);
            }
          }
          return;
        }
      } catch (err) {
        setErrorMsg('Unable to load student list from backend.');
      }
    };
    fetchStudents();
  }, [role, fetchSavedPrediction]);

  const activeStudent = studentsList.find(s => s.id === selectedStudent);

  const handlePredict = async () => {
    if (!selectedStudent) { toast.error('Please select a student'); return; }
    setLoading(true);
    setResult(null);
    setSimResult(null);
    setErrorMsg(null);
    try {
      if (role === 'student') {
        const histRes = await predictionsAPI.getByStudent(selectedStudent);
        const items = Array.isArray(histRes.data) ? histRes.data : [];
        if (items.length > 0) {
          setResult(items[0]);
          toast.success('Loaded your latest verified forecast from database.');
        } else {
          setErrorMsg('No faculty-generated ML forecast has been saved for your profile yet. Use the What-If Simulator below to explore scenarios.');
          toast.error('No saved forecast found yet.');
        }
      } else {
        const res = await api.post('/agents/predict-v2', { student_id: selectedStudent, prediction_type: predType, use_ensemble: true });
        setResult(mapV2Response(res.data));
        toast.success('v3 Multi-Agent Stacking prediction completed!');
      }
    } catch (err) {
      const msg = err?.response?.data?.detail || 'Prediction request failed.';
      setErrorMsg(msg);
      toast.error(msg);
    } finally { setLoading(false); }
  };

  const handleSimulate = async (data) => {
    setSimLoading(true);
    setErrorMsg(null);
    try {
      const res = await predictionsAPI.simulate({
        student_id: selectedStudent,
        ...data
      });
      setSimResult(res.data);
      toast.success('What-If scenario simulation updated!');
    } catch (err) {
      const detail = err?.response?.data?.detail;
      const msg = typeof detail === 'string' ? detail : 'Scenario simulation failed validation or server check.';
      setErrorMsg(msg);
      toast.error(msg);
    } finally { setSimLoading(false); }
  };

  const trendData = [
    { metric: '±1.0 Tol', value: 90.3 },
    { metric: '±0.5 Tol', value: 60.4 },
    { metric: 'At-Risk F1', value: 72.9 },
    { metric: 'ROC-AUC', value: 92.5 },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-2xl font-black text-slate-800 dark:text-white">
            {role === 'student' ? 'My Academic Forecast & Risk Engine' : 'ML Forecast & Prediction Engine'}
          </h1>
          <p className="text-slate-500 text-xs mt-1">Multi-Agent Stacking Ensemble • 5 Base Learners + Meta-Learner • SHAP Explainability</p>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Prediction Form */}
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
          <h3 className="font-bold text-slate-800 dark:text-white mb-1 text-sm">Run Stacking Prediction</h3>
          <p className="text-xs text-slate-500 mb-4">
            {role === 'student' ? 'Forecast your next semester performance' : 'Select a student to generate AI forecast'}
          </p>

          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-2">Student Profile</label>
              {role === 'student' ? (
                <div className="px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-700 text-slate-800 dark:text-white text-xs font-semibold flex items-center gap-2">
                  <span>🎓</span> {activeStudent?.name || 'Student'} ({activeStudent?.student_id || 'ID'})
                </div>
              ) : (
                <select value={selectedStudent} onChange={e => setSelectedStudent(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white text-xs focus:ring-2 focus:ring-blue-500 outline-none">
                  <option value="">Choose a student ({studentsList.length} available)...</option>
                  {studentsList.map(s => <option key={s.id} value={s.id}>{s.name} ({s.student_id})</option>)}
                </select>
              )}
            </div>

            <div className="p-3.5 bg-blue-50/60 dark:bg-blue-900/20 rounded-xl border border-blue-200/60 dark:border-blue-800/40 text-xs text-slate-700 dark:text-slate-300 space-y-1">
              <div className="flex items-center gap-2 font-bold text-blue-900 dark:text-blue-300">
                <span>🔬</span> Comprehensive Stacking Analysis
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">
                Unified Figure 3.3 Stacking Engine — simultaneously forecasts GPA, determines risk tier, evaluates SHAP drivers, and generates personalized recommendations.
              </p>
            </div>

            <button onClick={handlePredict} disabled={loading || !selectedStudent}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white font-semibold text-xs shadow-lg shadow-blue-500/30 transition-all disabled:opacity-50">
              {loading ? 'Analyzing Stacking Ensemble...' : (role === 'student' ? '📥 Load Latest Saved Forecast' : '🚀 Run Stacking Prediction')}
            </button>
          </div>
        </div>

        {/* What-If Simulator */}
        <WhatIfSimulator currentGpa={activeStudent?.cgpa ?? 7.5} onSimulate={handleSimulate} loading={simLoading} />

        {/* Verified Student-Disjoint Benchmark Summary */}
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700 space-y-4">
          <div>
            <h3 className="font-bold text-slate-800 dark:text-white text-sm">Verified Student-Disjoint Benchmarks</h3>
            <p className="text-xs text-slate-500">5-seed held-out evaluation (0–10 SGPA scale, &lt; 6.0 at-risk)</p>
          </div>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={trendData}>
              <XAxis dataKey="metric" tick={{ fontSize: 10 }} />
              <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
              <Tooltip contentStyle={{ borderRadius: '8px', border: 'none', fontSize: '11px' }} />
              <Bar dataKey="value" fill="#6366f1" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <div className="p-3 bg-indigo-50 dark:bg-indigo-900/20 rounded-xl text-xs text-indigo-800 dark:text-indigo-300 font-semibold">
            5-Seed Stacking: MAE 0.4763 · R² 0.6904 · ±1.0 SGPA Tol 90.31% · ROC-AUC 0.9250.
          </div>
        </div>
      </div>

      {/* Prediction Error Notice */}
      {errorMsg && (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 text-xs text-amber-800 dark:text-amber-300 font-medium">
          ⚠️ {errorMsg}
        </div>
      )}

      {/* Prediction Result & What-If Scenario Result */}
      {(result || simResult) && (
        <PredictionResult result={result} simResult={simResult} studentName={activeStudent?.name || 'Student'} />
      )}
    </div>
  );
}
