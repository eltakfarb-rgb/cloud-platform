from datetime import datetime, timezone
from typing import Any, Literal, Optional
from uuid import UUID
import re

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, status as http_status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from psycopg.types.json import Json

from auth import current_principal
from db import check_database, get_connection

APP_VERSION = "0.3.0"
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
WRITABLE_ROLES = {"owner", "admin", "developer"}


app = FastAPI(
    title="Cloud Platform API",
    description="Independent multi-cloud control plane with authenticated tenant and project management.",
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)


class Capability(BaseModel):
    name: str
    status: Literal["available", "not_configured"]
    detail: str


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=63, pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    environment: Literal["production", "staging", "development"] = "production"


def _database_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail={"code": "DATABASE_UNAVAILABLE", "message": "The control-plane database is unavailable."})


def _principal_subject(principal: dict[str, Any]) -> str:
    subject = principal.get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "The access token has no valid subject."})
    return subject


def _require_membership(cursor, organization_id: UUID, subject: str, write: bool = False) -> str:
    cursor.execute(
        """SELECT role FROM organization_memberships
           WHERE organization_id = %s AND auth_subject = %s AND status = 'active'""",
        (organization_id, subject),
    )
    membership = cursor.fetchone()
    if not membership:
        raise HTTPException(status_code=404, detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Organization not found."})
    role = membership["role"]
    if write and role not in WRITABLE_ROLES:
        raise HTTPException(status_code=403, detail={"code": "INSUFFICIENT_ROLE", "message": "Your organization role cannot perform this action."})
    return role


@app.get("/", tags=["dashboard"], response_class=HTMLResponse)
def root():
    return HTMLResponse(r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#090b14"><title>Cloud Platform — Control Center</title>
<style>
:root{color-scheme:dark;--bg:#090b14;--line:#252d40;--muted:#8993aa;--text:#f4f6ff;--green:#45d6a0}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 70% -15%,#292052 0,transparent 38%),var(--bg);color:var(--text);font:14px Inter,system-ui,sans-serif}a{color:inherit;text-decoration:none}.shell{min-height:100vh;display:grid;grid-template-columns:240px 1fr}.side{border-right:1px solid var(--line);padding:25px 16px;background:#0c0f19}.brand{display:flex;align-items:center;gap:12px;padding:2px 10px 32px;font-weight:750;font-size:16px}.mark{width:34px;height:34px;border-radius:11px;background:linear-gradient(140deg,#a88aff,#5b43cf);display:grid;place-items:center;font-size:20px}.navlabel{color:#69748d;font-size:10px;letter-spacing:1.5px;font-weight:700;padding:17px 12px 9px}.nav a{display:flex;gap:12px;padding:12px;border-radius:10px;color:#9da7bd;margin:3px 0}.nav a.active{background:#211b3b;color:#d9ceff;box-shadow:inset 2px 0 #9b7aff}.nav a:hover{background:#171d2b;color:white}.sidebottom{margin-top:55px;border:1px solid var(--line);background:#111522;border-radius:13px;padding:14px;color:#9da7bd;font-size:11px}.sidebottom b{display:block;color:#fff;margin:8px 0}.main{min-width:0}.top{height:70px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 34px;background:#0b0e18cc}.muted{color:var(--muted)}.pill{border:1px solid var(--line);border-radius:30px;padding:7px 11px;color:#b4bdd0;font-size:12px}.content{max-width:1400px;margin:auto;padding:34px}.welcome{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:28px}.eyebrow{color:#a993ff;font-size:11px;letter-spacing:1.6px;font-weight:700}.welcome h1{font-size:29px;margin:9px 0 7px}.welcome p{margin:0;color:var(--muted)}.actions{display:flex;gap:10px}.btn{border:1px solid var(--line);background:#151a29;color:#e7eaff;border-radius:9px;padding:10px 14px;font-weight:600;font-size:12px}.btn.primary{background:linear-gradient(120deg,#8868f4,#6446d3);border-color:#9478ff}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}.stat,.panel{border:1px solid var(--line);background:linear-gradient(145deg,#151a29,#101522);border-radius:15px}.stat{padding:18px;min-height:122px}.stathead{display:flex;justify-content:space-between;color:#9aa5bb;font-size:12px}.staticon{width:30px;height:30px;border-radius:9px;background:#292143;color:#b8a5ff;display:grid;place-items:center}.statvalue{font-size:22px;font-weight:700;margin:15px 0 4px}.statnote{font-size:11px;color:#77839c}.section{display:grid;grid-template-columns:1.4fr 1fr;gap:14px;margin-top:16px}.panel{padding:20px}.panelhead{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}.panelhead h2{font-size:14px;margin:0}.statusline{display:flex;align-items:center;justify-content:space-between;padding:14px 0;border-top:1px solid #20283a}.statusname{display:flex;align-items:center;gap:11px}.dot{width:8px;height:8px;border-radius:50%;background:#78839a}.dot.ok{background:var(--green)}.dot.warn{background:#f0b45f}.statusname b{display:block;font-size:12px}.statusname small{display:block;color:var(--muted);font-size:10px;margin-top:4px}.state{font-size:10px;color:#aeb8cb;border:1px solid var(--line);border-radius:20px;padding:5px 9px}.state.ok{color:#7de3bd;border-color:#27624f;background:#10271f}.state.warn{color:#f3c47e;border-color:#72552e;background:#2b2114}.quick{display:grid;grid-template-columns:1fr 1fr;gap:10px}.quick a{padding:14px;border:1px solid var(--line);background:#121827;border-radius:11px}.quick a:hover{border-color:#6956a9}.quick b{display:block;font-size:12px;margin:8px 0 4px}.quick small{color:var(--muted);font-size:10px}.empty{border:1px dashed #343e55;border-radius:11px;padding:22px;text-align:center;color:var(--muted);font-size:12px;line-height:1.7}.empty b{display:block;color:#e5e8f2;margin-bottom:5px}.foot{color:#647089;font-size:10px;text-align:center;padding:24px}
.workspace{margin-top:16px}.authgrid{display:grid;grid-template-columns:1fr 1.3fr;gap:14px}.field{width:100%;background:#0b1020;border:1px solid #303950;color:#f4f6ff;border-radius:9px;padding:11px;margin:6px 0 12px}.field:focus{outline:1px solid #9272ff;border-color:#9272ff}.formlabel{display:block;color:#aab4c8;font-size:11px}.orgitem,.projectitem{border:1px solid #2b3449;background:#111827;border-radius:10px;padding:12px;margin:8px 0;cursor:pointer}.orgitem.selected{border-color:#9272ff;background:#211b3b}.orgitem b,.projectitem b{display:block;font-size:12px}.orgitem small,.projectitem small{color:#8993aa;font-size:10px}.rowform{display:flex;gap:8px;flex-wrap:wrap}.rowform .field{flex:1;min-width:120px}.notice{font-size:11px;color:#aab4c8;min-height:18px;margin:8px 0}.tag{font-size:10px;border:1px solid #343e55;border-radius:20px;padding:4px 8px;color:#b9c3d6}.listempty{color:#8993aa;font-size:12px;padding:16px;text-align:center}@media(max-width:700px){.authgrid{grid-template-columns:1fr}}@media(max-width:900px){.shell{grid-template-columns:74px 1fr}.side{padding:20px 9px}.brand{justify-content:center;padding:2px 0 28px}.brand span,.navlabel,.nav a span,.sidebottom{display:none}.nav a{justify-content:center;padding:13px}.section{grid-template-columns:1fr}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.content{padding:24px 18px}.top{padding:0 18px}}
@media(max-width:560px){.shell{display:block}.side{display:none}.top{height:58px;padding:0 15px}.content{padding:23px 14px}.welcome{display:block}.welcome h1{font-size:24px}.actions{margin-top:16px}.grid{gap:9px}.stat{padding:13px;min-height:110px}.statvalue{font-size:19px}.section{margin-top:10px}.panel{padding:15px}.pill{display:none}}
</style></head><body><div class="shell">
<aside class="side"><div class="brand"><div class="mark">⌁</div><span>CLOUD PLATFORM</span></div><div class="navlabel">WORKSPACE</div><nav class="nav">
<a class="active" href="/">▦ <span>Overview</span></a><a href="/docs">⌘ <span>API Explorer</span></a><a href="/v1/capabilities">◈ <span>Capabilities</span></a>
<div class="navlabel">INFRASTRUCTURE</div><a href="/v1/providers">▤ <span>Providers</span></a><a href="/v1/compute/availability">▣ <span>Compute</span></a><a href="/v1/database/status">◫ <span>Database</span></a></nav>
<div class="sidebottom">PLATFORM STATUS<b>● Control plane online</b>Compute provider connection pending</div></aside>
<main class="main"><header class="top"><div class="muted">Cloud Platform　/　<b style="color:white">Overview</b></div><span class="pill">Control plane · v0.3.0</span></header>
<div class="content"><div class="welcome"><div><div class="eyebrow">CLOUD CONTROL CENTER</div><h1>Welcome to your cloud.</h1><p>Manage your platform, services and infrastructure from one place.</p></div><div class="actions"><a class="btn" href="/docs">API docs ↗</a><a class="btn primary" href="/v1/status">System status ↗</a></div></div>
<div class="grid">
<div class="stat"><div class="stathead"><span>Control Plane</span><span class="staticon">⌘</span></div><div class="statvalue" id="cp">Checking…</div><div class="statnote">API service availability</div></div>
<div class="stat"><div class="stathead"><span>Database</span><span class="staticon">▤</span></div><div class="statvalue" id="db">Checking…</div><div class="statnote">Neon PostgreSQL connection</div></div>
<div class="stat"><div class="stathead"><span>Authentication</span><span class="staticon">⌑</span></div><div class="statvalue" id="auth">Checking…</div><div class="statnote">Managed identity verification</div></div>
<div class="stat"><div class="stathead"><span>Compute</span><span class="staticon">▦</span></div><div class="statvalue" id="compute">Checking…</div><div class="statnote">Real provider adapter status</div></div></div>
<div class="section"><section class="panel"><div class="panelhead"><h2>Platform services</h2><span class="muted" id="updated" style="font-size:11px">Live API check</span></div>
<div class="statusline"><div class="statusname"><i class="dot" id="d-api"></i><div><b>Control plane API</b><small>Request handling and routing</small></div></div><span class="state" id="s-api">Checking</span></div>
<div class="statusline"><div class="statusname"><i class="dot" id="d-db"></i><div><b>PostgreSQL metadata</b><small>Tenant and resource records</small></div></div><span class="state" id="s-db">Checking</span></div>
<div class="statusline"><div class="statusname"><i class="dot" id="d-auth"></i><div><b>Managed authentication</b><small>JWT issuer and signing keys</small></div></div><span class="state" id="s-auth">Checking</span></div>
<div class="statusline"><div class="statusname"><i class="dot" id="d-compute"></i><div><b>Compute provisioning</b><small>Virtual machine provider integration</small></div></div><span class="state" id="s-compute">Checking</span></div></section>
<section class="panel"><div class="panelhead"><h2>Quick access</h2><span class="muted" style="font-size:11px">Developer tools</span></div><div class="quick">
<a href="/docs"><span style="color:#a993ff">⌘</span><b>API Reference</b><small>Explore endpoints</small></a><a href="/redoc"><span style="color:#a993ff">▤</span><b>ReDoc</b><small>API documentation</small></a><a href="/v1/capabilities"><span style="color:#a993ff">◈</span><b>Capabilities</b><small>Available services</small></a><a href="/health"><span style="color:#a993ff">⌁</span><b>Health Check</b><small>Service heartbeat</small></a></div></section></div>
<div class="panel workspace">
<div class="panelhead"><h2>Workspace management</h2><span class="tag" id="sessionState">Signed out</span></div>
<div class="authgrid">
<section>
<div id="authForms">
<div class="eyebrow">NEON MANAGED AUTH</div><h3 style="margin:8px 0">Sign in to your cloud</h3>
<label class="formlabel">Email</label><input class="field" id="authEmail" type="email" autocomplete="email" placeholder="you@example.com">
<label class="formlabel">Password</label><input class="field" id="authPassword" type="password" autocomplete="current-password" placeholder="Your password">
<div id="nameWrap" style="display:none"><label class="formlabel">Name</label><input class="field" id="authName" autocomplete="name" placeholder="Your name"></div>
<div class="rowform"><button class="btn primary" id="signInBtn" type="button">Sign in</button><button class="btn" id="signUpBtn" type="button">Create account</button></div>
<div class="notice" id="authNotice">Your session is handled by Neon Auth. Tokens stay in memory and are not saved in browser storage.</div>
</div>
<div id="signedIn" style="display:none"><div class="eyebrow">AUTHENTICATED SESSION</div><h3 id="userEmail" style="margin:8px 0">Signed in</h3><p class="muted" style="font-size:11px">Your organizations and projects are loaded from the control-plane database.</p><button class="btn" id="signOutBtn" type="button">Sign out</button></div>
</section>
<section>
<div class="panelhead"><h2 style="font-size:13px">Organizations</h2><button class="btn" id="newOrgBtn" type="button" style="display:none">+ New organization</button></div>
<div id="orgList" class="listempty">Sign in to load your organizations.</div>
<div id="orgCreate" style="display:none;border-top:1px solid #252d40;padding-top:12px;margin-top:12px">
<label class="formlabel">Organization name</label><input class="field" id="orgName" placeholder="My organization">
<label class="formlabel">Unique slug (lowercase)</label><input class="field" id="orgSlug" placeholder="my-organization">
<button class="btn primary" id="createOrgBtn" type="button">Create organization</button>
</div>
</section>
</div>
<div id="projectArea" style="display:none;border-top:1px solid #252d40;margin-top:18px;padding-top:16px">
<div class="section" style="margin-top:0">
<section><div class="panelhead"><h2>Projects</h2><button class="btn" id="newProjectBtn" type="button">+ New project</button></div><div id="projectList" class="listempty">Choose an organization.</div>
<div id="projectCreate" style="display:none"><div class="rowform"><input class="field" id="projectName" placeholder="Project name"><input class="field" id="projectSlug" placeholder="project-slug"></div><div class="rowform"><select class="field" id="projectEnv"><option value="production">Production</option><option value="staging">Staging</option><option value="development">Development</option></select><button class="btn primary" id="createProjectBtn" type="button">Create project</button></div></div></section>
<section><div class="panelhead"><h2>Selected project</h2><span class="tag" id="projectState">No project</span></div><div id="resourceList" class="listempty">Select a project to inspect its resources.</div></section>
</div>
<div class="section"><section class="panel"><div class="panelhead"><h2>Provisioning operations</h2><span class="muted" style="font-size:10px">Organization scope</span></div><div id="jobList" class="listempty">Choose an organization.</div></section><section class="panel"><div class="panelhead"><h2>Audit history</h2><span class="muted" style="font-size:10px">Latest events</span></div><div id="auditList" class="listempty">Choose an organization.</div></section></div>
<div class="section"><section class="panel"><div class="panelhead"><h2>Provider connections</h2><span class="muted" style="font-size:10px">Organization scope</span></div><div id="providerList" class="listempty">Choose an organization.</div></section><section class="panel"><div class="panelhead"><h2>Usage summary</h2><span class="muted" style="font-size:10px">Last 30 days</span></div><div id="usageList" class="listempty">Choose an organization.</div></section></div>
<div class="notice" id="workspaceNotice"></div>
</div></div><div class="panel" style="margin-top:15px"><div class="panelhead"><h2>Infrastructure readiness</h2><span class="muted" style="font-size:11px">Verified state</span></div><div class="empty"><b id="readiness">Checking platform configuration…</b><span id="message">Loading verified service information.</span></div></div><div class="foot">CLOUD PLATFORM · MULTI-CLOUD CONTROL PLANE · <span id="year"></span></div></div></main></div>
<script type="module">
import { createAuthClient } from "https://esm.sh/@neon/auth";
const $=id=>document.getElementById(id);function state(k,label,ok){$('s-'+k).textContent=label;$('s-'+k).className='state '+(ok===true?'ok':ok===false?'warn':'');$('d-'+k).className='dot '+(ok===true?'ok':ok===false?'warn':'')}
async function refresh(){try{const [h,s]=await Promise.all([fetch('/health',{cache:'no-store'}),fetch('/v1/status',{cache:'no-store'})]);const health=await h.json(),v=await s.json();$('cp').textContent=health.status==='healthy'?'Online':'Unavailable';$('db').textContent=v.database||'Unknown';$('auth').textContent=v.authentication==='configured'?'Configured':'Pending';$('compute').textContent=v.compute_provisioning==='available'?'Available':'Not ready';state('api','Operational',health.status==='healthy');state('db',v.database||'Unknown',v.database==='connected'||v.database==='healthy');state('auth',v.authentication==='configured'?'Configured':'Not configured',v.authentication==='configured');state('compute',v.compute_provisioning==='available'?'Available':'Not configured',v.compute_provisioning==='available');$('readiness').textContent=v.provider_adapter_configured?'Provider adapter configured':'Provider connection required';$('message').textContent=v.message||'Live control-plane status retrieved.';$('updated').textContent='Updated '+new Date().toLocaleTimeString()}catch(e){$('cp').textContent='Unavailable';$('readiness').textContent='Live status unavailable';$('message').textContent='Could not retrieve status from the API.'}}
$('year').textContent=new Date().getFullYear();refresh();setInterval(refresh,30000);

let authClient=null, accessToken=null, selectedOrg=null, selectedProject=null;
const api=async(path,options={})=>{const headers=Object.assign({"Content-Type":"application/json"},options.headers||{});if(accessToken)headers.Authorization="Bearer "+accessToken;const response=await fetch(path,Object.assign({},options,{headers}));let body={};try{body=await response.json()}catch(e){}if(!response.ok)throw new Error((body.detail&&body.detail.message)||body.message||body.code||("Request failed: "+response.status));return body};
const esc=s=>String(s??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const notice=(id,msg)=>{$(id).textContent=msg};
async function refreshToken(){const token=await authClient.getJWTToken();if(!token)throw new Error("No authenticated access token is available. Please sign in again.");accessToken=token}
async function loadWorkspace(){
 await refreshToken();const me=await api("/v1/auth/me");$("authForms").style.display="none";$("signedIn").style.display="block";$("newOrgBtn").style.display="inline-block";$("sessionState").textContent="Authenticated";$("userEmail").textContent=me.email||"Signed in";const orgs=await api("/v1/organizations");renderOrgs(orgs.items||[]);
}
function renderOrgs(items){const box=$("orgList");if(!items.length){box.innerHTML='<div class="listempty">No organizations yet. Create your first organization.</div>';return}box.innerHTML=items.map(o=>'<div class="orgitem '+(selectedOrg===o.id?'selected':'')+'" data-id="'+esc(o.id)+'"><b>'+esc(o.name)+'</b><small>'+esc(o.slug)+' · '+esc(o.role)+' · '+esc(o.status)+'</small></div>').join("");box.querySelectorAll(".orgitem").forEach(el=>el.addEventListener("click",()=>selectOrganization(el.dataset.id)))}
async function selectOrganization(id){selectedOrg=id;selectedProject=null;$("projectArea").style.display="block";const orgs=await api("/v1/organizations");renderOrgs(orgs.items||[]);const projects=await api("/v1/organizations/"+id+"/projects");$("projectList").innerHTML=(projects.items||[]).length?projects.items.map(p=>'<div class="projectitem" data-id="'+esc(p.id)+'"><b>'+esc(p.name)+'</b><small>'+esc(p.slug)+' · '+esc(p.environment)+' · '+esc(p.status)+'</small></div>').join(""):'<div class="listempty">No projects in this organization yet.</div>'; $("projectList").querySelectorAll(".projectitem").forEach(el=>el.addEventListener("click",()=>selectProject(el.dataset.id)));const [jobs,audit,providers,usage]=await Promise.all([api("/v1/organizations/"+id+"/provisioning-jobs"),api("/v1/organizations/"+id+"/audit-events"),api("/v1/organizations/"+id+"/providers"),api("/v1/organizations/"+id+"/usage")]);$("jobList").innerHTML=(jobs.items||[]).length?jobs.items.map(j=>'<div class="projectitem"><b>'+esc(j.operation)+' · '+esc(j.status)+'</b><small>'+esc(j.created_at||"")+'</small></div>').join(""):'<div class="listempty">No provisioning jobs recorded.</div>';$("auditList").innerHTML=(audit.items||[]).length?audit.items.map(a=>'<div class="projectitem"><b>'+esc(a.action)+'</b><small>'+esc(a.target_type)+' · '+esc(a.created_at||"")+'</small></div>').join(""):'<div class="listempty">No audit events recorded.</div>';$("providerList").innerHTML=(providers.items||[]).length?providers.items.map(p=>'<div class="projectitem"><b>'+esc(p.display_name)+' · '+esc(p.status)+'</b><small>'+esc(p.provider_code)+' · validated '+esc(p.validated_at||"not yet validated")+'</small></div>').join(""):'<div class="listempty">No provider connections registered.</div>';$("usageList").innerHTML=(usage.items||[]).length?usage.items.map(u=>'<div class="projectitem"><b>'+esc(u.metric)+' · '+esc(u.quantity)+' '+esc(u.unit)+'</b><small>'+esc(u.event_count)+' events · last '+esc(u.last_observed_at||"unknown")+'</small></div>').join(""):'<div class="listempty">No usage events recorded for this period.</div>';notice("workspaceNotice","Organization data loaded from the database.");}
async function selectProject(id){selectedProject=id;$("projectState").textContent="Loading";const result=await api("/v1/projects/"+id+"/resources");$("resourceList").innerHTML=(result.items||[]).length?result.items.map(r=>'<div class="projectitem"><b>'+esc(r.name||r.resource_type)+'</b><small>'+esc(r.resource_type)+' · '+esc(r.region||"Region not set")+' · '+esc(r.lifecycle_state)+'</small></div>').join(""):'<div class="listempty">No cloud resources recorded for this project yet.</div>';$("projectState").textContent="Project selected";}
$("signInBtn").addEventListener("click",async()=>{try{notice("authNotice","Signing in…");const result=await authClient.signIn.email({email:$("authEmail").value.trim(),password:$("authPassword").value});if(result.error)throw new Error(result.error.message||"Sign in failed");await loadWorkspace();notice("authNotice","")}catch(e){notice("authNotice",e.message)}});
$("signUpBtn").addEventListener("click",async()=>{try{const name=$("authName").value.trim();if(!name){$("nameWrap").style.display="block";notice("authNotice","Enter your name, then select Create account again.");return}notice("authNotice","Creating account…");const result=await authClient.signUp.email({email:$("authEmail").value.trim(),password:$("authPassword").value,name});if(result.error)throw new Error(result.error.message||"Sign up failed");await loadWorkspace();notice("authNotice","Account created and signed in.")}catch(e){notice("authNotice",e.message)}});
$("newOrgBtn").addEventListener("click",()=>$("orgCreate").style.display=$("orgCreate").style.display==="none"?"block":"none");
$("createOrgBtn").addEventListener("click",async()=>{try{const o=await api("/v1/organizations",{method:"POST",body:JSON.stringify({name:$("orgName").value.trim(),slug:$("orgSlug").value.trim().toLowerCase()})});$("orgCreate").style.display="none";await loadWorkspace();await selectOrganization(o.id);notice("workspaceNotice","Organization created.")}catch(e){notice("workspaceNotice",e.message)}});
$("newProjectBtn").addEventListener("click",()=>$("projectCreate").style.display=$("projectCreate").style.display==="none"?"block":"none");
$("createProjectBtn").addEventListener("click",async()=>{try{await api("/v1/organizations/"+selectedOrg+"/projects",{method:"POST",body:JSON.stringify({name:$("projectName").value.trim(),slug:$("projectSlug").value.trim().toLowerCase(),environment:$("projectEnv").value})});$("projectCreate").style.display="none";await selectOrganization(selectedOrg);notice("workspaceNotice","Project created.")}catch(e){notice("workspaceNotice",e.message)}});
$("signOutBtn").addEventListener("click",async()=>{try{await authClient.signOut()}finally{accessToken=null;selectedOrg=null;selectedProject=null;$("signedIn").style.display="none";$("authForms").style.display="block";$("newOrgBtn").style.display="none";$("projectArea").style.display="none";$("sessionState").textContent="Signed out";$("orgList").textContent="Sign in to load your organizations.";notice("authNotice","Signed out.")}});
(async()=>{try{const cfg=await fetch("/v1/auth/config").then(r=>r.json());if(!cfg.configured||!cfg.auth_url){notice("authNotice","Neon Auth browser URL is not configured. Configure CLOUD_VITE_NEON_AUTH_URL.");return}authClient=createAuthClient(cfg.auth_url);const session=await authClient.getSession();if(session.data?.user){await loadWorkspace()} }catch(e){notice("authNotice","Auth initialization failed: "+e.message)}})();
</script></body></html>""")


@app.get("/health", tags=["system"])
def health():
    return {"status": "healthy", "service": "cloud-platform-api",
            "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/v1/status", tags=["system"])
def status():
    database = check_database()
    return {"control_plane": "operational", "database": database["state"],
            "authentication": "configured" if _auth_configuration_present() else "not_configured",
            "compute_provisioning": "not_configured", "provider_adapter_configured": False,
            "message": "No real infrastructure provider has been connected and validated. No virtual machines can be created yet."}


def _auth_configuration_present() -> bool:
    import os
    return bool(
        (os.getenv("NEON_AUTH_JWKS_URL") or os.getenv("CLOUD_NEON_AUTH_JWKS_URL"))
        and (os.getenv("NEON_AUTH_BASE_URL") or os.getenv("CLOUD_NEON_AUTH_BASE_URL"))
    )


@app.get("/v1/auth/config", tags=["authentication"])
def auth_config():
    import os
    auth_url = os.getenv("VITE_NEON_AUTH_URL") or os.getenv("CLOUD_VITE_NEON_AUTH_URL")
    return {"configured": bool(auth_url), "auth_url": auth_url}


@app.get("/v1/auth/me", tags=["authentication"])
def auth_me(principal: dict[str, Any] = Depends(current_principal)):
    return {
        "authenticated": True,
        "subject": _principal_subject(principal),
        "email": principal.get("email"),
        "email_verified": principal.get("email_verified"),
        "issuer": principal.get("iss"),
        "expires_at": principal.get("exp"),
    }


@app.get("/v1/database/status", tags=["database"])
def database_status():
    return check_database()


@app.get("/v1/capabilities", response_model=list[Capability], tags=["system"])
def capabilities():
    database = check_database()
    return [
        Capability(name="control_plane_api", status="available", detail="FastAPI control-plane endpoints"),
        Capability(name="postgresql_metadata", status="available" if database["reachable"] else "not_configured",
                   detail="PostgreSQL metadata store connectivity" if database["reachable"] else "Requires a reachable PostgreSQL DATABASE_URL"),
        Capability(name="managed_authentication", status="available" if _auth_configuration_present() else "not_configured",
                   detail="Neon Managed Auth JWT verification" if _auth_configuration_present() else "Requires Neon Auth issuer and JWKS configuration"),
        Capability(name="tenant_management", status="available" if database["reachable"] and _auth_configuration_present() else "not_configured",
                   detail="Authenticated organization and project management"),
        Capability(name="compute_provisioning", status="not_configured", detail="Requires a contracted infrastructure provider and validated adapter"),
        Capability(name="billing", status="not_configured", detail="No payment collection or customer billing is enabled"),
    ]


@app.get("/v1/organizations", tags=["organizations"])
def list_organizations(principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT o.id, o.name, o.slug, o.status, m.role, o.created_at
                       FROM organizations o
                       JOIN organization_memberships m ON m.organization_id = o.id
                       WHERE m.auth_subject = %s AND m.status = 'active'
                       ORDER BY o.created_at DESC""",
                    (subject,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.post("/v1/organizations", status_code=http_status.HTTP_201_CREATED, tags=["organizations"])
def create_organization(payload: OrganizationCreate, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO organizations (name, slug)
                       VALUES (%s, %s)
                       RETURNING id, name, slug, status, created_at""",
                    (payload.name.strip(), payload.slug),
                )
                organization = cursor.fetchone()
                cursor.execute(
                    """INSERT INTO organization_memberships (organization_id, auth_subject, role, status)
                       VALUES (%s, %s, 'owner', 'active')""",
                    (organization["id"], subject),
                )
                cursor.execute(
                    """INSERT INTO audit_events (organization_id, actor_subject, action, target_type, target_id, metadata)
                       VALUES (%s, %s, 'organization.created', 'organization', %s, %s)""",
                    (organization["id"], subject, organization["id"], Json({"slug": payload.slug})),
                )
        return {**organization, "role": "owner"}
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail={"code": "SLUG_ALREADY_EXISTS", "message": "An organization with this slug already exists."})
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/projects", tags=["projects"])
def list_projects(organization_id: UUID, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                cursor.execute(
                    """SELECT id, organization_id, name, slug, environment, status, created_at
                       FROM projects WHERE organization_id = %s
                       ORDER BY created_at DESC""",
                    (organization_id,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.post("/v1/organizations/{organization_id}/projects", status_code=http_status.HTTP_201_CREATED, tags=["projects"])
def create_project(organization_id: UUID, payload: ProjectCreate, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject, write=True)
                cursor.execute(
                    """INSERT INTO projects (organization_id, name, slug, environment)
                       VALUES (%s, %s, %s, %s)
                       RETURNING id, organization_id, name, slug, environment, status, created_at""",
                    (organization_id, payload.name.strip(), payload.slug, payload.environment),
                )
                project = cursor.fetchone()
                cursor.execute(
                    """INSERT INTO audit_events (organization_id, actor_subject, action, target_type, target_id, metadata)
                       VALUES (%s, %s, 'project.created', 'project', %s, %s)""",
                    (organization_id, subject, project["id"], psycopg.types.json.Json({"slug": payload.slug, "environment": payload.environment})),
                )
        return project
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail={"code": "PROJECT_SLUG_ALREADY_EXISTS", "message": "A project with this slug already exists in this organization."})
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/providers", tags=["providers"])
def list_organization_providers(
    organization_id: UUID,
    principal: dict[str, Any] = Depends(current_principal),
):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                cursor.execute(
                    """SELECT id, provider_code, display_name, status, capabilities,
                              validated_at, created_at
                       FROM provider_connections
                       WHERE organization_id = %s
                       ORDER BY created_at DESC""",
                    (organization_id,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/usage", tags=["usage"])
def organization_usage(
    organization_id: UUID,
    days: int = Query(default=30, ge=1, le=365),
    principal: dict[str, Any] = Depends(current_principal),
):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                cursor.execute(
                    """SELECT metric, unit, SUM(quantity) AS quantity,
                              COUNT(*) AS event_count,
                              MAX(observed_at) AS last_observed_at
                       FROM usage_events
                       WHERE organization_id = %s
                         AND observed_at >= now() - (%s * interval '1 day')
                       GROUP BY metric, unit
                       ORDER BY metric, unit""",
                    (organization_id, days),
                )
                return {"items": cursor.fetchall(), "window_days": days, "source": "usage_events"}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/provisioning-jobs", tags=["operations"])
def list_provisioning_jobs(
    organization_id: UUID,
    job_status: Optional[Literal["queued", "running", "succeeded", "failed", "cancelled", "retrying"]] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: dict[str, Any] = Depends(current_principal),
):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                filters = ["organization_id = %s"]
                params: list[Any] = [organization_id]
                if job_status:
                    filters.append("status = %s")
                    params.append(job_status)
                params.extend([limit, offset])
                query = (
                    "SELECT id, project_id, resource_id, operation, status, attempts, "
                    "max_attempts, available_at, started_at, finished_at, error_code, created_at "
                    "FROM provisioning_jobs WHERE " + " AND ".join(filters) +
                    " ORDER BY created_at DESC LIMIT %s OFFSET %s"
                )
                cursor.execute(query, tuple(params))
                return {"items": cursor.fetchall(), "limit": limit, "offset": offset}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/organizations/{organization_id}/audit-events", tags=["operations"])
def list_audit_events(
    organization_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: dict[str, Any] = Depends(current_principal),
):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                _require_membership(cursor, organization_id, subject)
                cursor.execute(
                    """SELECT id, actor_subject, action, target_type, target_id,
                              request_id, metadata, created_at
                       FROM audit_events
                       WHERE organization_id = %s
                       ORDER BY created_at DESC
                       LIMIT %s OFFSET %s""",
                    (organization_id, limit, offset),
                )
                return {"items": cursor.fetchall(), "limit": limit, "offset": offset}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/projects/{project_id}/resources", tags=["resources"])
def list_project_resources(project_id: UUID, principal: dict[str, Any] = Depends(current_principal)):
    subject = _principal_subject(principal)
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT organization_id FROM projects WHERE id = %s", (project_id,))
                project = cursor.fetchone()
                if not project:
                    raise HTTPException(status_code=404, detail={"code": "PROJECT_NOT_FOUND", "message": "Project not found."})
                _require_membership(cursor, project["organization_id"], subject)
                cursor.execute(
                    """SELECT id, project_id, provider_connection_id, provider_resource_id,
                              resource_type, name, region, plan_code, lifecycle_state,
                              configuration, created_at, updated_at
                       FROM cloud_resources
                       WHERE project_id = %s
                       ORDER BY created_at DESC""",
                    (project_id,),
                )
                return {"items": cursor.fetchall()}
    except HTTPException:
        raise
    except Exception:
        raise _database_unavailable()


@app.get("/v1/providers", tags=["providers"])
def providers():
    return {"items": [], "status": "no_provider_connected",
            "note": "Only verified provider integrations will appear here."}


@app.get("/v1/compute/availability", tags=["compute"])
def compute_availability():
    return JSONResponse(status_code=503, content={
        "available": False, "code": "PROVIDER_NOT_CONFIGURED",
        "message": "Connect and validate a real infrastructure provider before offering compute resources.",
    })
