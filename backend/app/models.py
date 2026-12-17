"""SQLAlchemy 2.0 models — multi-tenant Employee Management & Wellness Platform."""
from __future__ import annotations
import enum
from datetime import datetime, date, timezone
from sqlalchemy import String, Integer, Float, Boolean, DateTime, Date, ForeignKey, Text, Enum, UniqueConstraint, JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

def now(): return datetime.now(timezone.utc)

class Base(DeclarativeBase): pass

class Role(str, enum.Enum):
    super_admin="super_admin"; company_admin="company_admin"; hr="hr"; manager="manager"; employee="employee"
class CompanyStatus(str, enum.Enum):
    active="active"; suspended="suspended"; deactivated="deactivated"
class ReqStatus(str, enum.Enum):
    pending="pending"; approved="approved"; rejected="rejected"; cancelled="cancelled"
class DataSource(str, enum.Enum):
    auto="auto"; manual="manual"
class AwardTier(str, enum.Enum):
    silver="silver"; gold="gold"; diamond="diamond"; custom="custom"

class Company(Base):
    __tablename__="companies"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(200),unique=True)
    slug:Mapped[str]=mapped_column(String(100),unique=True)
    plan:Mapped[str]=mapped_column(String(50),default="starter")
    status:Mapped[CompanyStatus]=mapped_column(Enum(CompanyStatus),default=CompanyStatus.active)
    features:Mapped[dict]=mapped_column(JSON,default=lambda:{"wellness":True,"awards":True,"challenges":True})
    onboarded_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class User(Base):
    __tablename__="users"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int|None]=mapped_column(ForeignKey("companies.id"),nullable=True,index=True)  # null only for super_admin
    email:Mapped[str]=mapped_column(String(255),unique=True,index=True)
    password_hash:Mapped[str]=mapped_column(String(255))
    full_name:Mapped[str]=mapped_column(String(200))
    role:Mapped[Role]=mapped_column(Enum(Role),default=Role.employee)
    department:Mapped[str]=mapped_column(String(100),default="General")
    designation:Mapped[str]=mapped_column(String(100),default="Employee")
    manager_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    points:Mapped[int]=mapped_column(Integer,default=0)
    streak_days:Mapped[int]=mapped_column(Integer,default=0)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    manager=relationship("User",remote_side=[id])

class Attendance(Base):
    __tablename__="attendance"
    __table_args__=(UniqueConstraint("user_id","work_date",name="uq_attendance_user_date"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    work_date:Mapped[date]=mapped_column(Date)
    check_in:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    check_out:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    status:Mapped[str]=mapped_column(String(30),default="present")  # present|late|half_day|absent
    @property
    def hours(self):
        if self.check_in and self.check_out:
            ci=self.check_in.replace(tzinfo=None); co=self.check_out.replace(tzinfo=None)
            return round((co-ci).total_seconds()/3600,2)
        return None

class LeavePolicy(Base):
    __tablename__="leave_policies"
    __table_args__=(UniqueConstraint("company_id","leave_type",name="uq_policy"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    leave_type:Mapped[str]=mapped_column(String(50))  # casual|sick|earned
    annual_days:Mapped[float]=mapped_column(Float,default=12)

class LeaveRequest(Base):
    __tablename__="leave_requests"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    leave_type:Mapped[str]=mapped_column(String(50))
    start_date:Mapped[date]=mapped_column(Date); end_date:Mapped[date]=mapped_column(Date)
    days:Mapped[float]=mapped_column(Float)
    reason:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[ReqStatus]=mapped_column(Enum(ReqStatus),default=ReqStatus.pending)
    approver_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class PermissionRequest(Base):
    __tablename__="permission_requests"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    kind:Mapped[str]=mapped_column(String(50))  # late_arrival|early_departure|short_absence
    req_date:Mapped[date]=mapped_column(Date)
    start_time:Mapped[str]=mapped_column(String(10)); end_time:Mapped[str]=mapped_column(String(10))
    reason:Mapped[str]=mapped_column(Text,default="")
    status:Mapped[ReqStatus]=mapped_column(Enum(ReqStatus),default=ReqStatus.pending)
    approver_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class WellnessGoal(Base):
    """Dynamic goal: scope company|department|individual. Configured from portal, no app release needed."""
    __tablename__="wellness_goals"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    metric:Mapped[str]=mapped_column(String(50))  # steps|sleep_hours|water_ml|workout_kcal|meal_reminder
    target:Mapped[float]=mapped_column(Float)
    scope:Mapped[str]=mapped_column(String(20),default="company")
    department:Mapped[str|None]=mapped_column(String(100),nullable=True)
    user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    period:Mapped[str]=mapped_column(String(20),default="daily")  # daily|weekly
    reminder_window:Mapped[str|None]=mapped_column(String(50),nullable=True)  # e.g. "08:00-09:00" for meals
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class WellnessLog(Base):
    __tablename__="wellness_logs"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    log_date:Mapped[date]=mapped_column(Date)
    steps:Mapped[int]=mapped_column(Integer,default=0)
    sleep_hours:Mapped[float]=mapped_column(Float,default=0)
    water_ml:Mapped[int]=mapped_column(Integer,default=0)
    workout_kcal:Mapped[float]=mapped_column(Float,default=0)
    breakfast:Mapped[bool]=mapped_column(Boolean,default=False)
    lunch:Mapped[bool]=mapped_column(Boolean,default=False)
    dinner:Mapped[bool]=mapped_column(Boolean,default=False)
    source:Mapped[DataSource]=mapped_column(Enum(DataSource),default=DataSource.manual)  # auto=wearable/health, manual=user entry
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Challenge(Base):
    __tablename__="challenges"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    title:Mapped[str]=mapped_column(String(200))
    metric:Mapped[str]=mapped_column(String(50),default="steps")
    target:Mapped[float]=mapped_column(Float)
    duration_days:Mapped[int]=mapped_column(Integer,default=25)
    start_date:Mapped[date]=mapped_column(Date)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)

class ChallengeParticipant(Base):
    __tablename__="challenge_participants"
    __table_args__=(UniqueConstraint("challenge_id","user_id",name="uq_challenge_user"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    challenge_id:Mapped[int]=mapped_column(ForeignKey("challenges.id"))
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"))
    progress:Mapped[float]=mapped_column(Float,default=0)

class AwardRule(Base):
    """Configurable from portal: tier, metric, threshold, period, scope, auto/manual."""
    __tablename__="award_rules"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    name:Mapped[str]=mapped_column(String(200))
    tier:Mapped[AwardTier]=mapped_column(Enum(AwardTier))
    metric:Mapped[str]=mapped_column(String(50))  # wellness_score|steps_total|attendance_days|challenge_progress|points
    threshold:Mapped[float]=mapped_column(Float)
    period:Mapped[str]=mapped_column(String(50),default="monthly")  # evaluation period label; part of dedupe key
    scope:Mapped[str]=mapped_column(String(20),default="company")  # company|department|individual
    department:Mapped[str|None]=mapped_column(String(100),nullable=True)
    user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    points:Mapped[int]=mapped_column(Integer,default=100)
    reward:Mapped[str|None]=mapped_column(String(200),nullable=True)  # optional company-defined reward
    auto_distribute:Mapped[bool]=mapped_column(Boolean,default=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    is_template:Mapped[bool]=mapped_column(Boolean,default=False)  # global template (super admin)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Award(Base):
    __tablename__="awards"
    __table_args__=(UniqueConstraint("rule_id","user_id","period_key",name="uq_award_no_duplicate"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    rule_id:Mapped[int]=mapped_column(ForeignKey("award_rules.id"))
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    tier:Mapped[AwardTier]=mapped_column(Enum(AwardTier))
    period_key:Mapped[str]=mapped_column(String(50))  # e.g. 2026-12 — prevents duplicate distribution
    points:Mapped[int]=mapped_column(Integer,default=0)
    issued_by:Mapped[str]=mapped_column(String(20),default="auto")  # auto|manual
    issued_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Notification(Base):
    __tablename__="notifications"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int|None]=mapped_column(ForeignKey("companies.id"),nullable=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    title:Mapped[str]=mapped_column(String(200)); body:Mapped[str]=mapped_column(Text,default="")
    kind:Mapped[str]=mapped_column(String(50),default="info")
    is_read:Mapped[bool]=mapped_column(Boolean,default=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Announcement(Base):
    __tablename__="announcements"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    title:Mapped[str]=mapped_column(String(200)); body:Mapped[str]=mapped_column(Text,default="")
    created_by:Mapped[int]=mapped_column(ForeignKey("users.id"))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class Holiday(Base):
    __tablename__="holidays"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int]=mapped_column(ForeignKey("companies.id"),index=True)
    name:Mapped[str]=mapped_column(String(200)); holiday_date:Mapped[date]=mapped_column(Date)

class Plan(Base):
    __tablename__="plans"
    id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(50),unique=True)
    max_employees:Mapped[int]=mapped_column(Integer,default=50)
    features:Mapped[dict]=mapped_column(JSON,default=dict)

class AuditLog(Base):
    __tablename__="audit_logs"
    id:Mapped[int]=mapped_column(primary_key=True)
    company_id:Mapped[int|None]=mapped_column(ForeignKey("companies.id"),nullable=True,index=True)
    actor_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    action:Mapped[str]=mapped_column(String(100))
    detail:Mapped[str]=mapped_column(Text,default="")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
