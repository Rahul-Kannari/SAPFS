import React, { useState, useEffect } from 'react';
import {
  BarChart, Bar, RadarChart, Radar, PolarGrid, PolarAngleAxis,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, Cell
} from 'recharts';
import api from '../../services/api';

const MODEL_META = {
  mean_baseline:        { label: 'Mean Baseline',     color: '#94a3b8' },
  persistence_baseline: { label: 'Persistence (t)',   color: '#64748b' },
  linear_regression:    { label: 'Linear Reg',        color: '#a3a3a3' },
  ridge_regression:     { label: 'Ridge Reg',         color: '#737373' },
  decision_tree:        { label: 'Decision Tree',     color: '#d97706' },
  random_forest:        { label: 'Random Forest',     color: '#10b981' },
  xgboost:              { label: 'XGBoost',           color: '#3b82f6' },
  lightgbm:             { label: 'LightGBM',          color: '#8b5cf6' },
  catboost:             { label: 'CatBoost',          color: '#f59e0b' },
  lstm:                 { label: 'LSTM',              color: '#0ea5e9' },
  bilstm:               { label: 'BiLSTM',            color: '#14b8a6' },
  bilstm_attention:     { label: 'BiLSTM+Attn',       color: '#06b6d4' },
  stacking_4:           { label: '4-Model Tree Stack',color: '#ec4899' },
  stacking_5:           { label: '5-Model Hybrid Stack', color: '#ef4444' },
  stacking_ensemble:    { label: 'Stacking Ensemble', color: '#ef4444' },
};

const CORE_COMPARE = ['xgboost', 'lightgbm', 'catboost', 'random_forest', 'bilstm_attention', 'stacking_4', 'stacking_5'];

export default function EvaluationDashboard() {
  const [metrics, setMetrics] = useState({});
  const [metadata, setMetadata] = useState(null);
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
        const res = await api.get('/agents/evaluation');
        const data = res.data;
        if (data && typeof data === 'object') {
          if (data._metadata) setMetadata(data._metadata);
          const mapped = {};
          Object.entries(data).forEach(([k, v]) => {
            if (k.startsWith('_') || typeof v !== 'object' || v === null) return;
            const key = k.replace(/-/g, '_');
            const toPct = (val) => (val === undefined || val === null ? 0 : parseFloat((val > 1 ? val : val * 100).toFixed(2)));
            mapped[key] = {
              mae: parseFloat(v.mae ?? 0),
              rmse: parseFloat(v.rmse ?? 0),
              r2: parseFloat(v.r2 ?? v.r2_score ?? 0),
              medae: parseFloat(v.medae ?? 0),
              tol_acc: toPct(v.tolerance_acc_050 ?? v.accuracy ?? 0),
              cls_accuracy: toPct(v.cls_accuracy ?? 0),
              balanced_accuracy: toPct(v.balanced_accuracy ?? 0),
              precision: toPct(v.precision ?? 0),
              recall: toPct(v.recall ?? 0),
              specificity: toPct(v.specificity ?? 0),
              f1: toPct(v.f1_score ?? v.f1 ?? 0),
              roc_auc: parseFloat(v.roc_auc ?? 0),
              pr_auc: parseFloat(v.pr_auc ?? v.avg_precision ?? 0),
              mcc: parseFloat(v.mcc ?? 0),
              brier_score: parseFloat(v.brier_score ?? 0),
              confusion_matrix: v.confusion_matrix || null,
              n_test_samples: v.n_test_samples || 0,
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

  const barData = modelKeys.map((k) => ({
    model: MODEL_META[k]?.label || k,
    value: parseFloat(metrics[k][activeMetric] ?? 0),
    color: metrics[k].color,
    key: k,
  }));

  const radarData = ['cls_accuracy', 'precision', 'recall', 'specificity', 'f1'].map((m) => ({
    metric: m.replace('cls_', '').toUpperCase(),
    ...Object.fromEntries(displayHeadline.map((k) => [MODEL_META[k]?.label || k, metrics[k]?.[m] ?? 0])),
  }));

  const metricOptions = [
    { key: 'mae', label: 'MAE (SGPA, lower=better)' },
    { key: 'rmse', label: 'RMSE (SGPA, lower=better)' },
    { key: 'r2', label: 'R² Score (higher=better)' },
    { key: 'tol_acc', label: 'Tolerance Accuracy ±0.50 SGPA (%)' },
    { key: 'cls_accuracy', label: 'At-Risk Classification Accuracy (%)' },
    { key: 'f1', label: 'At-Risk F1 Score (%)' },
    { key: 'roc_auc', label: 'ROC-AUC' },
    { key: 'mcc', label: 'Matthews Correlation Coefficient (MCC)' },
  ];

  const sel = metrics[selectedModel] || {};
  const cm = sel.confusion_matrix;

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">ML Evaluation Dashboard</h1>
        <p className="text-slate-500 text-sm mt-1">
          {metadata?.protocol || 'Leakage-free Student-Disjoint Evaluation'} · {metadata?.n_features ? `${metadata.n_features} Non-Anticipatory Features` : 'Verified Metrics'}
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
                  <p className="text-xl font-black mt-1" style={{ color: v.color }}>{v.mae.toFixed(4)}</p>
                  <p className="text-[11px] text-slate-400">MAE (R² {v.r2.toFixed(3)})</p>
                </div>
              );
            })}
          </div>

          {/* Tabs */}
          <div className="flex gap-2 flex-wrap bg-white dark:bg-slate-800 rounded-2xl p-1.5 w-fit shadow-sm border border-slate-100 dark:border-slate-700">
            {[
              ['comparison', '📊 Comparison'],
              ['radar', '🕸 Classification Radar'],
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
                <ResponsiveContainer width="100%" height={360}>
                  <BarChart data={barData} layout="vertical" margin={{ left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis type="number" tick={{ fontSize: 10 }} />
                    <YAxis type="category" dataKey="model" tick={{ fontSize: 10.5 }} width={130} />
                    <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} formatter={(v) => [typeof v === 'number' ? v.toFixed(4) : v, activeMetric]} />
                    <Bar dataKey="value" radius={[0, 6, 6, 0]}>
                      {barData.map((entry, i) => <Cell key={i} fill={entry.color} opacity={entry.key === selectedModel ? 1 : 0.72} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-4">{MODEL_META[selectedModel]?.label || selectedModel} — Held-Out Metrics</h3>
                <div className="grid grid-cols-3 gap-3">
                  {[
                    { label: 'MAE (SGPA)', value: sel.mae?.toFixed(4), color: '#3b82f6' },
                    { label: 'RMSE (SGPA)', value: sel.rmse?.toFixed(4), color: '#64748b' },
                    { label: 'R² Score', value: sel.r2?.toFixed(4), color: '#0ea5e9' },
                    { label: 'TolAcc (±0.5)', value: `${sel.tol_acc}%`, color: '#14b8a6' },
                    { label: 'Cls Accuracy', value: `${sel.cls_accuracy}%`, color: '#10b981' },
                    { label: 'Balanced Acc', value: `${sel.balanced_accuracy}%`, color: '#059669' },
                    { label: 'At-Risk Prec', value: `${sel.precision}%`, color: '#8b5cf6' },
                    { label: 'At-Risk Recall', value: `${sel.recall}%`, color: '#10b981' },
                    { label: 'At-Risk F1', value: `${sel.f1}%`, color: '#06b6d4' },
                    { label: 'ROC-AUC', value: sel.roc_auc?.toFixed(4), color: '#ef4444' },
                    { label: 'PR-AUC', value: sel.pr_auc?.toFixed(4), color: '#f97316' },
                    { label: 'MCC', value: sel.mcc?.toFixed(4), color: '#6366f1' },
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
                      {Object.entries(metadata.meta_5_coef).map(([k, w]) => `${k}: ${w}`).join(' · ')}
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
                  <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          )}

          {tab === 'confusion' && (
            <div className="grid lg:grid-cols-2 gap-6">
              <div className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-1">Binary At-Risk Confusion Matrix</h3>
                <p className="text-xs text-slate-500 mb-4">
                  {MODEL_META[selectedModel]?.label || selectedModel} — Positive Class: At-Risk (&lt; 6.0 SGPA), n={sel.n_test_samples} test transitions
                </p>
                {cm ? (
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
                    {Object.entries(metadata.conformal).map(([k, c]) => (
                      <div key={k} className="p-3 rounded-xl bg-slate-50 dark:bg-slate-700/50">
                        <p className="text-xs font-bold text-slate-600 dark:text-slate-300">
                          Split Conformal ({Math.round(c.nominal_coverage * 100)}%)
                        </p>
                        <p className="text-lg font-black text-blue-600 mt-1">{(c.empirical_coverage * 100).toFixed(2)}% coverage</p>
                        <p className="text-xs text-slate-500">Avg width: {c.avg_interval_width.toFixed(3)} SGPA</p>
                      </div>
                    ))}
                  </div>
                )}
                {metadata?.calibration && (
                  <div className="p-3 rounded-xl bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-800 text-xs">
                    <p className="font-bold text-emerald-800 dark:text-emerald-300">Risk Probability Calibration (Brier Score, lower = better)</p>
                    <p className="text-emerald-700 dark:text-emerald-400 mt-1 font-mono">
                      Uncalibrated: {metadata.calibration.uncalibrated?.brier_score} · Platt: {metadata.calibration.platt_sigmoid?.brier_score} · Isotonic: {metadata.calibration.isotonic?.brier_score}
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
                      {['Model', 'MAE', 'RMSE', 'R²', 'TolAcc(±0.5)', 'ClsAcc', 'Prec', 'Recall', 'Spec', 'F1', 'ROC-AUC', 'MCC'].map((h) => (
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
                            v.mae?.toFixed(4), v.rmse?.toFixed(4), v.r2?.toFixed(4),
                            `${v.tol_acc}%`, `${v.cls_accuracy}%`, `${v.precision}%`,
                            `${v.recall}%`, `${v.specificity}%`, `${v.f1}%`,
                            v.roc_auc?.toFixed(4), v.mcc?.toFixed(4),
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
                <span>{metadata?.protocol || 'Student-level disjoint holdout'}</span>
                <button
                  onClick={() => {
                    const rows = [
                      ['Model', 'MAE', 'RMSE', 'R2', 'TolAcc_050', 'ClsAcc', 'Precision', 'Recall', 'Specificity', 'F1', 'ROC_AUC', 'MCC'],
                      ...modelKeys.map((k) => {
                        const v = metrics[k];
                        return [MODEL_META[k]?.label || k, v.mae, v.rmse, v.r2, v.tol_acc, v.cls_accuracy, v.precision, v.recall, v.specificity, v.f1, v.roc_auc, v.mcc];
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
