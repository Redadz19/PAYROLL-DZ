import { useEffect, useState } from "react";
import { Settings2, Plus, RefreshCw, ShieldCheck, FileText, CheckCircle2, AlertTriangle, Pencil, X, Save, Trash2 } from "lucide-react";

const now = new Date();
const today = `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,"0")}-${String(now.getDate()).padStart(2,"0")}`;
const blank = {
  organization_id: "", code: "DZ-GENERAL", version: "1.0", name_ar: "القواعد العامة للأجور",
  effective_from: today, effective_to: "", enable_social_security: true, enable_income_tax: true,
  employee_social_rate: "", employer_social_rate: "", social_security_ceiling: "",
  tax_brackets: '[]',
  deduct_employee_social_from_tax_base: true, taxable_base_deduction: "0",
  tax_relief_percent: "0", tax_relief_cap: "",
  proration_method: "none", weekly_rest_days: "4,5",
  source_title: "", issuing_authority: "", legal_reference: "", publication_date: "",
  source_effective_date: today, source_url: "", source_notes: "", verification_note: ""
};

export default function PayrollRules({ token, profile, apiRequest }) {
  const [rules, setRules] = useState([]);
  const [organizations, setOrganizations] = useState([]);
  const [form, setForm] = useState({...blank, organization_id: profile.organization_id ? String(profile.organization_id) : ""});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editingId, setEditingId] = useState(null);
  const [extraLegalSources, setExtraLegalSources] = useState([]);
  const canWrite = profile.is_superuser || profile.permissions?.includes("hr:write");

  function set(key, value) { setForm(old => ({...old, [key]: value})); }

  async function load() {
    setError("");
    try {
      const orgs = await apiRequest("/hr/organizations", token);
      setOrganizations(orgs);
      const org = form.organization_id || (profile.organization_id ? String(profile.organization_id) : (orgs[0] ? String(orgs[0].id) : ""));
      if (org && !form.organization_id) set("organization_id", org);
      const rows = await apiRequest(`/payroll/rules?organization_id=${org || ""}&include_drafts=true`, token);
      setRules(rows);
    } catch (e) { setError(e.message); }
  }

  useEffect(() => { load(); }, [token]);

  function resetForm(organizationId = profile.organization_id ? String(profile.organization_id) : "") {
    setEditingId(null);
    setExtraLegalSources([]);
    setForm({...blank, organization_id: organizationId});
  }

  function editDraft(rule) {
    const config = rule.calculation_config || {};
    const sources = rule.legal_sources || [];
    const source = sources[0] || {};
    setExtraLegalSources(sources.slice(1));
    setEditingId(rule.id);
    setForm({
      ...blank,
      organization_id: rule.organization_id ? String(rule.organization_id) : "",
      code: rule.code, version: rule.version, name_ar: rule.name_ar,
      effective_from: rule.effective_from, effective_to: rule.effective_to || "",
      enable_social_security: config.enable_social_security !== false,
      enable_income_tax: config.enable_income_tax !== false,
      employee_social_rate: config.employee_social_rate ?? "",
      employer_social_rate: config.employer_social_rate ?? "",
      social_security_ceiling: config.social_security_ceiling ?? "",
      tax_brackets: JSON.stringify(config.tax_brackets || [], null, 2),
      deduct_employee_social_from_tax_base: config.deduct_employee_social_from_tax_base !== false,
      taxable_base_deduction: config.taxable_base_deduction ?? "0",
      tax_relief_percent: config.tax_relief_percent ?? "0",
      tax_relief_cap: config.tax_relief_cap ?? "",
      proration_method: config.proration_method || "none",
      weekly_rest_days: (config.weekly_rest_days || []).join(","),
      source_title: source.title || "", issuing_authority: source.issuing_authority || "",
      legal_reference: source.legal_reference || "", publication_date: source.publication_date || "",
      source_effective_date: source.effective_date || rule.effective_from,
      source_url: source.url || "", source_notes: source.notes || "", verification_note: rule.verification_note || ""
    });
    setError(""); setNotice(`تعديل مسودة المجموعة #${rule.id}. لا يمكن تعديل الإصدارات المعتمدة.`);
  }

  async function createDraft(event) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const config = {
        enable_social_security: form.enable_social_security,
        enable_income_tax: form.enable_income_tax,
        deduct_employee_social_from_tax_base: form.deduct_employee_social_from_tax_base,
        proration_method: form.proration_method,
        weekly_rest_days: form.weekly_rest_days.split(",").map(x=>x.trim()).filter(Boolean).map(Number)
      };
      if (form.enable_social_security) {
        config.employee_social_rate = Number(form.employee_social_rate);
        config.employer_social_rate = Number(form.employer_social_rate);
        if (form.social_security_ceiling !== "") config.social_security_ceiling = Number(form.social_security_ceiling);
      }
      if (form.enable_income_tax) {
        config.tax_brackets = JSON.parse(form.tax_brackets);
        if (!Array.isArray(config.tax_brackets) || !config.tax_brackets.length) throw new Error("أدخل شريحة ضريبية واحدة على الأقل.");
        for (const bracket of config.tax_brackets) {
          const lower = Number(bracket.lower), rate = Number(bracket.rate_percent);
          const upper = bracket.upper === null ? null : Number(bracket.upper);
          if (!Number.isFinite(lower) || lower < 0 || !Number.isFinite(rate) || rate < 0 || rate > 100 ||
              (upper !== null && (!Number.isFinite(upper) || upper <= lower))) {
            throw new Error("تحقق من حدود شرائح IRG ونسبها؛ يجب أن تكون النسبة بين 0 و100.");
          }
        }
        config.taxable_base_deduction = Number(form.taxable_base_deduction || 0);
        config.tax_relief_percent = Number(form.tax_relief_percent || 0);
        if (form.tax_relief_cap !== "") config.tax_relief_cap = Number(form.tax_relief_cap);
      }
      const payload = {
        organization_id: form.organization_id ? Number(form.organization_id) : null,
        code: form.code.trim(), version: form.version.trim(), name_ar: form.name_ar.trim(),
        effective_from: form.effective_from, effective_to: form.effective_to || null,
        currency: "DZD", calculation_config: config,
        legal_sources: [{
          title: form.source_title.trim(), issuing_authority: form.issuing_authority.trim(),
          legal_reference: form.legal_reference.trim(), publication_date: form.publication_date || null,
          effective_date: form.source_effective_date, url: form.source_url.trim() || null,
          notes: form.source_notes.trim() || null
        }, ...extraLegalSources]
      };
      const saved = editingId
        ? await apiRequest(`/payroll/rules/${editingId}`, token, {method:"PATCH", body:JSON.stringify(payload)})
        : await apiRequest("/payroll/rules", token, {method:"POST", body:JSON.stringify(payload)});
      setNotice(editingId ? `تم تحديث المسودة رقم ${saved.id}.` : `تم إنشاء المسودة رقم ${saved.id}. راجع القيم والمراجع قبل اعتمادها.`);
      resetForm(saved.organization_id ? String(saved.organization_id) : "");
      await load();
    } catch (e) { setError(e.message || "تحقق من القيم المدخلة، ومن صيغة شرائح IRG."); }
    finally { setBusy(false); }
  }

  async function approve(rule) {
    const note = window.prompt("اكتب ملاحظة المراجعة القانونية والحسابية (10 أحرف على الأقل):");
    if (!note || note.trim().length < 10) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`/payroll/rules/${rule.id}/validate`, token, {method:"POST", body:JSON.stringify({verification_note:note.trim()})});
      setNotice("تم اعتماد مجموعة القواعد.");
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }


  async function deleteRule(rule) {
    const usedWarning = "إذا كانت المجموعة مرتبطة بتشغيل رواتب فلن يسمح النظام بحذفها.";
    if (!window.confirm(`حذف مجموعة القواعد «${rule.name_ar}» الإصدار ${rule.version}؟\\n${usedWarning}\\nلا يمكن التراجع عن الحذف.`)) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`/payroll/rules/${rule.id}`, token, {method:"DELETE"});
      if (editingId === rule.id) resetForm();
      setNotice(`تم حذف مجموعة القواعد غير المستخدمة ${rule.code} · ${rule.version}.`);
      await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  return <div className="payroll-page" dir="rtl">
    <div className="page-heading">
      <div><small>إعدادات محرك الأجور</small><h1>مجموعات القواعد</h1><p>إنشاء إصدارات مؤرخة لقواعد CNAS وIRG ومراجعتها واعتمادها.</p></div>
      <button className="secondary-action" onClick={load} disabled={busy}><RefreshCw size={16}/> تحديث</button>
    </div>
    {error && <div className="payroll-alert error">{error}</div>}
    {notice && <div className="payroll-alert success">{notice}</div>}
    <section className="payroll-panel">
      <div className="payroll-panel-head"><div><Settings2/><span><b>{editingId ? `تعديل مسودة المجموعة #${editingId}` : "إنشاء مجموعة قواعد جديدة"}</b><small>تُحفظ أولاً كمسودة ولا تدخل في الحساب قبل الاعتماد.</small></span></div>{editingId && <button type="button" className="secondary-action" onClick={resetForm}><X size={14}/> إلغاء التعديل</button>}</div>
      {!canWrite && <div className="payroll-alert">ليس لديك صلاحية إنشاء مجموعات القواعد.</div>}
      {canWrite && <form onSubmit={createDraft}>
        <div className="payroll-controls">
          {profile.is_superuser && <label>المؤسسة<select value={form.organization_id} disabled={Boolean(editingId)} onChange={e=>set("organization_id",e.target.value)}><option value="">قواعد عامة</option>{organizations.map(o=><option key={o.id} value={o.id}>{o.legal_name}</option>)}</select></label>}
          <label>رمز المجموعة<input required minLength="2" maxLength="60" value={form.code} onChange={e=>set("code",e.target.value)}/></label>
          <label>اسم المجموعة<input required value={form.name_ar} onChange={e=>set("name_ar",e.target.value)}/></label>
          <label>الإصدار<input required value={form.version} onChange={e=>set("version",e.target.value)}/></label>
          <label>بداية السريان<input type="date" required value={form.effective_from} onChange={e=>set("effective_from",e.target.value)}/></label>
          <label>نهاية السريان<input type="date" value={form.effective_to} onChange={e=>set("effective_to",e.target.value)}/></label>
        </div>
        <div className="payroll-panel-head"><div><ShieldCheck/><span><b>الضمان الاجتماعي والضريبة</b><small>أدخل القيم من النصوص الرسمية المعمول بها؛ لا تضع المنصة نسباً افتراضية.</small></span></div></div>
        <div className="payroll-controls">
          <label className="module-switch"><input type="checkbox" checked={form.enable_social_security} onChange={e=>set("enable_social_security",e.target.checked)}/><span><b>تفعيل CNAS</b><small>احتساب اشتراكات العامل والمستخدم</small></span></label>
          <label className="module-switch"><input type="checkbox" checked={form.enable_income_tax} onChange={e=>set("enable_income_tax",e.target.checked)}/><span><b>تفعيل IRG</b><small>احتساب الضريبة على الدخل الإجمالي</small></span></label>
        </div>
        {form.enable_social_security && <div className="payroll-controls">
          <label>نسبة العامل (%)<input type="number" min="0" max="100" step="0.0001" required value={form.employee_social_rate} onChange={e=>set("employee_social_rate",e.target.value)}/></label>
          <label>نسبة المستخدم (%)<input type="number" min="0" max="100" step="0.0001" required value={form.employer_social_rate} onChange={e=>set("employer_social_rate",e.target.value)}/></label>
          <label>سقف وعاء الاشتراك (دج)<input type="number" min="0" step="0.01" value={form.social_security_ceiling} onChange={e=>set("social_security_ceiling",e.target.value)} placeholder="اختياري"/></label>
        </div>}
        {form.enable_income_tax && <div className="payroll-controls">
          <label style={{minWidth:"100%"}}>شرائح IRG بصيغة JSON<textarea required rows={6} value={form.tax_brackets} onChange={e=>set("tax_brackets",e.target.value)} spellCheck="false"/></label>
          <label>خصم من الوعاء الضريبي (دج)<input type="number" min="0" step="0.01" value={form.taxable_base_deduction} onChange={e=>set("taxable_base_deduction",e.target.value)}/></label>
          <label>نسبة التخفيض (%)<input type="number" min="0" max="100" step="0.0001" value={form.tax_relief_percent} onChange={e=>set("tax_relief_percent",e.target.value)}/></label>
          <label>سقف التخفيض (دج)<input type="number" min="0" step="0.01" value={form.tax_relief_cap} onChange={e=>set("tax_relief_cap",e.target.value)} placeholder="اختياري"/></label>
          <label className="module-switch"><input type="checkbox" checked={form.deduct_employee_social_from_tax_base} onChange={e=>set("deduct_employee_social_from_tax_base",e.target.checked)}/><span><b>خصم حصة العامل من الوعاء الضريبي</b></span></label>
        </div>}
        <div className="payroll-panel-head"><div><FileText/><span><b>التناسب الزمني والغياب</b><small>إعدادات تؤثر في الراتب حسب أيام العمل والغياب.</small></span></div></div>
        <div className="payroll-controls">
          <label>طريقة التناسب<select value={form.proration_method} onChange={e=>set("proration_method",e.target.value)}><option value="none">بدون تناسب</option><option value="calendar_days">الأيام التقويمية</option><option value="fixed_30">شهر ثابت 30 يوماً</option><option value="scheduled_workdays">أيام العمل المجدولة</option></select></label>
          <label>أيام الراحة الأسبوعية (0=الإثنين، 6=الأحد)<input value={form.weekly_rest_days} onChange={e=>set("weekly_rest_days",e.target.value)} placeholder="4,5"/></label>
        </div>
        <div className="payroll-panel-head"><div><FileText/><span><b>المرجع القانوني</b><small>إلزامي لاعتماد المجموعة، ويجب أن يطابق القاعدة وتاريخ سريانها.</small></span></div></div>
        <div className="payroll-controls">
          <label>عنوان النص القانوني<input required minLength="3" value={form.source_title} onChange={e=>set("source_title",e.target.value)}/></label>
          <label>الجهة المصدرة<input required minLength="2" value={form.issuing_authority} onChange={e=>set("issuing_authority",e.target.value)}/></label>
          <label>رقم / مرجع النص<input required minLength="2" value={form.legal_reference} onChange={e=>set("legal_reference",e.target.value)}/></label>
          <label>تاريخ النشر<input type="date" value={form.publication_date} onChange={e=>set("publication_date",e.target.value)}/></label>
          <label>تاريخ سريان النص<input type="date" required value={form.source_effective_date} onChange={e=>set("source_effective_date",e.target.value)}/></label>
          <label>رابط النص الرسمي<input type="url" value={form.source_url} onChange={e=>set("source_url",e.target.value)} placeholder="https://..."/></label>
          <label style={{minWidth:"100%"}}>ملاحظات المرجع<textarea rows={2} value={form.source_notes} onChange={e=>set("source_notes",e.target.value)}/></label>
        </div>
        <div className="payroll-alert"><AlertTriangle size={16}/> لا تعتمد المجموعة قبل مطابقة النسب وشرائح الضريبة مع النصوص الرسمية السارية ومراجعتها من مختص.</div>
        <div className="payroll-actions"><button className="primary-action" disabled={busy}>{editingId ? <><Save size={16}/> حفظ التعديلات</> : <><Plus size={16}/> حفظ كمسودة</>}</button>{editingId && <button type="button" className="secondary-action" onClick={resetForm} disabled={busy}>إلغاء</button>}</div>
      </form>}
    </section>
    <section className="payroll-panel">
      <div className="payroll-panel-head"><div><FileText/><span><b>المجموعات والإصدارات</b><small>المسودات لا تستخدم في حساب الرواتب.</small></span></div></div>
      <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>المجموعة</th><th>الإصدار</th><th>السريان</th><th>الحالة</th><th>CNAS</th><th>IRG</th><th>الإجراء</th></tr></thead><tbody>
        {rules.map(r=><tr key={r.id}><td><b>{r.name_ar}</b><small>{r.code} · #{r.id}</small></td><td>{r.version}</td><td>{r.effective_from} إلى {r.effective_to || "مفتوح"}</td><td>{r.status==="validated"?"معتمدة":"مسودة"}</td><td>{r.calculation_config?.enable_social_security===false?"معطل":"مفعل"}</td><td>{r.calculation_config?.enable_income_tax===false?"معطل":"مفعل"}</td><td><div className="payroll-actions">{r.status==="draft" && canWrite && (profile.is_superuser || r.organization_id===profile.organization_id) && <button className="secondary-action" onClick={()=>editDraft(r)} disabled={busy}><Pencil size={14}/> تعديل</button>}{r.status==="draft" && profile.is_superuser && <button className="primary-action" onClick={()=>approve(r)} disabled={busy}><CheckCircle2 size={14}/> مراجعة واعتماد</button>}{canWrite && (profile.is_superuser || (r.organization_id && r.organization_id===profile.organization_id)) && <button className="secondary-action danger-action" onClick={()=>deleteRule(r)} disabled={busy}><Trash2 size={14}/> حذف</button>}</div></td></tr>)}}
        {!rules.length && <tr><td colSpan={7} className="table-empty">لا توجد مجموعات قواعد مسجلة لهذه المؤسسة.</td></tr>}
      </tbody></table></div>
    </section>
  </div>;
}
