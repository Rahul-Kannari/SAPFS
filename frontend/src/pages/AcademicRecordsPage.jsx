import React, { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import { useAuthStore } from '../store/authStore';
import { academicAPI, studentsAPI, coursesAPI, departmentsAPI } from '../services/api';

const GRADE_STYLE = {
  O: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
  'A+': 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300',
  A: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300',
  'B+': 'bg-purple-100 text-purple-700 dark:bg-purple-900/40 dark:text-purple-300',
  B: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
  C: 'bg-orange-100 text-orange-700 dark:bg-orange-900/40 dark:text-orange-300',
  F: 'bg-rose-100 text-rose-700 dark:bg-rose-900/40 dark:text-rose-300',
};

const downloadCsv = (filename, rows) => {
  const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const csv = rows.map((r) => r.map(esc).join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
};

export default function AcademicRecordsPage() {
  const { role, studentProfile } = useAuthStore();
  const isStaff = role === 'admin' || role === 'faculty';

  const [students, setStudents] = useState([]);
  const [courses, setCourses] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [selectedStudentId, setSelectedStudentId] = useState(studentProfile?.id || '');
  const [selectedSem, setSelectedSem] = useState(0);
  const [search, setSearch] = useState('');
  const [records, setRecords] = useState([]);
  const [transcript, setTranscript] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [showAddModal, setShowAddModal] = useState(false);
  const [editingRecord, setEditingRecord] = useState(null);
  const [showGradeCard, setShowGradeCard] = useState(false);
  const [saving, setSaving] = useState(false);

  const [addForm, setAddForm] = useState({
    student_id: '',
    course_id: '',
    semester_number: 1,
    academic_year: '2024-25',
    internal_marks: 30,
    external_marks: 50,
    max_marks: 100,
    remarks: '',
  });

  const [editForm, setEditForm] = useState({
    internal_marks: 0,
    external_marks: 0,
    max_marks: 100,
    remarks: '',
  });

  const loadMeta = useCallback(async () => {
    try {
      const [sRes, cRes, dRes] = await Promise.all([
        studentsAPI.list({ page: 1, page_size: 3000 }),
        coursesAPI.list(),
        departmentsAPI.list(),
      ]);
      const sItems = sRes.data?.items || (Array.isArray(sRes.data) ? sRes.data : []);
      const cItems = Array.isArray(cRes.data) ? cRes.data : [];
      const dItems = Array.isArray(dRes.data) ? dRes.data : [];
      setStudents(sItems);
      setCourses(cItems);
      setDepartments(dItems);

      const defaultStuId = (role === 'student' && studentProfile?.id) ? studentProfile.id : (sItems[0]?.id || '');
      setSelectedStudentId((prev) => prev || defaultStuId);
      setAddForm((prev) => ({
        ...prev,
        student_id: prev.student_id || defaultStuId,
        course_id: prev.course_id || (cItems[0]?.id || ''),
      }));
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load students and courses from PostgreSQL.');
    }
  }, [role, studentProfile?.id]);

  const loadRecords = useCallback(async () => {
    if (!selectedStudentId) {
      setRecords([]);
      setTranscript([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMsg('');
    try {
      const [recRes, trRes] = await Promise.all([
        academicAPI.getByStudent(selectedStudentId),
        academicAPI.getTranscript(selectedStudentId),
      ]);
      setRecords(Array.isArray(recRes.data) ? recRes.data : []);
      setTranscript(Array.isArray(trRes.data?.semesters) ? trRes.data.semesters : []);
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to fetch academic records from PostgreSQL.');
      setRecords([]);
      setTranscript([]);
    } finally {
      setLoading(false);
    }
  }, [selectedStudentId]);

  useEffect(() => {
    loadMeta();
  }, [loadMeta]);

  useEffect(() => {
    loadRecords();
  }, [loadRecords]);

  const courseMap = Object.fromEntries(courses.map((c) => [c.id, c]));
  const deptMap = Object.fromEntries(departments.map((d) => [d.id, d]));
  const activeStudent = students.find((s) => s.id === selectedStudentId) || studentProfile || null;

  const filteredRecords = records.filter((r) => {
    const semOk = !selectedSem || Number(r.semester_number) === Number(selectedSem);
    const c = courseMap[r.course_id];
    const q = search.trim().toLowerCase();
    const searchOk = !q || `${c?.course_code || ''} ${c?.name || ''} ${r.grade || ''} ${r.academic_year || ''}`.toLowerCase().includes(q);
    return semOk && searchOk;
  });

  const handleAddRecord = async (e) => {
    e.preventDefault();
    const targetStu = addForm.student_id || selectedStudentId;
    if (!targetStu || !addForm.course_id) {
      toast.error('Please select both a student and a PostgreSQL course (create a course first if empty).');
      return;
    }
    if (Number(addForm.internal_marks) + Number(addForm.external_marks) > Number(addForm.max_marks)) {
      toast.error('Internal + External marks cannot exceed Max Marks.');
      return;
    }
    setSaving(true);
    try {
      await academicAPI.create({
        student_id: targetStu,
        course_id: addForm.course_id,
        academic_year: addForm.academic_year,
        semester_number: Number(addForm.semester_number),
        internal_marks: Number(addForm.internal_marks),
        external_marks: Number(addForm.external_marks),
        max_marks: Number(addForm.max_marks),
        remarks: addForm.remarks || null,
      });
      toast.success('Academic record saved & CGPA synchronized in PostgreSQL!');
      setShowAddModal(false);
      setSelectedStudentId(targetStu);
      await Promise.all([loadMeta(), loadRecords()]);
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to persist academic record.');
    } finally {
      setSaving(false);
    }
  };

  const openEdit = (rec) => {
    setEditingRecord(rec);
    setEditForm({
      internal_marks: Number(rec.internal_marks || 0),
      external_marks: Number(rec.external_marks || 0),
      max_marks: Number(rec.max_marks || 100),
      remarks: rec.remarks || '',
    });
  };

  const handleUpdateRecord = async (e) => {
    e.preventDefault();
    if (!editingRecord) return;
    if (Number(editForm.internal_marks) + Number(editForm.external_marks) > Number(editForm.max_marks)) {
      toast.error('Internal + External marks cannot exceed Max Marks.');
      return;
    }
    setSaving(true);
    try {
      await academicAPI.update(editingRecord.id, {
        internal_marks: Number(editForm.internal_marks),
        external_marks: Number(editForm.external_marks),
        max_marks: Number(editForm.max_marks),
        remarks: editForm.remarks || null,
      });
      toast.success('Marks updated & grade recalculated in PostgreSQL!');
      setEditingRecord(null);
      await Promise.all([loadMeta(), loadRecords()]);
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to update marks.');
    } finally {
      setSaving(false);
    }
  };

  const handleExportCsv = () => {
    if (filteredRecords.length === 0) {
      toast.error('No academic records available for the selected student to export.');
      return;
    }
    const headers = [
      'Student_ID',
      'Student_Name',
      'Semester',
      'Academic_Year',
      'Course_Code',
      'Course_Title',
      'Internal_Marks',
      'External_Marks',
      'Total_Marks',
      'Max_Marks',
      'Grade',
      'Grade_Points',
      'Credits_Earned',
      'Status',
    ];
    const rows = filteredRecords.map((r) => {
      const c = courseMap[r.course_id];
      return [
        activeStudent?.student_id || selectedStudentId,
        activeStudent ? `${activeStudent.first_name} ${activeStudent.last_name}`.trim() : '',
        r.semester_number,
        r.academic_year,
        c?.course_code || r.course_id,
        c?.name || '',
        r.internal_marks,
        r.external_marks,
        r.total_marks,
        r.max_marks,
        r.grade,
        r.grade_points,
        r.credits_earned,
        r.is_passed ? 'PASSED' : 'FAIL',
      ];
    });
    downloadCsv(`academic_records_${activeStudent?.student_id || 'student'}.csv`, [headers, ...rows]);
    toast.success(`Downloaded ${filteredRecords.length} PostgreSQL academic record(s) as CSV.`);
  };

  const totalPassed = filteredRecords.filter((r) => r.is_passed).length;
  const avgMarks = filteredRecords.length
    ? (filteredRecords.reduce((acc, r) => acc + Number(r.total_marks || 0), 0) / filteredRecords.length).toFixed(1)
    : 'N/A';

  return (
    <div className="space-y-6 animate-fade-in pb-12">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white flex items-center gap-2">
            🎓 {role === 'student' ? 'My Academic Records & Transcript' : 'Academic Records & Grade Cards (PostgreSQL)'}
          </h1>
          <p className="text-slate-500 text-sm mt-1">
            Live database marks, GPA grade-point calculation, and verifiable official transcripts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {filteredRecords.length > 0 && (
            <button
              type="button"
              onClick={() => setShowGradeCard(true)}
              className="px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all"
            >
              📜 Official Grade Card
            </button>
          )}
          <button
            type="button"
            onClick={handleExportCsv}
            className="px-4 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all"
          >
            📥 Export CSV
          </button>
          {isStaff && (
            <button
              type="button"
              onClick={() => {
                setAddForm((prev) => ({
                  ...prev,
                  student_id: selectedStudentId || students[0]?.id || '',
                  course_id: prev.course_id || courses[0]?.id || '',
                }));
                setShowAddModal(true);
              }}
              className="px-4 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all"
            >
              + Add Marks Record
            </button>
          )}
        </div>
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {/* Filter Bar */}
      <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700 flex flex-wrap gap-3 items-center">
        {isStaff && (
          <div className="flex-1 min-w-[230px]">
            <label htmlFor="ar-student-select" className="block text-[11px] font-semibold text-slate-500 mb-1">
              Student Record ({students.length} loaded)
            </label>
            <select
              id="ar-student-select"
              value={selectedStudentId}
              onChange={(e) => setSelectedStudentId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs text-slate-800 dark:text-white outline-none"
            >
              {students.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.first_name} {s.last_name} ({s.student_id}) — CGPA {s.cgpa ?? 'N/A'}
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="min-w-[160px]">
          <label htmlFor="ar-sem-select" className="block text-[11px] font-semibold text-slate-500 mb-1">
            Semester Filter
          </label>
          <select
            id="ar-sem-select"
            value={selectedSem}
            onChange={(e) => setSelectedSem(Number(e.target.value))}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs text-slate-800 dark:text-white outline-none"
          >
            <option value={0}>All Semesters</option>
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
              <option key={s} value={s}>Semester {s}</option>
            ))}
          </select>
        </div>
        <div className="flex-1 min-w-[190px]">
          <label htmlFor="ar-search-input" className="block text-[11px] font-semibold text-slate-500 mb-1">
            Search Subject / Grade
          </label>
          <input
            id="ar-search-input"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Course code, title, or grade..."
            className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-700 text-xs text-slate-800 dark:text-white outline-none"
          />
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 border border-slate-100 dark:border-slate-700">
          <p className="text-xs text-slate-400">Stored CGPA</p>
          <p className="text-2xl font-bold text-blue-600 mt-1">{activeStudent?.cgpa ?? 'N/A'}</p>
        </div>
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 border border-slate-100 dark:border-slate-700">
          <p className="text-xs text-slate-400">Subject Records Found</p>
          <p className="text-2xl font-bold text-slate-800 dark:text-white mt-1">{filteredRecords.length}</p>
        </div>
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 border border-slate-100 dark:border-slate-700">
          <p className="text-xs text-slate-400">Average Marks</p>
          <p className="text-2xl font-bold text-indigo-600 mt-1">{avgMarks}</p>
        </div>
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 border border-slate-100 dark:border-slate-700">
          <p className="text-xs text-slate-400">Subjects Passed</p>
          <p className="text-2xl font-bold text-emerald-600 mt-1">
            {filteredRecords.length ? `${totalPassed} / ${filteredRecords.length}` : '0'}
          </p>
        </div>
      </div>

      {/* Semester Transcript Summaries */}
      {transcript.length > 0 && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {transcript.map((semObj) => (
            <div key={semObj.semester} className="bg-white dark:bg-slate-800 rounded-xl p-4 border border-slate-100 dark:border-slate-700">
              <div className="flex justify-between items-center">
                <span className="text-xs font-bold text-slate-700 dark:text-slate-200">Semester {semObj.semester}</span>
                <span className="text-[11px] text-slate-400">{semObj.academic_year}</span>
              </div>
              <p className="text-xl font-black text-blue-600 mt-1">SGPA {semObj.sgpa}</p>
              <p className="text-xs text-slate-500 mt-0.5">{semObj.courses?.length || 0} subjects • {semObj.credits} credits</p>
            </div>
          ))}
        </div>
      )}

      {/* Records Table */}
      {loading ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">
          Loading academic records from PostgreSQL...
        </div>
      ) : filteredRecords.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700 space-y-2">
          <p className="font-semibold text-slate-700 dark:text-slate-200">
            No subject-level academic records stored in PostgreSQL for {activeStudent ? `${activeStudent.first_name} ${activeStudent.last_name}` : 'this selection'} yet.
          </p>
          <p className="text-xs text-slate-400">
            The 2,000 imported base-paper records track semester-level CGPA and timeseries summaries; use &ldquo;+ Add Marks Record&rdquo; after creating a course to record course marks.
          </p>
        </div>
      ) : (
        <div className="bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-700/50 border-b border-slate-100 dark:border-slate-700 text-xs font-semibold text-slate-500 uppercase">
                  <th className="px-4 py-3">Sem / Year</th>
                  <th className="px-4 py-3">Course</th>
                  <th className="px-4 py-3 text-center">Internal</th>
                  <th className="px-4 py-3 text-center">External</th>
                  <th className="px-4 py-3 text-center">Total / Max</th>
                  <th className="px-4 py-3 text-center">Grade</th>
                  <th className="px-4 py-3 text-center">GP</th>
                  {isStaff && <th className="px-4 py-3 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-700">
                {filteredRecords.map((r) => {
                  const c = courseMap[r.course_id];
                  return (
                    <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-700/30">
                      <td className="px-4 py-3 text-xs font-semibold">Sem {r.semester_number} ({r.academic_year})</td>
                      <td className="px-4 py-3">
                        <p className="font-bold text-slate-800 dark:text-white text-xs">{c?.course_code || 'COURSE'}</p>
                        <p className="text-xs text-slate-500">{c?.name || r.course_id}</p>
                      </td>
                      <td className="px-4 py-3 text-center text-xs">{r.internal_marks}</td>
                      <td className="px-4 py-3 text-center text-xs">{r.external_marks}</td>
                      <td className="px-4 py-3 text-center text-xs font-bold">{r.total_marks} / {r.max_marks}</td>
                      <td className="px-4 py-3 text-center">
                        <span className={`px-2 py-0.5 rounded-lg text-xs font-bold ${GRADE_STYLE[r.grade] || 'bg-slate-100 text-slate-700'}`}>
                          {r.grade}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-center text-xs font-bold text-indigo-600">{r.grade_points}</td>
                      {isStaff && (
                        <td className="px-4 py-3 text-right">
                          <button
                            type="button"
                            onClick={() => openEdit(r)}
                            className="px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 dark:bg-slate-700 dark:hover:bg-slate-600 text-xs font-semibold"
                          >
                            ✏️ Edit
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Add Marks Modal */}
      {showAddModal && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 w-full max-w-lg shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-slate-800 dark:text-white">Add Academic Marks Record</h3>
              <button type="button" onClick={() => setShowAddModal(false)} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
            </div>
            <form onSubmit={handleAddRecord} className="space-y-3">
              <div>
                <label htmlFor="add-ar-stu" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Student</label>
                <select
                  id="add-ar-stu"
                  value={addForm.student_id}
                  onChange={(e) => setAddForm({ ...addForm, student_id: e.target.value })}
                  required
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs text-slate-800 dark:text-white"
                >
                  {students.map((s) => (
                    <option key={s.id} value={s.id}>{s.first_name} {s.last_name} ({s.student_id})</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="add-ar-course" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Course</label>
                <select
                  id="add-ar-course"
                  value={addForm.course_id}
                  onChange={(e) => setAddForm({ ...addForm, course_id: e.target.value })}
                  required
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs text-slate-800 dark:text-white"
                >
                  {courses.length === 0 ? (
                    <option value="">No courses in PostgreSQL (add a course first)</option>
                  ) : (
                    courses.map((c) => (
                      <option key={c.id} value={c.id}>{c.course_code} — {c.name}</option>
                    ))
                  )}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="add-ar-sem" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Semester (1-12)</label>
                  <input
                    id="add-ar-sem"
                    type="number"
                    min="1"
                    max="12"
                    value={addForm.semester_number}
                    onChange={(e) => setAddForm({ ...addForm, semester_number: e.target.value })}
                    required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="add-ar-yr" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Academic Year</label>
                  <input
                    id="add-ar-yr"
                    value={addForm.academic_year}
                    onChange={(e) => setAddForm({ ...addForm, academic_year: e.target.value })}
                    required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs"
                  />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor="add-ar-int" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Internal Marks</label>
                  <input
                    id="add-ar-int"
                    type="number"
                    min="0"
                    max="500"
                    value={addForm.internal_marks}
                    onChange={(e) => setAddForm({ ...addForm, internal_marks: e.target.value })}
                    required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="add-ar-ext" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">External Marks</label>
                  <input
                    id="add-ar-ext"
                    type="number"
                    min="0"
                    max="500"
                    value={addForm.external_marks}
                    onChange={(e) => setAddForm({ ...addForm, external_marks: e.target.value })}
                    required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="add-ar-max" className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Max Marks</label>
                  <input
                    id="add-ar-max"
                    type="number"
                    min="1"
                    max="1000"
                    value={addForm.max_marks}
                    onChange={(e) => setAddForm({ ...addForm, max_marks: e.target.value })}
                    required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs"
                  />
                </div>
              </div>
              <div className="flex gap-3 pt-2">
                <button type="button" onClick={() => setShowAddModal(false)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs">Cancel</button>
                <button type="submit" disabled={saving || courses.length === 0} className="flex-1 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-50">
                  {saving ? 'Saving...' : 'Save Academic Record'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Marks Modal */}
      {editingRecord && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 w-full max-w-md shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-slate-800 dark:text-white">Edit Subject Marks</h3>
              <button type="button" onClick={() => setEditingRecord(null)} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
            </div>
            <form onSubmit={handleUpdateRecord} className="space-y-3">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor="edit-ar-int" className="block text-xs font-medium mb-1">Internal</label>
                  <input id="edit-ar-int" type="number" min="0" max="500" value={editForm.internal_marks}
                    onChange={(e) => setEditForm({ ...editForm, internal_marks: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs" />
                </div>
                <div>
                  <label htmlFor="edit-ar-ext" className="block text-xs font-medium mb-1">External</label>
                  <input id="edit-ar-ext" type="number" min="0" max="500" value={editForm.external_marks}
                    onChange={(e) => setEditForm({ ...editForm, external_marks: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs" />
                </div>
                <div>
                  <label htmlFor="edit-ar-max" className="block text-xs font-medium mb-1">Max</label>
                  <input id="edit-ar-max" type="number" min="1" max="1000" value={editForm.max_marks}
                    onChange={(e) => setEditForm({ ...editForm, max_marks: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs" />
                </div>
              </div>
              <div className="flex gap-3 pt-2">
                <button type="button" onClick={() => setEditingRecord(null)} className="flex-1 py-2 rounded-xl border border-slate-200 text-xs">Cancel</button>
                <button type="submit" disabled={saving} className="flex-1 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold">
                  {saving ? 'Updating...' : 'Save Changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Official Grade Card Modal */}
      {showGradeCard && activeStudent && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-slate-900 rounded-2xl p-6 w-full max-w-2xl shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-200 pb-3">
              <div>
                <h3 className="text-lg font-bold text-slate-800 dark:text-white">Official PostgreSQL Grade Card</h3>
                <p className="text-xs text-slate-500">
                  {activeStudent.first_name} {activeStudent.last_name} ({activeStudent.student_id}) •{' '}
                  {deptMap[activeStudent.department_id]?.name || activeStudent.department_name || 'Department'} • CGPA {activeStudent.cgpa ?? 'N/A'}
                </p>
              </div>
              <button type="button" onClick={() => setShowGradeCard(false)} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
            </div>
            <div className="max-h-72 overflow-y-auto">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 font-bold text-slate-500">
                    <th className="py-2">Sem</th>
                    <th className="py-2">Course</th>
                    <th className="py-2 text-center">Marks</th>
                    <th className="py-2 text-center">Grade</th>
                    <th className="py-2 text-center">GP</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredRecords.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2">Sem {r.semester_number}</td>
                      <td className="py-2 font-semibold">{courseMap[r.course_id]?.course_code || ''} {courseMap[r.course_id]?.name || ''}</td>
                      <td className="py-2 text-center">{r.total_marks}/{r.max_marks}</td>
                      <td className="py-2 text-center font-bold">{r.grade}</td>
                      <td className="py-2 text-center">{r.grade_points}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex justify-end gap-3 pt-2 border-t border-slate-200">
              <button type="button" onClick={() => setShowGradeCard(false)} className="px-4 py-2 rounded-xl border border-slate-200 text-xs">Close</button>
              <button type="button" onClick={() => window.print()} className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold">🖨️ Print Grade Card</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
