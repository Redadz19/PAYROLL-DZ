import { useCallback, useEffect, useState } from "react";
import { ArrowDownToLine, Archive, FileText, FolderOpen, LoaderCircle, Plus, RefreshCw, Upload, X } from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const types = [
  ["identity", "وثيقة الهوية"], ["birth", "شهادة الميلاد"], ["residence", "شهادة الإقامة"],
  ["diploma", "الشهادة أو المؤهل"], ["appointment", "قرار التعيين"], ["contract", "عقد العمل"],
  ["medical", "وثيقة طبية"], ["family", "وثيقة عائلية"], ["other", "أخرى"]
];
const emptyForm = { document_type: "identity", title: "", issue_date: "", expiry_date: "", notes: "", file: null };

export default function EmployeeDocuments({ employee, token, canWrite, apiRequest, onClose }) {
  const [documents, setDocuments] = useState([]);
  const [contracts, setContracts] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [activeTab, setActiveTab] = useState("documents");
  const [showContractForm, setShowContractForm] = useState(false);
  const [contractForm, setContractForm] = useState({ contract_type: "محدد المدة", contract_reference: "", start_date: "", end_date: "", weekly_hours: "40", contractual_base_salary: "", notes: "" });
  const [form, setForm] = useState(emptyForm);
  const [showForm, setShowForm] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { const [docs, ctrs, moves] = await Promise.all([apiRequest(`/hr/employees/${employee.id}/documents`, token), apiRequest(`/hr/employees/${employee.id}/contracts`, token), apiRequest(`/hr/employees/${employee.id}/assignments`, token)]); setDocuments(docs); setContracts(ctrs); setAssignments(moves); }
    catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }, [employee.id, token, apiRequest]);

  useEffect(() => { load(); }, [load]);

  async function saveContract(event) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    const payload = { employee_id: employee.id, contract_type: contractForm.contract_type, contract_reference: contractForm.contract_reference || null, start_date: contractForm.start_date, end_date: contractForm.end_date || null, weekly_hours: contractForm.weekly_hours ? Number(contractForm.weekly_hours) : null, contractual_base_salary: contractForm.contractual_base_salary ? Number(contractForm.contractual_base_salary) : null, status: "active", notes: contractForm.notes || null };
    try { await apiRequest(`/hr/employees/${employee.id}/contracts`, token, { method: "POST", body: JSON.stringify(payload) }); setNotice("تم تسجيل عقد العمل."); setShowContractForm(false); setContractForm({ contract_type: "محدد المدة", contract_reference: "", start_date: "", end_date: "", weekly_hours: "40", contractual_base_salary: "", notes: "" }); await load(); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  async function upload(event) {
    event.preventDefault();
    if (!form.file) { setError("اختر ملفاً قبل الرفع."); return; }
    const body = new FormData();
    for (const key of ["document_type", "title", "issue_date", "expiry_date", "notes"]) {
      if (form[key]) body.append(key, form[key]);
    }
    body.append("file", form.file);
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`/hr/employees/${employee.id}/documents`, token, { method: "POST", body });
      setNotice("تم رفع الوثيقة وحفظها في الملف الإداري.");
      setForm(emptyForm); setShowForm(false); await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function download(doc) {
    setError("");
    try {
      const response = await fetch(`${API_BASE}/api/v1/hr/employees/documents/${doc.id}/download`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!response.ok) {
        let message = "تعذر تنزيل الوثيقة.";
        try { message = (await response.json()).detail || message; } catch {}
        throw new Error(message);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = doc.original_filename;
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      URL.revokeObjectURL(url);
    } catch (e) { setError(e.message); }
  }

  async function archive(doc) {
    if (!window.confirm(`أرشفة الوثيقة «${doc.title}»؟`)) return;
    setError(""); setNotice("");
    try {
      await apiRequest(`/hr/employees/documents/${doc.id}`, token, { method: "DELETE" });
      setNotice("تمت أرشفة الوثيقة."); await load();
    } catch (e) { setError(e.message); }
  }

  const formatSize = n => n < 1024 * 1024 ? `${Math.ceil(n / 1024)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`;
  const typeName = value => types.find(([key]) => key === value)?.[1] || value;

  return <section className="employee-documents">
    <div className="employee-documents-head">
      <div><small>الملف الإداري للموظف</small><h2>{employee.first_name_ar} {employee.last_name_ar}</h2><p>رقم الموظف: {employee.employee_code} · الوثائق الإدارية</p></div>
      <div className="employee-documents-actions">{canWrite && <button className="add" onClick={()=>setShowForm(v=>!v)}><Plus/> إضافة وثيقة</button>}<button className="secondary-action" onClick={onClose}><X/> إغلاق الملف</button></div>
    </div>
    {error && <div className="employee-alert" role="alert">{error}<button onClick={()=>setError("")}><X/></button></div>}
    {notice && <div className="employee-success" role="status">{notice}<button onClick={()=>setNotice("")}><X/></button></div>}
    {showForm && canWrite && <form className="document-upload-form" onSubmit={upload}>
      <div className="document-form-title"><b><Upload size={17}/> رفع وثيقة جديدة</b><small>PDF أو PNG أو JPG · الحد الأقصى 10 MB</small></div>
      <label>نوع الوثيقة<select value={form.document_type} onChange={e=>setForm({...form,document_type:e.target.value})}>{types.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
      <label>عنوان الوثيقة<input required minLength="2" maxLength="180" value={form.title} onChange={e=>setForm({...form,title:e.target.value})} placeholder="مثال: قرار التعيين"/></label>
      <label>تاريخ الإصدار<input type="date" value={form.issue_date} onChange={e=>setForm({...form,issue_date:e.target.value})}/></label>
      <label>تاريخ الانتهاء<input type="date" min={form.issue_date || undefined} value={form.expiry_date} onChange={e=>setForm({...form,expiry_date:e.target.value})}/></label>
      <label className="document-file">الملف المرفق<input required type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" onChange={e=>setForm({...form,file:e.target.files?.[0] || null})}/></label>
      <label className="document-notes">ملاحظات<textarea maxLength="1000" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})}/></label>
      <div className="document-form-actions"><button type="button" className="secondary-action" onClick={()=>setShowForm(false)}>إلغاء</button><button className="add" disabled={busy}>{busy?<LoaderCircle className="spin"/>:<Upload/>} رفع الوثيقة</button></div>
    </form>}
    <div className="employee-file-tabs" role="tablist" aria-label="أقسام الملف الإداري">
      <button className={activeTab==="documents"?"active":""} onClick={()=>setActiveTab("documents")}>الوثائق ({documents.length})</button>
      <button className={activeTab==="contracts"?"active":""} onClick={()=>setActiveTab("contracts")}>العقود ({contracts.length})</button>
      <button className={activeTab==="career"?"active":""} onClick={()=>setActiveTab("career")}>السجل المهني ({assignments.length})</button>
    </div>
    {activeTab==="documents" && <>
      <div className="document-list-head"><div><FileText/><span><b>الوثائق المحفوظة</b><small>{documents.length} وثيقة نشطة</small></span></div><button className="secondary-action" onClick={load}><RefreshCw size={15}/> تحديث</button></div>
      {loading ? <div className="documents-empty"><LoaderCircle className="spin"/> جارٍ تحميل الوثائق...</div> : documents.length === 0 ? <div className="documents-empty"><FolderOpen/><b>لا توجد وثائق محفوظة</b><small>يمكن إضافة قرارات التعيين والشهادات والعقود وغيرها.</small></div> :
        <div className="documents-table-wrap"><table className="documents-table"><thead><tr><th>الوثيقة</th><th>النوع</th><th>الإصدار</th><th>الانتهاء</th><th>الحجم</th><th>الإجراءات</th></tr></thead><tbody>{documents.map(doc=><tr key={doc.id}><td><b>{doc.title}</b><small>{doc.original_filename}</small></td><td>{typeName(doc.document_type)}</td><td>{doc.issue_date || "—"}</td><td>{doc.expiry_date || "—"}</td><td>{formatSize(doc.size_bytes)}</td><td><div className="row-actions"><button title="تنزيل الوثيقة" onClick={()=>download(doc)}><ArrowDownToLine/></button>{canWrite && <button title="أرشفة الوثيقة" onClick={()=>archive(doc)}><Archive/></button>}</div></td></tr>)}</tbody></table></div>}
    </>}
    {activeTab==="contracts" && <>
      <div className="document-list-head"><div><FileText/><span><b>عقود العمل</b><small>{contracts.length} عقد مسجل</small></span></div>{canWrite && <button className="add" onClick={()=>setShowContractForm(v=>!v)}><Plus/> تسجيل عقد</button>}</div>
      {showContractForm && canWrite && <form className="document-upload-form" onSubmit={saveContract}>
        <label>نوع العقد<select value={contractForm.contract_type} onChange={e=>setContractForm({...contractForm,contract_type:e.target.value})}><option>محدد المدة</option><option>غير محدد المدة</option><option>دوام جزئي</option><option>تدريب</option><option>آخر</option></select></label>
        <label>مرجع العقد<input value={contractForm.contract_reference} onChange={e=>setContractForm({...contractForm,contract_reference:e.target.value})}/></label>
        <label>تاريخ البداية *<input required type="date" value={contractForm.start_date} onChange={e=>setContractForm({...contractForm,start_date:e.target.value})}/></label>
        <label>تاريخ النهاية<input type="date" min={contractForm.start_date || undefined} value={contractForm.end_date} onChange={e=>setContractForm({...contractForm,end_date:e.target.value})}/></label>
        <label>الساعات الأسبوعية<input type="number" min="1" max="168" step="0.5" value={contractForm.weekly_hours} onChange={e=>setContractForm({...contractForm,weekly_hours:e.target.value})}/></label>
        <label>الأجر الأساسي التعاقدي (دج)<input type="number" min="0" step="0.01" value={contractForm.contractual_base_salary} onChange={e=>setContractForm({...contractForm,contractual_base_salary:e.target.value})}/></label>
        <label className="document-notes">ملاحظات<textarea value={contractForm.notes} onChange={e=>setContractForm({...contractForm,notes:e.target.value})}/></label>
        <div className="document-form-actions"><button type="button" className="secondary-action" onClick={()=>setShowContractForm(false)}>إلغاء</button><button className="add" disabled={busy}>{busy?<LoaderCircle className="spin"/>:<Plus/>} حفظ العقد</button></div>
      </form>}
      {loading ? <div className="documents-empty"><LoaderCircle className="spin"/> جارٍ تحميل العقود...</div> : contracts.length===0 ? <div className="documents-empty"><FolderOpen/><b>لا توجد عقود مسجلة</b></div> : <div className="documents-table-wrap"><table className="documents-table"><thead><tr><th>نوع العقد</th><th>المرجع</th><th>البداية</th><th>النهاية</th><th>الأجر التعاقدي</th><th>الحالة</th></tr></thead><tbody>{contracts.map(x=><tr key={x.id}><td><b>{x.contract_type}</b></td><td>{x.contract_reference||"—"}</td><td>{x.start_date}</td><td>{x.end_date||"مفتوح"}</td><td>{x.contractual_base_salary==null?"—":Number(x.contractual_base_salary).toLocaleString("fr-DZ")+" دج"}</td><td>{x.status==="active"?"نشط":x.status}</td></tr>)}</tbody></table></div>}
    </>}
    {activeTab==="career" && <>
      <div className="document-list-head"><div><FolderOpen/><span><b>الحركات المهنية</b><small>{assignments.length} حركة مسجلة</small></span></div></div>
      {loading ? <div className="documents-empty"><LoaderCircle className="spin"/> جارٍ تحميل السجل...</div> : assignments.length===0 ? <div className="documents-empty"><b>لا توجد حركات مهنية مسجلة</b><small>يمكن تسجيل التعيينات والتحويلات من قسم المسار المهني.</small></div> : <div className="documents-table-wrap"><table className="documents-table"><thead><tr><th>تاريخ السريان</th><th>تاريخ النهاية</th><th>مرجع / سبب الحركة</th></tr></thead><tbody>{assignments.map(x=><tr key={x.id}><td>{x.effective_from}</td><td>{x.effective_to||"مستمر"}</td><td>{x.reason||"تغيير مهني"}</td></tr>)}</tbody></table></div>}
    </>}
  </section>;
  </section>;
}
