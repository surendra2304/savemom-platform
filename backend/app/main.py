"""FastAPI backend — multi-tenant Employee Management & Wellness Platform.

Tenant isolation: every company-scoped query filters by the caller's company_id
taken from the JWT (never from client input). Super admin (company_id=None) is
the only cross-tenant role and is restricted to /super/* + read-only stats.
"""
from __future__ import annotations
import os, hashlib, hmac, secrets, csv, io
from datetime import datetime, date, timedelta, timezone
from typing import Optional
import jwt
from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session, sessionmaker
from .models import (Base, Company, User, Role, CompanyStatus, Attendance, LeavePolicy,
    LeaveRequest, PermissionRequest, ReqStatus, WellnessGoal, WellnessLog, DataSource,
    Challenge, ChallengeParticipant, AwardRule, Award, AwardTier, Notification,
    Announcement, Holiday, Plan, AuditLog)

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./savemom.db")
SECRET = os.getenv("JWT_SECRET", "dev-only-change-me-in-production")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
app = FastAPI(title="Savemom Employee Management & Wellness Platform API", version="1.0.0",
              description="Multi-tenant HR + wellness API. Swagger UI at /docs, OpenAPI at /openapi.json.")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS","*").split(","),
                   allow_methods=["*"], allow_headers=["*"])

def db():
    s = SessionLocal()
    try: yield s
    finally: s.close()

# ---------- security ----------
def hash_pw(pw: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"
def verify_pw(pw: str, stored: str) -> bool:
    try:
        _, iters, salt, hx = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(dk.hex(), hx)
    except Exception: return False
def make_token(user: User, kind: str, minutes: int) -> str:
    return jwt.encode({"sub": str(user.id), "role": user.role.value, "company_id": user.company_id,
                       "type": kind, "exp": datetime.now(timezone.utc)+timedelta(minutes=minutes)},
                      SECRET, algorithm="HS256")

from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
bearer = HTTPBearer(auto_error=False)
def current_user(creds: Optional[HTTPAuthorizationCredentials]=Depends(bearer), s: Session=Depends(db)) -> User:
    if not creds: raise HTTPException(401, "Missing bearer token")
    try: payload = jwt.decode(creds.credentials, SECRET, algorithms=["HS256"])
    except jwt.PyJWTError: raise HTTPException(401, "Invalid or expired token")
    if payload.get("type") != "access": raise HTTPException(401, "Access token required")
    user = s.get(User, int(payload["sub"]))
    if not user or not user.is_active: raise HTTPException(401, "User inactive or not found")
    return user

def require(*roles: Role):
    def dep(user: User=Depends(current_user)) -> User:
        if user.role not in roles: raise HTTPException(403, f"Requires role: {', '.join(r.value for r in roles)}")
        return user
    return dep
ADMIN = require(Role.company_admin, Role.hr)
APPROVER = require(Role.company_admin, Role.hr, Role.manager)
SUPER = require(Role.super_admin)

def tenant_user(user: User) -> int:
    if user.company_id is None: raise HTTPException(403, "Super admin has no company tenant; use /super endpoints")
    return user.company_id
def audit(s, user, action, detail=""):
    s.add(AuditLog(company_id=user.company_id, actor_id=user.id, action=action, detail=detail))
def notify(s, user_id, company_id, title, body="", kind="info"):
    s.add(Notification(user_id=user_id, company_id=company_id, title=title, body=body, kind=kind))
def paginate(q, s, page, size, order=None):
    total = s.scalar(select(func.count()).select_from(q.subquery()))
    if order is not None: q = q.order_by(order)
    rows = s.scalars(q.offset((page-1)*size).limit(size)).all()
    return rows, {"page": page, "size": size, "total": total, "pages": (total+size-1)//size if size else 0}

# ---------- schemas ----------
class LoginIn(BaseModel): email: str; password: str
class RefreshIn(BaseModel): refresh_token: str
class CompanyIn(BaseModel):
    name: str; slug: str; plan: str="starter"
    admin_email: str; admin_name: str; admin_password: str=Field(min_length=8)
class CompanyPatch(BaseModel): status: Optional[CompanyStatus]=None; plan: Optional[str]=None; features: Optional[dict]=None
class UserIn(BaseModel):
    email: str; full_name: str; password: str=Field(min_length=8); role: Role=Role.employee
    department: str="General"; designation: str="Employee"; manager_id: Optional[int]=None
class UserPatch(BaseModel):
    full_name: Optional[str]=None; department: Optional[str]=None; designation: Optional[str]=None
    role: Optional[Role]=None; manager_id: Optional[int]=None; is_active: Optional[bool]=None
class LeaveIn(BaseModel):
    leave_type: str; start_date: date; end_date: date; reason: str=""
    @field_validator("end_date")
    @classmethod
    def _order(cls, v, info):
        if info.data.get("start_date") and v < info.data["start_date"]: raise ValueError("end_date before start_date")
        return v
class PermissionIn(BaseModel): kind: str; req_date: date; start_time: str; end_time: str; reason: str=""
class DecisionIn(BaseModel): approve: bool; note: str=""
class GoalIn(BaseModel):
    metric: str; target: float=Field(gt=0); scope: str="company"; department: Optional[str]=None
    user_id: Optional[int]=None; period: str="daily"; reminder_window: Optional[str]=None
class WellnessIn(BaseModel):
    log_date: Optional[date]=None; steps: int=Field(default=0, ge=0); sleep_hours: float=Field(default=0, ge=0, le=24)
    water_ml: int=Field(default=0, ge=0); workout_kcal: float=Field(default=0, ge=0)
    breakfast: bool=False; lunch: bool=False; dinner: bool=False; source: DataSource=DataSource.manual
class ChallengeIn(BaseModel): title: str; metric: str="steps"; target: float=Field(gt=0); duration_days: int=25; start_date: Optional[date]=None
class AwardRuleIn(BaseModel):
    name: str; tier: AwardTier; metric: str; threshold: float=Field(ge=0); period: str="monthly"
    scope: str="company"; department: Optional[str]=None; user_id: Optional[int]=None
    points: int=100; reward: Optional[str]=None; auto_distribute: bool=True
class ManualAwardIn(BaseModel): rule_id: int; user_id: int; period_key: Optional[str]=None
class AnnouncementIn(BaseModel): title: str; body: str=""
class HolidayIn(BaseModel): name: str; holiday_date: date
class PolicyIn(BaseModel): leave_type: str; annual_days: float=Field(ge=0)
class PlanIn(BaseModel): name: str; max_employees: int=50; features: dict={}

# ---------- serializers ----------
def u_out(u: User): return {"id":u.id,"email":u.email,"full_name":u.full_name,"role":u.role.value,
    "company_id":u.company_id,"department":u.department,"designation":u.designation,
    "manager_id":u.manager_id,"is_active":u.is_active,"points":u.points,"streak_days":u.streak_days}
def c_out(s,c: Company): return {"id":c.id,"name":c.name,"slug":c.slug,"plan":c.plan,"status":c.status.value,
    "features":c.features,"onboarded_at":c.onboarded_at.isoformat() if c.onboarded_at else None,
    "employee_count":s.scalar(select(func.count()).select_from(User).where(User.company_id==c.id))}
def att_out(a: Attendance): return {"id":a.id,"user_id":a.user_id,"work_date":str(a.work_date),
    "check_in":a.check_in.isoformat() if a.check_in else None,"check_out":a.check_out.isoformat() if a.check_out else None,
    "status":a.status,"hours":a.hours}
def req_out(r): return {"id":r.id,"user_id":r.user_id,"status":r.status.value,"approver_id":r.approver_id,
    **{k:(str(getattr(r,k)) if isinstance(getattr(r,k),date) else getattr(r,k))
       for k in r.__table__.columns.keys() if k not in ("id","user_id","status","approver_id","company_id","created_at")}}

# ---------- health & auth ----------
@app.get("/health", tags=["system"])
def health(): return {"status":"ok","service":"savemom-api","time":datetime.now(timezone.utc).isoformat()}

@app.post("/auth/login", tags=["auth"])
def login(body: LoginIn, s: Session=Depends(db)):
    user = s.scalar(select(User).where(User.email==body.email.lower().strip()))
    if not user or not verify_pw(body.password, user.password_hash): raise HTTPException(401,"Invalid credentials")
    if user.company_id:
        comp = s.get(Company, user.company_id)
        if comp and comp.status != CompanyStatus.active: raise HTTPException(403,f"Company is {comp.status.value}")
    return {"access_token":make_token(user,"access",60),"refresh_token":make_token(user,"refresh",60*24*7),
            "token_type":"bearer","user":u_out(user)}

@app.post("/auth/refresh", tags=["auth"])
def refresh(body: RefreshIn, s: Session=Depends(db)):
    try: payload = jwt.decode(body.refresh_token, SECRET, algorithms=["HS256"])
    except jwt.PyJWTError: raise HTTPException(401,"Invalid refresh token")
    if payload.get("type")!="refresh": raise HTTPException(401,"Refresh token required")
    user = s.get(User, int(payload["sub"]))
    if not user: raise HTTPException(401,"User not found")
    return {"access_token":make_token(user,"access",60),"token_type":"bearer"}

@app.get("/auth/me", tags=["auth"])
def me(user: User=Depends(current_user), s: Session=Depends(db)):
    out = u_out(user)
    if user.manager_id:
        m = s.get(User, user.manager_id); out["manager_name"] = m.full_name if m else None
    if user.company_id:
        c = s.get(Company, user.company_id); out["company_name"] = c.name if c else None
    return out

@app.post("/auth/logout", tags=["auth"])
def logout(user: User=Depends(current_user)): return {"detail":"Logged out (stateless JWT: discard tokens client-side)"}

# ---------- super admin ----------
@app.get("/super/stats", tags=["super-admin"])
def super_stats(user: User=Depends(SUPER), s: Session=Depends(db)):
    return {"companies":s.scalar(select(func.count()).select_from(Company)),
            "employees":s.scalar(select(func.count()).select_from(User).where(User.company_id.is_not(None))),
            "active_companies":s.scalar(select(func.count()).select_from(Company).where(Company.status==CompanyStatus.active)),
            "awards_issued":s.scalar(select(func.count()).select_from(Award))}

@app.get("/super/companies", tags=["super-admin"])
def list_companies(user: User=Depends(SUPER), s: Session=Depends(db), search: str="",
                   status: Optional[CompanyStatus]=None, page: int=Query(1,ge=1), size: int=Query(20,ge=1,le=100)):
    q = select(Company)
    if search: q = q.where(Company.name.ilike(f"%{search}%"))
    if status: q = q.where(Company.status==status)
    rows, meta = paginate(q, s, page, size, Company.id)
    return {"items":[c_out(s,c) for c in rows], **meta}

@app.post("/super/companies", status_code=201, tags=["super-admin"])
def onboard_company(body: CompanyIn, user: User=Depends(SUPER), s: Session=Depends(db)):
    """Onboard a company + initial company admin + default leave/wellness/award policies."""
    if s.scalar(select(Company).where(Company.slug==body.slug)): raise HTTPException(409,"Slug already exists")
    if s.scalar(select(User).where(User.email==body.admin_email.lower())): raise HTTPException(409,"Admin email already exists")
    comp = Company(name=body.name, slug=body.slug, plan=body.plan); s.add(comp); s.flush()
    admin = User(company_id=comp.id, email=body.admin_email.lower(), password_hash=hash_pw(body.admin_password),
                 full_name=body.admin_name, role=Role.company_admin, department="Administration", designation="Company Admin")
    s.add(admin)
    for lt, days in [("casual",12),("sick",10),("earned",15)]:
        s.add(LeavePolicy(company_id=comp.id, leave_type=lt, annual_days=days))
    for metric, target, window in [("steps",6000,None),("sleep_hours",7,None),("water_ml",2500,None),
                                   ("workout_kcal",100,None),("meal_reminder",3,"08:00-09:00 / 13:00-14:00 / 19:00-20:00")]:
        s.add(WellnessGoal(company_id=comp.id, metric=metric, target=target, reminder_window=window))
    for name, tier, thr, pts in [("Silver Wellness Star",AwardTier.silver,50,100),
                                 ("Gold Wellness Champion",AwardTier.gold,75,250),
                                 ("Diamond Wellness Legend",AwardTier.diamond,90,500)]:
        s.add(AwardRule(company_id=comp.id, name=name, tier=tier, metric="wellness_score", threshold=thr, points=pts))
    audit(s, user, "company.onboard", f"{comp.name} ({comp.slug}) admin={body.admin_email}")
    s.commit(); s.refresh(comp)
    return {**c_out(s,comp), "admin_email":body.admin_email,
            "invite_link":f"https://portal.example.com/invite/{comp.slug}/{secrets.token_hex(8)}",
            "note":"Invite link is a placeholder token; email delivery is not wired (documented gap)."}

@app.patch("/super/companies/{company_id}", tags=["super-admin"])
def patch_company(company_id: int, body: CompanyPatch, user: User=Depends(SUPER), s: Session=Depends(db)):
    comp = s.get(Company, company_id)
    if not comp: raise HTTPException(404,"Company not found")
    for k,v in body.model_dump(exclude_none=True).items(): setattr(comp,k,v)
    audit(s,user,"company.update",f"{comp.slug}: {body.model_dump(exclude_none=True)}"); s.commit()
    return c_out(s,comp)

@app.get("/super/plans", tags=["super-admin"])
def list_plans(user: User=Depends(SUPER), s: Session=Depends(db)):
    return [{"id":p.id,"name":p.name,"max_employees":p.max_employees,"features":p.features} for p in s.scalars(select(Plan)).all()]
@app.post("/super/plans", status_code=201, tags=["super-admin"])
def create_plan(body: PlanIn, user: User=Depends(SUPER), s: Session=Depends(db)):
    p = Plan(**body.model_dump()); s.add(p); audit(s,user,"plan.create",body.name); s.commit(); s.refresh(p)
    return {"id":p.id,"name":p.name,"max_employees":p.max_employees,"features":p.features}

@app.get("/super/audit-logs", tags=["super-admin"])
def super_audit(user: User=Depends(SUPER), s: Session=Depends(db), page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    rows, meta = paginate(select(AuditLog), s, page, size, AuditLog.id.desc())
    return {"items":[{"id":a.id,"company_id":a.company_id,"actor_id":a.actor_id,"action":a.action,
            "detail":a.detail,"created_at":a.created_at.isoformat()} for a in rows], **meta}

@app.post("/super/templates/award-rules", status_code=201, tags=["super-admin"])
def create_template(body: AwardRuleIn, user: User=Depends(SUPER), s: Session=Depends(db)):
    """Global award template (company_id=0 sentinel stored on first company? No: templates live with is_template and company_id of platform=0 via nullable workaround)."""
    # Templates are stored against a dedicated platform company if present, else rejected with guidance.
    platform = s.scalar(select(Company).where(Company.slug=="platform"))
    if not platform: raise HTTPException(409,"No platform template company seeded")
    r = AwardRule(company_id=platform.id, is_template=True, **body.model_dump()); s.add(r)
    audit(s,user,"template.award_rule.create",body.name); s.commit(); s.refresh(r)
    return {"id":r.id,"name":r.name,"tier":r.tier.value,"is_template":True}

# ---------- employees ----------
@app.get("/employees", tags=["employees"])
def list_employees(user: User=Depends(current_user), s: Session=Depends(db), search: str="",
                   department: str="", role: Optional[Role]=None, sort: str="id",
                   page: int=Query(1,ge=1), size: int=Query(20,ge=1,le=100)):
    cid = tenant_user(user)
    q = select(User).where(User.company_id==cid)
    if user.role==Role.employee: q = q.where(User.id==user.id)  # employees see only themselves in directory listing
    if user.role==Role.manager: q = q.where((User.manager_id==user.id)|(User.id==user.id))
    if search: q = q.where(User.full_name.ilike(f"%{search}%")|User.email.ilike(f"%{search}%"))
    if department: q = q.where(User.department==department)
    if role: q = q.where(User.role==role)
    order = {"id":User.id,"name":User.full_name,"points":User.points.desc()}.get(sort, User.id)
    rows, meta = paginate(q, s, page, size, order)
    return {"items":[u_out(u) for u in rows], **meta}

@app.post("/employees", status_code=201, tags=["employees"])
def create_employee(body: UserIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid = tenant_user(user)
    if body.role==Role.super_admin: raise HTTPException(403,"Cannot create super admin inside a company")
    if s.scalar(select(User).where(User.email==body.email.lower())): raise HTTPException(409,"Email already exists")
    if body.manager_id:
        m = s.get(User, body.manager_id)
        if not m or m.company_id!=cid: raise HTTPException(404,"Manager not found in your company")
    u = User(company_id=cid, email=body.email.lower(), password_hash=hash_pw(body.password),
             full_name=body.full_name, role=body.role, department=body.department,
             designation=body.designation, manager_id=body.manager_id)
    s.add(u); audit(s,user,"employee.create",body.email); s.commit(); s.refresh(u); return u_out(u)

@app.get("/employees/{user_id}", tags=["employees"])
def get_employee(user_id: int, user: User=Depends(current_user), s: Session=Depends(db)):
    cid = tenant_user(user)
    u = s.get(User, user_id)
    if not u or u.company_id!=cid: raise HTTPException(404,"Employee not found")  # cross-tenant = 404, no existence leak
    if user.role==Role.employee and u.id!=user.id: raise HTTPException(403,"Employees can view only their own profile")
    return u_out(u)

@app.patch("/employees/{user_id}", tags=["employees"])
def patch_employee(user_id: int, body: UserPatch, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid = tenant_user(user); u = s.get(User, user_id)
    if not u or u.company_id!=cid: raise HTTPException(404,"Employee not found")
    for k,v in body.model_dump(exclude_none=True).items(): setattr(u,k,v)
    audit(s,user,"employee.update",f"{u.email}: {body.model_dump(exclude_none=True)}"); s.commit(); return u_out(u)

# ---------- attendance ----------
@app.post("/attendance/check-in", tags=["attendance"])
def check_in(user: User=Depends(current_user), s: Session=Depends(db)):
    cid = tenant_user(user); today = date.today()
    existing = s.scalar(select(Attendance).where(Attendance.user_id==user.id, Attendance.work_date==today))
    if existing and existing.check_in: raise HTTPException(409,"Already checked in today (duplicate prevented)")
    now = datetime.now(timezone.utc)
    status = "late" if now.hour>=10 else "present"
    if existing: existing.check_in=now; existing.status=status; a=existing
    else:
        a = Attendance(company_id=cid,user_id=user.id,work_date=today,check_in=now,status=status); s.add(a)
    s.commit(); s.refresh(a); return att_out(a)

@app.post("/attendance/check-out", tags=["attendance"])
def check_out(user: User=Depends(current_user), s: Session=Depends(db)):
    tenant_user(user); today=date.today()
    a = s.scalar(select(Attendance).where(Attendance.user_id==user.id, Attendance.work_date==today))
    if not a or not a.check_in: raise HTTPException(409,"No check-in found for today")
    if a.check_out: raise HTTPException(409,"Already checked out today")
    a.check_out = datetime.now(timezone.utc)
    if a.hours is not None and a.hours < 4: a.status="half_day"
    s.commit(); s.refresh(a); return att_out(a)

@app.get("/attendance", tags=["attendance"])
def list_attendance(user: User=Depends(current_user), s: Session=Depends(db), user_id: Optional[int]=None,
                    month: Optional[str]=None, page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    cid = tenant_user(user)
    q = select(Attendance).where(Attendance.company_id==cid)
    if user.role==Role.employee: q = q.where(Attendance.user_id==user.id)
    elif user_id: q = q.where(Attendance.user_id==user_id)
    if month:
        y,m = map(int, month.split("-"))
        lo=date(y,m,1); hi=date(y+ (m==12), m%12+1, 1)
        q = q.where(Attendance.work_date>=lo, Attendance.work_date<hi)
    rows, meta = paginate(q, s, page, size, Attendance.work_date.desc())
    return {"items":[att_out(a) for a in rows], **meta,
            "total_hours":round(sum(a.hours or 0 for a in rows),2)}

@app.get("/attendance/summary", tags=["attendance"])
def attendance_summary(user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user); today=date.today()
    q = select(Attendance).where(Attendance.company_id==cid, Attendance.work_date==today)
    rows = s.scalars(q).all() if user.role!=Role.employee else [a for a in s.scalars(q).all() if a.user_id==user.id]
    return {"date":str(today),"present":len([a for a in rows if a.check_in]),
            "checked_out":len([a for a in rows if a.check_out]),
            "missing_checkin_user_ids":[u.id for u in s.scalars(select(User).where(User.company_id==cid,User.is_active==True)).all()
                                        if u.id not in {a.user_id for a in rows}] if user.role in (Role.hr,Role.company_admin,Role.manager) else []}

# ---------- leave & permissions ----------
def balances(s, user):
    year = date.today().year; out=[]
    for p in s.scalars(select(LeavePolicy).where(LeavePolicy.company_id==user.company_id)).all():
        used = s.scalar(select(func.coalesce(func.sum(LeaveRequest.days),0)).where(
            LeaveRequest.user_id==user.id, LeaveRequest.leave_type==p.leave_type,
            LeaveRequest.status==ReqStatus.approved,
            LeaveRequest.start_date>=date(year,1,1), LeaveRequest.start_date<date(year+1,1,1))) or 0
        pending = s.scalar(select(func.coalesce(func.sum(LeaveRequest.days),0)).where(
            LeaveRequest.user_id==user.id, LeaveRequest.leave_type==p.leave_type,
            LeaveRequest.status==ReqStatus.pending)) or 0
        out.append({"leave_type":p.leave_type,"annual_days":p.annual_days,"used":float(used),
                    "pending":float(pending),"available":float(p.annual_days-used)})
    return out

@app.get("/leave/balances", tags=["leave"])
def leave_balances(user: User=Depends(current_user), s: Session=Depends(db)):
    tenant_user(user); return {"balances":balances(s,user),
        "policies":[{"leave_type":p.leave_type,"annual_days":p.annual_days}
                    for p in s.scalars(select(LeavePolicy).where(LeavePolicy.company_id==user.company_id)).all()]}

@app.put("/leave/policies", tags=["leave"])
def upsert_policy(body: PolicyIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user)
    p = s.scalar(select(LeavePolicy).where(LeavePolicy.company_id==cid, LeavePolicy.leave_type==body.leave_type))
    if p: p.annual_days=body.annual_days
    else: p=LeavePolicy(company_id=cid,**body.model_dump()); s.add(p)
    audit(s,user,"leave.policy.update",f"{body.leave_type}={body.annual_days}"); s.commit()
    return {"leave_type":p.leave_type,"annual_days":p.annual_days}

@app.post("/leave", status_code=201, tags=["leave"])
def apply_leave(body: LeaveIn, user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user); days=(body.end_date-body.start_date).days+1
    bal = {b["leave_type"]:b for b in balances(s,user)}
    if body.leave_type not in bal: raise HTTPException(422,f"Unknown leave type '{body.leave_type}' for this company")
    if days > bal[body.leave_type]["available"]: raise HTTPException(422,"Insufficient leave balance")
    overlap = s.scalar(select(LeaveRequest).where(LeaveRequest.user_id==user.id,
        LeaveRequest.status.in_([ReqStatus.pending,ReqStatus.approved]),
        LeaveRequest.start_date<=body.end_date, LeaveRequest.end_date>=body.start_date))
    if overlap: raise HTTPException(409,"Overlapping leave request exists")
    r = LeaveRequest(company_id=cid,user_id=user.id,days=days,**body.model_dump()); s.add(r); s.flush()
    for approver in approvers_for(s,user):
        notify(s,approver.id,cid,"Leave request",f"{user.full_name} applied for {body.leave_type} leave ({days}d)","leave")
    s.commit(); s.refresh(r); return req_out(r)

def approvers_for(s, user):
    out=[]
    if user.manager_id:
        m=s.get(User,user.manager_id)
        if m: out.append(m)
    out += s.scalars(select(User).where(User.company_id==user.company_id, User.role.in_([Role.hr,Role.company_admin]))).all()
    return {u.id:u for u in out}.values()

@app.get("/leave", tags=["leave"])
def list_leave(user: User=Depends(current_user), s: Session=Depends(db), status: Optional[ReqStatus]=None,
               page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    cid=tenant_user(user); q=select(LeaveRequest).where(LeaveRequest.company_id==cid)
    if user.role==Role.employee: q=q.where(LeaveRequest.user_id==user.id)
    elif user.role==Role.manager:
        team=[u.id for u in s.scalars(select(User).where(User.manager_id==user.id)).all()]+[user.id]
        q=q.where(LeaveRequest.user_id.in_(team))
    if status: q=q.where(LeaveRequest.status==status)
    rows,meta=paginate(q,s,page,size,LeaveRequest.id.desc())
    return {"items":[req_out(r) for r in rows],**meta}

def decide(s, user, req, approve, kind):
    if req.user_id==user.id: raise HTTPException(403,"Cannot approve your own request")
    if user.role==Role.manager:
        requester=s.get(User,req.user_id)
        if not requester or requester.manager_id!=user.id: raise HTTPException(403,"Manager can decide only direct reports' requests")
    if req.status!=ReqStatus.pending: raise HTTPException(409,f"Request already {req.status.value}")
    req.status=ReqStatus.approved if approve else ReqStatus.rejected; req.approver_id=user.id
    notify(s,req.user_id,req.company_id,f"{kind} {req.status.value}",f"Your {kind} request was {req.status.value}",kind)
    audit(s,user,f"{kind}.{'approve' if approve else 'reject'}",f"request {req.id} user {req.user_id}")

@app.post("/leave/{req_id}/decision", tags=["leave"])
def decide_leave(req_id:int, body:DecisionIn, user:User=Depends(APPROVER), s:Session=Depends(db)):
    cid=tenant_user(user); r=s.get(LeaveRequest,req_id)
    if not r or r.company_id!=cid: raise HTTPException(404,"Leave request not found")
    decide(s,user,r,body.approve,"leave"); s.commit(); return req_out(r)

@app.post("/leave/{req_id}/cancel", tags=["leave"])
def cancel_leave(req_id:int, user:User=Depends(current_user), s:Session=Depends(db)):
    cid=tenant_user(user); r=s.get(LeaveRequest,req_id)
    if not r or r.company_id!=cid or r.user_id!=user.id: raise HTTPException(404,"Leave request not found")
    if r.status not in (ReqStatus.pending,ReqStatus.approved) or r.start_date<date.today():
        raise HTTPException(409,"Only upcoming pending/approved leave can be cancelled")
    r.status=ReqStatus.cancelled; s.commit(); return req_out(r)

@app.post("/permissions", status_code=201, tags=["permissions"])
def apply_permission(body: PermissionIn, user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user)
    if body.kind not in ("late_arrival","early_departure","short_absence"): raise HTTPException(422,"Invalid permission kind")
    r=PermissionRequest(company_id=cid,user_id=user.id,**body.model_dump()); s.add(r); s.flush()
    for a in approvers_for(s,user): notify(s,a.id,cid,"Permission request",f"{user.full_name}: {body.kind} on {body.req_date}","permission")
    s.commit(); s.refresh(r); return req_out(r)

@app.get("/permissions", tags=["permissions"])
def list_permissions(user: User=Depends(current_user), s: Session=Depends(db), status: Optional[ReqStatus]=None,
                     page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    cid=tenant_user(user); q=select(PermissionRequest).where(PermissionRequest.company_id==cid)
    if user.role==Role.employee: q=q.where(PermissionRequest.user_id==user.id)
    elif user.role==Role.manager:
        team=[u.id for u in s.scalars(select(User).where(User.manager_id==user.id)).all()]+[user.id]
        q=q.where(PermissionRequest.user_id.in_(team))
    if status: q=q.where(PermissionRequest.status==status)
    rows,meta=paginate(q,s,page,size,PermissionRequest.id.desc())
    return {"items":[req_out(r) for r in rows],**meta}

@app.post("/permissions/{req_id}/decision", tags=["permissions"])
def decide_permission(req_id:int, body:DecisionIn, user:User=Depends(APPROVER), s:Session=Depends(db)):
    cid=tenant_user(user); r=s.get(PermissionRequest,req_id)
    if not r or r.company_id!=cid: raise HTTPException(404,"Permission request not found")
    decide(s,user,r,body.approve,"permission"); s.commit(); return req_out(r)

@app.post("/permissions/{req_id}/cancel", tags=["permissions"])
def cancel_permission(req_id:int, user:User=Depends(current_user), s:Session=Depends(db)):
    cid=tenant_user(user); r=s.get(PermissionRequest,req_id)
    if not r or r.company_id!=cid or r.user_id!=user.id: raise HTTPException(404,"Permission request not found")
    if r.status!=ReqStatus.pending: raise HTTPException(409,"Only pending permission requests can be cancelled")
    r.status=ReqStatus.cancelled; s.commit(); return req_out(r)

# ---------- wellness ----------
def effective_goals(s, user):
    goals=s.scalars(select(WellnessGoal).where(WellnessGoal.company_id==user.company_id,
                                               WellnessGoal.is_active==True)).all()
    best={}
    rank={"company":1,"department":2,"individual":3}
    for g in goals:
        if g.scope=="department" and g.department!=user.department: continue
        if g.scope=="individual" and g.user_id!=user.id: continue
        if g.metric not in best or rank[g.scope]>rank[best[g.metric].scope]: best[g.metric]=g
    return best

def score_for(log: WellnessLog, goals: dict) -> float:
    if not log: return 0.0
    parts=[]
    vals={"steps":log.steps,"sleep_hours":log.sleep_hours,"water_ml":log.water_ml,"workout_kcal":log.workout_kcal}
    for metric,val in vals.items():
        if metric in goals and goals[metric].target>0: parts.append(min(val/goals[metric].target,1.0))
    meals=sum([log.breakfast,log.lunch,log.dinner])/3; parts.append(meals)
    return round(100*sum(parts)/len(parts),1) if parts else 0.0

@app.get("/wellness/goals", tags=["wellness"])
def list_goals(user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user)
    rows=s.scalars(select(WellnessGoal).where(WellnessGoal.company_id==cid)).all()
    return {"items":[{"id":g.id,"metric":g.metric,"target":g.target,"scope":g.scope,"department":g.department,
            "user_id":g.user_id,"period":g.period,"reminder_window":g.reminder_window,"is_active":g.is_active} for g in rows],
            "effective_for_me":{m:{"target":g.target,"scope":g.scope,"period":g.period,"reminder_window":g.reminder_window}
                                for m,g in effective_goals(s,user).items()}}

@app.post("/wellness/goals", status_code=201, tags=["wellness"])
def create_goal(body: GoalIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user)
    if body.scope not in ("company","department","individual"): raise HTTPException(422,"scope must be company|department|individual")
    if body.scope=="department" and not body.department: raise HTTPException(422,"department required for department scope")
    if body.scope=="individual":
        t=s.get(User,body.user_id or 0)
        if not t or t.company_id!=cid: raise HTTPException(404,"Target employee not in your company")
    g=WellnessGoal(company_id=cid,**body.model_dump()); s.add(g)
    audit(s,user,"wellness.goal.create",f"{body.metric}={body.target} scope={body.scope}"); s.commit(); s.refresh(g)
    return {"id":g.id,"metric":g.metric,"target":g.target,"scope":g.scope}

@app.patch("/wellness/goals/{goal_id}", tags=["wellness"])
def patch_goal(goal_id:int, body:GoalIn, user:User=Depends(ADMIN), s:Session=Depends(db)):
    cid=tenant_user(user); g=s.get(WellnessGoal,goal_id)
    if not g or g.company_id!=cid: raise HTTPException(404,"Goal not found")
    for k,v in body.model_dump().items(): setattr(g,k,v)
    audit(s,user,"wellness.goal.update",f"{g.metric}={g.target}"); s.commit()
    return {"id":g.id,"metric":g.metric,"target":g.target,"scope":g.scope}

@app.delete("/wellness/goals/{goal_id}", tags=["wellness"])
def delete_goal(goal_id:int, user:User=Depends(ADMIN), s:Session=Depends(db)):
    cid=tenant_user(user); g=s.get(WellnessGoal,goal_id)
    if not g or g.company_id!=cid: raise HTTPException(404,"Goal not found")
    g.is_active=False; audit(s,user,"wellness.goal.deactivate",g.metric); s.commit()
    return {"detail":"Goal deactivated"}

@app.post("/wellness/logs", status_code=201, tags=["wellness"])
def log_wellness(body: WellnessIn, user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user); d=body.log_date or date.today()
    log=s.scalar(select(WellnessLog).where(WellnessLog.user_id==user.id, WellnessLog.log_date==d,
                                           WellnessLog.source==body.source))
    data=body.model_dump(exclude={"log_date"})
    if log:
        for k,v in data.items(): setattr(log,k,v)
    else:
        log=WellnessLog(company_id=cid,user_id=user.id,log_date=d,**data); s.add(log)
    s.flush()
    # update challenge progress + streak
    for p in s.scalars(select(ChallengeParticipant).where(ChallengeParticipant.user_id==user.id)).all():
        ch=s.get(Challenge,p.challenge_id)
        if ch and ch.is_active:
            p.progress=float(getattr(log, ch.metric, 0) or 0) if ch.metric in ("steps","water_ml","workout_kcal","sleep_hours") else p.progress
    goals=effective_goals(s,user); sc=score_for(log,goals)
    issued=evaluate_awards(s,user,period_key=d.strftime("%Y-%m"))
    s.commit(); s.refresh(log)
    return {"id":log.id,"log_date":str(d),"source":log.source.value,"steps":log.steps,"sleep_hours":log.sleep_hours,
            "water_ml":log.water_ml,"workout_kcal":log.workout_kcal,"breakfast":log.breakfast,"lunch":log.lunch,
            "dinner":log.dinner,"wellness_score":sc,"awards_auto_issued":issued}

@app.get("/wellness/dashboard", tags=["wellness"])
def wellness_dashboard(user: User=Depends(current_user), s: Session=Depends(db), days: int=Query(7,ge=1,le=90)):
    tenant_user(user); goals=effective_goals(s,user); today=date.today()
    logs=s.scalars(select(WellnessLog).where(WellnessLog.user_id==user.id,
        WellnessLog.log_date>today-timedelta(days=days)).order_by(WellnessLog.log_date)).all()
    today_log=next((l for l in logs if l.log_date==today),None)
    def ring(metric,val):
        g=goals.get(metric); t=g.target if g else None
        return {"value":val,"target":t,"percent":round(min(100,100*val/t),1) if t else None,
                "source":today_log.source.value if today_log else None}
    weekly=[{"date":str(l.log_date),"score":score_for(l,goals),"steps":l.steps,"source":l.source.value} for l in logs]
    return {"date":str(today),"wellness_score":score_for(today_log,goals) if today_log else 0,
            "rings":{"steps":ring("steps",today_log.steps if today_log else 0),
                     "sleep_hours":ring("sleep_hours",today_log.sleep_hours if today_log else 0),
                     "water_ml":ring("water_ml",today_log.water_ml if today_log else 0),
                     "workout_kcal":ring("workout_kcal",today_log.workout_kcal if today_log else 0)},
            "meals":{"breakfast":bool(today_log and today_log.breakfast),"lunch":bool(today_log and today_log.lunch),
                     "dinner":bool(today_log and today_log.dinner),
                     "reminder_window":goals["meal_reminder"].reminder_window if "meal_reminder" in goals else None},
            "data_source_note":"source=auto means wearable/mobile-health measured; source=manual means user-entered.",
            "history":weekly,"points":user.points,"streak_days":user.streak_days}

@app.get("/wellness/history", tags=["wellness"])
def wellness_history(user: User=Depends(current_user), s: Session=Depends(db),
                     page: int=Query(1,ge=1), size: int=Query(30,ge=1,le=200)):
    tenant_user(user)
    rows,meta=paginate(select(WellnessLog).where(WellnessLog.user_id==user.id),s,page,size,WellnessLog.log_date.desc())
    goals=effective_goals(s,user)
    return {"items":[{"log_date":str(l.log_date),"steps":l.steps,"sleep_hours":l.sleep_hours,"water_ml":l.water_ml,
            "workout_kcal":l.workout_kcal,"source":l.source.value,"score":score_for(l,goals)} for l in rows],**meta}

@app.get("/wellness/analytics", tags=["wellness"])
def wellness_analytics(user: User=Depends(APPROVER), s: Session=Depends(db), days: int=Query(30,ge=1,le=365)):
    cid=tenant_user(user); since=date.today()-timedelta(days=days)
    logs=s.scalars(select(WellnessLog).where(WellnessLog.company_id==cid,WellnessLog.log_date>=since)).all()
    participants=len({l.user_id for l in logs})
    total=s.scalar(select(func.count()).select_from(User).where(User.company_id==cid,User.is_active==True)) or 0
    by_dept={}
    for l in logs:
        u=s.get(User,l.user_id)
        if u: by_dept.setdefault(u.department,[]).append(l.steps)
    return {"period_days":days,"participants":participants,"total_employees":total,
            "participation_rate":round(100*participants/total,1) if total else 0,
            "avg_steps":round(sum(l.steps for l in logs)/len(logs),1) if logs else 0,
            "avg_sleep_hours":round(sum(l.sleep_hours for l in logs)/len(logs),2) if logs else 0,
            "avg_water_ml":round(sum(l.water_ml for l in logs)/len(logs),1) if logs else 0,
            "auto_logs":len([l for l in logs if l.source==DataSource.auto]),
            "manual_logs":len([l for l in logs if l.source==DataSource.manual]),
            "avg_steps_by_department":{k:round(sum(v)/len(v),1) for k,v in by_dept.items()}}

# ---------- challenges & leaderboard ----------
@app.get("/challenges", tags=["challenges"])
def list_challenges(user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user)
    out=[]
    for ch in s.scalars(select(Challenge).where(Challenge.company_id==cid)).all():
        parts=s.scalars(select(ChallengeParticipant).where(ChallengeParticipant.challenge_id==ch.id)).all()
        mine=next((p for p in parts if p.user_id==user.id),None)
        out.append({"id":ch.id,"title":ch.title,"metric":ch.metric,"target":ch.target,
                    "duration_days":ch.duration_days,"start_date":str(ch.start_date),"is_active":ch.is_active,
                    "participants":len(parts),"my_progress":mine.progress if mine else None,
                    "joined":mine is not None})
    return {"items":out}

@app.post("/challenges", status_code=201, tags=["challenges"])
def create_challenge(body: ChallengeIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user)
    ch=Challenge(company_id=cid,title=body.title,metric=body.metric,target=body.target,
                 duration_days=body.duration_days,start_date=body.start_date or date.today())
    s.add(ch); audit(s,user,"challenge.create",body.title); s.commit(); s.refresh(ch)
    return {"id":ch.id,"title":ch.title}

@app.post("/challenges/{challenge_id}/join", tags=["challenges"])
def join_challenge(challenge_id:int, user:User=Depends(current_user), s:Session=Depends(db)):
    cid=tenant_user(user); ch=s.get(Challenge,challenge_id)
    if not ch or ch.company_id!=cid: raise HTTPException(404,"Challenge not found")
    if s.scalar(select(ChallengeParticipant).where(ChallengeParticipant.challenge_id==ch.id,
                                                   ChallengeParticipant.user_id==user.id)):
        raise HTTPException(409,"Already joined")
    s.add(ChallengeParticipant(challenge_id=ch.id,user_id=user.id)); s.commit()
    return {"detail":"Joined challenge","challenge_id":ch.id}

@app.get("/leaderboard", tags=["challenges"])
def leaderboard(user: User=Depends(current_user), s: Session=Depends(db), metric: str="points",
                page: int=Query(1,ge=1), size: int=Query(20,ge=1,le=100)):
    cid=tenant_user(user)
    if metric=="points":
        rows,meta=paginate(select(User).where(User.company_id==cid,User.is_active==True),s,page,size,User.points.desc())
        return {"items":[{"rank":(page-1)*size+i+1,"user_id":u.id,"full_name":u.full_name,
                "department":u.department,"points":u.points} for i,u in enumerate(rows)],**meta}
    since=date.today()-timedelta(days=7)
    agg=s.execute(select(WellnessLog.user_id,func.sum(WellnessLog.steps)).where(
        WellnessLog.company_id==cid,WellnessLog.log_date>=since).group_by(WellnessLog.user_id)
        .order_by(func.sum(WellnessLog.steps).desc()).limit(size)).all()
    return {"items":[{"rank":i+1,"user_id":uid,"full_name":(s.get(User,uid).full_name if s.get(User,uid) else "?"),
            "steps_7d":int(total or 0)} for i,(uid,total) in enumerate(agg)]}

# ---------- awards ----------
def metric_value(s, user, metric, period_key):
    y,m=map(int,period_key.split("-")); lo=date(y,m,1); hi=date(y+(m==12),m%12+1,1)
    if metric=="points": return float(user.points)
    if metric=="attendance_days":
        return float(s.scalar(select(func.count()).select_from(Attendance).where(
            Attendance.user_id==user.id,Attendance.check_in.is_not(None),
            Attendance.work_date>=lo,Attendance.work_date<hi)) or 0)
    logs=s.scalars(select(WellnessLog).where(WellnessLog.user_id==user.id,
        WellnessLog.log_date>=lo,WellnessLog.log_date<hi)).all()
    if metric=="steps_total": return float(sum(l.steps for l in logs))
    if metric=="challenge_progress":
        return float(s.scalar(select(func.coalesce(func.max(ChallengeParticipant.progress),0)).where(
            ChallengeParticipant.user_id==user.id)) or 0)
    # wellness_score: best daily score in period
    goals=effective_goals(s,user)
    return max([score_for(l,goals) for l in logs], default=0.0)

def evaluate_awards(s, user, period_key=None):
    """Auto-distribution with duplicate prevention (unique rule+user+period). Returns issued list."""
    period_key=period_key or date.today().strftime("%Y-%m")
    issued=[]
    rules=s.scalars(select(AwardRule).where(AwardRule.company_id==user.company_id,
                    AwardRule.is_active==True,AwardRule.auto_distribute==True,AwardRule.is_template==False)).all()
    for r in rules:
        if r.scope=="department" and r.department!=user.department: continue
        if r.scope=="individual" and r.user_id!=user.id: continue
        if s.scalar(select(Award).where(Award.rule_id==r.id,Award.user_id==user.id,Award.period_key==period_key)):
            continue  # no duplicates
        if metric_value(s,user,r.metric,period_key) >= r.threshold:
            a=Award(company_id=user.company_id,rule_id=r.id,user_id=user.id,tier=r.tier,
                    period_key=period_key,points=r.points,issued_by="auto")
            s.add(a); user.points+=r.points
            notify(s,user.id,user.company_id,f"{r.tier.value.title()} award earned!",
                   f"You earned '{r.name}' (+{r.points} points). {('Reward: '+r.reward) if r.reward else ''}","award")
            audit(s,user,"award.auto_issue",f"{r.name} -> user {user.id} period {period_key}")
            issued.append({"rule":r.name,"tier":r.tier.value,"points":r.points,"period_key":period_key})
    return issued

@app.get("/awards/rules", tags=["awards"])
def list_rules(user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user)
    return {"items":[{"id":r.id,"name":r.name,"tier":r.tier.value,"metric":r.metric,"threshold":r.threshold,
            "period":r.period,"scope":r.scope,"department":r.department,"points":r.points,"reward":r.reward,
            "auto_distribute":r.auto_distribute,"is_active":r.is_active}
            for r in s.scalars(select(AwardRule).where(AwardRule.company_id==cid,AwardRule.is_template==False)).all()]}

@app.post("/awards/rules", status_code=201, tags=["awards"])
def create_rule(body: AwardRuleIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user); r=AwardRule(company_id=cid,**body.model_dump()); s.add(r)
    audit(s,user,"award.rule.create",f"{body.name} {body.tier.value} {body.metric}>={body.threshold}")
    s.commit(); s.refresh(r); return {"id":r.id,"name":r.name,"tier":r.tier.value}

@app.patch("/awards/rules/{rule_id}", tags=["awards"])
def patch_rule(rule_id:int, body:AwardRuleIn, user:User=Depends(ADMIN), s:Session=Depends(db)):
    cid=tenant_user(user); r=s.get(AwardRule,rule_id)
    if not r or r.company_id!=cid: raise HTTPException(404,"Award rule not found")
    for k,v in body.model_dump().items(): setattr(r,k,v)
    audit(s,user,"award.rule.update",r.name); s.commit(); return {"id":r.id,"name":r.name}

@app.post("/awards/evaluate", tags=["awards"])
def evaluate(user: User=Depends(ADMIN), s: Session=Depends(db), period_key: Optional[str]=None):
    """Run auto-distribution for every employee in the company."""
    cid=tenant_user(user); total=[]
    for u in s.scalars(select(User).where(User.company_id==cid,User.is_active==True)).all():
        total += [{"user_id":u.id,**i} for i in evaluate_awards(s,u,period_key)]
    s.commit(); return {"issued":total,"count":len(total)}

@app.post("/awards/manual", status_code=201, tags=["awards"])
def manual_award(body: ManualAwardIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user); r=s.get(AwardRule,body.rule_id); target=s.get(User,body.user_id)
    if not r or r.company_id!=cid: raise HTTPException(404,"Award rule not found")
    if not target or target.company_id!=cid: raise HTTPException(404,"Employee not found in your company")
    period_key=body.period_key or date.today().strftime("%Y-%m")
    if s.scalar(select(Award).where(Award.rule_id==r.id,Award.user_id==target.id,Award.period_key==period_key)):
        raise HTTPException(409,"Award already issued to this employee for this period (duplicate prevented)")
    a=Award(company_id=cid,rule_id=r.id,user_id=target.id,tier=r.tier,period_key=period_key,
            points=r.points,issued_by="manual"); s.add(a); target.points+=r.points
    notify(s,target.id,cid,f"{r.tier.value.title()} award earned!",f"You received '{r.name}' (+{r.points} points).","award")
    audit(s,user,"award.manual_issue",f"{r.name} -> user {target.id} period {period_key}")
    s.commit(); s.refresh(a)
    return {"id":a.id,"tier":a.tier.value,"user_id":a.user_id,"points":a.points,"period_key":period_key}

@app.get("/awards/mine", tags=["awards"])
def my_awards(user: User=Depends(current_user), s: Session=Depends(db)):
    tenant_user(user)
    rows=s.scalars(select(Award).where(Award.user_id==user.id).order_by(Award.issued_at.desc())).all()
    rules={r.id:r for r in s.scalars(select(AwardRule).where(AwardRule.company_id==user.company_id)).all()}
    period_key=date.today().strftime("%Y-%m")
    progress=[]
    for r in rules.values():
        if r.is_template or not r.is_active: continue
        val=metric_value(s,user,r.metric,period_key)
        progress.append({"rule":r.name,"tier":r.tier.value,"metric":r.metric,"current":val,
                         "threshold":r.threshold,"percent":round(min(100,100*val/r.threshold),1) if r.threshold else 100})
    return {"awards":[{"id":a.id,"tier":a.tier.value,"rule":rules[a.rule_id].name if a.rule_id in rules else None,
            "points":a.points,"period_key":a.period_key,"issued_by":a.issued_by,
            "issued_at":a.issued_at.isoformat(),
            "share_card":{"title":f"{a.tier.value.title()} Award","subtitle":rules[a.rule_id].name if a.rule_id in rules else "",
                          "employee":user.full_name}} for a in rows],
            "points":user.points,"streak_days":user.streak_days,"progress_to_next":progress}

@app.get("/awards/history", tags=["awards"])
def award_history(user: User=Depends(APPROVER), s: Session=Depends(db),
                  page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    cid=tenant_user(user)
    rows,meta=paginate(select(Award).where(Award.company_id==cid),s,page,size,Award.issued_at.desc())
    return {"items":[{"id":a.id,"user_id":a.user_id,"tier":a.tier.value,"points":a.points,
            "period_key":a.period_key,"issued_by":a.issued_by,"issued_at":a.issued_at.isoformat()} for a in rows],**meta}

@app.get("/awards/eligible", tags=["awards"])
def eligible(user: User=Depends(ADMIN), s: Session=Depends(db), period_key: Optional[str]=None):
    cid=tenant_user(user); period_key=period_key or date.today().strftime("%Y-%m"); out=[]
    for r in s.scalars(select(AwardRule).where(AwardRule.company_id==cid,AwardRule.is_active==True,
                                               AwardRule.is_template==False)).all():
        for u in s.scalars(select(User).where(User.company_id==cid,User.is_active==True)).all():
            if metric_value(s,u,r.metric,period_key)>=r.threshold:
                already=bool(s.scalar(select(Award).where(Award.rule_id==r.id,Award.user_id==u.id,
                                                          Award.period_key==period_key)))
                out.append({"rule":r.name,"tier":r.tier.value,"user_id":u.id,"full_name":u.full_name,
                            "already_issued":already})
    return {"period_key":period_key,"eligible":out}

# ---------- dashboard, notifications, announcements, holidays, reports ----------
@app.get("/dashboard", tags=["dashboard"])
def dashboard(user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user); today=date.today()
    att=s.scalar(select(Attendance).where(Attendance.user_id==user.id,Attendance.work_date==today))
    out={"user":u_out(user),"today_attendance":att_out(att) if att else None,
         "leave_balances":balances(s,user),
         "pending_my_requests":{"leave":s.scalar(select(func.count()).select_from(LeaveRequest).where(
                LeaveRequest.user_id==user.id,LeaveRequest.status==ReqStatus.pending)),
             "permissions":s.scalar(select(func.count()).select_from(PermissionRequest).where(
                PermissionRequest.user_id==user.id,PermissionRequest.status==ReqStatus.pending))},
         "unread_notifications":s.scalar(select(func.count()).select_from(Notification).where(
                Notification.user_id==user.id,Notification.is_read==False)),
         "announcements":[{"title":a.title,"body":a.body} for a in s.scalars(
                select(Announcement).where(Announcement.company_id==cid).order_by(Announcement.id.desc()).limit(5)).all()],
         "upcoming_holidays":[{"name":h.name,"date":str(h.holiday_date)} for h in s.scalars(
                select(Holiday).where(Holiday.company_id==cid,Holiday.holiday_date>=today).order_by(Holiday.holiday_date).limit(5)).all()]}
    if user.role in (Role.manager,Role.hr,Role.company_admin):
        team_ids=[u.id for u in s.scalars(select(User).where(User.company_id==cid)).all()] \
            if user.role!=Role.manager else [u.id for u in s.scalars(select(User).where(User.manager_id==user.id)).all()]
        out["team"]={"size":len(team_ids),
            "present_today":s.scalar(select(func.count()).select_from(Attendance).where(
                Attendance.company_id==cid,Attendance.work_date==today,Attendance.user_id.in_(team_ids or [0]))),
            "pending_approvals":{"leave":s.scalar(select(func.count()).select_from(LeaveRequest).where(
                    LeaveRequest.company_id==cid,LeaveRequest.status==ReqStatus.pending,
                    LeaveRequest.user_id.in_(team_ids or [0]))),
                "permissions":s.scalar(select(func.count()).select_from(PermissionRequest).where(
                    PermissionRequest.company_id==cid,PermissionRequest.status==ReqStatus.pending,
                    PermissionRequest.user_id.in_(team_ids or [0])))}}
    return out

@app.get("/notifications", tags=["notifications"])
def list_notifications(user: User=Depends(current_user), s: Session=Depends(db),
                       page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    rows,meta=paginate(select(Notification).where(Notification.user_id==user.id),s,page,size,Notification.id.desc())
    return {"items":[{"id":n.id,"title":n.title,"body":n.body,"kind":n.kind,"is_read":n.is_read,
            "created_at":n.created_at.isoformat()} for n in rows],**meta}

@app.post("/notifications/{nid}/read", tags=["notifications"])
def read_notification(nid:int, user:User=Depends(current_user), s:Session=Depends(db)):
    n=s.get(Notification,nid)
    if not n or n.user_id!=user.id: raise HTTPException(404,"Notification not found")
    n.is_read=True; s.commit(); return {"detail":"Marked read"}

@app.post("/announcements", status_code=201, tags=["notifications"])
def create_announcement(body: AnnouncementIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user); a=Announcement(company_id=cid,created_by=user.id,**body.model_dump()); s.add(a)
    for u in s.scalars(select(User).where(User.company_id==cid,User.is_active==True)).all():
        notify(s,u.id,cid,body.title,body.body,"announcement")
    audit(s,user,"announcement.create",body.title); s.commit(); s.refresh(a)
    return {"id":a.id,"title":a.title}

@app.get("/holidays", tags=["dashboard"])
def list_holidays(user: User=Depends(current_user), s: Session=Depends(db)):
    cid=tenant_user(user)
    return {"items":[{"id":h.id,"name":h.name,"date":str(h.holiday_date)} for h in s.scalars(
        select(Holiday).where(Holiday.company_id==cid).order_by(Holiday.holiday_date)).all()]}
@app.post("/holidays", status_code=201, tags=["dashboard"])
def create_holiday(body: HolidayIn, user: User=Depends(ADMIN), s: Session=Depends(db)):
    cid=tenant_user(user); h=Holiday(company_id=cid,**body.model_dump()); s.add(h); s.commit(); s.refresh(h)
    return {"id":h.id,"name":h.name,"date":str(h.holiday_date)}

@app.get("/reports/{kind}.csv", tags=["reports"])
def report_csv(kind: str, user: User=Depends(APPROVER), s: Session=Depends(db)):
    cid=tenant_user(user); buf=io.StringIO(); w=csv.writer(buf)
    if kind=="attendance":
        w.writerow(["user_id","date","check_in","check_out","status","hours"])
        for a in s.scalars(select(Attendance).where(Attendance.company_id==cid)).all():
            w.writerow([a.user_id,a.work_date,a.check_in,a.check_out,a.status,a.hours])
    elif kind=="leave":
        w.writerow(["user_id","type","start","end","days","status"])
        for r in s.scalars(select(LeaveRequest).where(LeaveRequest.company_id==cid)).all():
            w.writerow([r.user_id,r.leave_type,r.start_date,r.end_date,r.days,r.status.value])
    elif kind=="wellness":
        w.writerow(["user_id","date","steps","sleep_hours","water_ml","workout_kcal","source"])
        for l in s.scalars(select(WellnessLog).where(WellnessLog.company_id==cid)).all():
            w.writerow([l.user_id,l.log_date,l.steps,l.sleep_hours,l.water_ml,l.workout_kcal,l.source.value])
    elif kind=="awards":
        w.writerow(["user_id","tier","points","period","issued_by","issued_at"])
        for a in s.scalars(select(Award).where(Award.company_id==cid)).all():
            w.writerow([a.user_id,a.tier.value,a.points,a.period_key,a.issued_by,a.issued_at])
    else: raise HTTPException(404,"Report kind must be attendance|leave|wellness|awards")
    audit(s,user,"report.export",kind); s.commit()
    return PlainTextResponse(buf.getvalue(), media_type="text/csv")

@app.get("/audit-logs", tags=["reports"])
def company_audit(user: User=Depends(ADMIN), s: Session=Depends(db),
                  page: int=Query(1,ge=1), size: int=Query(50,ge=1,le=200)):
    cid=tenant_user(user)
    rows,meta=paginate(select(AuditLog).where(AuditLog.company_id==cid),s,page,size,AuditLog.id.desc())
    return {"items":[{"id":a.id,"actor_id":a.actor_id,"action":a.action,"detail":a.detail,
            "created_at":a.created_at.isoformat()} for a in rows],**meta}

# ---------- seed ----------
SEED_PASSWORDS = {"super":"SuperAdmin@123","admin":"Admin@12345","hr":"Hr@12345678",
                  "manager":"Manager@123","employee":"Employee@123"}
def seed(s: Session):
    if s.scalar(select(User).where(User.role==Role.super_admin)): return
    for name,mx in [("starter",50),("growth",250),("enterprise",10000)]:
        s.add(Plan(name=name,max_employees=mx,features={"wellness":True,"awards":True,"challenges":True}))
    s.add(User(email="superadmin@savemom.example",password_hash=hash_pw(SEED_PASSWORDS["super"]),
               full_name="Platform Super Admin",role=Role.super_admin,department="Platform",designation="Super Admin"))
    platform=Company(name="Platform Templates",slug="platform",plan="enterprise",status=CompanyStatus.active)
    s.add(platform); s.flush()
    s.add(AwardRule(company_id=platform.id,name="Global Silver Template",tier=AwardTier.silver,
                    metric="wellness_score",threshold=50,points=100,is_template=True))
    companies=[("Acme Wellness Pvt Ltd","acme","growth"),("Beta Health Labs","beta","starter")]
    for cname,slug,plan in companies:
        comp=Company(name=cname,slug=slug,plan=plan); s.add(comp); s.flush()
        admin=User(company_id=comp.id,email=f"admin@{slug}.example",password_hash=hash_pw(SEED_PASSWORDS["admin"]),
                   full_name=f"{slug.title()} Company Admin",role=Role.company_admin,department="Administration",designation="Company Admin")
        hr=User(company_id=comp.id,email=f"hr@{slug}.example",password_hash=hash_pw(SEED_PASSWORDS["hr"]),
                full_name=f"{slug.title()} HR",role=Role.hr,department="Human Resources",designation="HR Manager")
        mgr=User(company_id=comp.id,email=f"manager@{slug}.example",password_hash=hash_pw(SEED_PASSWORDS["manager"]),
                 full_name=f"{slug.title()} Manager",role=Role.manager,department="Engineering",designation="Engineering Manager")
        s.add_all([admin,hr,mgr]); s.flush()
        emp=User(company_id=comp.id,email=f"employee@{slug}.example",password_hash=hash_pw(SEED_PASSWORDS["employee"]),
                 full_name=f"{slug.title()} Employee",role=Role.employee,department="Engineering",
                 designation="Software Engineer",manager_id=mgr.id,points=120,streak_days=4)
        emp2=User(company_id=comp.id,email=f"employee2@{slug}.example",password_hash=hash_pw(SEED_PASSWORDS["employee"]),
                  full_name=f"{slug.title()} Employee Two",role=Role.employee,department="Design",
                  designation="Product Designer",manager_id=mgr.id,points=40,streak_days=1)
        s.add_all([emp,emp2]); s.flush()
        for lt,days in [("casual",12),("sick",10),("earned",15)]:
            s.add(LeavePolicy(company_id=comp.id,leave_type=lt,annual_days=days))
        for metric,target,window in [("steps",6000,None),("sleep_hours",7,None),("water_ml",2500,None),
                                     ("workout_kcal",100,None),("meal_reminder",3,"08:00-09:00 / 13:00-14:00 / 19:00-20:00")]:
            s.add(WellnessGoal(company_id=comp.id,metric=metric,target=target,reminder_window=window))
        s.add(WellnessGoal(company_id=comp.id,metric="steps",target=8000,scope="department",department="Engineering"))
        for name,tier,thr,pts in [("Silver Wellness Star",AwardTier.silver,50,100),
                                  ("Gold Wellness Champion",AwardTier.gold,75,250),
                                  ("Diamond Wellness Legend",AwardTier.diamond,90,500)]:
            s.add(AwardRule(company_id=comp.id,name=name,tier=tier,metric="wellness_score",threshold=thr,points=pts))
        ch=Challenge(company_id=comp.id,title="25-Day Step Challenge",metric="steps",target=150000,
                     duration_days=25,start_date=date.today()); s.add(ch); s.flush()
        s.add(ChallengeParticipant(challenge_id=ch.id,user_id=emp.id,progress=6500))
        s.add(Holiday(company_id=comp.id,name="New Year",holiday_date=date(date.today().year+1,1,1)))
        s.add(Announcement(company_id=comp.id,title="Welcome to the Wellness Platform",
                           body="Track attendance, leave and wellness in one place.",created_by=admin.id))
        # a week of wellness history for the demo employee (mixed auto/manual)
        for i in range(6,-1,-1):
            s.add(WellnessLog(company_id=comp.id,user_id=emp.id,log_date=date.today()-timedelta(days=i),
                steps=5200+i*350,sleep_hours=6.5+i*0.15,water_ml=1800+i*120,workout_kcal=60+i*10,
                breakfast=True,lunch=True,dinner=i%2==0,
                source=DataSource.auto if i%2==0 else DataSource.manual))
    s.commit()

@app.on_event("startup")
def _startup():
    Base.metadata.create_all(engine)
    with SessionLocal() as s: seed(s)

if __name__=="__main__":
    import uvicorn; uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT","8000")))
