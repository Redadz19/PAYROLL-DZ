import { useEffect, useState } from "react";
import Employees from "./Employees.jsx";
import OrgStructure from "./OrgStructure.jsx";
import Career from "./Career.jsx";
import Payroll from "./Payroll.jsx";
import PayrollRules from "./PayrollRules.jsx";
import Attendance from "./Attendance.jsx";
import HRAlerts from "./HRAlerts.jsx";
import {
  Building2, Users, Wallet, CalendarDays, Clock3, FileText,
  ChartNoAxesCombined, Settings, Search, Bell, Plus, ArrowUpLeft,
  ShieldCheck, BriefcaseBusiness, GraduationCap, ClipboardList,
  Languages, LogOut, LockKeyhole, Eye, EyeOff, LoaderCircle
} from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const menu = [
  ["لوحة القيادة", ChartNoAxesCombined], ["الموظفون", Users],
  ["المسار المهني", BriefcaseBusiness], ["الأجور والرواتب", Wallet], ["إعدادات الأجور", Settings],
  ["الحضور والغياب", Clock3], ["العطل والرخص", CalendarDays],
  ["السلف والقروض", Wallet], ["الوثائق الإدارية", FileText],
  ["التقييم والتكوين", GraduationCap], ["التصريحات الاجتماعية", ClipboardList],
  ["التقارير والإحصائيات", ChartNoAxesCombined], ["تنبيهات الموارد البشرية", Bell], ["المؤسسات والهيكل التنظيمي", Settings]
];

async function apiRequest(path, token, options = {}) {
  const { responseType, ...requestOptions } = options;
  const response = await fetch(`${API_BASE}/api/v1${path}`, {
    ...requestOptions,
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers
    }
  });
  if (!response.ok) {
    let message = "تعذر تنفيذ الطلب.";
    try { message = (await response.json()).detail || message; } catch {}
    if (response.status === 401) throw new Error("انتهت الجلسة أو بيانات الدخول غير صحيحة. سجل الدخول مجدداً.");
    throw new Error(message);
  }
  if (response.status === 204) return null;
  if (responseType === "blob") return response.blob();
  return response.json();
}

function Login({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activeSection, setActiveSection] = useState("لوحة القيادة");

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = new URLSearchParams({ username, password });
      const response = await fetch(`${API_BASE}/api/v1/auth/token`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "تعذر تسجيل الدخول.");
      await onLogin(data.access_token);
    } catch (e) {
      setError(e.message || "تعذر الاتصال بالخادم.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="login-shell" dir="rtl">
    <div className="login-decoration"><div className="login-orbit orbit-one"/><div className="login-orbit orbit-two"/><div className="login-brand"><div className="brand-icon">PD</div><div><b>PAYROLL-DZ</b><small>منصة إدارة الموارد البشرية والأجور</small></div></div><div className="login-message"><span>إدارة أكثر وضوحاً.</span><h1>مواردك البشرية<br/>في مكان واحد.</h1><p>منصة موحدة لتنظيم ملفات الموظفين، متابعة المسار المهني، وإدارة عمليات الأجور.</p><div className="login-points"><span><ShieldCheck/> صلاحيات حسب الدور</span><span><LockKeyhole/> حماية بيانات الدخول</span></div></div><small className="login-foot">PAYROLL-DZ · الجزائر</small></div>
    <div className="login-form-wrap"><form className="login-card" onSubmit={submit}>
      <div className="login-mobile-brand"><div className="brand-icon">PD</div><b>PAYROLL-DZ</b></div>
      <div className="login-icon"><LockKeyhole/></div>
      <small className="eyebrow">فضاء العمل الآمن</small>
      <h2>تسجيل الدخول</h2>
      <p className="login-subtitle">أدخل بيانات حسابك للوصول إلى لوحة الإدارة.</p>
      <label className="field-label">اسم المستخدم</label>
      <div className="login-input"><Users/><input autoComplete="username" value={username} onChange={e=>setUsername(e.target.value)} placeholder="اسم المستخدم" required/></div>
      <label className="field-label">كلمة المرور</label>
      <div className="login-input"><LockKeyhole/><input autoComplete="current-password" type={showPassword?"text":"password"} value={password} onChange={e=>setPassword(e.target.value)} placeholder="كلمة المرور" required/><button type="button" aria-label="إظهار كلمة المرور" onClick={()=>setShowPassword(!showPassword)}>{showPassword?<EyeOff/>:<Eye/>}</button></div>
      {error && <div className="login-error" role="alert">{error}</div>}
      <button className="login-submit" disabled={busy}>{busy?<><LoaderCircle className="spin"/> جارٍ التحقق...</>:<>الدخول إلى النظام <ArrowUpLeft/></>}</button>
      <small className="login-note"><ShieldCheck/> الاتصال محمي. لا تشارك بيانات حسابك مع الآخرين.</small>
    </form></div>
  </div>;
}

function ModuleNotice({ title, description = "هذه الوحدة لم تُنفّذ بعد في النسخة الحالية." }) {
  return <div className="payroll-page" dir="rtl">
    <div className="page-heading"><div><small>حالة الوحدة</small><h1>{title}</h1><p>{description} لم نربطها بعمليات شكلية حتى لا تظهر بيانات أو أزرار لا تعمل.</p></div></div>
    <div className="payroll-panel"><div className="payroll-alert"><ShieldCheck size={16}/> الوحدة قيد التطوير، ولن تُسجّل أو تعدّل أي بيانات من هذه الشاشة.</div></div>
  </div>;
}

export default function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem("payroll_token") || "");
  const [profile, setProfile] = useState(null);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(Boolean(sessionStorage.getItem("payroll_token")));
  const [error, setError] = useState("");
  const [activeSection, setActiveSection] = useState("لوحة القيادة");

  async function establishSession(accessToken) {
    const me = await apiRequest("/auth/me", accessToken);
    sessionStorage.setItem("payroll_token", accessToken);
    setToken(accessToken);
    setProfile(me);
    const stats = await apiRequest("/dashboard/summary", accessToken);
    setSummary(stats);
    setError("");
  }

  useEffect(() => {
    if (!token) { setLoading(false); return; }
    let active = true;
    Promise.all([apiRequest("/auth/me", token), apiRequest("/dashboard/summary", token)])
      .then(([me, stats]) => { if (active) { setProfile(me); setSummary(stats); } })
      .catch(() => { sessionStorage.removeItem("payroll_token"); if (active) { setToken(""); setProfile(null); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  function logout() {
    sessionStorage.removeItem("payroll_token");
    setToken(""); setProfile(null); setSummary(null);
  }

  if (!token || !profile) {
    if (loading) return <div className="app-loading"><LoaderCircle className="spin"/> جارٍ تحميل مساحة العمل...</div>;
    return <Login onLogin={establishSession}/>;
  }

  const stats = [
    ["إجمالي الموظفين", String(summary?.employees_total ?? "—"), "ضمن المؤسسة الحالية", Users, "blue"],
    ["الموظفون النشطون", String(summary?.employees_active ?? "—"), "من إجمالي الموظفين", ShieldCheck, "green"],
    ["كتلة الأجور الشهرية", "—", "بعد إعداد دورة الأجور", Wallet, "violet"],
    ["الطلبات قيد المعالجة", "—", "تُفعّل مع وحدة العطل", CalendarDays, "orange"]
  ];

  return <div className="shell"><aside className="sidebar"><div className="brand"><div className="brand-icon">PD</div><div><b>PAYROLL-DZ</b><small>إدارة الموارد البشرية والأجور</small></div></div><div className="company"><Building2/><span><b>{profile.organization_id ? `المؤسسة رقم ${profile.organization_id}` : "الإدارة المركزية"}</b><small>فضاء العمل الحالي</small></span></div><label className="caption">القائمة الرئيسية</label><nav>{menu.map(([name,Icon])=><button className={activeSection===name?"active":""} key={name} type="button" onClick={()=>setActiveSection(name)}><Icon size={18}/>{name}</button>)}</nav><div className="security"><ShieldCheck/><span><b>جلسة محمية</b><small>الوصول حسب الصلاحيات</small></span></div><div className="sidebar-user"><div className="user-avatar">{profile.username?.slice(0,1)?.toUpperCase() || "U"}</div><span><b>{profile.username}</b><small>{profile.is_superuser?"مدير النظام":"مستخدم"}</small></span><button onClick={logout} title="تسجيل الخروج" aria-label="تسجيل الخروج"><LogOut/></button></div><small className="version">الإصدار التمهيدي 0.2</small></aside><main><header><div className="crumb">الرئيسية <i>/</i> <b>{activeSection}</b></div><div className="tools"><label><Search size={17}/><input placeholder="البحث العام غير متاح في هذه النسخة" disabled/></label><button type="button" title="تنبيهات الموارد البشرية" aria-label="تنبيهات الموارد البشرية" onClick={()=>setActiveSection("تنبيهات الموارد البشرية")}><Bell/></button><span className="language-indicator"><Languages/> العربية</span><div className="avatar">{profile.username?.slice(0,1)?.toUpperCase() || "U"}</div></div></header><section className="content">{activeSection==="الموظفون" ? <Employees token={token} profile={profile} apiRequest={apiRequest}/> : activeSection==="المسار المهني" ? <Career token={token} profile={profile} apiRequest={apiRequest}/> : activeSection==="الأجور والرواتب" ? <Payroll token={token} profile={profile} apiRequest={apiRequest} apiBase={API_BASE}/> : activeSection==="إعدادات الأجور" ? <PayrollRules token={token} profile={profile} apiRequest={apiRequest}/> : activeSection==="الحضور والغياب" ? <Attendance token={token} profile={profile} apiRequest={apiRequest}/> : activeSection==="تنبيهات الموارد البشرية" ? <HRAlerts token={token} apiRequest={apiRequest}/> : activeSection==="المؤسسات والهيكل التنظيمي" ? <OrgStructure token={token} profile={profile} apiRequest={apiRequest}/> : activeSection==="العطل والرخص" ? <Attendance token={token} profile={profile} apiRequest={apiRequest}/> : activeSection==="الوثائق الإدارية" ? <ModuleNotice title={activeSection} description="واجهات حفظ وتنزيل وأرشفة الوثائق متوفرة في الخادم، لكن شاشة إدارة الوثائق المستقلة لم تُربط بعد."/> : activeSection==="التصريحات الاجتماعية" ? <ModuleNotice title={activeSection} description="لم تُفعّل بعد واجهات إعداد وإنتاج التصريحات الاجتماعية والضريبية؛ لا تُعرض شاشة الأجور بدلًا منها."/> : ["السلف والقروض","التقييم والتكوين","التقارير والإحصائيات"].includes(activeSection) ? <ModuleNotice title={activeSection}/> : <><div className="welcome"><div><small>لوحة القيادة</small><h1>مرحباً بك في PAYROLL-DZ</h1><p>نظرة شاملة على وضعية الموارد البشرية في مؤسستك.</p></div><button className="add" onClick={()=>setActiveSection("الموظفون")}><Plus/> إضافة موظف</button></div>{error && <div className="dashboard-notice">{error}<button onClick={()=>setError("")}>×</button></div>}<div className="stats">{stats.map(([label,value,note,Icon,tone])=><article className="stat" key={label}><div className="stat-head">{label}<span className={tone}><Icon/></span></div><strong>{value}</strong><small>{note}</small></article>)}</div><div className="columns"><article className="panel"><div className="panel-title"><div><b>متابعة الأجور</b><small>حالة دورة الأجور الشهرية</small></div><button type="button" onClick={()=>setActiveSection("الأجور والرواتب")}>إدارة الأجور ←</button></div><div className="empty"><div><Wallet/></div><b>لم يتم إعداد دورة الأجور بعد</b><p>ستظهر هنا مؤشرات كتلة الأجور وصافي الرواتب بعد إدخال البيانات وإعداد القواعد القانونية المعتمدة.</p><button type="button" onClick={()=>setActiveSection("الأجور والرواتب")}>الانتقال إلى الأجور</button></div></article><article className="panel"><div className="panel-title"><div><b>الوصول السريع</b><small>المهام الأساسية</small></div></div>{[[Users,"ملفات الموظفين","البيانات الشخصية والمهنية","الموظفون"],[Clock3,"الحضور والغياب","متابعة الحضور والتأخرات","الحضور والغياب"],[FileText,"الوثائق الإدارية","الشهادات والقرارات","الوثائق الإدارية"],[ChartNoAxesCombined,"التقارير والإحصائيات","مؤشرات المؤسسة","التقارير والإحصائيات"]].map(([Icon,title,sub,target])=><button type="button" className="shortcut" key={title} onClick={()=>setActiveSection(target)}><span><Icon/></span><div><b>{title}</b><small>{sub}</small></div><ArrowUpLeft/></button>)}</article></div><article className="panel setup"><div className="panel-title"><div><b>خطوات الانطلاق</b><small>أكمل الإعدادات الأساسية لتشغيل النظام</small></div><label>0 من 4 مكتملة</label></div><div className="steps">{[["إعداد المؤسسة","بيانات المؤسسة والهيكل التنظيمي"],["إضافة أول موظف","إنشاء الملف الإداري والمهني"],["ضبط عناصر الأجر","تعريف المنح والاقتطاعات"],["تهيئة السنة المالية","تحديد الفترات الشهرية للأجور"]].map(([a,b],i)=><div className="step" key={a}><span>{i+1}</span><div><b>{a}</b><small>{b}</small></div><em>لم يبدأ</em></div>)}</div></article><footer>© 2026 PAYROLL-DZ <span>نظام إدارة الموارد البشرية والأجور · الجزائر</span></footer></>}</section></main></div>;
}
