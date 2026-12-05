import { useEffect, useState } from "react";
import { BriefcaseBusiness, Plus, RefreshCw, LoaderCircle, AlertCircle, CheckCircle2 } from "lucide-react";

const emptyForm = { department_id: "", position_id: "", effective_from: "", effective_to: "", reason: "" };

export default function Career({ token, profile, apiRequest }) {
  const [organizations, setOrganizations] = useState([]);
  const [organizationId, setOrganizationId] = useState(profile.organization_id ? String(profile.organization_id) : "");
  const [employees, setEmployees] = useState([]);
  const [employeeId, setEmployeeId] = useState("");
  const [departments, setDepartments] = useState([]);
  const [positions, setPositions] = useState([]);
  const [history, setHistory] = useState([]);
  const [form, setForm] = useState(emptyForm);
  const [showForm, setShowForm] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const canWrite = profile.is_superuser || profile.permissions?.includes("hr:write");

  useEffect(() => {
    let active = true;
    apiRequest("/hr/organizations", token).then(rows => {
      if (!active) return;
      setOrganizations(rows);
      if (!organizationId && rows.length) setOrganizationId(String(profile.organization_id || rows[0].id));
    }).catch(e => setError(e.message));
    return () => { active = false; };
  }, [token]);

  useEffect(() => {
    if (!organizationId) { setEmployees([]); setDepartments([]); setPositions([]); setEmployeeId(""); return; }
    let active = true;
    const params = new URLSearchParams({ organization_id: organizationId, limit: "500" });
    Promise.all([
      apiRequest(`/hr/employees?${params}`, token),
      apiRequest(`/hr/departments?organization_id=${organizationId}`, token),
      apiRequest(`/hr/positions?organization_id=${organizationId}`, token)
    ]).then(([e, d, p]) => {
      if (!active) return;
      setEmployees(e); setDepartments(d.filter(x => x.is_active)); setPositions(p.filter(x => x.is_active));
      setEmployeeId(current => e.some(x => String(x.id) === current) ? current : (e[0] ? String(e[0].id) : ""));
    }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [organizationId, token]);

  async function loadHistory(id = employeeId) {
    if (!id) { setHistory([]); return; }
    setLoading(true); setError("");
    try { setHistory(await apiRequest(`/hr/employees/${id}/assignments`, token)); }
    catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }

  useEffect(() => { loadHistory(employeeId); }, [employeeId, token]);

  async function saveAssignment(event) {
    event.preventDefault();
    setSaving(true); setError(""); setNotice("");
    const payload = {
      department_id: form.department_id ? Number(form.department_id) : null,
      position_id: form.position_id ? Number(form.position_id) : null,
      effective_from: form.effective_from,
      effective_to: form.effective_to || null,
      reason: form.reason.trim() || null
    };
    try {
      await apiRequest(`/hr/employees/${employeeId}/assignments`, token, { method: "POST", body: JSON.stringify(payload) });
      setNotice("تم تسجيل الحركة المهنية بنجاح.");
      setShowForm(false); setForm(emptyForm);
      await loadHistory(employeeId);
    } catch (e) { setError(e.message); }
    finally { setSaving(false); }
  }

  const selectedEmployee = employees.find(e => String(e.id) === employeeId);
  const departmentName = id => departments.find(x => x.id === id)?.name_ar || (id ? `قسم رقم ${id}` : "غير محدد");
  const positionName = id => positions.find(x => x.id === id)?.title_ar || (id ? `منصب رقم ${id}` : "غير محدد");

  return <div className="career-page" dir="rtl">
    <div className="page-heading"><div><small>إدارة الموارد البشرية</small><h1>المسار المهني</h1><p>متابعة التعيينات والتحويلات والتغييرات المهنية حسب تاريخ سريانها.</p></div>{canWrite && <button className="add" disabled={!employeeId} onClick={() => { setForm(emptyForm); setShowForm(true); }}><Plus/> تسجيل حركة مهنية</button>}</div>
    <div className="career-filters">
      {profile.is_superuser && <label>المؤسسة<select value={organizationId} onChange={e => setOrganizationId(e.target.value)}><option value="">اختر المؤسسة</option>{organizations.map(o => <option key={o.id} value={o.id}>{o.legal_name}</option>)}</select></label>}
      <label>الموظف<select value={employeeId} onChange={e => setEmployeeId(e.target.value)}><option value="">اختر الموظف</option>{employees.map(e => <option key={e.id} value={e.id}>{e.employee_code} — {e.first_name_ar} {e.last_name_ar}</option>)}</select></label>
      <button className="refresh-career" onClick={() => loadHistory()} disabled={!employeeId || loading}><RefreshCw size={17}/></button>
    </div>
    {error && <div className="career-alert"><AlertCircle size={17}/>{error}</div>}
    {notice && <div className="career-notice"><CheckCircle2 size={17}/>{notice}</div>}
    {showForm && <form className="career-form" onSubmit={saveAssignment}>
      <div className="career-form-head"><b>تسجيل حركة مهنية جديدة</b><small>تُحفظ الحركة في السجل التاريخي ولا تستبدل السجلات السابقة.</small></div>
      <label>القسم الجديد<select value={form.department_id} onChange={e => setForm({...form, department_id:e.target.value})}><option value="">بدون تغيير / غير محدد</option>{departments.map(d=><option key={d.id} value={d.id}>{d.code} — {d.name_ar}</option>)}</select></label>
      <label>المنصب الجديد<select value={form.position_id} onChange={e => setForm({...form, position_id:e.target.value})}><option value="">بدون تغيير / غير محدد</option>{positions.map(p=><option key={p.id} value={p.id}>{p.code} — {p.title_ar}</option>)}</select></label>
      <label>تاريخ السريان *<input type="date" required value={form.effective_from} onChange={e=>setForm({...form,effective_from:e.target.value})}/></label>
      <label>تاريخ الانتهاء (اختياري)<input type="date" min={form.effective_from || undefined} value={form.effective_to} onChange={e=>setForm({...form,effective_to:e.target.value})}/></label>
      <label className="career-reason">سبب الحركة / مرجع القرار<input maxLength={250} value={form.reason} onChange={e=>setForm({...form,reason:e.target.value})} placeholder="مثال: قرار تحويل رقم ..."/></label>
      <div className="career-actions"><button type="button" className="cancel" onClick={()=>setShowForm(false)}>إلغاء</button><button className="add" disabled={saving || !employeeId}>{saving?<LoaderCircle className="spin"/>:<Plus/>} حفظ الحركة</button></div>
    </form>}
    <section className="career-card">
      <div className="career-card-head"><div><BriefcaseBusiness/><span><b>{selectedEmployee ? `${selectedEmployee.first_name_ar} ${selectedEmployee.last_name_ar}` : "سجل المسار المهني"}</b><small>{selectedEmployee ? `رقم الموظف: ${selectedEmployee.employee_code}` : "اختر موظفاً لعرض حركاته المهنية"}</small></span></div><span className="career-count">{history.length} حركة</span></div>
      {!employeeId ? <div className="career-empty">اختر الموظف لعرض سجله المهني.</div> : loading ? <div className="career-empty"><LoaderCircle className="spin"/> جارٍ تحميل السجل...</div> : history.length === 0 ? <div className="career-empty">لا توجد حركات مهنية مسجلة لهذا الموظف.</div> :
        <div className="career-timeline">{history.map(item=><article className="career-event" key={item.id}><span className="career-dot"/><div className="career-event-main"><div className="career-event-top"><b>{item.reason || "تعيين / تغيير مهني"}</b><time>{item.effective_from}</time></div><div className="career-event-details"><span>القسم: {departmentName(item.department_id)}</span><span>المنصب: {positionName(item.position_id)}</span>{item.effective_to && <span>إلى: {item.effective_to}</span>}</div></div></article>)}</div>}
    </section>
  </div>;
}
