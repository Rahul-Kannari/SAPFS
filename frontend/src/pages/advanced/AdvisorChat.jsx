import React, { useState, useRef, useEffect } from 'react';
import toast from 'react-hot-toast';
import api, { studentsAPI } from '../../services/api';
import { useAuthStore } from '../../store/authStore';

const STUDENT_QUESTIONS = [
  "How can I improve my GPA next semester?",
  "Which subjects should I focus on?",
  "Why is my performance decreasing?",
  "How do I clear my backlogs?",
  "What study plan should I follow?",
  "How to improve my attendance?",
  "Am I eligible for placements?",
  "What skills should I develop?",
];

const FACULTY_QUESTIONS = [
  "Which students in my class are at risk?",
  "How can I help Vikram improve his attendance?",
  "What is this student's performance trend?",
  "Generate a counseling summary for this student",
  "What intervention should I recommend?",
  "How does this student compare to class average?",
  "What are the common risk factors in my class?",
  "Suggest a study plan for this struggling student",
];

const getWelcomeMsg = (student, isFaculty) => {
  if (!student) {
    return "Hello! No student record is currently loaded from PostgreSQL. Select a student once records are available.";
  }
  if (isFaculty) {
    return `Hello! 👨‍🏫 I'm your AI Student Counseling Assistant.\n\nCurrently viewing: ${student.name} (CGPA: ${student.cgpa ?? 'N/A'}, Attendance: ${student.attendance ?? 'N/A'}%, Risk: ${String(student.risk || 'medium').toUpperCase()})\n\nAsk about their performance, intervention strategies, or counseling plans.`;
  }
  return `Hello ${student.name}! I'm your AI Academic Advisor powered by SAPFS. Your current CGPA is ${student.cgpa ?? 'N/A'} (Semester ${student.semester ?? 'N/A'}). How can I help you today?`;
};

const RULE_RESPONSES = {};
const getRuleResponse = () => "Please rely on live backend advisor responses from /api/v2/agents/advisor/chat.";

const Message = ({ msg }) => (
  <div className={`flex gap-3 ${msg.role === 'user' ? 'flex-row-reverse' : ''}`}>
    <div className={`w-8 h-8 rounded-xl flex items-center justify-center text-sm flex-shrink-0 ${msg.role === 'user' ? 'bg-blue-600' : 'bg-gradient-to-br from-purple-500 to-indigo-600'} text-white`}>
      {msg.role === 'user' ? '👤' : '🎓'}
    </div>
    <div className={`max-w-[75%] rounded-2xl px-4 py-3 text-sm ${msg.role === 'user' ? 'bg-blue-600 text-white rounded-tr-none' : 'bg-white dark:bg-slate-800 border border-slate-100 dark:border-slate-700 text-slate-700 dark:text-slate-300 rounded-tl-none shadow-sm'}`}>
      {msg.content.split('\n').map((line, i) => (
        <p key={i} className={`${line.startsWith('•') ? 'ml-2' : ''} ${i > 0 ? 'mt-1' : ''} leading-relaxed`}>{line}</p>
      ))}
      <p className={`text-xs mt-2 ${msg.role === 'user' ? 'text-blue-200' : 'text-slate-400'}`}>{msg.time}</p>
    </div>
  </div>
);

export default function AdvisorChat() {
  const { user, role, studentProfile } = useAuthStore();
  const isFaculty = role === 'faculty';
  const isStudent = role === 'student';

  const currentStudent = isStudent && studentProfile ? {
    id: studentProfile.id,
    name: studentProfile.full_name || `${studentProfile.first_name || ''} ${studentProfile.last_name || ''}`.trim() || user?.email || 'Student',
    cgpa: studentProfile.cgpa != null ? parseFloat(studentProfile.cgpa) : null,
    risk: studentProfile.risk_level || 'medium',
    semester: studentProfile.current_semester ?? null,
    attendance: studentProfile.attendance_pct != null ? parseFloat(studentProfile.attendance_pct) : null,
  } : null;

  const suggestedQuestions = isFaculty ? FACULTY_QUESTIONS : STUDENT_QUESTIONS;

  const [liveStudents, setLiveStudents] = useState(currentStudent ? [currentStudent] : []);
  const [selectedStudent, setSelectedStudent] = useState(currentStudent);
  const [messages, setMessages] = useState([
    { id: 1, role: 'assistant', content: getWelcomeMsg(currentStudent, isFaculty), time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    if (isStudent && currentStudent?.id) return;
    studentsAPI.list({ page_size: isStudent ? 5 : 200 }).then(res => {
      const raw = res.data?.items || res.data || [];
      if (Array.isArray(raw) && raw.length > 0) {
        const mapped = raw.slice(0, 50).map(s => ({
          id: s.id,
          name: `${s.first_name || ''} ${s.last_name || ''}`.trim() || s.student_id,
          cgpa: s.cgpa != null ? parseFloat(s.cgpa) : null,
          risk: s.risk_level || 'medium',
          semester: s.current_semester || 1,
          attendance: s.attendance_pct != null ? parseFloat(s.attendance_pct) : null,
        }));
        setLiveStudents(mapped);
        setSelectedStudent(mapped[0]);
        setMessages([{ id: Date.now(), role: 'assistant',
          content: getWelcomeMsg(mapped[0], isFaculty),
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) }]);
      }
    }).catch(() => {
      toast.error('Unable to load student list from backend.');
    });
  }, [isStudent, isFaculty]);

  const displayStudents = liveStudents;

  const scrollToBottom = () => messagesEndRef.current?.scrollIntoView({ behavior:'smooth' });
  useEffect(() => { scrollToBottom(); }, [messages]);

  const handleSend = async (query = input) => {
    if (!query.trim() || loading) return;
    const userMsg = { id: Date.now(), role:'user', content: query, time: new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const res = await api.post('/agents/advisor/chat', {
        student_id: selectedStudent?.id || '', query, history: messages.slice(-6)
      });
      const data = res.data;
      setMessages(prev => [...prev, {
        id: Date.now()+1, role:'assistant',
        content: data.response || getRuleResponse(query, isFaculty),
        time: new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}),
        suggested: data.suggested_questions || []
      }]);
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Advisor service unavailable — please try again.');
      setMessages(prev => [...prev, {
        id: Date.now()+1, role:'assistant',
        content: `Unable to fetch live advisor response from backend (${err?.response?.data?.detail || 'network/server error'}).`,
        time: new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}),
        suggested: suggestedQuestions.slice(0, 3)
      }]);
    } finally { setLoading(false); }
  };

  const riskColors = { low:'text-emerald-600 bg-emerald-100', medium:'text-amber-600 bg-amber-100', high:'text-red-600 bg-red-100' };

  return (
    <div className="h-full flex flex-col gap-4 animate-fade-in" style={{minHeight:'600px'}}>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-white">
            {isFaculty ? 'Student Counseling Assistant' : 'AI Academic Advisor'}
          </h1>
          <p className="text-slate-500 text-sm mt-1">
            {isFaculty ? 'AI-powered mentee counseling — select a student and get intervention recommendations' : 'Powered by Agent 8 — Conversational AI Mentor with LLM support'}
          </p>
        </div>
        {isStudent ? (
          <div className="px-4 py-2 rounded-xl bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800">
            <p className="text-xs text-blue-600 dark:text-blue-400 font-semibold">🎓 {selectedStudent?.name || 'Student'}</p>
            <p className="text-xs text-blue-500">CGPA: {selectedStudent?.cgpa ?? 'N/A'} • Sem {selectedStudent?.semester ?? 'N/A'}</p>
          </div>
        ) : (
          <select value={selectedStudent?.id || ''} onChange={e => {
            const s = displayStudents.find(d => d.id === e.target.value);
            if (!s) return;
            setSelectedStudent(s);
            setMessages([{ id: Date.now(), role: 'assistant',
              content: getWelcomeMsg(s, isFaculty),
              time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) }]);
          }} className="px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-700 text-slate-700 dark:text-slate-300 text-sm focus:ring-2 focus:ring-blue-500 outline-none">
            {displayStudents.length === 0 ? <option value="">No students available</option> : displayStudents.map(s => <option key={s.id} value={s.id}>{isFaculty ? '🎓 ' : ''}{s.name} (CGPA: {s.cgpa ?? 'N/A'})</option>)}
          </select>
        )}
      </div>

      <div className="grid lg:grid-cols-4 gap-4 flex-1">
        {/* Sidebar */}
        <div className="space-y-4">
          {/* Student Card */}
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700">
            <div className="flex items-center gap-3 mb-3">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center text-white font-bold">
                {(selectedStudent?.name || 'S').split(' ').map(n => n[0]).join('')}
              </div>
              <div>
                <p className="font-bold text-slate-800 dark:text-white text-sm">{selectedStudent?.name || 'No student loaded'}</p>
                <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${riskColors[selectedStudent?.risk || 'medium'] || 'text-slate-600 bg-slate-100'}`}>{String(selectedStudent?.risk || 'N/A').toUpperCase()}</span>
              </div>
            </div>
            {[['CGPA', selectedStudent?.cgpa ?? 'N/A'], ['Semester', selectedStudent?.semester ? `Sem ${selectedStudent.semester}` : 'N/A'], ['Attendance', selectedStudent?.attendance != null ? `${selectedStudent.attendance}%` : 'N/A']].map(([k, v]) => (
              <div key={k} className="flex justify-between py-1.5 border-b border-slate-50 dark:border-slate-700 last:border-0">
                <span className="text-xs text-slate-500">{k}</span>
                <span className="text-xs font-bold text-slate-700 dark:text-slate-300">{v}</span>
              </div>
            ))}
          </div>

          {/* Suggested Questions */}
          <div className="bg-white dark:bg-slate-800 rounded-2xl p-4 shadow-sm border border-slate-100 dark:border-slate-700">
            <p className="text-xs font-bold text-slate-600 dark:text-slate-400 uppercase mb-3">
              {isFaculty ? 'Counseling Prompts' : 'Quick Questions'}
            </p>
            <div className="space-y-2">
              {suggestedQuestions.map((q, i) => (
                <button key={i} onClick={() => handleSend(q)}
                  className="w-full text-left text-xs p-2.5 rounded-xl bg-slate-50 dark:bg-slate-700/50 text-slate-600 dark:text-slate-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 hover:text-blue-700 dark:hover:text-blue-400 transition-colors">
                  {q}
                </button>
              ))}
            </div>
          </div>

          {/* Provider badge */}
          <div className="bg-gradient-to-r from-purple-50 to-indigo-50 dark:from-purple-900/20 dark:to-indigo-900/20 rounded-2xl p-4 border border-purple-100 dark:border-purple-800">
            <p className="text-xs font-bold text-purple-700 dark:text-purple-300 mb-1">{isFaculty ? '💬 Counseling Mode' : '🤖 AI Provider'}</p>
            <p className="text-xs text-purple-600 dark:text-purple-400">{isFaculty ? 'AI-assisted student counseling active. Ask about risk analysis, intervention plans, or generate counseling summaries.' : 'Rule-based engine active. Connect Gemini or OpenAI API key in settings for advanced responses.'}</p>
          </div>
        </div>

        {/* Chat Window */}
        <div className="lg:col-span-3 bg-white dark:bg-slate-800 rounded-2xl shadow-sm border border-slate-100 dark:border-slate-700 flex flex-col">
          {/* Chat header */}
          <div className="flex items-center gap-3 p-4 border-b border-slate-100 dark:border-slate-700">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-purple-500 to-indigo-600 flex items-center justify-center text-white text-lg">🎓</div>
            <div>
              <p className="font-bold text-slate-800 dark:text-white text-sm">SAPFS Academic Advisor</p>
              <div className="flex items-center gap-1.5">
                <span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse"/>
                <span className="text-xs text-emerald-600">Online — Agent 8 Active</span>
              </div>
            </div>
            <div className="ml-auto">
              <button onClick={() => setMessages([messages[0]])} className="text-xs text-slate-400 hover:text-slate-600 px-3 py-1.5 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-700">Clear</button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4" style={{minHeight:'350px',maxHeight:'400px'}}>
            {messages.map(msg => <Message key={msg.id} msg={msg}/>)}
            {loading && (
              <div className="flex gap-3">
                <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-purple-500 to-indigo-600 flex items-center justify-center text-sm text-white">🎓</div>
                <div className="bg-white dark:bg-slate-800 border border-slate-100 dark:border-slate-700 rounded-2xl rounded-tl-none px-4 py-3 shadow-sm">
                  <div className="flex gap-1.5">
                    {[0,1,2].map(i => <span key={i} className="w-2 h-2 bg-slate-300 rounded-full animate-bounce" style={{animationDelay:`${i*0.15}s`}}/>)}
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef}/>
          </div>

          {/* Input */}
          <div className="p-4 border-t border-slate-100 dark:border-slate-700">
            <div className="flex gap-3">
              <input value={input} onChange={e => setInput(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && !e.shiftKey && handleSend()}
                placeholder={isFaculty ? 'Ask about this student\'s performance, risk factors, or intervention strategies...' : 'Ask your academic advisor anything...'}
                className="flex-1 px-4 py-3 rounded-xl border border-slate-200 dark:border-slate-600 bg-slate-50 dark:bg-slate-700 text-slate-800 dark:text-white text-sm focus:ring-2 focus:ring-blue-500 outline-none"/>
              <button onClick={() => handleSend()} disabled={loading || !input.trim()}
                className="px-5 py-3 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-semibold transition-colors">
                Send →
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
