import React, { useState, useEffect, useCallback } from 'react';
import { facultyAPI, departmentsAPI } from '../services/api';
import toast from 'react-hot-toast';

const DEPT_COLORS = {
  CSE: 'bg-blue-100 text-blue-700',
  ECE: 'bg-purple-100 text-purple-700',
  MECH: 'bg-amber-100 text-amber-700',
  IT: 'bg-emerald-100 text-emerald-700',
};

const AddFacultyModal = ({ departments, onClose, onCreated }) => {
  const [form, setForm] = useState({
    first_name: '',
    last_name: '',
    email: '',
    password: 'FacultyPassword123!',
    designation: 'Assistant Professor',
    specialization: '',
    phone: '',
    department_id: departments[0]?.id || '',
  });
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await facultyAPI.create(form);
      toast.success('Faculty member saved to PostgreSQL');
      onCreated();
      onClose();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to create faculty record');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 w-full max-w-lg shadow-2xl">
        <div className="flex items-center justify-between mb-5">
          <h3 className="text-lg font-bold text-slate-800 dark:text-white">Add Faculty Member</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            {[['first_name', 'First Name'], ['last_name', 'Last Name']].map(([k, l]) => (
              <div key={k}>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">{l}</label>
                <input value={form[k]} onChange={e => setForm({ ...form, [k]: e.target.value })} required
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none" />
              </div>
            ))}
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Email</label>
            <input type="email" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} required
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Designation</label>
              <select value={form.designation} onChange={e => setForm({ ...form, designation: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none">
                {['Professor', 'Associate Professor', 'Assistant Professor', 'Lecturer'].map(d => <option key={d}>{d}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Department</label>
              <select value={form.department_id} onChange={e => setForm({ ...form, department_id: e.target.value })} required
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none">
                {departments.map(d => <option key={d.id} value={d.id}>{d.code} — {d.name}</option>)}
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Specialization</label>
            <input value={form.specialization} onChange={e => setForm({ ...form, specialization: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm text-slate-800 dark:text-white outline-none" placeholder="e.g. Machine Learning" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-600 text-slate-600 text-sm">Cancel</button>
            <button type="submit" disabled={submitting} className="flex-1 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold disabled:opacity-50">
              {submitting ? 'Saving...' : 'Add Faculty'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

const EditFacultyModal = ({ faculty, departments, onClose, onSaved }) => {
  const [form, setForm] = useState({
    first_name: faculty.first_name || '',
    last_name: faculty.last_name || '',
    designation: faculty.designation || 'Professor',
    specialization: faculty.specialization || '',
    phone: faculty.phone || '',
    department_id: faculty.department_id || departments[0]?.id || '',
  });
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await facultyAPI.update(faculty.id, form);
      toast.success(`Faculty ${form.first_name} ${form.last_name} updated in PostgreSQL`);
      onSaved();
      onClose();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Failed to update faculty record');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 w-full max-w-lg shadow-2xl">
        <div className="flex items-center justify-between mb-5">
          <h3 className="text-lg font-bold text-slate-800 dark:text-white">✏️ Edit Faculty Member</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">First Name</label>
              <input value={form.first_name} onChange={e => setForm({ ...form, first_name: e.target.value })} required
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm outline-none text-slate-800 dark:text-white" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Last Name</label>
              <input value={form.last_name} onChange={e => setForm({ ...form, last_name: e.target.value })} required
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm outline-none text-slate-800 dark:text-white" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Designation</label>
              <select value={form.designation} onChange={e => setForm({ ...form, designation: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm outline-none text-slate-800 dark:text-white">
                {['Professor', 'Associate Professor', 'Assistant Professor', 'Lecturer'].map(d => <option key={d}>{d}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Phone</label>
              <input value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm outline-none text-slate-800 dark:text-white" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Specialization</label>
            <input value={form.specialization} onChange={e => setForm({ ...form, specialization: e.target.value })}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-sm outline-none text-slate-800 dark:text-white" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 py-2.5 rounded-xl border border-slate-200 dark:border-slate-600 text-slate-600 text-sm">Cancel</button>
            <button type="submit" disabled={submitting} className="flex-1 py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white text-sm font-semibold disabled:opacity-50">
              {submitting ? 'Saving...' : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default function FacultyPage() {
  const [faculty, setFaculty] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [search, setSearch] = useState('');
  const [filterDept, setFilterDept] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [selected, setSelected] = useState(null);
  const [editingFaculty, setEditingFaculty] = useState(null);

  const loadFaculty = useCallback(async () => {
    try {
      setLoading(true);
      setErrorMsg('');
      const [facRes, deptRes] = await Promise.all([facultyAPI.list(), departmentsAPI.list()]);
      const depts = Array.isArray(deptRes.data) ? deptRes.data : [];
      setDepartments(depts);
      const deptLookup = Object.fromEntries(depts.map(d => [d.id, d.code]));
      const rows = Array.isArray(facRes.data) ? facRes.data : [];
      setFaculty(rows.map(f => ({
        ...f,
        department: deptLookup[f.department_id] || 'N/A',
      })));
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load faculty records from PostgreSQL.');
      setFaculty([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadFaculty();
  }, [loadFaculty]);

  const filtered = faculty.filter(f =>
    (!search || `${f.first_name} ${f.last_name} ${f.faculty_id}`.toLowerCase().includes(search.toLowerCase())) &&
    (!filterDept || f.department === filterDept)
  );

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Faculty Management</h1>
          <p className="text-slate-500 text-sm mt-1">{filtered.length} PostgreSQL faculty records</p>
        </div>
        <button type="button" onClick={() => setShowAdd(true)}
          className="flex items-center gap-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white rounded-xl text-sm font-semibold shadow-lg shadow-blue-500/30 transition-all">
          + Add Faculty
        </button>
      </div>

      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 text-xs text-amber-800">
          ⚠️ {errorMsg}
        </div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: 'Total Faculty', value: faculty.length, icon: '👨‍🏫', color: 'bg-blue-500' },
          { label: 'Professors', value: faculty.filter(f => (f.designation || '').includes('Professor')).length, icon: '🎓', color: 'bg-purple-500' },
          { label: 'Departments Represented', value: [...new Set(faculty.map(f => f.department).filter(d => d !== 'N/A'))].length, icon: '🏛️', color: 'bg-emerald-500' },
        ].map(s => (
          <div key={s.label} className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700 flex items-center gap-3">
            <div className={`w-10 h-10 ${s.color} rounded-xl flex items-center justify-center text-lg text-white`}>{s.icon}</div>
            <div>
              <p className="text-xs text-slate-500">{s.label}</p>
              <p className="text-xl font-bold text-slate-800 dark:text-white">{s.value}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Filters */}
      <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700 flex flex-wrap gap-3">
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="🔍 Search faculty..."
          className="flex-1 min-w-[200px] px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-700 text-slate-800 dark:text-white text-sm outline-none" />
        <select value={filterDept} onChange={e => setFilterDept(e.target.value)}
          className="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-300 text-sm outline-none">
          <option value="">All Departments</option>
          {departments.map(d => <option key={d.id} value={d.code}>{d.code}</option>)}
        </select>
      </div>

      {/* Faculty Grid */}
      {loading ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">Loading faculty...</div>
      ) : filtered.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-400 bg-white dark:bg-slate-800 rounded-2xl border border-slate-100 dark:border-slate-700">No faculty members match the current filter.</div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map(f => (
            <div key={f.id} className="bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border border-slate-100 dark:border-slate-700 hover:shadow-md transition-all">
              <div className="flex items-start justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-purple-500 to-indigo-600 flex items-center justify-center text-white font-bold text-lg">
                    {(f.first_name?.[0] || 'F')}{(f.last_name?.[0] || '')}
                  </div>
                  <div>
                    <h3 className="font-bold text-slate-800 dark:text-white text-sm">{f.first_name} {f.last_name}</h3>
                    <p className="text-xs text-slate-500">{f.faculty_id}</p>
                  </div>
                </div>
                <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${DEPT_COLORS[f.department] || 'bg-slate-100 text-slate-600'}`}>{f.department}</span>
              </div>
              <div className="space-y-2 mb-4">
                <div className="flex items-center gap-2 text-xs text-slate-500"><span>🎓</span><span>{f.designation || 'Faculty'}</span></div>
                <div className="flex items-center gap-2 text-xs text-slate-500"><span>🔬</span><span className="truncate">{f.specialization || 'Not specified'}</span></div>
                <div className="flex items-center gap-2 text-xs text-slate-500"><span>📞</span><span>{f.phone || 'N/A'}</span></div>
              </div>
              <div className="flex gap-2 mt-3">
                <button type="button" onClick={() => setSelected(f)} className="flex-1 py-2 rounded-xl text-xs font-semibold bg-blue-50 dark:bg-blue-900/20 text-blue-600 dark:text-blue-400">View Profile</button>
                <button type="button" onClick={() => setEditingFaculty(f)} className="flex-1 py-2 rounded-xl text-xs font-semibold bg-slate-50 dark:bg-slate-700/50 text-slate-600 dark:text-slate-400">Edit</button>
              </div>
            </div>
          ))}
        </div>
      )}

      {showAdd && <AddFacultyModal departments={departments} onClose={() => setShowAdd(false)} onCreated={loadFaculty} />}
      {editingFaculty && <EditFacultyModal faculty={editingFaculty} departments={departments} onClose={() => setEditingFaculty(null)} onSaved={loadFaculty} />}

      {selected && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-6 w-full max-w-md shadow-2xl">
            <div className="flex items-center justify-between mb-5">
              <h3 className="font-bold text-slate-800 dark:text-white text-lg">Faculty Profile</h3>
              <button type="button" onClick={() => setSelected(null)} className="text-slate-400 hover:text-slate-600 text-xl">✕</button>
            </div>
            <div className="space-y-3">
              {[
                ['Name', `${selected.first_name} ${selected.last_name}`],
                ['Faculty ID', selected.faculty_id],
                ['Department', selected.department],
                ['Designation', selected.designation || 'Faculty'],
                ['Specialization', selected.specialization || 'N/A'],
                ['Phone', selected.phone || 'N/A'],
              ].map(([k, v]) => (
                <div key={k} className="flex items-center justify-between py-2 border-b border-slate-100 dark:border-slate-700 last:border-0">
                  <span className="text-sm text-slate-500">{k}</span>
                  <span className="text-sm font-medium text-slate-800 dark:text-white">{v}</span>
                </div>
              ))}
            </div>
            <div className="mt-4">
              <button type="button" onClick={() => setSelected(null)} className="w-full py-2 rounded-xl border border-slate-200 dark:border-slate-600 text-slate-600 text-sm">Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
