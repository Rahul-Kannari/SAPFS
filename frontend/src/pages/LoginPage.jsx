import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuthStore } from '../store/authStore';
import { authAPI } from '../services/api';
import toast from 'react-hot-toast';

const roles = [
  { id: 'admin', label: 'Administrator', icon: '🛡️', color: 'from-purple-600 to-purple-800', desc: 'Full system access' },
  { id: 'faculty', label: 'Faculty', icon: '👨‍🏫', color: 'from-blue-600 to-blue-800', desc: 'Course management' },
  { id: 'student', label: 'Student', icon: '🎓', color: 'from-emerald-600 to-emerald-800', desc: 'Performance tracking' },
];

export default function LoginPage() {
  const navigate = useNavigate();
  const login = useAuthStore((s) => s.login);
  const [selectedRole, setSelectedRole] = useState('admin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const handleRoleSelect = (role) => {
    setSelectedRole(role);
    setErrorMsg(null);
  };

  const executeLogin = async (targetEmail, targetPassword, targetRole) => {
    setLoading(true);
    setErrorMsg(null);
    const em = targetEmail !== undefined ? targetEmail : email;
    const pw = targetPassword !== undefined ? targetPassword : password;
    const rl = targetRole || selectedRole;

    try {
      const res = await authAPI.login({ email: em, password: pw });
      const { access_token, refresh_token, role: serverRole, user_id, student_profile } = res.data;
      if (!access_token || !user_id) {
        throw new Error('Authentication server returned an incomplete token payload.');
      }
      const finalRole = serverRole || rl;
      const activeProfile = student_profile || null;

      login({ email: em, role: finalRole, id: user_id, ...(activeProfile || {}) }, access_token, refresh_token, activeProfile);
      toast.success(`Welcome back, ${activeProfile?.full_name || finalRole}!`);
      navigate('/dashboard');
    } catch (err) {
      const detail = err?.response?.data?.detail;
      const msg = typeof detail === 'string'
        ? detail
        : Array.isArray(detail) && detail[0]?.msg
          ? detail[0].msg
          : (err?.message || 'Invalid credentials or authentication service unavailable.');
      setErrorMsg(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = (e) => {
    if (e) e.preventDefault();
    executeLogin();
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-blue-950 to-slate-900 flex items-center justify-center p-4">
      {/* Background decoration */}
      <div className="absolute inset-0 overflow-hidden pointer-events-none">
        {[...Array(20)].map((_, i) => (
          <div key={i} className="absolute w-2 h-2 rounded-full bg-blue-400/20 animate-pulse"
            style={{ left: `${(i * 19 + 7) % 100}%`, top: `${(i * 29 + 11) % 100}%`, animationDelay: `${i*0.3}s` }} />
        ))}
      </div>

      <div className="w-full max-w-5xl grid md:grid-cols-2 gap-0 rounded-3xl overflow-hidden shadow-2xl relative">
        {/* Left Panel */}
        <div className="bg-gradient-to-br from-blue-900 via-blue-800 to-indigo-900 p-10 flex flex-col justify-between text-white">
          <div>
            <div className="flex items-center gap-3 mb-8">
              <div className="w-12 h-12 rounded-2xl bg-white/20 flex items-center justify-center text-2xl">🎓</div>
              <div>
                <h1 className="text-xl font-bold leading-tight">SAPFS</h1>
                <p className="text-blue-300 text-xs">Academic Forecasting System</p>
              </div>
            </div>
            <h2 className="text-3xl font-bold mb-4 leading-tight">Smart Academic<br />Performance<br />Forecasting</h2>
            <p className="text-blue-200 text-sm mb-8">AI-powered academic forecasting using a 5-model Hybrid Stacking Ensemble with SHAP explainability &amp; conformal prediction intervals</p>
            
            <div className="space-y-4">
              {[
                { icon: '🤖', text: '5-Model Stacking + BiLSTM-Attention' },
                { icon: '📊', text: 'SHAP Explainable AI' },
                { icon: '⚡', text: 'Real-time Risk Detection' },
                { icon: '💡', text: 'Personalized Recommendations' },
              ].map((f, i) => (
                <div key={i} className="flex items-center gap-3 text-sm">
                  <span>{f.icon}</span>
                  <span className="text-blue-100">{f.text}</span>
                </div>
              ))}
            </div>
          </div>
          
          <div className="text-xs text-blue-300 mt-8">
            Final Year Project • Computer Science Engineering<br />
            Batch 2021-2025
          </div>
        </div>

        {/* Right Panel */}
        <div className="bg-white dark:bg-slate-900 p-10 flex flex-col justify-center">
          <h3 className="text-2xl font-bold text-slate-800 dark:text-white mb-2">Welcome Back</h3>
          <p className="text-slate-500 text-sm mb-8">Select your role and sign in</p>

          {/* Role selector */}
          <div className="grid grid-cols-3 gap-2 mb-6">
            {roles.map((r) => (
              <button key={r.id} type="button" onClick={() => handleRoleSelect(r.id)}
                className={`p-3 rounded-xl border-2 text-center transition-all text-xs ${
                  selectedRole === r.id
                    ? 'border-blue-500 bg-blue-50 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300'
                    : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-400 hover:border-slate-300'
                }`}>
                <div className="text-xl mb-1">{r.icon}</div>
                <div className="font-semibold">{r.label}</div>
                <div className="text-xs opacity-70">{r.desc}</div>
              </button>
            ))}
          </div>

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label htmlFor="login-email" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Email</label>
              <input id="login-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="Enter institutional email"
                className="w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-800 dark:text-white focus:ring-2 focus:ring-blue-500 outline-none text-sm" />
            </div>
            <div>
              <label htmlFor="login-password" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Password</label>
              <div className="relative">
                <input id="login-password" type={showPassword ? 'text' : 'password'} value={password} onChange={(e) => setPassword(e.target.value)} required placeholder="Enter your password"
                  className="w-full px-4 py-3 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-800 dark:text-white focus:ring-2 focus:ring-blue-500 outline-none text-sm pr-12" />
                <button type="button" aria-label="Toggle password visibility" onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
                  {showPassword ? '🙈' : '👁️'}
                </button>
              </div>
            </div>
            {errorMsg && (
              <div id="login-error-alert" role="alert" className="p-3 rounded-xl bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 text-xs text-red-700 dark:text-red-300 font-semibold">
                {errorMsg}
              </div>
            )}
            <button type="submit" disabled={loading}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 text-white font-semibold text-sm transition-all shadow-lg shadow-blue-500/30 disabled:opacity-60 disabled:cursor-not-allowed">
              {loading ? '⏳ Signing in...' : `Sign In as ${roles.find(r => r.id === selectedRole)?.label}`}
            </button>
          </form>

          <p className="mt-6 text-xs text-center text-slate-500 dark:text-slate-400">
            Authenticated institutional access via JWT Bearer tokens. Contact administrator for account provisioning.
          </p>
        </div>
      </div>
    </div>
  );
}
