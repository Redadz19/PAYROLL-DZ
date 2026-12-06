import { useEffect, useMemo, useState } from "react";
import { Wallet, Plus, RefreshCw, Calculator, CheckCircle2, Lock, FileText, Printer, LoaderCircle, CalendarDays } from "lucide-react";

const money = (value, currency = "DZD") => new Intl.NumberFormat("ar-DZ", {
  style: "currency", currency, maximumFractionDigits: 2
}).format(Number(value || 0));

const monthNames = ["جانفي","فيفري","مارس","أفريل","ماي","جوان","جويلية","أوت","سبتمبر","أكتوبر","نوفمبر","ديسمبر"];

export default function Payroll({ token, profile, apiRequest }) {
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
    const rows = await apiRequest(`/payroll/rules?organization_id=${org}`, token);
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

  const summaryCards = useMemo(() => [
    ["إجمالي الاستحقاقات", totals.gross_earnings],
    ["اشتراك العامل", totals.employee_social_contribution],
    ["ضريبة الدخل", totals.income_tax],
    ["صافي الرواتب", totals.net_payable],
    ["تكلفة المستخدم", totals.total_employer_cost]
  ], [selectedRun]);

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
        <label className="rule-select">مجموعة القواعد المعتمدة<select value={ruleId} onChange={e=>setRuleId(e.target.value)}><option value="">اختر مجموعة القواعد</option>{rules.map(r=><option key={r.id} value={r.id}>{r.name_ar} · {r.code} · {r.version}</option>)}</select></label>
        <button className="primary-action" onClick={createRun} disabled={busy || !ruleId}><Plus size={16}/> إنشاء تشغيل</button>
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

    {selectedRun && <section className="payroll-panel">
      <div className="payroll-panel-head"><div><FileText/><span><b>ملخص التشغيل</b><small>القواعد: {selectedRun.rule_snapshot?.code} · الإصدار {selectedRun.rule_snapshot?.version}</small></span></div><span className="state-open">{selectedRun.status}</span></div>
      {selectedRun.status!=="draft" && <div className="payroll-summary-grid">{summaryCards.map(([label,value])=><div key={label}><small>{label}</small><b>{money(value, selectedRun.rule_snapshot?.currency || "DZD")}</b></div>)}</div>}
      <div className="payroll-panel-head slips-head"><div><UsersIcon/><span><b>كشوف الموظفين</b><small>{slipCount} كشف راتب محفوظ</small></span></div><button className="secondary-action" onClick={()=>window.print()} disabled={!slipCount}><Printer size={15}/> طباعة الصفحة</button></div>
      <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>الموظف</th><th>الأجر الخام</th><th>اشتراك العامل</th><th>ضريبة الدخل</th><th>اقتطاعات أخرى</th><th>الصافي المستحق</th></tr></thead><tbody>
        {slips.map(s=><tr key={s.id}><td><b>{s.employee_name_snapshot}</b><small>{s.employee_code_snapshot}</small></td><td>{money(s.totals_snapshot.gross_earnings,s.currency)}</td><td>{money(s.totals_snapshot.employee_social_contribution,s.currency)}</td><td>{money(s.totals_snapshot.income_tax,s.currency)}</td><td>{money(s.totals_snapshot.other_employee_deductions,s.currency)}</td><td className="net-value">{money(s.totals_snapshot.net_payable,s.currency)}</td></tr>)}
        {!slips.length && <tr><td colSpan="6" className="table-empty">لا توجد كشوف محفوظة. أنشئ التشغيل ثم نفّذ الحساب.</td></tr>}
      </tbody></table></div>
    </section>}
    {loading && <div className="payroll-loading"><LoaderCircle className="spin"/> جارٍ تحميل بيانات الأجور...</div>}
  </div>;
}

function UsersIcon() {
  return <FileText/>;
}
