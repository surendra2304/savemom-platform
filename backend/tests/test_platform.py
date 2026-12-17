"""Automated tests: auth, authz/RBAC, attendance, leave, permissions, wellness,
awards (auto + no duplicates), challenges, super-admin onboarding, tenant isolation."""
import os, tempfile
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["JWT_SECRET"] = "test-secret"
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c: yield c

def login(c, email, pw):
    r = c.post("/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()

@pytest.fixture(scope="module")
def H(client):
    return {
        "super": login(client, "superadmin@savemom.example", "SuperAdmin@123")[0],
        "admin": login(client, "admin@acme.example", "Admin@12345")[0],
        "hr": login(client, "hr@acme.example", "Hr@12345678")[0],
        "mgr": login(client, "manager@acme.example", "Manager@123")[0],
        "emp": login(client, "employee@acme.example", "Employee@123")[0],
        "beta_emp": login(client, "employee@beta.example", "Employee@123")[0],
        "beta_admin": login(client, "admin@beta.example", "Admin@12345")[0],
    }

# --- auth ---
def test_health_and_swagger(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/docs").status_code == 200

def test_login_wrong_password_rejected(client):
    assert client.post("/auth/login", json={"email":"employee@acme.example","password":"wrong"}).status_code == 401

def test_no_token_rejected(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/employees").status_code == 401

def test_refresh_token_flow(client):
    _, body = login(client, "employee@acme.example", "Employee@123")
    r = client.post("/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert r.status_code == 200 and r.json()["access_token"]
    # access token cannot be used as refresh
    assert client.post("/auth/refresh", json={"refresh_token": body["access_token"]}).status_code == 401

def test_me_per_role(client, H):
    for key, role in [("super","super_admin"),("admin","company_admin"),("hr","hr"),("mgr","manager"),("emp","employee")]:
        r = client.get("/auth/me", headers=H[key]); assert r.status_code == 200
        assert r.json()["role"] == role

# --- RBAC ---
def test_employee_cannot_create_employee_or_goal_or_rule(client, H):
    assert client.post("/employees", headers=H["emp"], json={
        "email":"x@acme.example","full_name":"X","password":"Password@123"}).status_code == 403
    assert client.post("/wellness/goals", headers=H["emp"], json={"metric":"steps","target":100}).status_code == 403
    assert client.post("/awards/rules", headers=H["emp"], json={
        "name":"X","tier":"silver","metric":"points","threshold":1}).status_code == 403
    assert client.get("/super/companies", headers=H["admin"]).status_code == 403

def test_employee_directory_scoped_to_self(client, H):
    items = client.get("/employees", headers=H["emp"]).json()["items"]
    assert len(items) == 1 and items[0]["email"] == "employee@acme.example"
    assert len(client.get("/employees", headers=H["admin"]).json()["items"]) >= 5

# --- tenant isolation ---
def test_cross_tenant_employee_invisible(client, H):
    acme_emp_id = client.get("/auth/me", headers=H["emp"]).json()["id"]
    assert client.get(f"/employees/{acme_emp_id}", headers=H["beta_admin"]).status_code == 404
    beta_items = client.get("/employees", headers=H["beta_admin"]).json()["items"]
    assert all(u["email"].endswith("@beta.example") for u in beta_items)

def test_cross_tenant_leave_decision_blocked(client, H):
    start = date.today() + timedelta(days=30)
    r = client.post("/leave", headers=H["emp"], json={"leave_type":"casual",
        "start_date":str(start),"end_date":str(start),"reason":"family"})
    assert r.status_code == 201; lid = r.json()["id"]
    # Beta admin cannot see/decide Acme leave
    assert client.post(f"/leave/{lid}/decision", headers=H["beta_admin"],
                       json={"approve":True}).status_code == 404
    assert all(x["id"] != lid for x in client.get("/leave", headers=H["beta_admin"]).json()["items"])
    # cleanup: owner cancels
    assert client.post(f"/leave/{lid}/cancel", headers=H["emp"]).status_code == 200

def test_super_admin_has_no_tenant_data_access(client, H):
    assert client.get("/employees", headers=H["super"]).status_code == 403
    assert client.get("/super/stats", headers=H["super"]).json()["companies"] >= 2

# --- attendance ---
def test_attendance_checkin_checkout_no_duplicates(client, H):
    r = client.post("/attendance/check-in", headers=H["emp"]); assert r.status_code == 200
    assert client.post("/attendance/check-in", headers=H["emp"]).status_code == 409  # duplicate prevented
    r = client.post("/attendance/check-out", headers=H["emp"]); assert r.status_code == 200
    assert r.json()["hours"] is not None
    assert client.post("/attendance/check-out", headers=H["emp"]).status_code == 409
    hist = client.get("/attendance", headers=H["emp"]).json()
    assert hist["total"] >= 1 and "total_hours" in hist

# --- leave ---
def test_leave_apply_approve_balance(client, H):
    before = {b["leave_type"]: b for b in client.get("/leave/balances", headers=H["emp"]).json()["balances"]}
    # stay inside current calendar year so balance deduction is observable
    start = min(date.today() + timedelta(days=5), date(date.today().year, 12, 28))
    r = client.post("/leave", headers=H["emp"], json={"leave_type":"earned",
        "start_date":str(start),"end_date":str(start+timedelta(days=1)),"reason":"trip"})
    assert r.status_code == 201 and r.json()["days"] == 2
    lid = r.json()["id"]
    # overlapping request rejected
    assert client.post("/leave", headers=H["emp"], json={"leave_type":"earned",
        "start_date":str(start),"end_date":str(start),"reason":"dup"}).status_code == 409
    # employee cannot approve own; manager approves
    assert client.post(f"/leave/{lid}/decision", headers=H["emp"], json={"approve":True}).status_code == 403
    r = client.post(f"/leave/{lid}/decision", headers=H["mgr"], json={"approve":True})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    after = {b["leave_type"]: b for b in client.get("/leave/balances", headers=H["emp"]).json()["balances"]}
    assert after["earned"]["used"] == before["earned"]["used"] + 2
    # notification delivered
    notes = client.get("/notifications", headers=H["emp"]).json()["items"]
    assert any("leave approved" in n["title"] for n in notes)

def test_leave_insufficient_balance_and_bad_type(client, H):
    start = date.today() + timedelta(days=60)
    assert client.post("/leave", headers=H["emp"], json={"leave_type":"casual",
        "start_date":str(start),"end_date":str(start+timedelta(days=60)),"reason":"long"}).status_code == 422
    assert client.post("/leave", headers=H["emp"], json={"leave_type":"sabbatical",
        "start_date":str(start),"end_date":str(start),"reason":"x"}).status_code == 422

def test_permission_flow(client, H):
    r = client.post("/permissions", headers=H["emp"], json={"kind":"late_arrival",
        "req_date":str(date.today()+timedelta(days=1)),"start_time":"09:00","end_time":"10:30","reason":"traffic"})
    assert r.status_code == 201; pid = r.json()["id"]
    r = client.post(f"/permissions/{pid}/decision", headers=H["hr"], json={"approve":True})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert client.post("/permissions", headers=H["emp"], json={"kind":"bogus",
        "req_date":str(date.today()),"start_time":"09:00","end_time":"10:00"}).status_code == 422

# --- wellness ---
def test_wellness_log_score_and_source_distinction(client, H):
    r = client.post("/wellness/logs", headers=H["emp"], json={
        "steps":9000,"sleep_hours":8,"water_ml":3000,"workout_kcal":150,
        "breakfast":True,"lunch":True,"dinner":True,"source":"auto"})
    assert r.status_code == 201
    assert r.json()["source"] == "auto" and r.json()["wellness_score"] >= 90
    dash = client.get("/wellness/dashboard", headers=H["emp"]).json()
    assert dash["rings"]["steps"]["target"] == 8000  # department goal overrides company 6000
    assert dash["rings"]["steps"]["percent"] == 100
    assert "auto" in dash["data_source_note"]
    assert client.post("/wellness/logs", headers=H["emp"], json={"steps":-5}).status_code == 422

def test_dynamic_goal_configuration_reflected(client, H):
    r = client.post("/wellness/goals", headers=H["hr"], json={
        "metric":"water_ml","target":3500,"scope":"department","department":"Engineering"})
    assert r.status_code == 201
    dash = client.get("/wellness/dashboard", headers=H["emp"]).json()
    assert dash["rings"]["water_ml"]["target"] == 3500  # no app release needed

def test_wellness_analytics_admin_only(client, H):
    assert client.get("/wellness/analytics", headers=H["emp"]).status_code == 403
    a = client.get("/wellness/analytics", headers=H["hr"]).json()
    assert a["participants"] >= 1 and a["auto_logs"] + a["manual_logs"] >= 1

def test_challenge_join_and_leaderboard(client, H):
    chs = client.get("/challenges", headers=H["emp"]).json()["items"]
    assert chs and chs[0]["duration_days"] == 25
    lb = client.get("/leaderboard", headers=H["emp"]).json()["items"]
    assert lb and lb[0]["rank"] == 1

# --- awards ---
def test_award_auto_issue_and_no_duplicates(client, H):
    # high wellness log (previous test) should have auto-issued silver/gold/diamond
    mine = client.get("/awards/mine", headers=H["emp"]).json()
    tiers = {a["tier"] for a in mine["awards"]}
    assert "silver" in tiers and "diamond" in tiers, mine
    # re-evaluating must not duplicate
    before = len(mine["awards"])
    r = client.post("/awards/evaluate", headers=H["admin"]); assert r.status_code == 200
    after = client.get("/awards/mine", headers=H["emp"]).json()
    assert len(after["awards"]) == before
    assert after["progress_to_next"]  # progress toward tiers exposed

def test_award_rule_config_and_manual_award_no_duplicate(client, H):
    r = client.post("/awards/rules", headers=H["admin"], json={
        "name":"Attendance Hero","tier":"gold","metric":"attendance_days","threshold":1,
        "points":50,"auto_distribute":False,"reward":"Extra day off"})
    assert r.status_code == 201; rule_id = r.json()["id"]
    emp_id = client.get("/auth/me", headers=H["emp"]).json()["id"]
    assert client.post("/awards/manual", headers=H["admin"],
                       json={"rule_id":rule_id,"user_id":emp_id}).status_code == 201
    assert client.post("/awards/manual", headers=H["admin"],
                       json={"rule_id":rule_id,"user_id":emp_id}).status_code == 409  # duplicate prevented
    # cross-tenant manual award blocked
    beta_emp_id = client.get("/auth/me", headers=H["beta_emp"]).json()["id"]
    assert client.post("/awards/manual", headers=H["admin"],
                       json={"rule_id":rule_id,"user_id":beta_emp_id}).status_code == 404
    hist = client.get("/awards/history", headers=H["hr"]).json()
    assert hist["total"] >= 1
    elig = client.get("/awards/eligible", headers=H["admin"]).json()
    assert "eligible" in elig

# --- super admin onboarding ---
def test_super_admin_onboards_company_with_defaults(client, H):
    r = client.post("/super/companies", headers=H["super"], json={
        "name":"Gamma Care","slug":"gamma","plan":"starter",
        "admin_email":"admin@gamma.example","admin_name":"Gamma Admin","admin_password":"Gamma@12345"})
    assert r.status_code == 201, r.text
    gh, _ = login(client, "admin@gamma.example", "Gamma@12345")
    goals = client.get("/wellness/goals", headers=gh).json()["items"]
    assert {g["metric"] for g in goals} >= {"steps","sleep_hours","water_ml","workout_kcal"}
    rules = client.get("/awards/rules", headers=gh).json()["items"]
    assert {x["tier"] for x in rules} == {"silver","gold","diamond"}
    # gamma admin cannot see acme employees
    assert all(u["email"].endswith("@gamma.example")
               for u in client.get("/employees", headers=gh).json()["items"])
    # suspend company -> its users cannot log in
    cid = r.json()["id"]
    assert client.patch(f"/super/companies/{cid}", headers=H["super"],
                        json={"status":"suspended"}).status_code == 200
    assert client.post("/auth/login", json={"email":"admin@gamma.example",
                                            "password":"Gamma@12345"}).status_code == 403
    client.patch(f"/super/companies/{cid}", headers=H["super"], json={"status":"active"})
    audit = client.get("/super/audit-logs", headers=H["super"]).json()["items"]
    assert any(a["action"] == "company.onboard" for a in audit)

def test_reports_and_dashboard(client, H):
    for kind in ["attendance","leave","wellness","awards"]:
        r = client.get(f"/reports/{kind}.csv", headers=H["hr"])
        assert r.status_code == 200 and "," in r.text.splitlines()[0]
    assert client.get("/reports/attendance.csv", headers=H["emp"]).status_code == 403
    d = client.get("/dashboard", headers=H["mgr"]).json()
    assert "team" in d and "leave_balances" in d and "upcoming_holidays" in d

def test_pagination_filtering_sorting(client, H):
    r = client.get("/employees?search=Employee&sort=name&page=1&size=1", headers=H["admin"]).json()
    assert r["size"] == 1 and r["total"] >= 2 and len(r["items"]) == 1
