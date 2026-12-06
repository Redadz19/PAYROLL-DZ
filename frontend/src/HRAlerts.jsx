import { useEffect, useState } from "react";
import { AlertTriangle, CalendarClock, FileText, RefreshCw, ShieldAlert, BriefcaseBusiness } from "lucide-react";

const dateLabel = value => value ? new Date(`${value}T00:00:00`).toLocaleDateString("ar-DZ") : "—";

export default function HRAlerts({ token, apiRequest }) {
  const [days, setDays] = useState(30);
  const [kind, setKind] = useState("all");
  const [includeExpired, setIncludeExpired] = useState(true);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setBusy(true);
    setError("");
    try {
      const params = new URLSearchParams({ days: String(days), kind, include_expired: String(includeExpired) });
      setData(await apiRequest(`/hr/alerts/expiring?${params}`, token));
    } catch (e) {
      setError(e.message || "تعذر تحميل التنبيهات.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => { load(); }, [token, days, kind, includeExpired]);

  return <div className="hr-alerts-page" dir="rtl">
    <div className="page-heading"><div><small>المتابعة الإدارية</small><h1>تنبيهات الموارد البشرية</h1><p>متابعة العقود والوثائق التي انتهت أو اقترب موعد انتهائها.</p></div><button className="secondary-action" onClick={load} disabled={busy}><RefreshCw size={15}/> تحديث</button></div>
    <div className="hr-alert-filters">
      <div className="hr-alert-filter-group"><span>الفترة</span>{[7,30,60].map(n=><button key={n} className={days===n?"selected":""} onClick={()=>setDays(n)}>{n} يوماً</button>)}</div>
      <div className="hr-alert-filter-group"><span>نوع التنبيه</span>{[["all","الكل"],["documents","الوثائق"],["contracts","العقود"]].map(([v,label])=><button key={v} className={kind===v?"selected":""} onClick={()=>setKind(v)}>{label}</button>)}</div>
      <label className="hr-alert-expired"><input type="checkbox" checked={includeExpired} onChange={e=>setIncludeExpired(e.target.checked)}/> إظهار المنتهي</label>
    </div>
    {error && <div className="payroll-alert error">{error}</div>}
    <div className="hr-alert-metrics">
      <article><span className="all"><AlertTriangle/></span><small>إجمالي التنبيهات</small><b>{data?.total ?? "—"}</b></article>
      <article><span className="expired"><ShieldAlert/></span><small>منتهية</small><b>{data?.expired ?? "—"}</b></article>
      <article><span className="today"><CalendarClock/></span><small>تنتهي اليوم</small><b>{data?.due_today ?? "—"}</b></article>
      <article><span className="upcoming"><CalendarClock/></span><small>قيد الاقتراب</small><b>{data?.upcoming ?? "—"}</b></article>
    </div>
    <section className="payroll-panel">
      <div className="payroll-panel-head"><div><AlertTriangle/><span><b>قائمة الاستحقاقات</b><small>المنتهي وما يستحق خلال {days} يوماً</small></span></div><small>{data?.as_of ? `تاريخ المتابعة: ${dateLabel(data.as_of)}` : ""}</small></div>
      {busy ? <div className="payroll-loading">جارٍ تحميل التنبيهات...</div> : data?.items?.length ? <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>الموظف</th><th>النوع</th><th>البيان</th><th>تاريخ الانتهاء</th><th>الحالة</th></tr></thead><tbody>{data.items.map(item=><tr key={`${item.kind}-${item.id}`}><td><b>{item.employee_name}</b><small>{item.employee_code}</small></td><td><span className={`hr-alert-type ${item.kind}`}>{item.kind==="document"?<><FileText size={13}/> وثيقة</>:<><BriefcaseBusiness size={13}/> عقد</>}</span></td><td>{item.title}<small>{item.category || "—"}</small></td><td>{dateLabel(item.expiry_date)}</td><td><span className={`hr-alert-state ${item.state}`}>{item.state==="expired"?"منتهية":item.state==="today"?"تنتهي اليوم":`متبقي ${item.days_remaining} يوم`}</span></td></tr>)}</tbody></table></div> : <div className="payroll-loading">لا توجد وثائق أو عقود ضمن الفترة المحددة.</div>}
    </section>
  </div>;
}
