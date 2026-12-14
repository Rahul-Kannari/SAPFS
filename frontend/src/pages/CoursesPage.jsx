import React, { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import { coursesAPI, departmentsAPI } from '../services/api';
import { useAuthStore } from '../store/authStore';

export default function CoursesPage() {
  const { role } = useAuthStore();
  const [courses, setCourses] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [selectedDeptId, setSelectedDeptId] = useState('');
  const [selectedSem, setSelectedSem] = useState(0);
  const [search, setSearch] = useState('');
  const [showAddModal, setShowAddModal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [form, setForm] = useState({
    course_code: '',
    name: '',
    credits: 4,
    semester: 1,
    department_id: '',
    description: '',
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [cRes, dRes] = await Promise.all([coursesAPI.list(), departmentsAPI.list()]);
      const cList = Array.isArray(cRes.data) ? cRes.data : [];
      const dList = Array.isArray(dRes.data) ? dRes.data : [];
      setCourses(cList);
      setDepartments(dList);
      if (dList.length > 0) {
        setForm(prev => prev.department_id ? prev : { ...prev, department_id: dList[0].id });
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load courses from PostgreSQL.');
      setCourses([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const deptLookup = Object.fromEntries(departments.map(d => [d.id, d.code]));

  const filteredCourses = courses.filter(c => {
    const matchDept = !selectedDeptId || c.department_id === selectedDeptId;
    const matchSem = !selectedSem || Number(c.semester) === Number(selectedSem);
    const q = search.toLowerCase();
    const matchSearch = !search || `${c.course_code} ${c.name} ${deptLookup[c.department_id] || ''}`.toLowerCase().includes(q);
    return matchDept && matchSem && matchSearch;
  });

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!form.course_code.trim() || !form.name.trim() || !form.department_id) {
      toast.error('Course code, name, and department are required');
      return;
    }
    try {
      await coursesAPI.create({
        course_code: form.course_code.trim(),
        name: form.name.trim(),
        credits: Number(form.credits),
        semester: Number(form.semester),
        department_id: form.department_id,
        description: form.description || null,
      });
      toast.success(`Course ${form.course_code} saved to PostgreSQL!`);
      setShowAddModal(false);
      setForm(prev => ({ ...prev, course_code: '', name: '', description: '' }));
      loadData();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to create course');
    }
  };

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">📚 Course Catalog (PostgreSQL)</h1>
          <p className="text-slate-500 text-sm mt-1">Showing {filteredCourses.length} of {courses.length} database courses</p>
        </div>
        {role !== 'student' && (
          <button type="button" onClick={() => setShowAddModal(true)}
            className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-sm font-semibold shadow-lg shadow-blue-500/30 transition-all">
            ➕ Add Course
          </button>
        )}
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700 flex flex-wrap gap-3">
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="🔍 Search course code or title..."
          className="flex-1 min-w-[200px] px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-700 text-slate-800 dark:text-white text-sm outline-none" />
        <select value={selectedDeptId} onChange={e => setSelectedDeptId(e.target.value)}
          className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none">
          <option value="">All Departments</option>
          {departments.map(d => <option key={d.id} value={d.id}>{d.code} — {d.name}</option>)}
        </select>
        <select value={selectedSem} onChange={e => setSelectedSem(Number(e.target.value))}
          className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none">
          <option value={0}>All Semesters</option>
          {[1, 2, 3, 4, 5, 6, 7, 8].map(s => <option key={s} value={s}>Semester {s}</option>)}
        </select>
      </div>

      {loading ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">Loading courses...</div>
      ) : filteredCourses.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">No courses match the filter criteria in PostgreSQL.</div>
      ) : (
        <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-700/50 border-b border-slate-100 dark:border-slate-700">
                  {['Code', 'Course Title', 'Dept', 'Semester', 'Credits', 'Type'].map(h => (
                    <th key={h} className="text-left px-4 py-3 text-xs font-semibold text-slate-500 uppercase">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filteredCourses.map(c => (
                  <tr key={c.id} className="border-t border-slate-50 dark:border-slate-700/50 hover:bg-slate-50 dark:hover:bg-slate-700/30">
                    <td className="px-4 py-3 font-mono font-bold text-blue-600">{c.course_code}</td>
                    <td className="px-4 py-3 font-semibold text-slate-800 dark:text-white">{c.name}</td>
                    <td className="px-4 py-3 text-xs font-semibold text-slate-500">{deptLookup[c.department_id] || 'N/A'}</td>
                    <td className="px-4 py-3 text-xs">Sem {c.semester}</td>
                    <td className="px-4 py-3 text-xs font-bold">{c.credits}</td>
                    <td className="px-4 py-3 text-xs">
                      <span className={`px-2 py-0.5 rounded-full font-semibold ${c.is_elective ? 'bg-purple-100 text-purple-700' : 'bg-emerald-100 text-emerald-700'}`}>
                        {c.is_elective ? 'Elective' : 'Core'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showAddModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 w-full max-w-lg shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-slate-800 dark:text-white">➕ Add Course to Database</h3>
              <button type="button" onClick={() => setShowAddModal(false)} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
            </div>
            <form onSubmit={handleCreate} className="space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Course Code</label>
                  <input value={form.course_code} onChange={e => setForm({ ...form, course_code: e.target.value })} required placeholder="e.g. CSE701"
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white outline-none" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Department</label>
                  <select value={form.department_id} onChange={e => setForm({ ...form, department_id: e.target.value })} required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white outline-none">
                    {departments.map(d => <option key={d.id} value={d.id}>{d.code} — {d.name}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Course Name</label>
                <input value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required placeholder="e.g. Machine Learning"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white outline-none" />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Semester (1–12)</label>
                  <input type="number" min="1" max="12" value={form.semester} onChange={e => setForm({ ...form, semester: e.target.value })} required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white outline-none" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Credits (1–10)</label>
                  <input type="number" min="1" max="10" value={form.credits} onChange={e => setForm({ ...form, credits: e.target.value })} required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white outline-none" />
                </div>
              </div>
              <div className="flex gap-3 pt-2">
                <button type="button" onClick={() => setShowAddModal(false)} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-slate-600">Cancel</button>
                <button type="submit" className="flex-1 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-semibold">Save Course</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
