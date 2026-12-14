import React, { useState, useEffect, useCallback } from 'react';
import toast from 'react-hot-toast';
import { useAuthStore } from '../store/authStore';
import { assignmentsAPI, coursesAPI, studentsAPI } from '../services/api';

export default function AssignmentsPage() {
  const { user, role } = useAuthStore();
  const [assignmentList, setAssignmentList] = useState([]);
  const [submissions, setSubmissions] = useState([]);
  const [courses, setCourses] = useState([]);
  const [ownStudentId, setOwnStudentId] = useState(null);
  const [selectedAssignment, setSelectedAssignment] = useState(null);
  const [showCreate, setShowCreate] = useState(false);
  const [submitUrl, setSubmitUrl] = useState('');
  const [gradeInputs, setGradeInputs] = useState({});
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');

  const [createForm, setCreateForm] = useState({
    title: '',
    course_id: '',
    due_date: '',
    max_marks: 100,
    description: '',
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const [assRes, subRes, cRes] = await Promise.all([
        assignmentsAPI.list(),
        assignmentsAPI.listSubmissions(),
        coursesAPI.list(),
      ]);
      const aItems = Array.isArray(assRes.data) ? assRes.data : [];
      const sItems = Array.isArray(subRes.data) ? subRes.data : [];
      const cItems = Array.isArray(cRes.data) ? cRes.data : [];
      setAssignmentList(aItems);
      setSubmissions(sItems);
      setCourses(cItems);
      if (cItems.length > 0) {
        setCreateForm(prev => prev.course_id ? prev : { ...prev, course_id: cItems[0].id });
      }
      if (role === 'student') {
        const stRes = await studentsAPI.list({ page: 1, page_size: 5 });
        const stList = stRes.data?.items || (Array.isArray(stRes.data) ? stRes.data : []);
        if (stList.length > 0) setOwnStudentId(stList[0].id);
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load assignments from PostgreSQL.');
    } finally {
      setLoading(false);
    }
  }, [role]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const courseLookup = Object.fromEntries(courses.map(c => [c.id, `${c.course_code} — ${c.name}`]));

  const handleCreateAssignment = async (e) => {
    e.preventDefault();
    if (!createForm.title || !createForm.course_id || !createForm.due_date) {
      toast.error('Title, course, and due date are required');
      return;
    }
    try {
      await assignmentsAPI.create({
        title: createForm.title,
        course_id: createForm.course_id,
        due_date: new Date(createForm.due_date).toISOString(),
        max_marks: Number(createForm.max_marks) || 100,
        description: createForm.description || null,
      });
      toast.success(`Assignment "${createForm.title}" saved to PostgreSQL!`);
      setShowCreate(false);
      setCreateForm(prev => ({ ...prev, title: '', due_date: '', description: '' }));
      loadData();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to create assignment');
    }
  };

  const handleStudentSubmit = async (assignmentId) => {
    if (!ownStudentId) {
      toast.error('Student record ID unavailable');
      return;
    }
    if (!submitUrl.trim()) {
      toast.error('Enter a submission link or note');
      return;
    }
    try {
      await assignmentsAPI.submit({
        assignment_id: assignmentId,
        student_id: ownStudentId,
        submission_url: submitUrl.trim(),
      });
      toast.success('Assignment submitted cleanly to PostgreSQL!');
      setSubmitUrl('');
      loadData();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Submission failed');
    }
  };

  const handleGrade = async (subId, maxMarks) => {
    const val = Number(gradeInputs[subId]);
    if (Number.isNaN(val) || val < 0 || val > maxMarks) {
      toast.error(`Marks must be between 0 and ${maxMarks}`);
      return;
    }
    try {
      await assignmentsAPI.grade(subId, { marks_obtained: val, feedback: 'Graded via SAPFS' });
      toast.success('Grade persisted to PostgreSQL!');
      loadData();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to save grade');
    }
  };

  const modalSubs = selectedAssignment
    ? submissions.filter(s => s.assignment_id === selectedAssignment.id)
    : [];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">
            {role === 'student' ? 'My Assignments' : 'Assignment Management (PostgreSQL)'}
          </h1>
          <p className="text-slate-500 text-sm mt-1">
            {assignmentList.length} assignments • {submissions.length} submissions recorded
          </p>
        </div>
        {role !== 'student' && (
          <button type="button" onClick={() => setShowCreate(true)}
            className="flex items-center gap-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-sm font-semibold shadow-lg shadow-blue-500/30 transition-all">
            + New Assignment
          </button>
        )}
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {loading ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">
          Loading assignments...
        </div>
      ) : assignmentList.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">
          No assignments created in PostgreSQL yet.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {assignmentList.map(a => {
            const subCount = submissions.filter(s => s.assignment_id === a.id).length;
            return (
              <div key={a.id} className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs px-2.5 py-0.5 rounded-full bg-blue-100 text-blue-700 font-semibold">
                    {courseLookup[a.course_id] || 'Course'}
                  </span>
                  <span className="text-xs text-slate-400">
                    Due: {a.due_date ? new Date(a.due_date).toLocaleDateString() : 'N/A'}
                  </span>
                </div>
                <h3 className="font-bold text-slate-800 dark:text-white text-sm mb-1">{a.title}</h3>
                <p className="text-xs text-slate-500 mb-3">{a.description || 'No description'} • Max {a.max_marks} marks</p>
                <div className="flex items-center justify-between pt-3 border-t border-slate-100 dark:border-slate-700">
                  <span className="text-xs font-semibold text-slate-600 dark:text-slate-400">
                    {subCount} submission{subCount === 1 ? '' : 's'}
                  </span>
                  <button type="button" onClick={() => setSelectedAssignment(a)}
                    className="px-4 py-1.5 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-600 dark:text-blue-400 text-xs font-semibold">
                    {role === 'student' ? 'Submit / View Status' : 'View & Grade Submissions'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl w-full max-w-lg shadow-2xl p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-slate-800 dark:text-white">+ New Assignment</h3>
              <button type="button" onClick={() => setShowCreate(false)} className="text-slate-400 text-xl">✕</button>
            </div>
            <form onSubmit={handleCreateAssignment} className="space-y-4 text-sm">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Title</label>
                <input value={createForm.title} onChange={e => setCreateForm({ ...createForm, title: e.target.value })} required
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Course</label>
                <select value={createForm.course_id} onChange={e => setCreateForm({ ...createForm, course_id: e.target.value })} required
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white">
                  {courses.map(c => <option key={c.id} value={c.id}>{c.course_code} — {c.name}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Due Date</label>
                  <input type="date" value={createForm.due_date} onChange={e => setCreateForm({ ...createForm, due_date: e.target.value })} required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Max Marks</label>
                  <input type="number" min="1" max="500" value={createForm.max_marks} onChange={e => setCreateForm({ ...createForm, max_marks: e.target.value })} required
                    className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white" />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Description</label>
                <textarea rows={3} value={createForm.description} onChange={e => setCreateForm({ ...createForm, description: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-800 dark:text-white" />
              </div>
              <div className="flex gap-3 pt-2">
                <button type="button" onClick={() => setShowCreate(false)} className="flex-1 py-2.5 rounded-xl border border-slate-200 text-slate-600">Cancel</button>
                <button type="submit" className="flex-1 py-2.5 rounded-xl bg-blue-600 text-white font-semibold">Create Assignment</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {selectedAssignment && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl w-full max-w-2xl shadow-2xl p-6 max-h-[85vh] overflow-y-auto space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-700 pb-3">
              <div>
                <h3 className="font-bold text-slate-800 dark:text-white">{selectedAssignment.title}</h3>
                <p className="text-xs text-slate-500">Max {selectedAssignment.max_marks} marks</p>
              </div>
              <button type="button" onClick={() => setSelectedAssignment(null)} className="text-slate-400 text-xl">✕</button>
            </div>

            {role === 'student' && (
              <div className="p-4 bg-slate-50 dark:bg-slate-700/40 rounded-xl space-y-3">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">Submit Assignment Work (URL / Note)</p>
                <div className="flex gap-2">
                  <input value={submitUrl} onChange={e => setSubmitUrl(e.target.value)} placeholder="https://github.com/... or submission note"
                    className="flex-1 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-xs text-slate-800 dark:text-white" />
                  <button type="button" onClick={() => handleStudentSubmit(selectedAssignment.id)}
                    className="px-4 py-2 rounded-xl bg-blue-600 text-white text-xs font-semibold">
                    Submit
                  </button>
                </div>
              </div>
            )}

            {modalSubs.length === 0 ? (
              <p className="text-xs text-slate-400 text-center py-4">No submissions recorded yet.</p>
            ) : (
              <div className="space-y-3">
                {modalSubs.map(sub => (
                  <div key={sub.id} className="p-3 rounded-xl border border-slate-100 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-800 dark:text-white">{sub.student_name} ({sub.student_code})</p>
                      <p className="text-xs text-slate-500">{sub.submission_url} • Status: {sub.status}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-emerald-600">
                        {sub.marks_obtained != null ? `${sub.marks_obtained}/${selectedAssignment.max_marks}` : 'Ungraded'}
                      </span>
                      {role !== 'student' && (
                        <>
                          <input type="number" min="0" max={selectedAssignment.max_marks || 100}
                            placeholder="Marks"
                            value={gradeInputs[sub.id] ?? ''}
                            onChange={e => setGradeInputs({ ...gradeInputs, [sub.id]: e.target.value })}
                            className="w-20 px-2 py-1 rounded-lg border border-slate-200 dark:border-slate-600 text-xs" />
                          <button type="button" onClick={() => handleGrade(sub.id, Number(selectedAssignment.max_marks || 100))}
                            className="px-3 py-1 rounded-lg bg-emerald-600 text-white text-xs font-semibold">
                            Grade
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
