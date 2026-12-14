import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { useAuthStore } from './store/authStore';
import { notificationsAPI } from './services/api';
import Layout from './components/shared/Layout';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import StudentsPage from './pages/StudentsPage';
import FacultyPage from './pages/FacultyPage';
import CoursesPage from './pages/CoursesPage';
import AttendancePage from './pages/AttendancePage';
import AssignmentsPage from './pages/AssignmentsPage';
import AcademicRecordsPage from './pages/AcademicRecordsPage';
import PredictionsPage from './pages/PredictionsPage';
import AnalyticsPage from './pages/AnalyticsPage';
import ReportsPage from './pages/ReportsPage';
import RiskAnalytics from './pages/advanced/RiskAnalytics';
import RecommendationPage from './pages/advanced/RecommendationPage';
import AIAgentsDashboard from './pages/advanced/AIAgentsDashboard';
import AdvisorChat from './pages/advanced/AdvisorChat';
import EvaluationDashboard from './pages/advanced/EvaluationDashboard';

const NotificationsPage = () => {
  const [notifications, setNotifications] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [errorMsg, setErrorMsg] = React.useState('');

  const loadNotifications = React.useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await notificationsAPI.list();
      const rows = Array.isArray(res.data) ? res.data : [];
      setNotifications(rows);
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Unable to load notifications from backend.');
      setNotifications([]);
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const unreadCount = notifications.filter(n => !n.is_read).length;

  const markAsRead = async (id) => {
    try {
      await notificationsAPI.markRead(id);
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: true } : n));
    } catch {
      setErrorMsg('Failed to mark notification as read.');
    }
  };

  const markAllAsRead = async () => {
    try {
      await notificationsAPI.markAllRead();
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
    } catch {
      setErrorMsg('Failed to mark all notifications as read.');
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Notifications</h1>
          <p className="text-slate-500 text-sm mt-1">
            {loading ? 'Loading notifications...' : unreadCount > 0 ? `${unreadCount} unread notification${unreadCount > 1 ? 's' : ''}` : 'All caught up! No unread notifications.'}
          </p>
        </div>
        {unreadCount > 0 && (
          <button onClick={markAllAsRead} className="text-sm text-blue-600 hover:text-blue-800 hover:underline font-medium transition-colors px-3 py-1.5 rounded-lg hover:bg-blue-50 dark:hover:bg-blue-900/20">
            ✓ Mark all as read
          </button>
        )}
      </div>
      {errorMsg && (
        <div role="alert" className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 text-sm text-amber-800 dark:text-amber-300">
          {errorMsg}
        </div>
      )}
      {!loading && notifications.length === 0 ? (
        <div className="bg-white dark:bg-slate-800 rounded-2xl p-8 text-center border border-slate-100 dark:border-slate-700 text-slate-500 text-sm">
          No notifications recorded in database yet.
        </div>
      ) : (
        <div className="space-y-3">
          {notifications.map((n) => (
            <div key={n.id} className={`bg-white dark:bg-slate-800 rounded-2xl p-5 shadow-sm border-l-4 border-r border-t border-b transition-all hover:shadow-md ${
              n.notification_type === 'risk_alert' ? 'border-l-purple-500' : n.notification_type === 'attendance_alert' ? 'border-l-amber-500' : 'border-l-blue-500'
            } border-slate-100 dark:border-r-slate-700 dark:border-t-slate-700 dark:border-b-slate-700 ${!n.is_read ? 'bg-blue-50/30 dark:bg-blue-900/10' : ''}`}>
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-1.5">
                    <h4 className="font-semibold text-slate-800 dark:text-white text-sm">{n.title}</h4>
                    {!n.is_read && <span className="w-2 h-2 bg-blue-500 rounded-full flex-shrink-0 animate-pulse"/>}
                  </div>
                  <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">{n.message}</p>
                </div>
                <div className="text-right flex-shrink-0">
                  <p className="text-xs text-slate-400">{n.created_at ? new Date(n.created_at).toLocaleString() : ''}</p>
                  {!n.is_read ? (
                    <button onClick={() => markAsRead(n.id)} className="text-xs text-blue-600 hover:text-blue-800 hover:underline mt-1 transition-colors font-medium">
                      Mark read
                    </button>
                  ) : (
                    <span className="text-xs text-emerald-500 mt-1 inline-block">✓ Read</span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

function ProtectedRoute({ children, allowedRoles }) {
  const { isAuthenticated, role } = useAuthStore();
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }
  if (allowedRoles && !allowedRoles.includes(role)) {
    return <Navigate to="/dashboard" replace />;
  }
  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <Toaster position="top-right" toastOptions={{
        style: { borderRadius:'12px', background:'#fff', color:'#1e293b', boxShadow:'0 10px 40px rgba(0,0,0,0.12)' },
        duration: 4000,
      }}/>
      <Routes>
        <Route path="/login" element={<LoginPage/>}/>
        <Route path="/*" element={
          <ProtectedRoute>
            <Layout>
              <Routes>
                <Route path="/dashboard" element={<DashboardPage/>}/>
                <Route path="/students" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><StudentsPage/></ProtectedRoute>}/>
                <Route path="/faculty" element={<ProtectedRoute allowedRoles={['admin']}><FacultyPage/></ProtectedRoute>}/>
                <Route path="/courses" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><CoursesPage/></ProtectedRoute>}/>
                <Route path="/attendance" element={<AttendancePage/>}/>
                <Route path="/my-attendance" element={<AttendancePage/>}/>
                <Route path="/assignments" element={<AssignmentsPage/>}/>
                <Route path="/my-assignments" element={<AssignmentsPage/>}/>
                <Route path="/academic-records" element={<AcademicRecordsPage/>}/>
                <Route path="/predictions" element={<PredictionsPage/>}/>
                <Route path="/analytics" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><AnalyticsPage/></ProtectedRoute>}/>
                <Route path="/my-performance" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><AnalyticsPage/></ProtectedRoute>}/>
                <Route path="/reports" element={<ReportsPage/>}/>
                <Route path="/notifications" element={<NotificationsPage/>}/>
                <Route path="/risk-analytics" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><RiskAnalytics/></ProtectedRoute>}/>
                <Route path="/recommendations" element={<RecommendationPage/>}/>
                <Route path="/ai-agents" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><AIAgentsDashboard/></ProtectedRoute>}/>
                <Route path="/advisor-chat" element={<AdvisorChat/>}/>
                <Route path="/evaluation" element={<ProtectedRoute allowedRoles={['admin', 'faculty']}><EvaluationDashboard/></ProtectedRoute>}/>
                <Route path="/" element={<Navigate to="/dashboard" replace/>}/>
              </Routes>
            </Layout>
          </ProtectedRoute>
        }/>
      </Routes>
    </BrowserRouter>
  );
}
