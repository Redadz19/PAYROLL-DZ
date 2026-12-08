import { useEffect, useState } from "react";
import { Clock3, Plus, RefreshCw, Save, LoaderCircle, Search, FileDown, Upload } from "lucide-react";

const statuses = [
  ["present","حاضر"],["absent","غائب"],["partial_absence","غياب نصف يوم"],
  ["sick_leave","عطلة مرضية"],["annual_leave","عطلة سنوية"],["other_leave","رخصة أخرى"],
  ["rest_day","يوم راحة"],["holiday","عطلة رسمية"]
];
const today = new Date();
const localDateValue = date => `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,"0")}-${String(date.getDate()).padStart(2,"0")}`;
const todayValue = localDateValue(today);
const monthStart = localDateValue(new Date(today.getFullYear(), today.getMonth(), 1));
const monthEnd = localDateValue(new Date(today.getFullYear(), today.getMonth()+1, 0));

export default function Attendance({ token, profile, apiRequest }) {
  const [organizations,setOrganizations]=useState([]);
  const [organizationId,setOrganizationId]=useState(profile.organization_id?String(profile.organization_id):"");
  const [employees,setEmployees]=useState([]);
  const [records,setRecords]=useState([]);
  const [leaveRequests,setLeaveRequests]=useState([]);
  const [workSchedules,setWorkSchedules]=useState([]);
  const [editingScheduleId,setEditingScheduleId]=useState(null);
  const [scheduleForm,setScheduleForm]=useState({employee_id:"",weekday:"0",start_time:"08:00",end_time:"16:00",break_minutes:"60",grace_period_minutes:"10",effective_from:todayValue,effective_to:""});
  const [leaveForm,setLeaveForm]=useState({employee_id:"",leave_type:"annual",start_date:todayValue,end_date:todayValue,requested_days:"1",is_paid:true,reason:""});
  const [dateFrom,setDateFrom]=useState(monthStart);
  const [dateTo,setDateTo]=useState(monthEnd);
  const [form,setForm]=useState({employee_id:"",work_date:todayValue,status:"present",worked_hours:"8",overtime_hours:"0",absence_days:"0",is_paid_absence:true,notes:""});
  const [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [importFile,setImportFile]=useState(null);
  const [importPreview,setImportPreview]=useState(null);
  const [templateMonth,setTemplateMonth]=useState(`${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,"0")}`);
  const [templateEmployeeId,setTemplateEmployeeId]=useState("");
  const canWrite=profile.is_superuser||profile.permissions?.includes("hr:write");

  async function loadSchedules(org=organizationId) {
    if(!org){setWorkSchedules([]);return;}
    const rows=await apiRequest(`/work-schedules?organization_id=${org}`,token);
    setWorkSchedules(rows);
  }

  async function loadLeaves(org=organizationId) {
    if(!org){setLeaveRequests([]);return;}
    const params=new URLSearchParams({organization_id:org,date_from:dateFrom,date_to:dateTo});
    const rows=await apiRequest(`/leave-requests?${params.toString()}`,token);
    setLeaveRequests(rows);
  }

  async function loadRows(org=organizationId) {
    if(!org){setRecords([]);return;}
    const params=new URLSearchParams({organization_id:org,date_from:dateFrom,date_to:dateTo});
    const rows=await apiRequest(`/attendance/records?${params.toString()}`,token);
    setRecords(rows);
  }

  useEffect(()=>{
    let active=true;
    (async()=>{
      setLoading(true);setError("");
      try {
        const orgs=await apiRequest("/hr/organizations",token);
        if(!active)return;
        setOrganizations(orgs);
        const chosen=profile.organization_id?String(profile.organization_id):(orgs[0]?String(orgs[0].id):"");
        setOrganizationId(chosen);
        if(chosen){
          const [staff,rows]=await Promise.all([
            apiRequest(`/hr/employees?organization_id=${chosen}&limit=500`,token),
            apiRequest(`/attendance/records?organization_id=${chosen}&date_from=${dateFrom}&date_to=${dateTo}`,token)
          ]);
          if(active){setEmployees(staff);setRecords(rows);setForm(f=>({...f,employee_id:f.employee_id||String(staff[0]?.id||"")}));setLeaveForm(f=>({...f,employee_id:f.employee_id||String(staff[0]?.id||"")}));}
        }
      }catch(e){if(active)setError(e.message);}
      finally{if(active)setLoading(false);}
    })();
    return ()=>{active=false;};
  },[token,profile.organization_id]);

  useEffect(()=>{
    if(!organizationId)return;
    Promise.all([
      apiRequest(`/hr/employees?organization_id=${organizationId}&limit=500`,token),
      apiRequest(`/attendance/records?organization_id=${organizationId}&date_from=${dateFrom}&date_to=${dateTo}`,token)
    ]).then(([staff,rows])=>{setEmployees(staff);setRecords(rows);setForm(f=>({...f,employee_id:f.employee_id||String(staff[0]?.id||"")}));setLeaveForm(f=>({...f,employee_id:String(staff[0]?.id||"")}));})
      .catch(e=>setError(e.message));
  },[organizationId,dateFrom,dateTo]);

  useEffect(()=>{
    if(!organizationId)return;
    Promise.all([loadLeaves(),loadSchedules()]).catch(e=>setError(e.message));
  },[organizationId,dateFrom,dateTo]);

  async function submitLeave(event){
    event.preventDefault();setBusy(true);setError("");setNotice("");
    try{
      await apiRequest("/leave-requests",token,{method:"POST",body:JSON.stringify({...leaveForm,employee_id:Number(leaveForm.employee_id),requested_days:Number(leaveForm.requested_days)})});
      setNotice("تم تسجيل طلب الرخصة وإحالته للمراجعة.");
      await loadLeaves();
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  async function approveOvertime(id){
    setBusy(true);setError("");setNotice("");
    try{await apiRequest(`/attendance/records/${id}/approve-overtime`,token,{method:"POST"});await loadRows();setNotice("تم اعتماد الساعات الإضافية، وستدخل في حساب الأجر وفق قواعد المؤسسة.");}
    catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  async function reopenOvertime(id){
    if(!window.confirm("سيؤدي ذلك إلى استبعاد الساعات من حساب الأجر إلى حين إعادة اعتمادها. هل تريد المتابعة؟"))return;
    setBusy(true);setError("");setNotice("");
    try{await apiRequest(`/attendance/records/${id}/reopen-overtime`,token,{method:"POST"});await loadRows();setNotice("أعيدت الساعات الإضافية إلى حالة المراجعة.");}
    catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  async function decideLeave(id,decision){
    setBusy(true);setError("");
    try{await apiRequest(`/leave-requests/${id}/${decision}`,token,{method:"POST",body:JSON.stringify({decision_note:""})});await loadLeaves();setNotice(decision==="approve"?"تم اعتماد الرخصة.":"تم رفض طلب الرخصة.");}
    catch(e){setError(e.message);}
    finally{setBusy(false);}
  }


  async function previewImport(event){
    event.preventDefault();
    if(!importFile||!organizationId)return;
    setBusy(true);setError("");setNotice("");setImportPreview(null);
    try{
      const body=new FormData();body.append("file",importFile);
      const result=await apiRequest(`/attendance/import/preview?organization_id=${organizationId}`,token,{method:"POST",body});
      setImportPreview(result);
      setNotice(`تمت معاينة الملف: ${result.valid_count} سجل صالح و${result.invalid_count} سجل يحتاج إلى تصحيح.`);
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  async function commitImport(){
    if(!importPreview?.valid_rows?.length)return;
    setBusy(true);setError("");setNotice("");
    try{
      const result=await apiRequest("/attendance/import/commit",token,{method:"POST",body:JSON.stringify({
        organization_id:Number(organizationId),rows:importPreview.valid_rows
      })});
      setNotice(`تم استيراد ${result.created_count} سجل حضور. الساعات الإضافية تنتظر الاعتماد.`);
      setImportPreview(null);setImportFile(null);
      await loadRows();
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }


  async function downloadTemplate(){
    if(!organizationId||!templateMonth)return;
    setBusy(true);setError("");setNotice("");
    try{
      const [year,month]=templateMonth.split("-").map(Number);
      const employeeQuery=templateEmployeeId?`&employee_id=${templateEmployeeId}`:"";
      const blob=await apiRequest(`/attendance/import/template?organization_id=${organizationId}&year=${year}&month=${month}${employeeQuery}`,token,{responseType:"blob"});
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;link.download=`attendance-template-${templateMonth}.xlsx`;
      document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
      setNotice("تم تنزيل نموذج الحضور والغياب. بعد تعبئته يمكنك رفعه من هذه الصفحة.");
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  function localDateTime(){
    const now=new Date();
    const pad=n=>String(n).padStart(2,"0");
    return {work_date:`${now.getFullYear()}-${pad(now.getMonth()+1)}-${pad(now.getDate())}`,
      time:`${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`};
  }

  async function punchInNow(){
    if(!form.employee_id||!organizationId)return;
    setBusy(true);setError("");setNotice("");
    try{
      const now=localDateTime();
      const result=await apiRequest("/attendance/punch-in",token,{method:"POST",body:JSON.stringify({
        employee_id:Number(form.employee_id),work_date:now.work_date,check_in_time:now.time
      })});
      setNotice(`تم تسجيل الدخول عند ${now.time}. دقائق التأخر: ${result.late_minutes}.`);
      await loadRows();
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  async function punchOutNow(){
    if(!form.employee_id||!organizationId)return;
    setBusy(true);setError("");setNotice("");
    try{
      const now=localDateTime();
      const rows=await apiRequest(`/attendance/records?organization_id=${organizationId}&date_from=${now.work_date}&date_to=${now.work_date}&employee_id=${form.employee_id}`,token);
      const open=rows.find(r=>r.check_in_time&&!r.check_out_time);
      if(!open)throw new Error("لا يوجد تسجيل دخول مفتوح لهذا الموظف اليوم.");
      const result=await apiRequest(`/attendance/records/${open.id}/punch-out`,token,{method:"POST",body:JSON.stringify({check_out_time:now.time})});
      setNotice(`تم تسجيل الخروج. ساعات العمل: ${result.worked_hours}، الإضافي المسجل: ${result.overtime_hours}.`);
      await loadRows();
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  async function submitSchedule(event){
    event.preventDefault();setBusy(true);setError("");setNotice("");
    try{
      const payload={
        organization_id:Number(organizationId),employee_id:scheduleForm.employee_id?Number(scheduleForm.employee_id):null,
        weekday:Number(scheduleForm.weekday),start_time:scheduleForm.start_time,end_time:scheduleForm.end_time,
        break_minutes:Number(scheduleForm.break_minutes),grace_period_minutes:Number(scheduleForm.grace_period_minutes),
        effective_from:scheduleForm.effective_from,effective_to:scheduleForm.effective_to||null
      };
      if(editingScheduleId){
        const {organization_id,...changes}=payload;
        await apiRequest(`/work-schedules/${editingScheduleId}`,token,{method:"PATCH",body:JSON.stringify(changes)});
        setNotice("تم تحديث جدول الدوام.");
      }else{
        await apiRequest("/work-schedules",token,{method:"POST",body:JSON.stringify(payload)});
        setNotice("تم حفظ جدول الدوام الأسبوعي.");
      }
      setEditingScheduleId(null);
      await loadSchedules();
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  function editSchedule(schedule){
    setEditingScheduleId(schedule.id);
    setScheduleForm({
      employee_id:schedule.employee_id?String(schedule.employee_id):"",
      weekday:String(schedule.weekday),start_time:String(schedule.start_time).slice(0,5),
      end_time:String(schedule.end_time).slice(0,5),break_minutes:String(schedule.break_minutes),
      grace_period_minutes:String(schedule.grace_period_minutes),effective_from:schedule.effective_from,
      effective_to:schedule.effective_to||""
    });
    setNotice("تعديل جدول الدوام المحدد.");
  }

  async function deactivateSchedule(id){
    if(!window.confirm("هل تريد إيقاف جدول الدوام؟ سيبقى محفوظاً في السجل التاريخي."))return;
    setBusy(true);setError("");
    try{
      await apiRequest(`/work-schedules/${id}`,token,{method:"DELETE"});
      if(editingScheduleId===id)setEditingScheduleId(null);
      await loadSchedules();
      setNotice("تم إيقاف جدول الدوام مع الاحتفاظ بسجله.");
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  function change(key,value){
    setForm(old=>{
      const next={...old,[key]:value};
      if(key==="status"){
        if(value==="absent"){next.absence_days="1";next.worked_hours="0";}
        else if(value==="partial_absence"){next.absence_days="0.5";}
        else {next.absence_days="0";next.is_paid_absence=true;}
      }
      return next;
    });
  }

  async function submit(event){
    event.preventDefault();setBusy(true);setError("");setNotice("");
    try{
      await apiRequest("/attendance/records",token,{method:"POST",body:JSON.stringify({
        ...form,employee_id:Number(form.employee_id),worked_hours:Number(form.worked_hours),
        overtime_hours:Number(form.overtime_hours),absence_days:Number(form.absence_days)
      })});
      setNotice("تم حفظ سجل الحضور.");
      await loadRows();
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }

  return <div className="attendance-page" dir="rtl">
    <div className="page-heading"><div><small>متابعة الدوام</small><h1>الحضور والغياب</h1><p>تسجيل يومي للحضور والغياب وساعات العمل الإضافية.</p></div><button className="secondary-action" onClick={()=>loadRows().catch(e=>setError(e.message))}><RefreshCw size={16}/> تحديث</button></div>
    {error&&<div className="payroll-alert error">{error}</div>}{notice&&<div className="payroll-alert success">{notice}</div>}
    <div className="payroll-panel">
      <div className="payroll-panel-head"><div><Clock3/><span><b>تسجيل الدخول والخروج</b><small>يُحتسب التأخر بعد فترة السماح، وتُسجل الساعات الفعلية بعد خصم الاستراحة</small></span></div></div>
      <div className="attendance-form">
        <label>الموظف<select value={form.employee_id} onChange={e=>change("employee_id",e.target.value)}><option value="">اختر الموظف</option>{employees.map(e=><option key={e.id} value={e.id}>{e.employee_code} · {e.first_name_ar} {e.last_name_ar}</option>)}</select></label>
        <div className="attendance-actions"><button type="button" className="primary-action" disabled={busy||!form.employee_id||!canWrite} onClick={punchInNow}>تسجيل الدخول الآن</button><button type="button" className="secondary-action" disabled={busy||!form.employee_id||!canWrite} onClick={punchOutNow}>تسجيل الخروج الآن</button></div>
      </div>
    </div>
    <div className="payroll-panel">
      <div className="payroll-panel-head"><div><Clock3/><span><b>تسجيل حركة يومية</b><small>الغياب غير المدفوع لا يخصم إلا وفق إعدادات مجموعة قواعد الأجور</small></span></div></div>
      {canWrite&&<form className="attendance-form" onSubmit={submit}>
        {profile.is_superuser&&<label>المؤسسة<select value={organizationId} onChange={e=>setOrganizationId(e.target.value)}>{organizations.map(o=><option key={o.id} value={o.id}>{o.legal_name}</option>)}</select></label>}
        <label>الموظف<select required value={form.employee_id} onChange={e=>change("employee_id",e.target.value)}><option value="">اختر الموظف</option>{employees.map(e=><option key={e.id} value={e.id}>{e.employee_code} · {e.first_name_ar} {e.last_name_ar}</option>)}</select></label>
        <label>التاريخ<input type="date" required value={form.work_date} onChange={e=>change("work_date",e.target.value)}/></label>
        <label>الحالة<select value={form.status} onChange={e=>change("status",e.target.value)}>{statuses.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
        <label>ساعات العمل<input type="number" min="0" max="24" step="0.25" value={form.worked_hours} onChange={e=>change("worked_hours",e.target.value)}/></label>
        <label>ساعات إضافية<input type="number" min="0" max="24" step="0.25" value={form.overtime_hours} onChange={e=>change("overtime_hours",e.target.value)}/></label>
        {(form.status==="absent"||form.status==="partial_absence")&&<><label>أيام الغياب<input type="number" min="0" max="1" step="0.5" value={form.absence_days} onChange={e=>change("absence_days",e.target.value)}/></label><label className="paid-check"><input type="checkbox" checked={form.is_paid_absence} onChange={e=>change("is_paid_absence",e.target.checked)}/> غياب مدفوع</label></>}
        <label className="attendance-notes">ملاحظات<input value={form.notes} onChange={e=>change("notes",e.target.value)} maxLength="500" placeholder="ملاحظات اختيارية"/></label>
        <div className="attendance-actions"><button className="primary-action" disabled={busy||!form.employee_id}><Save size={16}/> حفظ السجل</button></div>
      </form>}
    </div>
    <div className="payroll-panel">
      <div className="payroll-panel-head"><div><FileDown/><span><b>النموذج الشهري للحضور والغياب</b><small>تنزيل ملف Excel مهيأ بأسماء الموظفين وأيام العمل، ثم تعبئته يدوياً وإعادة رفعه</small></span></div></div>
      <div className="attendance-form">
        <label>الشهر المطلوب<input type="month" required value={templateMonth} onChange={e=>setTemplateMonth(e.target.value)}/></label>
        <label>الموظف<select value={templateEmployeeId} onChange={e=>setTemplateEmployeeId(e.target.value)}><option value="">جميع الموظفين النشطين</option>{employees.map(e=><option key={e.id} value={e.id}>{e.employee_code} · {e.first_name_ar} {e.last_name_ar}</option>)}</select></label>
        <div className="attendance-actions"><button type="button" className="primary-action" disabled={busy||!organizationId||!templateMonth} onClick={downloadTemplate}><FileDown size={16}/> تنزيل نموذج Excel</button></div>
      </div>
      {canWrite&&<form className="attendance-form" onSubmit={previewImport}>
        <label className="attendance-notes">رفع الملف بعد تعبئته<input type="file" accept=".xlsx,.xlsm,.csv" onChange={e=>{setImportFile(e.target.files?.[0]||null);setImportPreview(null);}}/></label>
        <div className="attendance-actions"><button className="secondary-action" disabled={busy||!importFile}><Upload size={16}/> معاينة الملف</button></div>
      </form>}
      {importPreview&&<div className="payroll-table-wrap">
        <p>نتيجة المعاينة: <b>{importPreview.valid_count}</b> سجل صالح، <b>{importPreview.invalid_count}</b> سجل يحتاج إلى تصحيح.</p>
        <table className="payroll-table"><thead><tr><th>السطر</th><th>رمز الموظف</th><th>التاريخ</th><th>الحالة</th><th>النتيجة</th></tr></thead><tbody>
          {importPreview.rows.slice(0,100).map(row=><tr key={row.row_number}><td>{row.row_number}</td><td>{row.employee_code||"—"}</td><td>{row.work_date||"—"}</td><td>{statuses.find(s=>s[0]===row.status)?.[1]||row.status}</td><td>{row.valid?<span className="state-open">صالح</span>:<span className="state-closed">{row.error}</span>}</td></tr>)}
        </tbody></table>
        {importPreview.rows.length>100&&<p>يُعرض أول 100 سطر فقط في المعاينة.</p>}
        <div className="attendance-actions"><button type="button" className="primary-action" disabled={busy||!importPreview.valid_rows.length} onClick={commitImport}>تأكيد استيراد {importPreview.valid_count} سجل</button><button type="button" className="secondary-action" disabled={busy} onClick={()=>setImportPreview(null)}>إلغاء المعاينة</button></div>
      </div>}
    </div>
    <div className="payroll-panel">
      <div className="payroll-panel-head"><div><Clock3/><span><b>جداول الدوام الأسبوعية</b><small>جدول افتراضي للمؤسسة أو جدول خاص بموظف، مع تاريخ بداية السريان</small></span></div></div>
      {canWrite&&<form className="attendance-form" onSubmit={submitSchedule}>
        <label>نطاق الجدول<select value={scheduleForm.employee_id} onChange={e=>setScheduleForm(v=>({...v,employee_id:e.target.value}))}><option value="">كل موظفي المؤسسة</option>{employees.map(e=><option key={e.id} value={e.id}>{e.employee_code} · {e.first_name_ar} {e.last_name_ar}</option>)}</select></label>
        <label>اليوم<select value={scheduleForm.weekday} onChange={e=>setScheduleForm(v=>({...v,weekday:e.target.value}))}>{["الإثنين","الثلاثاء","الأربعاء","الخميس","الجمعة","السبت","الأحد"].map((d,i)=><option key={i} value={i}>{d}</option>)}</select></label>
        <label>بداية الدوام<input type="time" required value={scheduleForm.start_time} onChange={e=>setScheduleForm(v=>({...v,start_time:e.target.value}))}/></label>
        <label>نهاية الدوام<input type="time" required value={scheduleForm.end_time} onChange={e=>setScheduleForm(v=>({...v,end_time:e.target.value}))}/></label>
        <label>مدة الاستراحة (دقيقة)<input type="number" min="0" max="600" value={scheduleForm.break_minutes} onChange={e=>setScheduleForm(v=>({...v,break_minutes:e.target.value}))}/></label>
        <label>فترة السماح (دقيقة)<input type="number" min="0" max="240" value={scheduleForm.grace_period_minutes} onChange={e=>setScheduleForm(v=>({...v,grace_period_minutes:e.target.value}))}/></label>
        <label>ساري من<input type="date" required value={scheduleForm.effective_from} onChange={e=>setScheduleForm(v=>({...v,effective_from:e.target.value}))}/></label>
        <label>ساري إلى<input type="date" value={scheduleForm.effective_to} onChange={e=>setScheduleForm(v=>({...v,effective_to:e.target.value}))}/></label>
        <div className="attendance-actions"><button className="primary-action" disabled={busy||!organizationId}>{editingScheduleId?"حفظ التعديلات":"حفظ جدول الدوام"}</button>{editingScheduleId&&<button type="button" className="secondary-action" onClick={()=>setEditingScheduleId(null)}>إلغاء التعديل</button>}</div>
      </form>}
      <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>النطاق</th><th>اليوم</th><th>الدوام</th><th>الاستراحة</th><th>السماح</th><th>السريان</th>{canWrite&&<th>الإجراءات</th>}</tr></thead><tbody>
        {workSchedules.map(s=><tr key={s.id}><td>{s.employee_id?employees.find(e=>e.id===s.employee_id)?.first_name_ar||s.employee_id:"كل المؤسسة"}</td><td>{["الإثنين","الثلاثاء","الأربعاء","الخميس","الجمعة","السبت","الأحد"][s.weekday]}</td><td>{String(s.start_time).slice(0,5)} — {String(s.end_time).slice(0,5)}</td><td>{s.break_minutes} د</td><td>{s.grace_period_minutes} د</td><td>{s.effective_from} — {s.effective_to||"مفتوح"}</td>{canWrite&&<td><div className="run-actions"><button type="button" className="secondary-action" onClick={()=>editSchedule(s)}>تعديل</button><button type="button" className="secondary-action" disabled={busy} onClick={()=>deactivateSchedule(s.id)}>إيقاف</button></div></td>}</tr>)}
        {!workSchedules.length&&<tr><td colSpan={canWrite?7:6} className="table-empty">لا توجد جداول دوام مسجلة.</td></tr>}
      </tbody></table></div>
    </div>
    <div className="payroll-panel">
      <div className="payroll-panel-head"><div><Search/><span><b>سجلات الفترة</b><small>{records.length} سجل</small></span></div></div>
      <div className="attendance-filters"><label>من تاريخ<input type="date" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/></label><label>إلى تاريخ<input type="date" value={dateTo} onChange={e=>setDateTo(e.target.value)}/></label></div>
      <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>التاريخ</th><th>الموظف</th><th>الحالة</th><th>الدخول</th><th>الخروج</th><th>التأخر</th><th>الخروج المبكر</th><th>ساعات العمل</th><th>إضافي</th><th>اعتماد الإضافي</th><th>الغياب</th><th>الاحتساب</th>{canWrite&&<th>الإجراء</th>}</tr></thead><tbody>
        {records.map(r=><tr key={r.id}><td>{r.work_date}</td><td>{employees.find(e=>e.id===r.employee_id)?.first_name_ar||r.employee_id}</td><td>{statuses.find(s=>s[0]===r.status)?.[1]||r.status}</td><td>{r.check_in_time||"—"}</td><td>{r.check_out_time||"—"}</td><td>{r.late_minutes||0} د</td><td>{r.early_leave_minutes||0} د</td><td>{r.worked_hours}</td><td>{r.overtime_hours}</td><td><span className={r.overtime_approved?"state-open":r.overtime_hours>0?"state-pending":"state-closed"}>{r.overtime_hours>0?(r.overtime_approved?"معتمد":"بانتظار الاعتماد"):"—"}</span></td><td>{r.absence_days}</td><td><span className={r.is_paid_absence?"state-open":"state-closed"}>{r.absence_days>0?(r.is_paid_absence?"مدفوع":"غير مدفوع"):"—"}</span></td>{canWrite&&<td>{r.overtime_hours>0&&(r.overtime_approved?<button type="button" className="secondary-action" disabled={busy} onClick={()=>reopenOvertime(r.id)}>إعادة للمراجعة</button>:<button type="button" className="primary-action" disabled={busy} onClick={()=>approveOvertime(r.id)}>اعتماد الإضافي</button>)}</td>}</tr>)}
        {!records.length&&<tr><td colSpan={canWrite?13:12} className="table-empty">{loading?"جارٍ التحميل...":"لا توجد سجلات في هذه الفترة."}</td></tr>}
      </tbody></table></div>
    </div>
    <div className="payroll-panel">
      <div className="payroll-panel-head"><div><Plus/><span><b>إدارة طلبات الرخص والعطل</b><small>طلب، مراجعة، اعتماد أو رفض — دون افتراض أرصدة أو مدد قانونية تلقائية</small></span></div></div>
      {canWrite&&<form className="attendance-form leave-form" onSubmit={submitLeave}>
        <label>الموظف<select required value={leaveForm.employee_id} onChange={e=>setLeaveForm(f=>({...f,employee_id:e.target.value}))}><option value="">اختر الموظف</option>{employees.map(e=><option key={e.id} value={e.id}>{e.employee_code} · {e.first_name_ar} {e.last_name_ar}</option>)}</select></label>
        <label>نوع الرخصة<select value={leaveForm.leave_type} onChange={e=>setLeaveForm(f=>({...f,leave_type:e.target.value}))}>{[["annual","سنوية"],["sick","مرضية"],["exceptional","استثنائية"],["maternity","أمومة"],["paternity","أبوة"],["unpaid","بدون أجر"],["other","أخرى"]].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
        <label>من تاريخ<input type="date" required value={leaveForm.start_date} onChange={e=>setLeaveForm(f=>({...f,start_date:e.target.value}))}/></label>
        <label>إلى تاريخ<input type="date" required value={leaveForm.end_date} onChange={e=>setLeaveForm(f=>({...f,end_date:e.target.value}))}/></label>
        <label>عدد الأيام<input type="number" min="0.25" max="366" step="0.25" required value={leaveForm.requested_days} onChange={e=>setLeaveForm(f=>({...f,requested_days:e.target.value}))}/></label>
        <label className="paid-check"><input type="checkbox" checked={leaveForm.is_paid} onChange={e=>setLeaveForm(f=>({...f,is_paid:e.target.checked}))}/> رخصة مدفوعة</label>
        <label className="attendance-notes">السبب<input required minLength="3" maxLength="1000" value={leaveForm.reason} onChange={e=>setLeaveForm(f=>({...f,reason:e.target.value}))} placeholder="سبب طلب الرخصة"/></label>
        <div className="attendance-actions"><button className="primary-action" disabled={busy||!leaveForm.employee_id}><Save size={16}/> تسجيل الطلب</button></div>
      </form>}
      <div className="payroll-table-wrap"><table className="payroll-table"><thead><tr><th>الموظف</th><th>النوع</th><th>الفترة</th><th>الأيام</th><th>الأجر</th><th>الحالة</th>{canWrite&&<th>الإجراء</th>}</tr></thead><tbody>
        {leaveRequests.map(r=><tr key={r.id}><td>{employees.find(e=>e.id===r.employee_id)?.first_name_ar||r.employee_id}</td><td>{{annual:"سنوية",sick:"مرضية",exceptional:"استثنائية",maternity:"أمومة",paternity:"أبوة",unpaid:"بدون أجر",other:"أخرى"}[r.leave_type]||r.leave_type}</td><td>{r.start_date} — {r.end_date}</td><td>{r.requested_days}</td><td>{r.is_paid?"مدفوعة":"غير مدفوعة"}</td><td><span className={r.status==="approved"?"state-open":r.status==="rejected"?"state-closed":"state-pending"}>{{pending:"قيد المراجعة",approved:"معتمدة",rejected:"مرفوضة",cancelled:"ملغاة"}[r.status]||r.status}</span></td>{canWrite&&<td>{r.status==="pending"&&<div className="run-actions"><button className="primary-action" disabled={busy} onClick={()=>decideLeave(r.id,"approve")}>اعتماد</button><button className="secondary-action" disabled={busy} onClick={()=>decideLeave(r.id,"reject")}>رفض</button></div>}</td>}</tr>)}
        {!leaveRequests.length&&<tr><td colSpan={canWrite?7:6} className="table-empty">لا توجد طلبات رخص في هذه الفترة.</td></tr>}
      </tbody></table></div>
    </div>
    {loading&&<div className="payroll-loading"><LoaderCircle className="spin"/> جارٍ تحميل الحضور...</div>}
  </div>;
}
