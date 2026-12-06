from pathlib import Path
from datetime import date, timedelta
from tempfile import TemporaryDirectory
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.core.config import settings
from app.core.security import hash_password
from app.db.models import Employee, Organization, User
from app.db.session import Base, SessionLocal, engine
from app.main import app

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    org = Organization(legal_name="Document API Test")
    other = Organization(legal_name="Other Document Test")
    db.add_all([org, other]); db.flush()
    employee = Employee(organization_id=org.id, employee_code="DOC-1", first_name_ar="اختبار", last_name_ar="وثائق")
    db.add(employee)
    db.flush()
    user = User(username="doc_admin", password_hash=hash_password("Doc-Admin-Password!"), organization_id=org.id, is_active=True, is_superuser=True)
    db.add(user)
    employee_id = employee.id
    db.commit()

with TemporaryDirectory() as folder:
    settings.documents_storage_dir = folder
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/token", data={"username":"doc_admin","password":"Doc-Admin-Password!"})
        assert login.status_code == 200, login.text
        headers = {"Authorization":"Bearer " + login.json()["access_token"]}
        payload = b"%PDF-1.4\n%%EOF"
        response = client.post(
            f"/api/v1/hr/employees/{employee_id}/documents",
            headers=headers,
            data={"document_type":"contract","title":"عقد العمل","expiry_date":(date.today() + timedelta(days=14)).isoformat()},
            files={"file":("contract.pdf",payload,"application/pdf")},
        )
        assert response.status_code == 201, response.text
        doc = response.json()
        assert doc["size_bytes"] == len(payload)
        alerts = client.get("/api/v1/hr/alerts/expiring?days=30&kind=documents", headers=headers)
        assert alerts.status_code == 200, alerts.text
        assert alerts.json()["total"] == 1, alerts.text
        assert alerts.json()["items"][0]["kind"] == "document", alerts.text
        assert alerts.json()["items"][0]["employee_id"] == employee_id, alerts.text
        download = client.get(f"/api/v1/hr/employees/documents/{doc['id']}/download",headers=headers)
        assert download.status_code == 200 and download.content == payload
        assert client.delete(f"/api/v1/hr/employees/documents/{doc['id']}",headers=headers).status_code == 200
        assert client.get(f"/api/v1/hr/employees/documents/{doc['id']}/download",headers=headers).status_code == 404
print("Employee document upload/download/archive checks passed.")
