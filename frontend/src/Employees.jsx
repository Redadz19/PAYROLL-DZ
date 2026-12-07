import { useEffect, useMemo, useState } from "react";
import { Users, Plus, Search, RefreshCw, Pencil, UserRoundX, X, Save, LoaderCircle, FolderOpen, Wallet, CalendarDays } from "lucide-react";
import EmployeeDocuments from "./EmployeeDocuments.jsx";

const blank = { organization_id: "", employee_code: "", first_name_ar: "", last_name_ar: "", first_name_fr: "", last_name_fr: "", national_id: "", email: "", phone: "", hire_date: "" };

export default function Employees({ token, profile, apiRequest }) {
  const [organizations, setOrganizations] = useState([]);
  const [organizationId, setOrganizationId] = useState(profile.organization_id ? String(profile.organization_id) : "");
  const [employees, setEmployees] = useState([]);
  const [search, setSearch] = useState("");
  const [form, setForm] = useState(blank);
  const [editing, setEditing] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedEmployee, setSelectedEmployee] = useState(null);
  const [salaryEmployee, setSalaryEmployee] = useState(null);
  const [salaryComponents, setSalaryComponents] = useState([]);
  const [salaryAssignments, setSalaryAssignments] = useState([]);
  const [salaryComponentId, setSalaryComponentId] = useState("");
  const [salaryAmount, setSalaryAmount] = useState("");
  const [salaryStart, setSalaryStart] = useState(new Date().toISOString().slice(0, 10));
  const [salaryNotes, setSalaryNotes] = useState("");
  const [salaryBusy, setSalaryBusy] = useState(false);
  const [showNewComponent, setShowNewComponent] = useState(false);
  const [newComponent, setNewComponent] = useState({ code: "SAL_BASE", name_ar: "الأجر الأساسي", kind: "earning", taxable_for_irg: true, subject_to_social_security: true });

  async function loadOrganizations() {
    const data = await apiRequest("/hr/organizations", token);
    setOrganizations(data);
    if (!organizationId && data.length) setOrganizationId(String(profile.organization_id || data[0].id));
  }

  async function loadEmployees(org = organizationId, term = search) {
    if (!org) { setEmployees([]); return; }
    const params = new URLSearchParams({ organization_id: org, limit: "500" });
    if (term.trim()) params.set("search", term.trim());
    const data = await apiRequest(`/hr/employees?${params.toString()}`, token);
    setEmployees(data);
  }

  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true); setError("");
      try {
        const orgs = await apiRequest("/hr/organizations", token);
        if (!alive) return;
        setOrganizations(orgs);
        const chosen = profile.organization_id ? String(profile.organization_id) : (orgs[0] ? String(orgs[0].id) : "");
        setOrganizationId(chosen);
        if (chosen) {
          const params = new URLSearchParams({ organization_id: chosen, limit: "500" });
          const rows = await apiRequest(`/hr/employees?${params.toString()}`, token);
          if (alive) setEmployees(rows);
        }
      } catch (e) { if (alive) setError(e.message); }
      finally { if (alive) setLoading(false); }
    })();
    return () => { alive = false; };
  }, [token, profile.organization_id]);

  useEffect(() => {
    if (!organizationId) return;
    const handle = setTimeout(() => loadEmployees(organizationId, search).catch(e => setError(e.message)), 250);
    return () => clearTimeout(handle);
  }, [search, organizationId]);

  const activeCount = useMemo(() => employees.filter(e => e.employment_status === "active").length, [employees]);
  const canWrite = profile.is_superuser || profile.permissions?.includes("hr:write");

  function startCreate() {
    setEditing(null);
    setForm({ ...blank, organization_id: organizationId });
    setError(""); setNotice(""); setShowForm(true);
  }

  function startEdit(employee) {
    setEditing(employee.id);
    setForm({
      organization_id: String(employee.organization_id),
      employee_code: employee.employee_code || "",
      first_name_ar: employee.first_name_ar || "",
      last_name_ar: employee.last_name_ar || "",
      first_name_fr: employee.first_name_fr || "",
      last_name_fr: employee.last_name_fr || "",
      national_id: employee.national_id || "",
      email: employee.email || "",
      phone: employee.phone || "",
      hire_date: employee.hire_date || ""
    });
    setError(""); setNotice(""); setShowForm(true);
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    const payload = { ...form, organization_id: Number(form.organization_id), hire_date: form.hire_date || null, first_name_fr: form.first_name_fr || null, last_name_fr: form.last_name_fr || null, national_id: form.national_id || null, email: form.email || null, phone: form.phone || null };
    try {
      if (editing) {
        delete payload.organization_id;
        await apiRequest(`/hr/employees/${editing}`, token, { method: "PATCH", body: JSON.stringify(payload) });
        setNotice("تم تحديث ملف الموظف.");
      } else {
        await apiRequest("/hr/employees", token, { method: "POST", body: JSON.stringify(payload) });
        setNotice("تمت إضافة الموظف بنجاح.");
      }
      setShowForm(false); setEditing(null);
      await loadEmployees(organizationId, search);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function openSalary(employee) {
    setSalaryEmployee(employee);
    setSalaryAssignments([]);
    setSalaryComponents([]);
    setSalaryAmount("");
    setSalaryNotes("");
    setSalaryStart(employee.hire_date || new Date().toISOString().slice(0, 10));
    setSalaryComponentId("");
    setShowNewComponent(false);
    setError(""); setNotice("");
    try {
      const [components, assignments] = await Promise.all([
        apiRequest(`/payroll/components?organization_id=${employee.organization_id}`, token),
        apiRequest(`/payroll/employees/${employee.id}/components`, token)
      ]);
      setSalaryComponents(components);
      setSalaryAssignments(assignments);
      if (components.length) setSalaryComponentId(String(components[0].id));
    } catch (e) { setError(e.message); }
  }

  async function createSalaryComponent(event) {
    event.preventDefault();
    if (!salaryEmployee) return;
    setSalaryBusy(true); setError("");
    try {
      const created = await apiRequest("/payroll/components", token, {
        method: "POST",
        body: JSON.stringify({
          organization_id: salaryEmployee.organization_id,
          ...newComponent,
          name_fr: null
        })
      });
      setSalaryComponents(rows => [...rows, created]);
      setSalaryComponentId(String(created.id));
      setShowNewComponent(false);
      setNotice("تم إنشاء عنصر الأجر. يمكنك الآن إسناده إلى الموظف.");
    } catch (e) { setError(e.message); }
    finally { setSalaryBusy(false); }
  }

  async function assignSalary(event) {
    event.preventDefault();
    if (!salaryEmployee || !salaryComponentId || !salaryAmount || Number(salaryAmount) < 0) return;
    setSalaryBusy(true); setError(""); setNotice("");
    try {
      const componentId = Number(salaryComponentId);
      const nextStart = new Date(`${salaryStart}T00:00:00Z`);
      nextStart.setUTCDate(nextStart.getUTCDate() - 1);
      const previousEnd = nextStart.toISOString().slice(0, 10);
      const assignmentsToClose = salaryAssignments.filter(item =>
        item.pay_component_id === componentId &&
        (!item.effective_to || item.effective_to >= salaryStart)
      );
      const closedIds = new Set();
      for (const previous of assignmentsToClose) {
        if (previous.effective_from > previousEnd) {
          throw new Error("تاريخ بداية الأجر الجديد يتعارض مع إسناد سابق. راجع تواريخ السريان أولاً.");
        }
        const closed = await apiRequest(`/payroll/employees/${salaryEmployee.id}/components/${previous.id}/close`, token, {
          method: "PATCH",
          body: JSON.stringify({ effective_to: previousEnd })
        });
        closedIds.add(closed.id);
        setSalaryAssignments(rows => rows.map(item => item.id === closed.id ? { ...item, effective_to: previousEnd } : item));
      }
      const created = await apiRequest(`/payroll/employees/${salaryEmployee.id}/components`, token, {
        method: "POST",
        body: JSON.stringify({
          pay_component_id: componentId,
          amount: Number(salaryAmount),
          effective_from: salaryStart,
          effective_to: null,
          notes: salaryNotes || null
        })
      });
      setSalaryAssignments(rows => [created, ...rows]);
      setSalaryAmount(""); setSalaryNotes("");
      setNotice(assignmentsToClose.length
        ? "تم تحديث الأجر مع حفظ نهاية سريان القيمة السابقة."
        : "تم إسناد عنصر الأجر إلى الموظف بنجاح.");
    } catch (e) { setError(e.message); }
    finally { setSalaryBusy(false); }
  }

  async function closeSalaryAssignment(assignment) {
    const endDate = window.prompt("أدخل آخر يوم يسري فيه هذا الأجر (YYYY-MM-DD):", new Date().toISOString().slice(0, 10));
    if (!endDate) return;
    setSalaryBusy(true); setError(""); setNotice("");
    try {
      const updated = await apiRequest(`/payroll/employees/${salaryEmployee.id}/components/${assignment.id}/close`, token, {
        method: "PATCH", body: JSON.stringify({ effective_to: endDate })
      });
      setSalaryAssignments(rows => rows.map(row => row.id === updated.id ? updated : row));
      setNotice("تم إنهاء سريان عنصر الأجر بالتاريخ المحدد.");
    } catch (e) { setError(e.message); }
    finally { setSalaryBusy(false); }
  }

  async function suspendEmployee(employee) {
    if (!window.confirm(`هل تريد تغيير حالة الموظف ${employee.first_name_ar} ${employee.last_name_ar} إلى موقوف؟`)) return;
    setError(""); setNotice("");
    try {
      await apiRequest(`/hr/employees/${employee.id}`, token, { method: "PATCH", body: JSON.stringify({ employment_status: "suspended" }) });
      setNotice("تم تحديث الحالة الوظيفية.");
      await loadEmployees(organizationId, search);
    } catch (e) { setError(e.message); }
  }

  return <div className="employees-page">
    <div className="page-heading"><div><small>إدارة الموارد البشرية</small><h1>ملفات الموظفين</h1><p>إنشاء الملفات الإدارية ومراجعة البيانات الوظيفية.</p></div>{canWrite && <button className="add" onClick={startCreate} disabled={!organizationId}><Plus/> إضافة موظف</button>}</div>
    <div className="employee-metrics"><div><Users/><span><b>{employees.length}</b><small>الموظفون المعروضون</small></span></div><div><span className="metric-dot"/><span><b>{activeCount}</b><small>موظفون نشطون</small></span></div><div><span className="metric-dot muted"/><span><b>{employees.length-activeCount}</b><small>حالات أخرى</small></span></div></div>
    <div className="employee-toolbar">
      {profile.is_superuser && <select value={organizationId} onChange={e=>setOrganizationId(e.target.value)}><option value="">اختر المؤسسة</option>{organizations.map(o=><option value={o.id} key={o.id}>{o.legal_name}</option>)}</select>}
      <label><Search/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="ابحث بالاسم أو رقم الموظف أو رقم التعريف..."/></label>
      <button onClick={()=>loadEmployees().catch(e=>setError(e.message))}><RefreshCw/></button>
    </div>
    {error && <div className="employee-alert">{error}<button onClick={()=>setError("")}><X/></button></div>}
    {notice && <div className="employee-success">{notice}<button onClick={()=>setNotice("")}><X/></button></div>}
    {showForm && <div className="employee-form-panel"><div className="form-panel-title"><div><b>{editing?"تعديل ملف الموظف":"إضافة موظف جديد"}</b><small>الحقول التي تحمل علامة * إلزامية</small></div><button onClick={()=>setShowForm(false)}><X/></button></div><form onSubmit={submit}>
      {!profile.organization_id && <label>المؤسسة *<select required value={form.organization_id} onChange={e=>setForm({...form,organization_id:e.target.value})}><option value="">اختر المؤسسة</option>{organizations.map(o=><option value={o.id} key={o.id}>{o.legal_name}</option>)}</select></label>}
      <label>رقم الموظف *<input required value={form.employee_code} onChange={e=>setForm({...form,employee_code:e.target.value})}/></label>
      <label>الاسم بالعربية *<input required value={form.first_name_ar} onChange={e=>setForm({...form,first_name_ar:e.target.value})}/></label>
      <label>اللقب بالعربية *<input required value={form.last_name_ar} onChange={e=>setForm({...form,last_name_ar:e.target.value})}/></label>
      <label>الاسم بالفرنسية<input value={form.first_name_fr} onChange={e=>setForm({...form,first_name_fr:e.target.value})}/></label>
      <label>اللقب بالفرنسية<input value={form.last_name_fr} onChange={e=>setForm({...form,last_name_fr:e.target.value})}/></label>
      <label>رقم التعريف الوطني<input value={form.national_id} onChange={e=>setForm({...form,national_id:e.target.value})}/></label>
      <label>تاريخ التوظيف<input type="date" value={form.hire_date} onChange={e=>setForm({...form,hire_date:e.target.value})}/></label>
      <label>البريد الإلكتروني<input type="email" value={form.email} onChange={e=>setForm({...form,email:e.target.value})}/></label>
      <label>رقم الهاتف<input value={form.phone} onChange={e=>setForm({...form,phone:e.target.value})}/></label>
      <div className="employee-form-actions"><button type="button" className="cancel" onClick={()=>setShowForm(false)}>إلغاء</button><button type="submit" className="add" disabled={busy}>{busy?<LoaderCircle className="spin"/>:<Save/>}{editing?" حفظ التعديلات":" حفظ الموظف"}</button></div>
    </form></div>}
    {salaryEmployee && <section className="employee-form-panel salary-panel">
      <div className="form-panel-title"><div><b>إدارة أجر الموظف: {salaryEmployee.first_name_ar} {salaryEmployee.last_name_ar}</b><small>إسناد الأجر الأساسي والمنح والاقتطاعات مع تحديد تاريخ سريان كل عنصر</small></div><button type="button" onClick={()=>setSalaryEmployee(null)}><X/></button></div>
      <form className="salary-assignment-form" onSubmit={assignSalary}>
        <label>عنصر الأجر
          <select required value={salaryComponentId} onChange={e=>setSalaryComponentId(e.target.value)}>
            <option value="">اختر عنصر الأجر</option>
            {salaryComponents.map(item=><option key={item.id} value={item.id}>{item.name_ar} · {item.code}</option>)}
          </select>
        </label>
        <label>المبلغ (دج)<input type="number" min="0" step="0.01" required value={salaryAmount} onChange={e=>setSalaryAmount(e.target.value)} placeholder="مثال: 45000"/></label>
        <label>تاريخ بداية السريان<input type="date" required value={salaryStart} onChange={e=>setSalaryStart(e.target.value)}/></label>
        <label>ملاحظات<input value={salaryNotes} onChange={e=>setSalaryNotes(e.target.value)} placeholder="مثال: الأجر حسب العقد"/></label>
        <p className="salary-guidance">عند تغيير مبلغ عنصر سبق إسناده، يُغلق الإسناد السابق تلقائياً في اليوم الذي يسبق تاريخ السريان الجديد.</p>
        <div className="salary-actions"><button className="add" type="submit" disabled={salaryBusy || !salaryComponents.length}><Plus/> إسناد العنصر</button><button type="button" className="secondary-action" onClick={()=>setShowNewComponent(v=>!v)}><Plus/> إنشاء عنصر أجر</button></div>
      </form>
      {showNewComponent && <form className="salary-new-component" onSubmit={createSalaryComponent}>
        <b>تعريف عنصر أجر جديد</b>
        <label>رمز العنصر<input required maxLength="50" value={newComponent.code} onChange={e=>setNewComponent({...newComponent,code:e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g,"_")})}/></label>
        <label>التسمية بالعربية<input required maxLength="180" value={newComponent.name_ar} onChange={e=>setNewComponent({...newComponent,name_ar:e.target.value})}/></label>
        <label>نوع العنصر<select value={newComponent.kind} onChange={e=>setNewComponent({...newComponent,kind:e.target.value,taxable_for_irg:e.target.value==="earning",subject_to_social_security:e.target.value==="earning"})}><option value="earning">استحقاق</option><option value="employee_deduction">اقتطاع من الموظف</option><option value="employer_charge">عبء على المستخدم</option></select></label>
        {newComponent.kind==="earning" && <div className="salary-flags"><label><input type="checkbox" checked={newComponent.taxable_for_irg} onChange={e=>setNewComponent({...newComponent,taxable_for_irg:e.target.checked})}/> خاضع لـ IRG</label><label><input type="checkbox" checked={newComponent.subject_to_social_security} onChange={e=>setNewComponent({...newComponent,subject_to_social_security:e.target.checked})}/> خاضع لـ CNAS</label></div>}
        <button className="add" type="submit" disabled={salaryBusy}>{salaryBusy?<LoaderCircle className="spin"/>:<Save/>} حفظ عنصر الأجر</button>
      </form>}
      <div className="salary-history"><h3><CalendarDays/> سجل عناصر الأجر</h3>
        {salaryAssignments.length===0 ? <p className="salary-empty">لم يتم إسناد أي عنصر أجر لهذا الموظف بعد. أنشئ عنصر «الأجر الأساسي» ثم أدخل المبلغ وتاريخ السريان.</p> :
          <div className="salary-table-wrap"><table className="employee-table"><thead><tr><th>العنصر</th><th>المبلغ</th><th>من تاريخ</th><th>إلى تاريخ</th><th>ملاحظات</th><th>الإجراء</th></tr></thead><tbody>{salaryAssignments.map(item=>{const component=salaryComponents.find(c=>c.id===item.pay_component_id);return <tr key={item.id}><td><b>{component?.name_ar||`عنصر #${item.pay_component_id}`}</b></td><td>{Number(item.amount).toLocaleString("fr-DZ")} دج</td><td>{item.effective_from}</td><td>{item.effective_to||"مستمر"}</td><td>{item.notes||"—"}</td><td>{canWrite && !item.effective_to && <button className="secondary-action" type="button" disabled={salaryBusy} onClick={()=>closeSalaryAssignment(item)}>إنهاء السريان</button>}</td></tr>})}</tbody></table></div>}
      </div>
    </section>}
    {selectedEmployee && <EmployeeDocuments employee={selectedEmployee} token={token} canWrite={canWrite} apiRequest={apiRequest} onClose={()=>setSelectedEmployee(null)} />}
    {!selectedEmployee && <div className="employee-table-wrap">{loading?<div className="table-empty"><LoaderCircle className="spin"/> جارٍ تحميل البيانات...</div>:!organizationId?<div className="table-empty">لا توجد مؤسسة مرتبطة بهذا الحساب.</div>:employees.length===0?<div className="table-empty"><Users/><b>لا توجد ملفات موظفين بعد</b><small>ابدأ بإضافة أول موظف إلى المؤسسة.</small></div>:<table className="employee-table"><thead><tr><th>رقم الموظف</th><th>الاسم واللقب</th><th>رقم التعريف الوطني</th><th>تاريخ التوظيف</th><th>الحالة</th><th>الملف الإداري</th><th>الإجراءات</th></tr></thead><tbody>{employees.map(e=><tr key={e.id}><td><b>{e.employee_code}</b></td><td><strong>{e.first_name_ar} {e.last_name_ar}</strong><small>{[e.first_name_fr,e.last_name_fr].filter(Boolean).join(" ")}</small></td><td>{e.national_id||"—"}</td><td>{e.hire_date||"—"}</td><td><span className={`status-pill ${e.employment_status}`}>{({active:"نشط",suspended:"موقوف",terminated:"منتهية الخدمة",retired:"متقاعد"})[e.employment_status]||e.employment_status}</span></td><td><button className="secondary-action" onClick={()=>setSelectedEmployee(e)}><FolderOpen size={15}/> فتح الملف</button></td><td><div className="row-actions">{canWrite && <button title="إدارة الأجر" onClick={()=>openSalary(e)}><Wallet/></button>}{canWrite && <button title="تعديل" onClick={()=>startEdit(e)}><Pencil/></button>}{canWrite && e.employment_status==="active"&&<button title="إيقاف" onClick={()=>suspendEmployee(e)}><UserRoundX/></button>}</div></td></tr>)}</tbody></table>}</div>}
  </div>;
}
