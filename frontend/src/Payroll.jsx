import { Fragment, useEffect, useMemo, useState } from "react";
import { Wallet, Plus, RefreshCw, Calculator, CheckCircle2, Lock, FileText, Printer, LoaderCircle, CalendarDays, Download, ClipboardList } from "lucide-react";

const money = (value, currency = "DZD") => new Intl.NumberFormat("ar-DZ", {
  style: "currency", currency, maximumFractionDigits: 2
}).format(Number(value || 0));

const monthNames = ["جانفي","فيفري","مارس","أفريل","ماي","جوان","جويلية","أوت","سبتمبر","أكتوبر","نوفمبر","ديسمبر"];

export default function Payroll({ token, profile, apiRequest, apiBase = "" }) {
  const today = new Date();
  const [organizations, setOrganizations] = useState([]);
  const [organizationId, setOrganizationId] = useState(profile.organization_id ? String(profile.organization_id) : "");
  const [periods, setPeriods] = useState([]);
  const [rules, setRules] = useState([]);
  const [periodId, setPeriodId] = useState("");
  const [runs, setRuns] = useState([]);
  const [runId, setRunId] = useState("");
  const [slips, setSlips] = useState([]);
  const [year, setYear] = useState(String(today.getFullYear()));
  const [month, setMonth] = useState(String(today.getMonth() + 1));
  const [ruleId, setRuleId] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [enableSocialSecurity, setEnableSocialSecurity] = useState(true);
  const [enableIncomeTax, setEnableIncomeTax] = useState(true);
  const [moduleVersion, setModuleVersion] = useState("");
  const [verificationNote, setVerificationNote] = useState("");
  const [declarationType, setDeclarationType] = useState("social-security");
  const [declarationReport, setDeclarationReport] = useState(null);
  const [exportHistory, setExportHistory] = useState([]);
  const [expandedSlipId, setExpandedSlipId] = useState(null);
  const [printSlipId, setPrintSlipId] = useState(null);

  const canWrite = profile.is_superuser || profile.permissions?.includes("hr:write");
  const canApprove = profile.is_superuser || profile.permissions?.includes("payroll:approve");
  const selectedRun = runs.find(item => String(item.id) === String(runId));
  const selectedPeriod = periods.find(item => String(item.id) === String(periodId));
  const selectedRule = rules.find(item => String(item.id) === String(ruleId));
  const totals = selectedRun?.totals_snapshot || {};
  const slipCount = slips.length;

  async function loadOrganizations() {
    const data = await apiRequest("/hr/organizations", token);
    setOrganizations(data);
    const chosen = profile.organization_id ? String(profile.organization_id) : (data[0] ? String(data[0].id) : "");
    if (!organizationId && chosen) setOrganizationId(chosen);
  }

  async function loadPeriods(org = organizationId) {
    if (!org) { setPeriods([]); return; }
    const rows = await apiRequest(`/payroll/periods?organization_id=${org}`, token);
    setPeriods(rows);
    if (periodId && !rows.some(row => String(row.id) === String(periodId))) setPeriodId("");
  }

  async function loadRules(org = organizationId) {
    if (!org) { setRules([]); return; }
    const rows = await apiRequest(`/payroll/rules?organization_id=${org}&include_drafts=true`, token);
    setRules(rows);
    if (ruleId && !rows.some(row => String(row.id) === String(ruleId))) setRuleId("");
  }

  async function loadRuns(id = periodId) {
    if (!id) { setRuns([]); setRunId(""); setSlips([]); return; }
    const rows = await apiRequest(`/payroll/periods/${id}/runs`, token);
    setRuns(rows);
    if (runId && !rows.some(row => String(row.id) === String(runId))) setRunId("");
  }

  async function loadSlips(id = runId) {
    if (!id) { setSlips([]); return; }
    setSlips(await apiRequest(`/payroll/runs/${id}/payslips`, token));
  }

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true); setError("");
      try {
        const orgs = await apiRequest("/hr/organizations", token);
        if (!active) return;
        setOrganizations(orgs);
        const chosen = profile.organization_id ? String(profile.organization_id) : (orgs[0] ? String(orgs[0].id) : "");
        setOrganizationId(chosen);
        if (chosen) {
          const [periodRows, ruleRows] = await Promise.all([
            apiRequest(`/payroll/periods?organization_id=${chosen}`, token),
            apiRequest(`/payroll/rules?organization_id=${chosen}`, token)
          ]);
          if (active) { setPeriods(periodRows); setRules(ruleRows); }
        }
      } catch (e) { if (active) setError(e.message); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [token, profile.organization_id]);

  useEffect(() => {
    if (!organizationId) return;
    loadPeriods(organizationId).catch(e => setError(e.message));
    loadRules(organizationId).catch(e => setError(e.message));
    setPeriodId(""); setRunId(""); setRuns([]); setSlips([]);
  }, [organizationId]);

  useEffect(() => {
    if (!periodId) { setRuns([]); setRunId(""); setSlips([]); return; }
    loadRuns(periodId).catch(e => setError(e.message));
  }, [periodId]);

  useEffect(() => {
    if (!runId) { setSlips([]); return; }
    loadSlips(runId).catch(e => setError(e.message));
  }, [runId]);

  useEffect(() => {
    if (!printSlipId) return;
    const handleAfterPrint = () => setPrintSlipId(null);
    window.addEventListener("afterprint", handleAfterPrint);
    window.print();
    return () => window.removeEventListener("afterprint", handleAfterPrint);
  }, [printSlipId]);

  async function refresh() {
    setError(""); setNotice("");
    try { await loadPeriods(); await loadRuns(); await loadSlips(); }
    catch (e) { setError(e.message); }
  }

  async function createPeriod(event) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const created = await apiRequest("/payroll/periods", token, {
        method: "POST",
        body: JSON.stringify({ organization_id: Number(organizationId), year: Number(year), month: Number(month) })
      });
      await loadPeriods();
      setPeriodId(String(created.id));
      setNotice("تم إنشاء دورة الأجور الشهرية.");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function createModuleDraft() {
    if (!selectedRule || selectedRule.status !== "validated" || !moduleVersion.trim()) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const draft = await apiRequest(`/payroll/rules/${selectedRule.id}/clone-modules`, token, {
        method: "POST",
        body: JSON.stringify({
          version: moduleVersion.trim(),
          effective_from: selectedRule.effective_from,
          effective_to: selectedRule.effective_to,
          enable_social_security: enableSocialSecurity,
          enable_income_tax: enableIncomeTax
        })
      });
      await loadRules();
      setRuleId(String(draft.id));
      setNotice("تم إنشاء إصدار مسودة بإعدادات الوحدات الجديدة. راجع الإعدادات ثم اعتمده قبل استخدامه في دورة أجور.");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function validateRuleDraft() {
    if (!selectedRule || selectedRule.status !== "draft") return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`/payroll/rules/${selectedRule.id}/validate`, token, {
        method: "POST",
        body: JSON.stringify({ verification_note: verificationNote.trim() })
      });
      await loadRules();
      setVerificationNote("");
      setNotice("تم اعتماد إصدار القواعد. يمكن استخدامه في دورة أجور جديدة.");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function createRun() {
    if (!periodId || !ruleId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const created = await apiRequest(`/payroll/periods/${periodId}/runs`, token, {
        method: "POST", body: JSON.stringify({ rule_set_id: Number(ruleId) })
      });
      await loadRuns();
      setRunId(String(created.id));
      setNotice("تم إنشاء تشغيل مسودة. يمكنك الآن حساب الرواتب.");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function runAction(action, successText) {
    if (!runId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`/payroll/runs/${runId}/${action}`, token, { method: "POST" });
      await loadRuns();
      const latest = await apiRequest(`/payroll/periods/${periodId}/runs`, token);
      setRuns(latest);
      await loadSlips(runId);
      setNotice(successText);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function loadDeclaration() {
    if (!runId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const report = await apiRequest(`/payroll/runs/${runId}/declarations/${declarationType}`, token);
      setDeclarationReport(report);
      setNotice("تم تحميل تقرير المطابقة من نسخة الرواتب المعتمدة. التقرير تحضيري وليس تصريحاً رسمياً.");
    } catch (e) { setDeclarationReport(null); setError(e.message); }
    finally { setBusy(false); }
  }

  async function loadExportHistory() {
    if (!runId) return;
    setBusy(true); setError("");
    try {
      const result = await apiRequest(`/payroll/runs/${runId}/declarations/exports`, token);
      setExportHistory(result.exports || []);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function exportDeclaration(format) {
    if (!runId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch(`${apiBase}/api/v1/payroll/runs/${runId}/declarations/${declarationType}/export?format=${format}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {}
      });
      if (!response.ok) {
        let message = "تعذر تصدير التقرير.";
        try { message = (await response.json()).detail || message; } catch {}
        throw new Error(message);
      }
      const blob = await response.blob();
      const disposition = response.headers.get("Content-Disposition") || "";
      const filename = disposition.match(/filename="([^"]+)"/)?.[1] || `payroll-declaration-${runId}.${format}`;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = filename; document.body.appendChild(link); link.click(); link.remove();
      URL.revokeObjectURL(url);
      setNotice(`تم إنشاء ملف ${format.toUpperCase()} وتسجيل عملية التصدير.`);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  const declarationFields = declarationType === "social-security"
    ? [["employee_code","رقم الموظف"],["employee_name","اسم الموظف"],["social_security_base","وعاء الضمان"],["employee_social_contribution","حصة العامل"],["employer_social_contribution","حصة المستخدم"]]
    : [["employee_code","رقم الموظف"],["employee_name","اسم الموظف"],["taxable_base","الوعاء الضريبي"],["income_tax_before_relief","قبل التخفيض"],["income_tax_relief","التخفيض"],["income_tax","IRG"]];
  const declarationTotals = declarationType === "social-security"
    ? [["social_security_base","وعاء الضمان"],["employee_social_contribution","حصة العامل"],["employer_social_contribution","حصة المستخدم"]]
    : [["taxable_base","الوعاء الضريبي"],["income_tax_before_relief","قبل التخفيض"],["income_tax_relief","التخفيض"],["income_tax","IRG"]];

  const runConfig = selectedRun?.rule_snapshot?.calculation_config || {};
  const socialEnabled = runConfig.enable_social_security !== false;
  const taxEnabled = runConfig.enable_income_tax !== false;
  const summaryCards = useMemo(() => [
    ["إجمالي الاستحقاقات", totals.gross_earnings],
    ...(socialEnabled ? [["اشتراك العامل", totals.employee_social_contribution]] : []),
    ...(taxEnabled ? [["ضريبة الدخل", totals.income_tax]] : []),
    ["صافي الرواتب", totals.net_payable],
    ["تكلفة المستخدم", totals.total_employer_cost]
  ], [selectedRun, socialEnabled, taxEnabled]);

  return <div className="payroll-page" dir="rtl">
    <div className="page-heading">
      <div><small>محرك الأجور</small><h1>إدارة الأجور والرواتب</h1><p>إنشاء الدورات الشهرية، حساب الرواتب، ومراجعة كشوف الموظفين.</p></div>
      <button className="secondary-action" onClick={refresh} disabled={busy}><RefreshCw size={16}/> تحديث</button>
    </div>
    {error && <div className="payroll-alert error">{error}</div>}
    {notice && <div className="payroll-alert success">{notice}</div>}
    <section className="payroll-panel">
      <div className="payroll-panel-head"><div><CalendarDays/><span><b>الدورات الشهرية</b><small>اختر المؤسسة والفترة المراد معالجتها</small></span></div></div>
      <div className="payroll-controls">
        {profile.is_superuser && <label>المؤسسة<select value={organizationId} onChange={e=>setOrganizationId(e.target.value)}><option value="">اختر المؤسسة</option>{organizations.map(o=><option key={o.id} value={o.id}>{o.legal_name}</option>)}</select></label>}
        <label>الدورة الحالية<select value={periodId} onChange={e=>setPeriodId(e.target.value)}><option value="">اختر دورة أجور</option>{periods.map(p=><option key={p.id} value={p.id}>{monthNames[p.month-1]} {p.year} · {p.status==="closed"?"مقفلة":"مفتوحة"}</option>)}</select></label>
        <button className="secondary-action" onClick={refresh} disabled={busy}><RefreshCw size={15}/> تحديث القائمة</button>
      </div>
      {canWrite && <form className="create-period-form" onSubmit={createPeriod}>
        <b>إنشاء دورة جديدة</b>
        <label>السنة<input type="number" min="2000" max="2100" value={year} onChange={e=>setYear(e.target.value)} required/></label>
        <label>الشهر<select value={month} onChange={e=>setMonth(e.target.value)}>{monthNames.map((m,i)=><option key={m} value={i+1}>{m}</option>)}</select></label>
        <button className="primary-action" disabled={busy || !organizationId}><Plus size={16}/> إنشاء الدورة</button>
      </form>}
    </section>

    {selectedPeriod && <section className="payroll-panel">
      <div className="payroll-panel-head"><div><Wallet/><span><b>تشغيل الرواتب</b><small>{monthNames[selectedPeriod.month-1]} {selectedPeriod.year} · حالة الدورة: {selectedPeriod.status==="closed"?"مقفلة":"مفتوحة"}</small></span></div><span className={selectedPeriod.status==="closed"?"state-closed":"state-open"}>{selectedPeriod.status==="closed"?"مقفلة":"مفتوحة"}</span></div>
      {canWrite && selectedPeriod.status==="open" && <div className="create-period-form">
        <b>بدء تشغيل جديد</b>
        <label className="rule-select">مجموعة القواعد المعتمدة<select value={ruleId} onChange={e=>{const value=e.target.value;setRuleId(value);const item=rules.find(r=>String(r.id)===value);const cfg=item?.calculation_config||{};setEnableSocialSecurity(cfg.enable_social_security!==false);setEnableIncomeTax(cfg.enable_income_tax!==false);setModuleVersion(item?String(item.version)+"-next":"");}}><option value="">اختر مجموعة القواعد</option>{rules.map(r=><option key={r.id} value={r.id}>{r.name_ar} · {r.code} · {r.version} · {r.status==="draft"?"مسودة":"معتمدة"}</option>)}</select></label>
        <button className="primary-action" onClick={createRun} disabled={busy || !ruleId || selectedRule?.status!=="validated"}><Plus size={16}/> إنشاء تشغيل</button>
      </div>}
      <div className="runs-list">
        <label>التشغيلات<select value={runId} onChange={e=>setRunId(e.target.value)}><option value="">اختر تشغيل</option>{runs.map(r=><option key={r.id} value={r.id}>تشغيل #{r.sequence} · {({draft:"مسودة",calculated:"محسوب",approved:"معتمد",closed:"مقفل",superseded:"مستبدل"})[r.status] || r.status}</option>)}</select></label>
        {selectedRun && <div className="run-actions">
          {canWrite && ["draft","calculated"].includes(selectedRun.status) && <button className="primary-action" onClick={()=>runAction("calculate","اكتمل حساب الرواتب وحفظ الكشوف.")} disabled={busy}><Calculator size={16}/> حساب الرواتب</button>}
          {canApprove && selectedRun.status==="calculated" && <button className="primary-action" onClick={()=>runAction("approve","تم اعتماد تشغيل الرواتب.")} disabled={busy}><CheckCircle2 size={16}/> اعتماد</button>}
          {canApprove && selectedRun.status==="approved" && <button className="danger-action" onClick={()=>runAction("close","تم إقفال دورة الرواتب نهائياً.")} disabled={busy}><Lock size={16}/> إقفال الدورة</button>}
        </div>}
      </div>
    </section>}

    {selectedRule && <section className="payroll-panel">
      <div className="payroll-panel-head"><div><FileText/><span><b>إعدادات الضمان الاجتماعي والضريبة</b><small>{selectedRule.code} · الإصدار {selectedRule.version} · {selectedRule.status==="draft"?"مسودة":"معتمد"}</small></span></div><span className={selectedRule.status==="validated"?"state-open":"state-closed"}>{selectedRule.status==="validated"?"معتمد":"مسودة"}</span></div>
      <p className="payroll-hint">تغيير هذه الخيارات ينشئ إصداراً جديداً من القواعد ولا يغيّر كشوف الرواتب أو الإصدارات السابقة.</p>
      <div className="payroll-controls">
        <label className="module-switch"><input type="checkbox" checked={enableSocialSecurity} onChange={e=>setEnableSocialSecurity(e.target.checked)} disabled={selectedRule.status!=="validated"}/><span><b>الضمان الاجتماعي</b><small>احتساب وعاء الاشتراك وحصة العامل والمستخدم</small></span></label>
        <label className="module-switch"><input type="checkbox" checked={enableIncomeTax} onChange={e=>setEnableIncomeTax(e.target.checked)} disabled={selectedRule.status!=="validated"}/><span><b>ضريبة الدخل الإجمالي IRG</b><small>احتساب الوعاء الضريبي والاقتطاع والتخفيضات</small></span></label>
      </div>
      {canWrite && selectedRule.status==="validated" && <div className="create-period-form">
        <label>رقم الإصدار الجديد<input value={moduleVersion} onChange={e=>setModuleVersion(e.target.value)} placeholder="مثال: 1.1" maxLength={40}/></label>
        <button className="primary-action" onClick={createModuleDraft} disabled={busy || !moduleVersion.trim()}><Plus size={16}/> إنشاء إصدار بهذه الإعدادات</button>
      </div>}
      {selectedRule.status==="draft" && <div className="payroll-alert">هذه مسودة غير قابلة للاستخدام في حساب الأجور حتى اعتمادها من المشرف الأعلى بعد مراجعة المراجع القانونية.</div>}
      {selectedRule.status==="draft" && profile.is_superuser && <div className="create-period-form"><label>ملاحظة المراجعة قبل الاعتماد<textarea value={verificationNote} onChange={e=>setVerificationNote(e.target.value)} minLength={10} placeholder="دوّن نتيجة مراجعة إعدادات النسب والمراجع القانونية..." rows={3}/></label><button className="primary-action" onClick={validateRuleDraft} disabled={busy || verificationNote.trim().length<10}><CheckCircle2 size={16}/> اعتماد إصدار القواعد</button></div>}
    </section>}
    {selectedRun && ["approved","closed"].includes(selectedRun.status) && <section className="payroll-panel declaration-panel">
      <div className="payroll-panel-head"><div><ClipboardList/><span><b>التصريحات الاجتماعية والضريبية</b><small>تقارير مطابقة من نسخة كشف الراتب المحفوظة · لا تمثل نماذج إيداع رسمية</small></span></div><span className="state-open">مراجعة</span></div>
      <div className="declaration-toolbar">
        <label>نوع التقرير<select value={declarationType} onChange={e=>{setDeclarationType(e.target.value);setDeclarationReport(null);}}>
          <option value="social-security" disabled={!socialEnabled}>الضمان الاجتماعي</option>
          <option value="income-tax" disabled={!taxEnabled}>الضريبة على الدخل الإجمالي IRG</option>
        </select></label>
        <button className="secondary-action" onClick={loadDeclaration} disabled={busy || (declarationType==="social-security"?!socialEnabled:!taxEnabled)}><ClipboardList size={15}/> معاينة التقرير</button>
        <button className="secondary-action" onClick={()=>exportDeclaration("csv")} disabled={busy || (declarationType==="social-security"?!socialEnabled:!taxEnabled)}><Download size={15}/> CSV</button>
        <button className="primary-action" onClick={()=>exportDeclaration("xlsx")} disabled={busy || (declarationType==="social-security"?!socialEnabled:!taxEnabled)}><Download size={15}/> Excel</button>
        <button className="secondary-action" onClick={loadExportHistory} disabled={busy}><RefreshCw size={15}/> سجل التصدير</button>
      </div>
      <p className="payroll-hint">التصدير متاح بعد اعتماد تشغيل الرواتب. كل عملية تصدير تُسجّل في سجل التدقيق مع نوع التقرير والصيغة والإصدار المستخدم.</p>
      {exportHistory.length>0 && <div className="declaration-history"><b>سجل عمليات التصدير</b><div className="declaration-history-list">{exportHistory.map(item=><div key={item.id}><span>{item.declaration_type==="social-security"?"الضمان الاجتماعي":"IRG"} · {String(item.format||"").toUpperCase()}</span><small>{new Date(item.created_at).toLocaleString("ar-DZ")} · المستخدم #{item.user_id} · {item.employee_count} موظف</small><em>تحضيري / غير رسمي</em></div>)}</div></div>}
      {declarationReport && <div className="declaration-preview">
        <div className="declaration-meta"><b>{declarationType==="social-security"?"مطابقة الضمان الاجتماعي":"مطابقة IRG"}</b><span>{declarationReport.period?.year}-{String(declarationReport.period?.month||"").padStart(2,"0")} · {declarationReport.employee_count} موظف · تشغيل #{declarationReport.run_sequence}</span><span>الحالة: تحضيري / غير رسمي</span></div>
        <div className="declaration-total-grid">{declarationTotals.map(([key,label])=><div key={key}><small>{label}</small><b>{money(declarationReport.totals?.[key],declarationReport.currency||"DZD")}</b></div>)}</div>
        <div className="declaration-table-wrap"><table className="payroll-table"><thead><tr>{declarationFields.map(([key,label])=><th key={key}>{label}</th>)}</tr></thead><tbody>
          {(declarationReport.employees||[]).map((row,index)=><tr key={row.employee_id||index}>{declarationFields.map(([key])=><td key={key}>{key==="employee_code"||key==="employee_name"?row[key]:money(row[key],declarationReport.currency||"DZD")}</td>)}</tr>)}
          {!declarationReport.employees?.length && <tr><td colSpan={declarationFields.length} className="table-empty">لا توجد بيانات في التقرير.</td></tr>}
        </tbody></table></div>
      </div>}
    </section>}
    {selectedRun && <section className="payroll-panel">
      <div className="payroll-panel-head"><div><FileText/><span><b>ملخص التشغيل</b><small>القواعد: {selectedRun.rule_snapshot?.code} · الإصدار {selectedRun.rule_snapshot?.version}</small><small>الضمان الاجتماعي: {socialEnabled?"مفعّل":"معطّل"} · IRG: {taxEnabled?"مفعّل":"معطّل"}</small></span></div><span className="state-open">{selectedRun.status}</span></div>
      {selectedRun.status!=="draft" && <div className="payroll-summary-grid">{summaryCards.map(([label,value])=><div key={label}><small>{label}</small><b>{money(value, selectedRun.rule_snapshot?.currency || "DZD")}</b></div>)}</div>}
      <div className="payroll-panel-head slips-head"><div><UsersIcon/><span><b>كشوف الموظفين</b><small>{slipCount} كشف راتب محفوظ</small></span></div><button className="secondary-action" onClick={()=>window.print()} disabled={!slipCount}><Printer size={15}/> طباعة الصفحة</button></div>
      <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>الموظف</th><th>الأجر الخام</th>{socialEnabled&&<th>اشتراك العامل</th>}{taxEnabled&&<th>ضريبة الدخل</th>}<th>اقتطاعات أخرى</th><th>الصافي المستحق</th><th>الكشف</th></tr></thead><tbody>
        {slips.map(s=><Fragment key={s.id}>
          <tr><td><b>{s.employee_name_snapshot}</b><small>{s.employee_code_snapshot}</small></td><td>{money(s.totals_snapshot.gross_earnings,s.currency)}</td>{socialEnabled&&<td>{money(s.totals_snapshot.employee_social_contribution,s.currency)}</td>}{taxEnabled&&<td>{money(s.totals_snapshot.income_tax,s.currency)}</td>}<td>{money(s.totals_snapshot.other_employee_deductions,s.currency)}</td><td className="net-value">{money(s.totals_snapshot.net_payable,s.currency)}</td><td><button className="slip-detail-button" onClick={()=>setExpandedSlipId(expandedSlipId===s.id?null:s.id)}>{expandedSlipId===s.id?"إخفاء":"عرض التفاصيل"}</button></td></tr>
          {expandedSlipId===s.id && <tr key={`${s.id}-details`}><td colSpan={5 + Number(socialEnabled) + Number(taxEnabled)}><div className="slip-detail-panel">
            <div className="slip-detail-heading"><b>كشف راتب تفصيلي · {s.employee_name_snapshot}</b><button className="secondary-action" onClick={()=>setPrintSlipId(s.id)}><Printer size={14}/> طباعة الكشف</button></div>
            <div className="slip-detail-meta"><span>الفترة: {s.period_start} إلى {s.period_end}</span><span>رقم الموظف: {s.employee_code_snapshot}</span><span>القواعد: {s.rules_code_snapshot} · {s.rules_version_snapshot}</span></div>
            <table className="slip-lines-table"><thead><tr><th>البيان</th><th>النوع</th><th>المبلغ</th><th>خاضع لـ CNAS</th><th>خاضع لـ IRG</th></tr></thead><tbody>
              {(s.lines||[]).map((line,index)=><tr key={index}><td>{line.component_name_snapshot}<small>{line.component_code_snapshot}</small></td><td>{line.kind_snapshot==="earning"?"استحقاق":line.kind_snapshot==="employee_deduction"?"اقتطاع الموظف":"عبء المستخدم"}</td><td>{money(line.amount_snapshot,s.currency)}</td><td>{line.subject_to_social_security_snapshot?"نعم":"لا"}</td><td>{line.taxable_for_irg_snapshot?"نعم":"لا"}</td></tr>)}
              {!s.lines?.length && <tr><td colSpan={5}>لا توجد تفاصيل عناصر محفوظة.</td></tr>}
            </tbody></table>
            <div className="slip-detail-totals">
              <span>الأجر الخام <b>{money(s.totals_snapshot.gross_earnings,s.currency)}</b></span>
              {socialEnabled&&<span>اشتراك العامل <b>{money(s.totals_snapshot.employee_social_contribution,s.currency)}</b></span>}
              {socialEnabled&&<span>اشتراك المستخدم <b>{money(s.totals_snapshot.employer_social_contribution,s.currency)}</b></span>}
              {taxEnabled&&<span>الوعاء الضريبي <b>{money(s.totals_snapshot.taxable_base,s.currency)}</b></span>}
              {taxEnabled&&<span>ضريبة IRG <b>{money(s.totals_snapshot.income_tax,s.currency)}</b></span>}
              <span>اقتطاعات أخرى <b>{money(s.totals_snapshot.other_employee_deductions,s.currency)}</b></span>
              <span className="slip-net">الصافي المستحق <b>{money(s.totals_snapshot.net_payable,s.currency)}</b></span>
              <span>تكلفة المستخدم <b>{money(s.totals_snapshot.total_employer_cost,s.currency)}</b></span>
            </div>
          </div></td></tr>}
        </Fragment>)}
        {!slips.length && <tr><td colSpan={5 + Number(socialEnabled) + Number(taxEnabled)} className="table-empty">لا توجد كشوف محفوظة. أنشئ التشغيل ثم نفّذ الحساب.</td></tr>}
      </tbody></table></div>
      {printSlipId && (()=>{const s=slips.find(item=>item.id===printSlipId);return s?<div id="payslip-print-area" dir="rtl">
        <h1>كشف الراتب</h1><h2>{s.employee_name_snapshot}</h2>
        <p>رقم الموظف: {s.employee_code_snapshot} · الفترة: {s.period_start} إلى {s.period_end}</p>
        <p>مجموعة القواعد: {s.rules_code_snapshot} · الإصدار: {s.rules_version_snapshot}</p>
        <table><thead><tr><th>البيان</th><th>النوع</th><th>المبلغ</th></tr></thead><tbody>{(s.lines||[]).map((line,index)=><tr key={index}><td>{line.component_name_snapshot}</td><td>{line.kind_snapshot==="earning"?"استحقاق":line.kind_snapshot==="employee_deduction"?"اقتطاع الموظف":"عبء المستخدم"}</td><td>{money(line.amount_snapshot,s.currency)}</td></tr>)}</tbody></table>
        <h3>ملخص الحساب</h3><p>الأجر الخام: {money(s.totals_snapshot.gross_earnings,s.currency)}</p>
        <p>اشتراك العامل: {money(s.totals_snapshot.employee_social_contribution,s.currency)}</p><p>اشتراك المستخدم: {money(s.totals_snapshot.employer_social_contribution,s.currency)}</p>
        <p>الوعاء الضريبي: {money(s.totals_snapshot.taxable_base,s.currency)}</p><p>ضريبة IRG: {money(s.totals_snapshot.income_tax,s.currency)}</p>
        <p>اقتطاعات أخرى: {money(s.totals_snapshot.other_employee_deductions,s.currency)}</p>
        <h2>الصافي المستحق: {money(s.totals_snapshot.net_payable,s.currency)}</h2>
        <p>تكلفة المستخدم: {money(s.totals_snapshot.total_employer_cost,s.currency)}</p>
        <footer>تم إنشاء هذا الكشف من نظام PAYROLL-DZ · {new Date().toLocaleDateString("ar-DZ")}</footer>
      </div>:null})()}
    </section>}
    {loading && <div className="payroll-loading"><LoaderCircle className="spin"/> جارٍ تحميل بيانات الأجور...</div>}
  </div>;
}

function UsersIcon() {
  return <FileText/>;
}
