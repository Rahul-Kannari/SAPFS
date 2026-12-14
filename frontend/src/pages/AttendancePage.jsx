import React, { useState, useEffect, useCallback } from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import toast from 'react-hot-toast';
import { useAuthStore } from '../store/authStore';
import { attendanceAPI, coursesAPI, dashboardAPI, studentsAPI } from '../services/api';

export default function AttendancePage() {
  const { user, role, studentProfile } = useAuthStore();
  const [activeTab, setActiveTab] = useState(role === 'student' ? 'view' : 'mark');
  const [courses, setCourses] = useState([]);
  const [students, setStudents] = useState([]);
  const [selectedCourse, setSelectedCourse] = useState('');
  const [selectedDate, setSelectedDate] = useState(new Date().toISOString().split('T')[0]);
  const [attendance, setAttendance] = useState({});
  const [records, setRecords] = useState([]);
  const [monthlyData, setMonthlyData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [coursesRes, stuRes, monthlyRes] = await Promise.all([
        coursesAPI.list(),
        studentsAPI.list({ page: 1, page_size: 100 }),
        dashboardAPI.getAttendanceAnalytics(),
      ]);
      const cList = Array.isArray(coursesRes.data) ? coursesRes.data : [];
      const sItems = stuRes.data?.items || (Array.isArray(stuRes.data) ? stuRes.data : []);
      setCourses(cList);
      setStudents(sItems);
      setMonthlyData(Array.isArray(monthlyRes.data) ? monthlyRes.data : []);
      if (cList.length > 0) {
        setSelectedCourse(prev => prev || cList[0].id);
      }
      const studentTargetId = studentProfile?.id || sItems[0]?.id;
      if (role === 'student' && studentTargetId) {
        const attRes = await attendanceAPI.getByStudent(studentTargetId);
        setRecords(Array.isArray(attRes.data) ? attRes.data : []);
      }
      setAttendance(Object.fromEntries(sItems.map(s => [s.id, 'present'])));
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load attendance data from backend.');
    } finally {
      setLoading(false);
    }
  }, [role, studentProfile?.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!selectedCourse || !selectedDate || role === 'student') return;
    attendanceAPI.getByCourse(selectedCourse, selectedDate)
      .then(res => {
        const rows = Array.isArray(res.data) ? res.data : [];
        if (rows.length > 0) {
          const map = Object.fromEntries(students.map(s => [s.id, 'present']));
          rows.forEach(r => { if (r.student_id) map[r.student_id] = r.status; });
          setAttendance(map);
        }
      })
      .catch(() => {});
  }, [selectedCourse, selectedDate, role, students]);

  const handleStatusChange = (studentId, status) => {
    setAttendance(prev => ({ ...prev, [studentId]: status }));
  };

  const markAll = (status) => {
    setAttendance(Object.fromEntries(students.map(s => [s.id, status])));
  };

  const handleSave = async () => {
    if (!selectedCourse) {
      toast.error('Please select a course first');
      return;
    }
    if (students.length === 0) {
      toast.error('No enrolled students available to save');
      return;
    }
    setSaving(true);
    try {
      await attendanceAPI.markBulk({
        course_id: selectedCourse,
        date: selectedDate,
        records: students.map(s => ({
          student_id: s.id,
          status: attendance[s.id] || 'present',
          hour_number: 1,
        })),
      });
      toast.success(`Saved attendance for ${students.length} students on ${selectedDate}`);
      const monthlyRes = await dashboardAPI.getAttendanceAnalytics();
      setMonthlyData(Array.isArray(monthlyRes.data) ? monthlyRes.data : []);
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to save attendance to PostgreSQL');
    } finally {
      setSaving(false);
    }
  };

  const presentCount = Object.values(attendance).filter(v => v === 'present').length;
  const absentCount = Object.values(attendance).filter(v => v === 'absent').length;

  const avgStudentAtt = students.length
    ? (students.reduce((a, s) => a + Number(s.attendance_pct || 0), 0) / students.length).toFixed(1)
    : 'N/A';
  const below75Count = students.filter(s => s.attendance_pct != null && Number(s.attendance_pct) < 75).length;
  const below60Count = students.filter(s => s.attendance_pct != null && Number(s.attendance_pct) < 60).length;

  const myAttPct = (studentProfile?.attendance_pct ?? students[0]?.attendance_pct ?? user?.attendance_pct) != null
    ? Number(studentProfile?.attendance_pct ?? students[0]?.attendance_pct ?? user?.attendance_pct)
    : null;

  const tabs = role === 'student'
    ? [['view', '📋 My Attendance Records'], ['analytics', '📊 Attendance Analytics']]
    : [['mark', '✏️ Mark Attendance'], ['view', '📋 Attendance Summary'], ['analytics', '📊 Analytics']];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">
            {role === 'student' ? 'My Attendance' : 'Attendance Management'}
          </h1>
          <p className="text-slate-500 text-sm mt-1">
            {role === 'student' ? 'Verified PostgreSQL attendance status & logged sessions' : 'Persist & audit live student attendance records'}
          </p>
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {/* Quick Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {(role === 'student' ? [
          { label: 'Overall Rate', value: myAttPct != null ? `${myAttPct.toFixed(1)}%` : 'N/A', icon: '📊', color: 'bg-blue-500' },
          { label: 'Sessions Logged', value: `${records.length}`, icon: '📅', color: 'bg-emerald-500' },
          { label: 'Present Logs', value: `${records.filter(r => r.status === 'present').length}`, icon: '✅', color: 'bg-purple-500' },
          { label: 'Exam Eligibility', value: myAttPct != null ? (myAttPct >= 75 ? 'Eligible (>=75%)' : 'Below 75% Warning') : 'N/A', icon: '🚨', color: 'bg-teal-500' },
        ] : [
          { label: 'Roster Avg Rate', value: avgStudentAtt !== 'N/A' ? `${avgStudentAtt}%` : 'N/A', icon: '📊', color: 'bg-blue-500' },
          { label: 'Students Loaded', value: `${students.length}`, icon: '🎓', color: 'bg-emerald-500' },
          { label: 'Below 75%', value: `${below75Count}`, icon: '⚠️', color: 'bg-amber-500' },
          { label: 'Below 60%', value: `${below60Count}`, icon: '🚨', color: 'bg-red-500' },
        ]).map(s => (
          <div key={s.label} className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700 flex items-center gap-3">
            <div className={`w-10 h-10 ${s.color} rounded-xl flex items-center justify-center text-lg text-white`}>{s.icon}</div>
            <div>
              <p className="text-xs text-slate-500">{s.label}</p>
              <p className="text-xl font-bold text-slate-800 dark:text-white">{s.value}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 bg-white dark:bg-slate-800 rounded-2xl p-1.5 w-fit shadow-sm border border-slate-100 dark:border-slate-700">
        {tabs.map(([id, label]) => (
          <button key={id} onClick={() => setActiveTab(id)}
            className={`px-4 py-2 rounded-xl text-sm font-medium transition-all ${activeTab === id ? 'bg-blue-600 text-white' : 'text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-700'}`}>
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'mark' && role !== 'student' && (
        <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 overflow-hidden">
          <div className="p-5 border-b border-slate-100 dark:border-slate-700 flex flex-wrap gap-4 items-end">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Course</label>
              <select value={selectedCourse} onChange={e => setSelectedCourse(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white text-sm focus:ring-2 focus:ring-blue-500 outline-none">
                {courses.length === 0 ? <option value="">No courses in DB</option> : courses.map(c => (
                  <option key={c.id} value={c.id}>{c.course_code} — {c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Date</label>
              <input type="date" value={selectedDate} onChange={e => setSelectedDate(e.target.value)}
                className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white text-sm focus:ring-2 focus:ring-blue-500 outline-none" />
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={() => markAll('present')} className="px-3 py-2 rounded-xl bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 text-sm font-medium">✅ All Present</button>
              <button type="button" onClick={() => markAll('absent')} className="px-3 py-2 rounded-xl bg-red-100 dark:bg-red-900/30 text-red-700 text-sm font-medium">❌ All Absent</button>
            </div>
            <div className="ml-auto flex items-center gap-3">
              <div className="text-sm text-slate-500">
                <span className="text-emerald-600 font-bold">{presentCount}</span> present /
                <span className="text-red-500 font-bold ml-1">{absentCount}</span> absent
              </div>
              <button type="button" onClick={handleSave} disabled={saving || !selectedCourse || students.length === 0}
                className="px-5 py-2 rounded-xl text-sm font-semibold bg-blue-600 hover:bg-blue-700 text-white disabled:opacity-50">
                {saving ? '⏳ Saving...' : '💾 Save Attendance'}
              </button>
            </div>
          </div>

          <div className="divide-y divide-slate-50 dark:divide-slate-700/50">
            {loading ? (
              <p className="p-6 text-center text-sm text-slate-400">Loading students from PostgreSQL...</p>
            ) : students.length === 0 ? (
              <p className="p-6 text-center text-sm text-slate-400">No students found in PostgreSQL.</p>
            ) : (
              students.map((s, idx) => (
                <div key={s.id} className="flex items-center gap-4 px-5 py-4 hover:bg-slate-50 dark:hover:bg-slate-700/30 transition-colors">
                  <span className="text-sm text-slate-400 w-6">{idx + 1}</span>
                  <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-500 to-indigo-600 flex items-center justify-center text-white text-sm font-bold">
                    {(s.first_name?.[0] || 'S')}{(s.last_name?.[0] || '')}
                  </div>
                  <div className="flex-1">
                    <p className="text-sm font-semibold text-slate-800 dark:text-white">{s.first_name} {s.last_name}</p>
                    <p className="text-xs text-slate-500">{s.student_id}</p>
                  </div>
                  <div className="flex gap-2">
                    {[
                      { val: 'present', label: 'P', color: 'bg-emerald-500 text-white' },
                      { val: 'absent', label: 'A', color: 'bg-red-500 text-white' },
                      { val: 'late', label: 'L', color: 'bg-amber-500 text-white' },
                      { val: 'excused', label: 'E', color: 'bg-blue-500 text-white' },
                    ].map(btn => (
                      <button type="button" key={btn.val} onClick={() => handleStatusChange(s.id, btn.val)}
                        className={`w-9 h-9 rounded-xl text-sm font-bold transition-all ${attendance[s.id] === btn.val ? btn.color + ' shadow-md' : 'bg-slate-100 dark:bg-slate-700 text-slate-500'}`}>
                        {btn.label}
                      </button>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {activeTab === 'view' && (
        <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 overflow-hidden">
          <div className="p-5 border-b border-slate-100 dark:border-slate-700">
            <h3 className="font-bold text-slate-800 dark:text-white">
              {role === 'student' ? 'My Session Attendance History' : 'Student Attendance Summary (PostgreSQL)'}
            </h3>
          </div>
          {role === 'student' ? (
            records.length === 0 ? (
              <p className="p-8 text-center text-sm text-slate-400">No individual class attendance logs recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="bg-slate-50 dark:bg-slate-700/50">
                      {['Date', 'Course ID', 'Hour', 'Status'].map(h => (
                        <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {records.map(r => (
                      <tr key={r.id} className="border-t border-slate-50 dark:border-slate-700/50">
                        <td className="px-4 py-3 text-sm text-slate-800 dark:text-white">{r.date}</td>
                        <td className="px-4 py-3 text-xs font-mono text-slate-500">{r.course_id}</td>
                        <td className="px-4 py-3 text-sm text-slate-600 dark:text-slate-400">Hr {r.hour_number}</td>
                        <td className="px-4 py-3 text-xs font-bold uppercase">{r.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          ) : students.length === 0 ? (
            <p className="p-8 text-center text-sm text-slate-400">No students found in database.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="bg-slate-50 dark:bg-slate-700/50">
                    {['Student', 'Roll No', 'Attendance %', 'Status'].map(h => (
                      <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {students.map(s => {
                    const pct = Number(s.attendance_pct ?? 0);
                    return (
                      <tr key={s.id} className="border-t border-slate-50 dark:border-slate-700/50">
                        <td className="px-4 py-3 text-sm font-medium text-slate-800 dark:text-white">{s.first_name} {s.last_name}</td>
                        <td className="px-4 py-3 text-xs font-mono text-slate-500">{s.student_id}</td>
                        <td className="px-4 py-3 text-sm font-bold">{pct.toFixed(1)}%</td>
                        <td className="px-4 py-3">
                          <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${pct >= 75 ? 'bg-emerald-100 text-emerald-700' : pct >= 60 ? 'bg-amber-100 text-amber-700' : 'bg-red-100 text-red-700'}`}>
                            {pct >= 75 ? '✅ Eligible' : pct >= 60 ? '⚠️ Warning' : '🚨 Critical'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'analytics' && (
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 shadow-sm border border-slate-100 dark:border-slate-700">
          <h3 className="font-bold text-slate-800 dark:text-white mb-4">Monthly Attendance Analytics (Database)</h3>
          {monthlyData.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-400">No monthly attendance aggregates available yet.</p>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={monthlyData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                <Bar dataKey="percentage" fill="#10b981" radius={[4, 4, 0, 0]} name="Present %" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      )}
    </div>
  );
}
