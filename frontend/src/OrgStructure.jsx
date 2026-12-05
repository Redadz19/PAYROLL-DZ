import { useEffect, useState } from "react";
import { Building2, Plus, Pencil, Archive, RefreshCw, X, Save, Layers3, BriefcaseBusiness } from "lucide-react";

export default function OrgStructure({ token, profile, apiRequest }) {
  const [tab,setTab]=useState("organizations");
  const [organizations,setOrganizations]=useState([]);
  const [organizationId,setOrganizationId]=useState(profile.organization_id?String(profile.organization_id):"");
  const [departments,setDepartments]=useState([]);
  const [positions,setPositions]=useState([]);
  const [form,setForm]=useState({});
  const [editing,setEditing]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const canManageOrg=profile.is_superuser;
  const canWrite=profile.is_superuser||profile.permissions?.includes("hr:write");

  async function loadAll(){
    setError("");
    const orgs=await apiRequest("/hr/organizations",token);
    setOrganizations(orgs);
    const chosen=organizationId||(profile.organization_id?String(profile.organization_id):(orgs[0]?String(orgs[0].id):""));
    if(chosen!==organizationId)setOrganizationId(chosen);
    if(chosen){
      const [d,p]=await Promise.all([
        apiRequest(`/hr/departments?organization_id=${chosen}`,token),
        apiRequest(`/hr/positions?organization_id=${chosen}`,token)
      ]);
      setDepartments(d);setPositions(p);
    }else{setDepartments([]);setPositions([]);}
  }
  useEffect(()=>{loadAll().catch(e=>setError(e.message));},[token,organizationId]);
  function beginCreate(){setEditing(null);setForm(tab==="organizations"?{legal_name:"",trade_name:"",tax_id:"",registration_number:"",address:"",phone:"",email:""}:{organization_id:organizationId,code:"",name_ar:"",name_fr:"",title_ar:"",title_fr:"",parent_id:""});setError("");setNotice("");}
  function beginEdit(row){
    setEditing(row.id);
    setForm(tab==="organizations"?{legal_name:row.legal_name,trade_name:row.trade_name||"",tax_id:row.tax_id||"",registration_number:row.registration_number||"",address:row.address||"",phone:row.phone||"",email:row.email||""}:tab==="departments"?{code:row.code,name_ar:row.name_ar,name_fr:row.name_fr||"",parent_id:row.parent_id||""}:{code:row.code,title_ar:row.title_ar,title_fr:row.title_fr||""});
    setError("");setNotice("");
  }
  async function submit(e){
    e.preventDefault();setBusy(true);setError("");setNotice("");
    try{
      let path,method,payload={...form};
      if(tab==="organizations"){path=editing?`/hr/organizations/${editing}`:"/hr/organizations";method=editing?"PATCH":"POST";}
      else if(tab==="departments"){path=editing?`/hr/departments/${editing}`:"/hr/departments";method=editing?"PATCH":"POST";if(!editing)payload.organization_id=Number(organizationId);if(payload.parent_id==="")payload.parent_id=null;else if(payload.parent_id)payload.parent_id=Number(payload.parent_id);}
      else{path=editing?`/hr/positions/${editing}`:"/hr/positions";method=editing?"PATCH":"POST";if(!editing)payload.organization_id=Number(organizationId);}
      for(const k of Object.keys(payload))if(payload[k]==="")payload[k]=null;
      await apiRequest(path,token,{method,body:JSON.stringify(payload)});
      setNotice(editing?"تم حفظ التعديلات.":"تمت الإضافة بنجاح.");setEditing(null);setForm({});
      await loadAll();
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  async function archive(row){
    if(!window.confirm("سيتم أرشفة العنصر دون حذف سجلاته. هل تريد المتابعة؟"))return;
    try{await apiRequest(`/hr/${tab}/${row.id}`,token,{method:"DELETE"});setNotice("تمت الأرشفة.");await loadAll();}catch(e){setError(e.message);}
  }
  const rows=tab==="organizations"?organizations:tab==="departments"?departments:positions;
  const tabs=[["organizations","المؤسسات",Building2],["departments","الأقسام",Layers3],["positions","المناصب",BriefcaseBusiness]];
  return <div className="employees-page">
    <div className="page-heading"><div><small>الإعدادات الأساسية</small><h1>المؤسسات والهيكل التنظيمي</h1><p>إدارة المؤسسات والأقسام والمناصب مع أرشفة السجلات بدلاً من حذفها نهائياً.</p></div><button className="add" onClick={loadAll}><RefreshCw/> تحديث</button></div>
    <div className="structure-tabs">{tabs.map(([key,label,Icon])=><button key={key} className={tab===key?"selected":""} onClick={()=>{setTab(key);setEditing(null);setForm({});}}><Icon/>{label}</button>)}</div>
    {tab!=="organizations"&&<div className="employee-toolbar"><select value={organizationId} onChange={e=>setOrganizationId(e.target.value)} disabled={!profile.is_superuser}><option value="">اختر المؤسسة</option>{organizations.map(o=><option key={o.id} value={o.id}>{o.legal_name}</option>)}</select></div>}
    <div className="page-heading"><div><b>{tabs.find(t=>t[0]===tab)?.[1]}</b><p>{rows.length} سجل</p></div>{(tab==="organizations"?canManageOrg:canWrite)&&<button className="add" onClick={beginCreate}><Plus/> إضافة</button>}</div>
    {error&&<div className="employee-alert">{error}<button onClick={()=>setError("")}><X/></button></div>}
    {notice&&<div className="employee-success">{notice}<button onClick={()=>setNotice("")}><X/></button></div>}
    {Object.keys(form).length>0&&<div className="employee-form-panel"><div className="form-panel-title"><b>{editing?"تعديل البيانات":"إضافة سجل جديد"}</b><button onClick={()=>{setForm({});setEditing(null);}}><X/></button></div><form onSubmit={submit}>
      {tab==="organizations"?<>
        <label>الاسم القانوني *<input required value={form.legal_name||""} onChange={e=>setForm({...form,legal_name:e.target.value})}/></label>
        <label>الاسم التجاري<input value={form.trade_name||""} onChange={e=>setForm({...form,trade_name:e.target.value})}/></label>
        <label>رقم التعريف الجبائي<input value={form.tax_id||""} onChange={e=>setForm({...form,tax_id:e.target.value})}/></label>
        <label>رقم السجل<input value={form.registration_number||""} onChange={e=>setForm({...form,registration_number:e.target.value})}/></label>
        <label>الهاتف<input value={form.phone||""} onChange={e=>setForm({...form,phone:e.target.value})}/></label>
        <label>البريد الإلكتروني<input type="email" value={form.email||""} onChange={e=>setForm({...form,email:e.target.value})}/></label>
        <label>العنوان<input value={form.address||""} onChange={e=>setForm({...form,address:e.target.value})}/></label>
      </>:<>
        <label>الرمز *<input required value={form.code||""} onChange={e=>setForm({...form,code:e.target.value})}/></label>
        <label>التسمية بالعربية *<input required value={form.name_ar??form.title_ar??""} onChange={e=>setForm({...form,[tab==="departments"?"name_ar":"title_ar"]:e.target.value})}/></label>
        <label>التسمية بالفرنسية<input value={form.name_fr??form.title_fr??""} onChange={e=>setForm({...form,[tab==="departments"?"name_fr":"title_fr"]:e.target.value})}/></label>
        {tab==="departments"&&<label>القسم الأب<select value={form.parent_id||""} onChange={e=>setForm({...form,parent_id:e.target.value})}><option value="">دون قسم أب</option>{departments.filter(d=>d.id!==editing&&d.is_active).map(d=><option key={d.id} value={d.id}>{d.name_ar}</option>)}</select></label>}
      </>}
      <div className="employee-form-actions"><button type="button" className="cancel" onClick={()=>{setForm({});setEditing(null);}}>إلغاء</button><button className="add" disabled={busy}><Save/>{busy?"جارٍ الحفظ...":"حفظ"}</button></div>
    </form></div>}
    <div className="employee-table-wrap"><table className="employee-table"><thead><tr><th>الرمز / المعرف</th><th>التسمية</th><th>الحالة</th><th>الإجراءات</th></tr></thead><tbody>{rows.map(row=><tr key={row.id}><td><b>{row.code||row.id}</b></td><td><strong>{row.legal_name||row.name_ar||row.title_ar}</strong><small>{row.trade_name||row.name_fr||row.title_fr||row.tax_id||""}</small></td><td><span className={`status-pill ${row.is_active?"active":"suspended"}`}>{row.is_active?"نشط":"مؤرشف"}</span></td><td><div className="row-actions">{(tab==="organizations"?canManageOrg:canWrite)&&<><button title="تعديل" onClick={()=>beginEdit(row)}><Pencil/></button>{row.is_active&&<button title="أرشفة" onClick={()=>archive(row)}><Archive/></button>}</>}</div></td></tr>)}</tbody></table>{rows.length===0&&<div className="table-empty">لا توجد سجلات لعرضها.</div>}</div>
  </div>;
}
