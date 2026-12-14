import React, { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import { useAuthStore } from '../store/authStore';
import { studentsAPI, reportsAPI, agentsAPI } from '../services/api';

const reportTypes = [
  { id: 'student-report', title: 'Official Student Report Card (PDF)', desc: 'Verified PostgreSQL student PDF report with real academic records & latest saved ML prediction', icon: '📋', color: 'from-blue-500 to-blue-700', category: 'individual' },
  { id: 'at-risk-summary', title: 'At-Risk Students Summary (CSV)', desc: 'PostgreSQL list of High & Critical risk students requiring faculty counseling', icon: '⚠️', color: 'from-rose-500 to-rose-700', category: 'risk & alerts' },
  { id: 'attendance-warning', title: 'Attendance Defaulters List (CSV)', desc: 'Students below 75% attendance threshold from PostgreSQL records', icon: '⏰', color: 'from-amber-500 to-amber-700', category: 'risk & alerts' },
  { id: 'student-roster-export', title: 'Full Student Master Data (CSV)', desc: 'Export verified PostgreSQL student demographics, CGPA, attendance & risk scores', icon: '📊', color: 'from-purple-600 to-purple-800', category: 'system & exports' },
  { id: 'ai-forecast-metrics', title: 'AI Model Evaluation Audit (JSON)', desc: 'Verified v3 Stacking Ensemble held-out regression, classification & calibration metrics', icon: '🤖', color: 'from-cyan-600 to-blue-800', category: 'system & exports' },
];

const downloadBlob = (blob, filename) => {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
};

const exportToCSV = (filename, rows) => {
  const processRow = (row) => row.map(val => `"${String(val ?? '').replace(/"/g, '""')}"`).join(',');
  const csvContent = rows.map(processRow).join('\n');
  downloadBlob(new Blob([csvContent], { type: 'text/csv;charset=utf-8;' }), filename);
};

export default function ReportsPage() {
  const { user, role, studentProfile } = useAuthStore();
  const [activeCat, setActiveCat] = useState('All');
  const [summary, setSummary] = useState(null);
  const [studentsList, setStudentsList] = useState([]);
  const [selectedStudentId, setSelectedStudentId] = useState('');
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const loadReportsData = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [sumRes, stuRes] = await Promise.all([
        reportsAPI.summary(),
        studentsAPI.list({ page: 1, page_size: 3000 }),
      ]);
      setSummary(sumRes.data || null);
      const items = stuRes.data?.items || (Array.isArray(stuRes.data) ? stuRes.data : []);
      setStudentsList(items);
      if (items.length > 0) {
        const targetOwnId = studentProfile?.id || user?.id;
        const own = role === 'student' && targetOwnId ? items.find(s => s.id === targetOwnId || s.student_id === user?.student_id) : null;
        setSelectedStudentId(prev => prev || (own || items[0]).id);
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load reports summary from backend.');
    } finally {
      setLoading(false);
    }
  }, [role, user?.id, user?.student_id, studentProfile?.id]);

  useEffect(() => {
    loadReportsData();
  }, [loadReportsData]);

  const availableCategories = role === 'student'
    ? ['All', 'individual']
    : ['All', 'individual', 'risk & alerts', 'system & exports'];

  const availableReports = role === 'student'
    ? reportTypes.filter(r => r.category === 'individual')
    : reportTypes;

  const filtered = activeCat === 'All'
    ? availableReports
    : availableReports.filter(r => r.category === activeCat);

  const riskDist = summary?.risk_distribution || {};
  const totalStudents = summary?.total_students ?? studentsList.length;

  const handleGenerate = async (report) => {
    setGenerating(report.id);
    try {
      if (report.id === 'student-report') {
        const targetId = selectedStudentId || studentsList[0]?.id;
        if (!targetId) {
          toast.error('No student record available in PostgreSQL');
          return;
        }
        const res = await reportsAPI.downloadStudentReportCard(targetId);
        const stu = studentsList.find(s => s.id === targetId);
        downloadBlob(res.data, `report_${stu?.student_id || targetId}.pdf`);
        toast.success('Official PDF Report Card downloaded from backend!');
      } else if (report.id === 'student-roster-export') {
        const res = await reportsAPI.exportCohortCsv();
        downloadBlob(res.data, 'sapfs_cohort_roster.csv');
        toast.success('PostgreSQL Student Roster CSV downloaded!');
      } else if (report.id === 'at-risk-summary') {
        const atRisk = studentsList.filter(s => ['high', 'critical'].includes(String(s.risk_level || '').toLowerCase()));
        const headers = ['Student_ID', 'First_Name', 'Last_Name', 'CGPA', 'Attendance_Pct', 'Risk_Level'];
        const data = atRisk.map(s => [s.student_id, s.first_name, s.last_name, s.cgpa ?? '', s.attendance_pct ?? '', String(s.risk_level || '').toUpperCase()]);
        exportToCSV('at_risk_students_summary.csv', [headers, ...data]);
        toast.success(`Exported ${atRisk.length} high/critical risk students from PostgreSQL!`);
      } else if (report.id === 'attendance-warning') {
        const defaulters = studentsList.filter(s => s.attendance_pct != null && Number(s.attendance_pct) < 75);
        const headers = ['Student_ID', 'First_Name', 'Last_Name', 'Attendance_Pct', 'Status'];
        const data = defaulters.map(s => [s.student_id, s.first_name, s.last_name, Number(s.attendance_pct).toFixed(1), Number(s.attendance_pct) < 60 ? 'CRITICAL DEFICIT' : 'BELOW 75%']);
        exportToCSV('attendance_defaulters.csv', [headers, ...data]);
        toast.success(`Exported ${defaulters.length} attendance defaulters!`);
      } else if (report.id === 'ai-forecast-metrics') {
        const res = await agentsAPI.evaluation();
        downloadBlob(new Blob([JSON.stringify(res.data, null, 2)], { type: 'application/json' }), 'sapfs_v3_evaluation_audit.json');
        toast.success('Verified ML evaluation metrics downloaded!');
      }
    } catch (err) {
      toast.error(err?.response?.data?.detail || `Failed to generate ${report.title}`);
    } finally {
      setGenerating(null);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">
          {role === 'student' ? 'My Academic Documents & Reports' : 'Reports & Documents'}
        </h1>
        <p className="text-slate-500 text-sm mt-1">
          {role === 'student' ? 'Download your verified PostgreSQL academic report card PDF' : `Generate verified PDF & CSV reports from PostgreSQL (${totalStudents} students tracked)`}
        </p>
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {role !== 'student' && (
        <div className="bg-gradient-to-r from-blue-900 to-indigo-900 rounded-2xl p-5 text-white">
          <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
            <div>
              <h3 className="font-bold text-lg">📊 PostgreSQL Risk Snapshot</h3>
              <p className="text-blue-300 text-xs mt-1">
                {loading ? 'Loading live counts...' : `Real-time risk distribution across ${totalStudents} PostgreSQL student records`}
              </p>
            </div>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {[
              { label: 'Low Risk', key: 'low', color: '#10b981' },
              { label: 'Medium Risk', key: 'medium', color: '#f59e0b' },
              { label: 'High Risk', key: 'high', color: '#ef4444' },
              { label: 'Critical Risk', key: 'critical', color: '#7c3aed' },
            ].map(r => {
              const cnt = riskDist[r.key] || 0;
              const pct = totalStudents ? ((cnt / totalStudents) * 100).toFixed(0) : '0';
              return (
                <div key={r.label} className="bg-white/10 rounded-xl p-3 text-center">
                  <p className="text-2xl font-black" style={{ color: r.color }}>{cnt}</p>
                  <p className="text-xs text-blue-200 mt-1">{r.label}</p>
                  <p className="text-xs font-bold text-white">{pct}%</p>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="flex gap-2 flex-wrap">
        {availableCategories.map(c => (
          <button type="button" key={c} onClick={() => setActiveCat(c)}
            className={`px-4 py-2 rounded-xl text-sm font-medium border transition-all capitalize ${activeCat === c ? 'bg-blue-600 text-white border-blue-600' : 'border-slate-200 dark:border-slate-600 text-slate-600 dark:text-slate-400 bg-white dark:bg-slate-800'}`}>
            {c}
          </button>
        ))}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filtered.map(r => (
          <div key={r.id} className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700 flex flex-col">
            <div className={`w-14 h-14 rounded-2xl bg-gradient-to-br ${r.color} flex items-center justify-center text-2xl text-white mb-4`}>{r.icon}</div>
            <h3 className="font-bold text-slate-800 dark:text-white mb-1 text-sm">{r.title}</h3>
            <p className="text-xs text-slate-500 mb-4 flex-1 leading-relaxed">{r.desc}</p>

            {role !== 'student' && r.id === 'student-report' && (
              <div className="mb-3">
                <label className="block text-[11px] font-semibold text-slate-500 mb-1">Select PostgreSQL Student:</label>
                <select value={selectedStudentId} onChange={e => setSelectedStudentId(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs text-slate-800 dark:text-white">
                  {studentsList.map(s => (
                    <option key={s.id} value={s.id}>{s.first_name} {s.last_name} ({s.student_id})</option>
                  ))}
                </select>
              </div>
            )}

            <button type="button" onClick={() => handleGenerate(r)} disabled={generating === r.id}
              className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold transition-colors">
              {generating === r.id ? '⏳ Generating...' : '📥 Generate & Download'}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
