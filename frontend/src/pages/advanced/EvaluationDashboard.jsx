import React, { useState, useEffect, useMemo } from 'react';
import {
  BarChart, Bar, ScatterChart, Scatter, ReferenceLine,
  RadarChart, Radar, PolarGrid, PolarAngleAxis,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, Cell
} from 'recharts';
import api from '../../services/api';

const MODEL_META = {
  mean_baseline:        { label: 'Mean Baseline',        color: '#94a3b8' },
  persistence_baseline: { label: 'Persistence (t)',      color: '#64748b' },
  linear_regression:    { label: 'Linear Reg',           color: '#a3a3a3' },
  ridge_regression:     { label: 'Ridge Reg',            color: '#737373' },
  decision_tree:        { label: 'Decision Tree',        color: '#d97706' },
  random_forest:        { label: 'Random Forest',        color: '#10b981' },
  xgboost:              { label: 'XGBoost',              color: '#3b82f6' },
  lightgbm:             { label: 'LightGBM',             color: '#8b5cf6' },
  catboost:             { label: 'CatBoost',             color: '#f59e0b' },
  lstm:                 { label: 'LSTM',                 color: '#0ea5e9' },
  bilstm:               { label: 'BiLSTM',               color: '#14b8a6' },
  bilstm_attention:     { label: 'BiLSTM+Attn',          color: '#06b6d4' },
  stacking_4:           { label: '4-Model Tree Stack',   color: '#ec4899' },
  stacking_5:           { label: '5-Model Hybrid Stack', color: '#ef4444' },
  stacking_ensemble:    { label: 'Stacking Ensemble',    color: '#ef4444' },
};

const CORE_COMPARE = ['xgboost', 'lightgbm', 'catboost', 'random_forest', 'bilstm_attention', 'stacking_4', 'stacking_5'];

function toFiniteNum(val) {
  if (val === undefined || val === null || val === '' || typeof val === 'boolean') return null;
  const num = Number(val);
  return Number.isFinite(num) ? num : null;
}

function toPctMetric(val) {
  const num = toFiniteNum(val);
  if (num === null) return null;
  return parseFloat((num > 1 ? num : num * 100).toFixed(2));
}

function fmtNum(val, digits = 4, suffix = '') {
  const num = toFiniteNum(val);
  return num !== null ? `${num.toFixed(digits)}${suffix}` : 'N/A';
}

function fmtPct(val, digits = 2) {
  return fmtNum(val, digits, '%');
}

export default function EvaluationDashboard() {
  const [metrics, setMetrics] = useState({});
  const [metadata, setMetadata] = useState(null);
  const [diagnostics, setDiagnostics] = useState(null);
  const [diagModel, setDiagModel] = useState('stacking_5');
  const [activeMetric, setActiveMetric] = useState('mae');
  const [selectedModel, setSelectedModel] = useState('stacking_5');
  const [tab, setTab] = useState('comparison');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    const fetchMetrics = async () => {
      setLoading(true);
      setErrorMsg('');
      try {
        const [evalRes, diagRes] = await Promise.all([
          api.get('/agents/evaluation'),
          api.get('/agents/evaluation/diagnostics').catch(() => null),
        ]);
        const data = evalRes?.data;
        if (diagRes?.data && typeof diagRes.data === 'object') {
          setDiagnostics(diagRes.data);
          if (diagRes.data.available) {
            const dKeys = Object.keys(diagRes.data.regression_summary || {});
            if (dKeys.length > 0 && !dKeys.includes('stacking_5')) {
              setDiagModel(dKeys[0]);
            }
          }
        }
        if (data && typeof data === 'object') {
          if (data._metadata) setMetadata(data._metadata);
          const mapped = {};
          Object.entries(data).forEach(([k, v]) => {
            if (k.startsWith('_') || typeof v !== 'object' || v === null) return;
            const key = k.replace(/-/g, '_');
            mapped[key] = {
              mae: toFiniteNum(v.mae),
              rmse: toFiniteNum(v.rmse),
              r2: toFiniteNum(v.r2 ?? v.r2_score),
              medae: toFiniteNum(v.medae),
              mape: toFiniteNum(v.mape),
              tol_acc: toPctMetric(v.tolerance_acc_050 ?? v.accuracy),
              cls_accuracy: toPctMetric(v.cls_accuracy),
              balanced_accuracy: toPctMetric(v.balanced_accuracy),
              precision: toPctMetric(v.precision),
              recall: toPctMetric(v.recall),
              specificity: toPctMetric(v.specificity),
              f1: toPctMetric(v.f1_score ?? v.f1),
              roc_auc: toFiniteNum(v.roc_auc),
              pr_auc: toFiniteNum(v.pr_auc ?? v.avg_precision),
              mcc: toFiniteNum(v.mcc),
              brier_score: toFiniteNum(v.brier_score),
              confusion_matrix: Array.isArray(v.confusion_matrix) ? v.confusion_matrix : null,
              n_test_samples: toFiniteNum(v.n_test_samples),
              color: MODEL_META[key]?.color || '#64748b',
            };
          });
          setMetrics(mapped);
          if (mapped.stacking_5) setSelectedModel('stacking_5');
          else if (mapped.stacking_ensemble) setSelectedModel('stacking_ensemble');
          else if (Object.keys(mapped).length > 0) setSelectedModel(Object.keys(mapped)[0]);
        }
      } catch (err) {
        setErrorMsg(err?.response?.data?.detail || 'Verified evaluation metrics unavailable from backend.');
      } finally {
        setLoading(false);
      }
    };
    fetchMetrics();
  }, []);

  const modelKeys = Object.keys(metrics);
  const headlineKeys = modelKeys.filter((k) => CORE_COMPARE.includes(k));
  const displayHeadline = headlineKeys.length >= 3 ? headlineKeys : modelKeys.slice(0, 7);

  const diagSummary = diagnostics?.regression_summary || {};
  const diagKeys = Object.keys(diagSummary);
  const activeDiagModel = diagSummary[diagModel] ? diagModel : (diagKeys[0] || '');

  const scatterPairs = useMemo(() => {
    if (!diagnostics?.available || !activeDiagModel || !Array.isArray(diagnostics.actual_vs_predicted)) {
      return [];
    }
    return diagnostics.actual_vs_predicted
      .map((row) => {
        if (!row || typeof row !== 'object') return null;
        const actual = toFiniteNum(row.actual);
        const predicted = toFiniteNum(row[activeDiagModel]);
        if (actual === null || predicted === null) return null;
        return { actual, [activeDiagModel]: predicted };
      })
      .filter(Boolean);
  }, [diagnostics, activeDiagModel]);

  const barData = modelKeys
    .filter((k) => toFiniteNum(metrics[k][activeMetric]) !== null)
    .map((k) => ({
      model: MODEL_META[k]?.label || k,
      value: toFiniteNum(metrics[k][activeMetric]),
      color: metrics[k].color,
      key: k,
    }));

  const radarData = ['cls_accuracy', 'precision', 'recall', 'specificity', 'f1'].map((m) => ({
    metric: m.replace('cls_', '').toUpperCase(),
    ...Object.fromEntries(displayHeadline.map((k) => [MODEL_META[k]?.label || k, toFiniteNum(metrics[k]?.[m])])),
  }));

  const metricOptions = [
    { key: 'mae', label: 'MAE (SGPA, lower=better)' },
    { key: 'rmse', label: 'RMSE (SGPA, lower=better)' },
    { key: 'mape', label: 'MAPE (%, lower=better)' },
    { key: 'r2', label: 'R² Score (higher=better)' },
    { key: 'tol_acc', label: 'Tolerance Accuracy ±0.50 SGPA (%)' },
    { key: 'cls_accuracy', label: 'At-Risk Classification Accuracy (%)' },
    { key: 'f1', label: 'At-Risk F1 Score (%)' },
    { key: 'roc_auc', label: 'ROC-AUC' },
    { key: 'mcc', label: 'Matthews Correlation Coefficient (MCC)' },
  ];

  const sel = metrics[selectedModel] || {};
  const cm = sel.confusion_matrix;

  // Dynamic provenance values loaded strictly from verified API responses (no hardcoded experimental constants)
  const testTransitionCount = diagnostics?.available
    ? toFiniteNum(diagnostics.n_test_samples)
    : toFiniteNum(sel.n_test_samples);
  const uniqueTestStudents = toFiniteNum(
    metadata?.n_unique_test_students ?? diagnostics?.provenance?.n_unique_test_students
  );
  const stack5R2 = fmtNum(metrics.stacking_5?.r2, 4);
  const ridgeR2 = fmtNum(metrics.ridge_regression?.r2, 4);
  const persistR2 = fmtNum(metrics.persistence_baseline?.r2, 4);
  const plattCal = metadata?.calibration?.platt_sigmoid;
  const isoCal = metadata?.calibration?.isotonic;
  const skippedRocEntries = Object.entries(diagnostics?.roc_skipped || {});
  const activeDiagStats = activeDiagModel ? diagSummary[activeDiagModel] : null;

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">ML Evaluation Dashboard</h1>
        <p className="text-slate-500 text-sm mt-1">
          {metadata?.protocol || 'Leakage-free Student-Disjoint Evaluation'} · {toFiniteNum(metadata?.n_features) !== null ? `${metadata.n_features} Non-Anticipatory Features` : 'Verified Research Metrics'}
        </p>
        <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">
          Primary Benchmark: Synthetic SAPFS-Longitudinal-v3 cohort (
          {testTransitionCount !== null ? `${testTransitionCount.toLocaleString()} held-out transitions` : 'sample count N/A'}
          {uniqueTestStudents !== null ? ` across ${uniqueTestStudents.toLocaleString()} unique test students` : ''}
          ; Stacking-5 R²={stack5R2} vs Ridge {ridgeR2} &amp; Persistence {persistR2}
          {plattCal || isoCal
            ? `; Protocol B calibration — Platt Brier ${fmtNum(plattCal?.brier_score, 4)} / ECE ${fmtNum(plattCal?.ece, 4)}, Isotonic Brier ${fmtNum(isoCal?.brier_score, 4)} / ECE ${fmtNum(isoCal?.ece, 4)}`
            : ''}
          ). Results reflect synthetic benchmark validation (distinct from separate OULAD/UCI external benchmarks) and are not live institutional deployment accuracy.
        </p>
      </div>

      {loading && (
        <div className="p-6 bg-white dark:bg-slate-800 rounded-2xl text-sm text-slate-500">
          Loading verified experimental evaluation results…
        </div>
      )}

      {!loading && errorMsg && (
        <div className="p-5 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-700 rounded-2xl text-sm text-amber-800 dark:text-amber-300">
          ⚠️ {errorMsg}
        </div>
      )}

      {!loading && modelKeys.length > 0 && (
        <>
          {/* Headline cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
            {displayHeadline.map((k) => {
              const v = metrics[k];
              return (
                <div
                  key={k}
                  onClick={() => setSelectedModel(k)}
                  className={`bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border-2 cursor-pointer transition-all ${
                    selectedModel === k ? 'border-blue-500 shadow-md' : 'border-transparent border-slate-100 dark:border-slate-700 hover:border-slate-300'
                  }`}
                >
                  <div className="w-3 h-3 rounded-full mb-2" style={{ background: v.color }} />
                  <p className="text-xs text-slate-500 truncate">{MODEL_META[k]?.label || k}</p>
                  <p className="text-xl font-black mt-1" style={{ color: v.color }}>{fmtNum(v.mae, 4)}</p>
                  <p className="text-[11px] text-slate-400">MAE (R² {fmtNum(v.r2, 3)})</p>
                </div>
              );
            })}
          </div>

          {/* Tabs */}
          <div className="flex gap-2 flex-wrap bg-white dark:bg-slate-800 rounded-2xl p-1.5 w-fit shadow-sm border border-slate-100 dark:border-slate-700">
            {[
              ['comparison', '📊 Comparison'],
              ['radar', '🕸 Classification Radar'],
              ['diagnostics', '📈 ROC Curve & Actual vs Predicted'],
              ['confusion', '🔲 Confusion Matrix & Uncertainty'],
              ['table', '📋 Full 14-Model Table'],
            ].map(([id, label]) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`px-4 py-2 rounded-xl text-sm font-medium transition-all ${
                  tab === id ? 'bg-blue-600 text-white' : 'text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-700'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === 'comparison' && (
            <div className="grid lg:grid-cols-2 gap-6">
              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="font-bold text-slate-800 dark:text-white">All Models Comparison</h3>
                  <select
                    value={activeMetric}
                    onChange={(e) => setActiveMetric(e.target.value)}
                    className="text-xs px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-300 focus:ring-2 focus:ring-blue-500 outline-none"
                  >
                    {metricOptions.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
                  </select>
                </div>
                {barData.length > 0 ? (
                  <>
                    <ResponsiveContainer width="100%" height={360}>
                      <BarChart data={barData} layout="vertical" margin={{ left: 10 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                        <XAxis type="number" tick={{ fontSize: 10 }} />
                        <YAxis type="category" dataKey="model" tick={{ fontSize: 10.5 }} width={130} />
                        <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} formatter={(v) => [fmtNum(v, 4), activeMetric]} />
                        <Bar dataKey="value" radius={[0, 6, 6, 0]}>
                          {barData.map((entry, i) => <Cell key={i} fill={entry.color} opacity={entry.key === selectedModel ? 1 : 0.72} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                    {barData.length < modelKeys.length && (
                      <p className="text-[11px] text-slate-400 mt-2">
                        {modelKeys.length - barData.length} model(s) omitted because {activeMetric.toUpperCase()} is N/A.
                      </p>
                    )}
                  </>
                ) : (
                  <p className="text-xs text-slate-500 py-16 text-center">
                    {activeMetric.toUpperCase()} comparison unavailable (N/A) for the loaded models.
                  </p>
                )}
              </div>

              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-4">{MODEL_META[selectedModel]?.label || selectedModel} — Held-Out Metrics</h3>
                <div className="grid grid-cols-3 gap-3">
                  {[
                    { label: 'MAE (SGPA)', value: fmtNum(sel.mae, 4), color: '#3b82f6' },
                    { label: 'RMSE (SGPA)', value: fmtNum(sel.rmse, 4), color: '#64748b' },
                    { label: 'MAPE (%)', value: fmtPct(sel.mape, 2), color: '#f43f5e' },
                    { label: 'R² Score', value: fmtNum(sel.r2, 4), color: '#0ea5e9' },
                    { label: 'TolAcc (±0.5)', value: fmtPct(sel.tol_acc, 2), color: '#14b8a6' },
                    { label: 'Cls Accuracy', value: fmtPct(sel.cls_accuracy, 2), color: '#10b981' },
                    { label: 'Balanced Acc', value: fmtPct(sel.balanced_accuracy, 2), color: '#059669' },
                    { label: 'At-Risk Prec', value: fmtPct(sel.precision, 2), color: '#8b5cf6' },
                    { label: 'At-Risk Recall', value: fmtPct(sel.recall, 2), color: '#10b981' },
                    { label: 'At-Risk F1', value: fmtPct(sel.f1, 2), color: '#06b6d4' },
                    { label: 'ROC-AUC', value: fmtNum(sel.roc_auc, 4), color: '#ef4444' },
                    { label: 'PR-AUC', value: fmtNum(sel.pr_auc, 4), color: '#f97316' },
                    { label: 'MCC', value: fmtNum(sel.mcc, 4), color: '#6366f1' },
                  ].map((m) => (
                    <div key={m.label} className="bg-slate-50 dark:bg-slate-700/50 rounded-xl p-3 text-center">
                      <p className="text-xs text-slate-500">{m.label}</p>
                      <p className="text-base font-black mt-0.5" style={{ color: m.color }}>{m.value}</p>
                    </div>
                  ))}
                </div>
                {metadata?.meta_5_coef && (
                  <div className="mt-4 p-3 bg-blue-50 dark:bg-blue-900/20 rounded-xl border border-blue-200 dark:border-blue-800">
                    <p className="text-xs font-bold text-blue-900 dark:text-blue-300">Learned 5-Model Ridge Meta-Learner Weights</p>
                    <p className="text-xs text-blue-700 dark:text-blue-400 mt-1 font-mono">
                      {Object.entries(metadata.meta_5_coef).map(([k, w]) => `${k}: ${fmtNum(w, 4)}`).join(' · ')}
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === 'radar' && (
            <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
              <h3 className="font-bold text-slate-800 dark:text-white mb-4">At-Risk Classification Radar Comparison (SGPA &lt; 6.0)</h3>
              <ResponsiveContainer width="100%" height={380}>
                <RadarChart data={radarData}>
                  <PolarGrid stroke="#e2e8f0" />
                  <PolarAngleAxis dataKey="metric" tick={{ fontSize: 11 }} />
                  {displayHeadline.map((k) => (
                    <Radar
                      key={k}
                      name={MODEL_META[k]?.label || k}
                      dataKey={MODEL_META[k]?.label || k}
                      stroke={metrics[k].color}
                      fill={metrics[k].color}
                      fillOpacity={k === 'stacking_5' ? 0.28 : 0.05}
                      strokeWidth={k === 'stacking_5' ? 2.5 : 1.5}
                    />
                  ))}
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} formatter={(v) => [fmtNum(v, 2, '%'), '']} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          )}

          {tab === 'diagnostics' && (
            <div className="grid lg:grid-cols-2 gap-6">
              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-1">At-Risk ROC Curve Comparison (SGPA &lt; 6.0)</h3>
                <p className="text-xs text-slate-500 mb-4">
                  {diagnostics?.available
                    ? `Held-out synthetic test set (n=${toFiniteNum(diagnostics.n_test_samples) ?? 'N/A'} transitions · displayed points are downsampled and rounded empirical vertices without curve smoothing; AUC is computed over complete valid score arrays)`
                    : 'Held-out ROC diagnostics'}
                </p>
                {diagnostics?.available && Object.keys(diagnostics.roc_series || {}).length > 0 ? (
                  <>
                    <ResponsiveContainer width="100%" height={340}>
                      <ScatterChart margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="fpr" type="number" name="FPR" domain={[0, 1]} tick={{ fontSize: 10 }} label={{ value: 'False Positive Rate (FPR)', position: 'insideBottom', offset: -4, fontSize: 10 }} />
                        <YAxis dataKey="tpr" type="number" name="TPR" domain={[0, 1]} tick={{ fontSize: 10 }} label={{ value: 'True Positive Rate (TPR)', angle: -90, position: 'insideLeft', fontSize: 10 }} />
                        <Tooltip cursor={{ strokeDasharray: '3 3' }} formatter={(val, name) => [fmtNum(val, 4), name]} />
                        <Legend wrapperStyle={{ fontSize: '11px' }} />
                        <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="#94a3b8" strokeDasharray="4 4" strokeWidth={1.3} />
                        {Object.entries(diagnostics.roc_meta || {}).map(([mkey, info]) => {
                          const pts = diagnostics.roc_series?.[mkey];
                          if (!Array.isArray(pts) || pts.length === 0) return null;
                          const color = info?.color || '#3b82f6';
                          return (
                            <Scatter
                              key={mkey}
                              name={`${info?.label || mkey} (AUC=${fmtNum(info?.auc, 4)})`}
                              data={pts}
                              fill={color}
                              line={{ stroke: color, strokeWidth: mkey === 'haus_full' || mkey === 'stacking_5' ? 2.4 : 1.6 }}
                              lineType="joint"
                              shape={(props) => <circle cx={props.cx} cy={props.cy} r={1.6} fill={color} />}
                              isAnimationActive={false}
                            />
                          );
                        })}
                      </ScatterChart>
                    </ResponsiveContainer>
                    {skippedRocEntries.length > 0 && (
                      <p className="text-[11px] text-amber-600 dark:text-amber-400 mt-2">
                        Skipped ROC curves: {skippedRocEntries.map(([mk, rsn]) => `${MODEL_META[mk]?.label || mk} (${rsn})`).join(' · ')}
                      </p>
                    )}
                  </>
                ) : (
                  <div className="py-10 text-center space-y-2">
                    <p className="text-xs text-slate-500">
                      {diagnostics?.reason || 'ROC curve diagnostics unavailable.'}
                    </p>
                    {skippedRocEntries.length > 0 && (
                      <p className="text-[11px] text-amber-600 dark:text-amber-400">
                        Skipped ROC models: {skippedRocEntries.map(([mk, rsn]) => `${MODEL_META[mk]?.label || mk} (${rsn})`).join(' · ')}
                      </p>
                    )}
                  </div>
                )}
              </div>

              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <div className="flex items-center justify-between gap-2 mb-1 flex-wrap">
                  <h3 className="font-bold text-slate-800 dark:text-white">Actual vs. Predicted SGPA</h3>
                  {diagKeys.length > 0 && (
                    <select
                      value={activeDiagModel}
                      onChange={(e) => setDiagModel(e.target.value)}
                      className="text-xs px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-300 focus:ring-2 focus:ring-blue-500 outline-none"
                    >
                      {diagKeys.map((mk) => (
                        <option key={mk} value={mk}>{diagSummary[mk]?.label || mk}</option>
                      ))}
                    </select>
                  )}
                </div>
                <p className="text-xs text-slate-500 mb-3">
                  {activeDiagStats
                    ? `MAE ${fmtNum(activeDiagStats.mae, 4)} · RMSE ${fmtNum(activeDiagStats.rmse, 4)} · R² ${fmtNum(activeDiagStats.r2, 4)} · MAPE ${fmtPct(activeDiagStats.mape, 2)} · ±1.0 Tol ${fmtPct(activeDiagStats.tol_100, 2)} (plotted finite pairs=${scatterPairs.length} of ${toFiniteNum(diagnostics?.n_test_samples) ?? 'N/A'} transitions via ${diagnostics?.provenance?.sampling_method || 'deterministic sorted-stride sampling'})`
                    : 'Held-out test cohort predictions'}
                </p>
                {diagnostics?.available && activeDiagModel && scatterPairs.length > 0 ? (
                  <ResponsiveContainer width="100%" height={330}>
                    <ScatterChart margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" dataKey="actual" name="Actual SGPA" domain={[0, 10]} tick={{ fontSize: 10 }} label={{ value: 'Actual Next-Semester SGPA', position: 'insideBottom', offset: -4, fontSize: 10 }} />
                      <YAxis type="number" dataKey={activeDiagModel} name="Predicted SGPA" domain={[0, 10]} tick={{ fontSize: 10 }} label={{ value: 'Predicted SGPA', angle: -90, position: 'insideLeft', fontSize: 10 }} />
                      <Tooltip cursor={{ strokeDasharray: '3 3' }} formatter={(val, name) => [fmtNum(val, 3), name]} />
                      <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 10, y: 10 }]} stroke="#ef4444" strokeDasharray="5 5" strokeWidth={1.6} />
                      <Scatter name={`${activeDiagStats?.label || activeDiagModel} (n=${scatterPairs.length})`} data={scatterPairs} fill="#3b82f6" fillOpacity={0.55} isAnimationActive={false} />
                    </ScatterChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="text-xs text-slate-500 py-10 text-center">
                    {diagnostics?.available && activeDiagModel
                      ? `No valid finite Actual vs. Predicted scatter pairs available for ${activeDiagStats?.label || activeDiagModel}.`
                      : (diagnostics?.reason || 'Actual vs. Predicted diagnostics unavailable.')}
                  </p>
                )}
              </div>
            </div>
          )}

          {tab === 'confusion' && (
            <div className="grid lg:grid-cols-2 gap-6">
              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-1">Binary At-Risk Confusion Matrix</h3>
                <p className="text-xs text-slate-500 mb-4">
                  {MODEL_META[selectedModel]?.label || selectedModel} — Positive Class: At-Risk (&lt; 6.0 SGPA), n={sel.n_test_samples ?? 'N/A'} test transitions
                </p>
                {cm && Array.isArray(cm[0]) && Array.isArray(cm[1]) ? (
                  <table className="w-full text-center text-sm">
                    <thead>
                      <tr>
                        <th className="p-2 text-xs text-slate-400">True \ Pred</th>
                        <th className="p-2 text-xs font-bold text-slate-700 dark:text-slate-300">Not At-Risk (≥6.0)</th>
                        <th className="p-2 text-xs font-bold text-slate-700 dark:text-slate-300">At-Risk (&lt;6.0)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {['Not At-Risk (≥6.0)', 'At-Risk (<6.0)'].map((lbl, ri) => (
                        <tr key={lbl}>
                          <td className="p-2 font-bold text-xs text-slate-700 dark:text-slate-300">{lbl}</td>
                          {cm[ri].map((val, ci) => (
                            <td
                              key={ci}
                              className={`p-4 rounded font-bold text-base ${
                                ri === ci ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400' : 'bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400'
                              }`}
                            >
                              {val}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="text-xs text-slate-500">No confusion matrix available for this model.</p>
                )}
              </div>

              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700 space-y-4">
                <h3 className="font-bold text-slate-800 dark:text-white">Conformal Uncertainty &amp; Probability Calibration</h3>
                {metadata?.conformal && (
                  <div className="grid grid-cols-2 gap-3">
                    {Object.entries(metadata.conformal).map(([k, c]) => {
                      const nomCov = toFiniteNum(c?.nominal_coverage);
                      const empCov = toFiniteNum(c?.empirical_coverage);
                      return (
                        <div key={k} className="p-3 rounded-xl bg-slate-50 dark:bg-slate-700/50">
                          <p className="text-xs font-bold text-slate-600 dark:text-slate-300">
                            Split Conformal ({nomCov !== null ? `${Math.round(nomCov * 100)}%` : 'N/A'})
                          </p>
                          <p className="text-lg font-black text-blue-600 mt-1">
                            {empCov !== null ? `${(empCov * 100).toFixed(2)}%` : 'N/A'} coverage
                          </p>
                          <p className="text-xs text-slate-500">Avg width: {fmtNum(c?.avg_interval_width, 3)} SGPA</p>
                        </div>
                      );
                    })}
                  </div>
                )}
                {metadata?.calibration && (
                  <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 text-xs space-y-1">
                    <p className="font-bold text-emerald-800 dark:text-emerald-300">Risk Probability Calibration — Protocol B Synthetic Split (lower = better)</p>
                    <p className="text-emerald-700 dark:text-emerald-400 font-mono">
                      Uncalibrated: Brier {fmtNum(metadata.calibration.uncalibrated?.brier_score, 4)} / ECE {fmtNum(metadata.calibration.uncalibrated?.ece, 4)}
                    </p>
                    <p className="text-emerald-700 dark:text-emerald-400 font-mono">
                      Platt Sigmoid: Brier {fmtNum(plattCal?.brier_score, 4)} / ECE {fmtNum(plattCal?.ece, 4)} · Isotonic: Brier {fmtNum(isoCal?.brier_score, 4)} / ECE {fmtNum(isoCal?.ece, 4)}
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === 'table' && (
            <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="bg-slate-800 dark:bg-slate-900 text-white">
                      {['Model', 'MAE', 'RMSE', 'MAPE (%)', 'R²', 'TolAcc(±0.5)', 'ClsAcc', 'Prec', 'Recall', 'Spec', 'F1', 'ROC-AUC', 'MCC'].map((h) => (
                        <th key={h} className="px-3 py-3 text-xs font-semibold text-left whitespace-nowrap">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {modelKeys.map((k, i) => {
                      const v = metrics[k];
                      return (
                        <tr
                          key={k}
                          className={`border-b border-slate-50 dark:border-slate-700/50 ${
                            k === 'stacking_5' ? 'bg-emerald-50 dark:bg-emerald-900/20 font-bold' : i % 2 === 0 ? 'bg-white dark:bg-slate-800' : 'bg-slate-50 dark:bg-slate-700/30'
                          }`}
                        >
                          <td className="px-3 py-2.5 whitespace-nowrap">
                            <div className="flex items-center gap-2">
                              <div className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: v.color }} />
                              <span>{MODEL_META[k]?.label || k}</span>
                            </div>
                          </td>
                          {[
                            fmtNum(v.mae, 4), fmtNum(v.rmse, 4), fmtPct(v.mape, 2), fmtNum(v.r2, 4),
                            fmtPct(v.tol_acc, 2), fmtPct(v.cls_accuracy, 2), fmtPct(v.precision, 2),
                            fmtPct(v.recall, 2), fmtPct(v.specificity, 2), fmtPct(v.f1, 2),
                            fmtNum(v.roc_auc, 4), fmtNum(v.mcc, 4),
                          ].map((val, j) => (
                            <td key={j} className="px-3 py-2.5 text-center font-mono text-xs">{val}</td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="p-4 bg-slate-50 dark:bg-slate-700/30 text-xs text-slate-500 flex items-center justify-between">
                <span>{metadata?.protocol || 'Student-level disjoint holdout (Synthetic SAPFS-Longitudinal-v3)'}</span>
                <button
                  onClick={() => {
                    const csvVal = (x) => (toFiniteNum(x) !== null ? toFiniteNum(x) : 'N/A');
                    const rows = [
                      ['Model', 'MAE', 'RMSE', 'MAPE (%)', 'R2', 'TolAcc_050', 'ClsAcc', 'Precision', 'Recall', 'Specificity', 'F1', 'ROC_AUC', 'MCC'],
                      ...modelKeys.map((k) => {
                        const v = metrics[k];
                        return [
                          MODEL_META[k]?.label || k,
                          csvVal(v.mae), csvVal(v.rmse), csvVal(v.mape), csvVal(v.r2),
                          csvVal(v.tol_acc), csvVal(v.cls_accuracy), csvVal(v.precision),
                          csvVal(v.recall), csvVal(v.specificity), csvVal(v.f1),
                          csvVal(v.roc_auc), csvVal(v.mcc),
                        ];
                      }),
                    ];
                    const csv = rows.map((r) => r.join(',')).join('\n');
                    const a = document.createElement('a');
                    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
                    a.download = 'model_comparison_verified.csv';
                    a.click();
                  }}
                  className="px-3 py-1.5 bg-blue-600 text-white rounded-lg hover:bg-blue-700 text-xs font-medium"
                >
                  📥 Export Verified CSV
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
