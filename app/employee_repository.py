from .db import get_connection
from .settings import ORGANIZATION_ID

class EmployeeRepository:
    def organization(self):
        if not ORGANIZATION_ID:
            raise RuntimeError("اضبط ORGANIZATION_ID في ملف .env أولاً.")
        return ORGANIZATION_ID

    def departments(self):
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT id, COALESCE(name_ar, name_fr, '') FROM departments WHERE organization_id=%s ORDER BY name_ar", (self.organization(),))
            return cur.fetchall()

    def list_employees(self, search=""):
        pattern = f"%{search}%"
        sql = """SELECT e.id, e.employee_number, COALESCE(e.first_name_ar,'') || ' ' || COALESCE(e.last_name_ar,''), COALESCE(e.first_name_fr,'') || ' ' || COALESCE(e.last_name_fr,''), COALESCE(e.job_title,''), COALESCE(d.name_ar,''), e.hire_date, e.base_salary, e.employment_status FROM employees e LEFT JOIN departments d ON d.id=e.department_id WHERE e.organization_id=%s AND (%s='' OR e.employee_number ILIKE %s OR COALESCE(e.first_name_ar,'') ILIKE %s OR COALESCE(e.last_name_ar,'') ILIKE %s OR COALESCE(e.first_name_fr,'') ILIKE %s OR COALESCE(e.last_name_fr,'') ILIKE %s) ORDER BY e.employee_number"""
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(sql, (self.organization(), search, pattern, pattern, pattern, pattern, pattern))
            return cur.fetchall()

    def get(self, employee_id):
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute("""SELECT id, employee_number, first_name_ar, last_name_ar, first_name_fr, last_name_fr, national_id, social_security_number, hire_date, contract_type, job_title, department_id, bank_name, bank_account_iban, base_salary, employment_status FROM employees WHERE id=%s AND organization_id=%s""", (employee_id, self.organization()))
            return cur.fetchone()

    def save(self, data, employee_id=None):
        values = (data["employee_number"], data["first_name_ar"], data["last_name_ar"], data["first_name_fr"], data["last_name_fr"], data["national_id"], data["social_security_number"], data["hire_date"], data["contract_type"], data["job_title"], data["department_id"], data["bank_name"], data["bank_account_iban"], data["base_salary"], data["employment_status"])
        with get_connection() as conn, conn.cursor() as cur:
            if employee_id:
                cur.execute("""UPDATE employees SET employee_number=%s, first_name_ar=%s, last_name_ar=%s, first_name_fr=%s, last_name_fr=%s, national_id=%s, social_security_number=%s, hire_date=%s, contract_type=%s, job_title=%s, department_id=%s, bank_name=%s, bank_account_iban=%s, base_salary=%s, employment_status=%s, updated_at=now() WHERE id=%s AND organization_id=%s""", values + (employee_id, self.organization()))
                if cur.rowcount != 1: raise RuntimeError("الموظف غير موجود.")
            else:
                cur.execute("""INSERT INTO employees (organization_id, employee_number, first_name_ar, last_name_ar, first_name_fr, last_name_fr, national_id, social_security_number, hire_date, contract_type, job_title, department_id, bank_name, bank_account_iban, base_salary, employment_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", (self.organization(),) + values)
