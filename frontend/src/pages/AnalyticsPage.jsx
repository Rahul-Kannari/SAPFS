import React, { useState, useEffect } from 'react';
import { Line, BarChart, Bar, ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer, ComposedChart, Area, Cell } from 'recharts';
import { dashboardAPI } from '../services/api';

export default function AnalyticsPage() {
  const [activeTab, setActiveTab] = useState('performance');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [summary, setSummary] = useState({
    semester_bands: [],
    gpa_distribution: [],
    correlation_points: [],
    pearson_r: null,
    attendance_summary: { overall_attendance: null, below_75: 0, below_60: 0, high_90_plus: 0 },
    low_attendance_students: [],
    subject_stats: [],
  });

  useEffect(() => {
    const loadAnalytics = async () => {
      try {
        setErrorMsg('');
        const res = await dashboardAPI.getAnalyticsSummary();
        if (res.data) setSummary(res.data);
      } catch (err) {
        setErrorMsg(err?.response?.data?.detail || 'Unable to load analytics summary from backend.');
      } finally {
        setLoading(false);
      }
    };
    loadAnalytics();
  }, []);

  const semesterData = summary.semester_bands || [];
  const subjectData = summary.subject_stats || [];
  const correlationData = summary.correlation_points || [];
  const gpaDistribution = summary.gpa_distribution || [];
  const attSum = summary.attendance_summary || {};
  const lowAttList = summary.low_attendance_students || [];

  const tabs = [
    { id: 'performance', label: '📈 Performance' },
    { id: 'attendance', label: '📅 Attendance' },
    { id: 'subjects', label: '📚 Subjects' },
    { id: 'correlation', label: '🔗 Correlations' },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Analytics & Insights</h1>
        <p className="text-slate-500 text-sm mt-1">Live PostgreSQL academic performance distribution & correlation diagnostics</p>
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {/* Tab Bar */}
      <div className="flex flex-wrap gap-2 bg-white dark:bg-slate-800 rounded-2xl p-1.5 shadow-sm border border-slate-100 dark:border-slate-700 w-fit">
        {tabs.map(t => (
          <button key={t.id} onClick={() => setActiveTab(t.id)}
            className={`px-4 py-2 rounded-xl text-sm font-medium transition-all ${activeTab === t.id ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-700'}`}>
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="p-8 text-center text-sm text-slate-500 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">
          Loading real analytics from PostgreSQL...
        </div>
      ) : (
        <>
          {activeTab === 'performance' && (
            <div className="space-y-6">
              <div className="grid lg:grid-cols-2 gap-6">
                <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
                  <h3 className="font-bold text-slate-800 dark:text-white mb-1">GPA Band Analysis</h3>
                  <p className="text-xs text-slate-500 mb-5">Top, Average, and Bottom SGPA by semester (from PostgreSQL timeseries)</p>
                  {semesterData.length === 0 ? (
                    <div className="h-[240px] flex items-center justify-center text-xs text-slate-400">No semester timeseries rows available.</div>
                  ) : (
                    <ResponsiveContainer width="100%" height={240}>
                      <ComposedChart data={semesterData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                        <XAxis dataKey="sem" tick={{ fontSize: 11 }} />
                        <YAxis domain={[0, 10]} tick={{ fontSize: 11 }} />
                        <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                        <Legend wrapperStyle={{ fontSize: '11px' }} />
                        <Area type="monotone" dataKey="topGPA" fill="#dbeafe" stroke="#3b82f6" name="Top SGPA" strokeWidth={2} fillOpacity={0.4} />
                        <Line type="monotone" dataKey="avgGPA" stroke="#10b981" name="Avg SGPA" strokeWidth={2.5} dot={{ r: 4 }} />
                        <Line type="monotone" dataKey="bottomGPA" stroke="#ef4444" name="Bottom SGPA" strokeWidth={2} strokeDasharray="4 4" dot={{ r: 3 }} />
                      </ComposedChart>
                    </ResponsiveContainer>
                  )}
                </div>

                <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
                  <h3 className="font-bold text-slate-800 dark:text-white mb-1">CGPA Distribution</h3>
                  <p className="text-xs text-slate-500 mb-5">Number of students in each CGPA band (10-pt equiv.)</p>
                  {gpaDistribution.every(d => d.count === 0) ? (
                    <div className="h-[240px] flex items-center justify-center text-xs text-slate-400">No student CGPA records available.</div>
                  ) : (
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={gpaDistribution} margin={{ bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                        <XAxis dataKey="range" tick={{ fontSize: 10 }} angle={-25} textAnchor="end" />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                        <Bar dataKey="count" radius={[6, 6, 0, 0]} name="Students">
                          {gpaDistribution.map((entry, i) => <Cell key={i} fill={entry.color} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>
            </div>
          )}

          {activeTab === 'subjects' && (
            <div className="space-y-6">
              {subjectData.length === 0 ? (
                <div className="bg-white dark:bg-slate-800 rounded-2xl p-8 text-center text-sm text-slate-400 border border-slate-100 dark:border-slate-700">
                  No graded course academic records recorded in database yet.
                </div>
              ) : (
                <div className="grid lg:grid-cols-2 gap-6">
                  <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
                    <h3 className="font-bold text-slate-800 dark:text-white mb-1">Course-wise Average Marks</h3>
                    <p className="text-xs text-slate-500 mb-5">Aggregated from Academic Records</p>
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={subjectData} layout="vertical" margin={{ left: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                        <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11 }} />
                        <YAxis type="category" dataKey="subject" tick={{ fontSize: 10 }} width={110} />
                        <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                        <Bar dataKey="avg" name="Avg Marks" radius={[0, 6, 6, 0]}>
                          {subjectData.map((e, i) => <Cell key={i} fill={e.color} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
                    <h3 className="font-bold text-slate-800 dark:text-white mb-1">Course Pass Rates</h3>
                    <div className="space-y-4 mt-4">
                      {subjectData.map(s => (
                        <div key={s.subject}>
                          <div className="flex items-center justify-between mb-1.5">
                            <span className="text-sm text-slate-700 dark:text-slate-300">{s.subject}</span>
                            <span className="text-sm font-bold" style={{ color: s.color }}>{s.pass}%</span>
                          </div>
                          <div className="w-full h-2.5 bg-slate-100 dark:bg-slate-700 rounded-full overflow-hidden">
                            <div className="h-full rounded-full" style={{ width: `${s.pass}%`, background: s.color }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {activeTab === 'correlation' && (
            <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
              <h3 className="font-bold text-slate-800 dark:text-white mb-1">Attendance vs CGPA Scatter (Database)</h3>
              <p className="text-xs text-slate-500 mb-5">
                {summary.pearson_r != null
                  ? `Computed Pearson correlation on DB records: r = ${summary.pearson_r}`
                  : 'Insufficient variance/sample size to compute Pearson correlation.'}
              </p>
              {correlationData.length === 0 ? (
                <div className="h-[260px] flex items-center justify-center text-xs text-slate-400">No student attendance & CGPA pairs available.</div>
              ) : (
                <ResponsiveContainer width="100%" height={300}>
                  <ScatterChart margin={{ top: 20, right: 20, bottom: 20, left: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="attendance" name="Attendance %" unit="%" domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <YAxis dataKey="gpa" name="CGPA" domain={[0, 10]} tick={{ fontSize: 11 }} />
                    <Tooltip cursor={{ strokeDasharray: '3 3' }} contentStyle={{ borderRadius: '12px', border: 'none' }} />
                    <Scatter data={correlationData} fill="#3b82f6" opacity={0.7} />
                  </ScatterChart>
                </ResponsiveContainer>
              )}
            </div>
          )}

          {activeTab === 'attendance' && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  { label: 'Avg Attendance', value: attSum.overall_attendance != null ? `${attSum.overall_attendance}%` : 'N/A', icon: '📊', color: 'bg-blue-500' },
                  { label: 'Below 75%', value: `${attSum.below_75 ?? 0} students`, icon: '⚠️', color: 'bg-amber-500' },
                  { label: 'Below 60%', value: `${attSum.below_60 ?? 0} students`, icon: '🚨', color: 'bg-red-500' },
                  { label: '90%+ Attendance', value: `${attSum.high_90_plus ?? 0} students`, icon: '🏆', color: 'bg-emerald-500' },
                ].map(s => (
                  <div key={s.label} className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700 flex items-center gap-3">
                    <div className={`w-10 h-10 ${s.color} rounded-xl flex items-center justify-center text-lg text-white`}>{s.icon}</div>
                    <div>
                      <p className="text-xs text-slate-500">{s.label}</p>
                      <p className="text-base font-bold text-slate-800 dark:text-white">{s.value}</p>
                    </div>
                  </div>
                ))}
              </div>
              <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
                <h3 className="font-bold text-slate-800 dark:text-white mb-4">⚠️ Students Below 75% Attendance</h3>
                {lowAttList.length === 0 ? (
                  <p className="text-xs text-slate-400 py-4 text-center">No students below 75% attendance found in database.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead>
                        <tr className="border-b border-slate-100 dark:border-slate-700">
                          {['Student', 'Department', 'Attendance', 'Status'].map(h => (
                            <th key={h} className="text-left px-3 py-2 text-xs font-semibold text-slate-500 uppercase">{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {lowAttList.map((s, idx) => (
                          <tr key={`${s.name}-${idx}`} className="border-b border-slate-50 dark:border-slate-700/50">
                            <td className="px-3 py-3 text-sm font-medium text-slate-800 dark:text-white">{s.name}</td>
                            <td className="px-3 py-3 text-sm text-slate-500">{s.dept}</td>
                            <td className="px-3 py-3 text-sm font-bold text-red-600">{s.att}%</td>
                            <td className="px-3 py-3">
                              <span className={`text-xs px-2 py-1 rounded-full font-medium ${s.att < 60 ? 'bg-purple-100 text-purple-700' : 'bg-red-100 text-red-700'}`}>
                                {s.att < 60 ? 'Debarment Risk' : 'Warning Notice'}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
