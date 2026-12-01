from PySide6.QtWidgets import QDialog, QFormLayout, QLineEdit, QComboBox, QDoubleSpinBox, QDateEdit, QDialogButtonBox, QMessageBox
from PySide6.QtCore import QDate

class EmployeeDialog(QDialog):
    def __init__(self, departments, employee=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("بيانات الموظف")
        self.setMinimumWidth(490)
        form = QFormLayout(self)
        self.number = QLineEdit(); self.ar_first = QLineEdit(); self.ar_last = QLineEdit()
        self.fr_first = QLineEdit(); self.fr_last = QLineEdit()
        self.national_id = QLineEdit(); self.social = QLineEdit()
        self.hire = QDateEdit(); self.hire.setCalendarPopup(True); self.hire.setDisplayFormat("yyyy-MM-dd"); self.hire.setDate(QDate.currentDate())
        self.contract = QComboBox()
        for label, value in [("غير محدد", ""), ("دائم / CDI", "CDI"), ("محدد المدة / CDD", "CDD"), ("جزئي", "PART_TIME")]: self.contract.addItem(label, value)
        self.job = QLineEdit(); self.department = QComboBox(); self.department.addItem("بدون قسم", None)
        for ident, name in departments: self.department.addItem(name, str(ident))
        self.bank = QLineEdit(); self.account = QLineEdit(); self.salary = QDoubleSpinBox(); self.salary.setRange(0, 999999999); self.salary.setDecimals(2); self.salary.setSuffix(" دج")
        self.status = QComboBox()
        for label, value in [("نشط", "active"), ("معلّق", "suspended"), ("منتهية العلاقة", "terminated")]: self.status.addItem(label, value)
        fields = [("الرقم المهني *", self.number), ("الاسم بالعربية", self.ar_first), ("اللقب بالعربية", self.ar_last), ("Prénom", self.fr_first), ("Nom", self.fr_last), ("رقم التعريف الوطني", self.national_id), ("رقم الضمان الاجتماعي", self.social), ("تاريخ التوظيف *", self.hire), ("نوع العقد", self.contract), ("المنصب", self.job), ("القسم", self.department), ("البنك", self.bank), ("الحساب البنكي", self.account), ("الأجر الأساسي", self.salary), ("الحالة", self.status)]
        for label, widget in fields: form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.validate); buttons.rejected.connect(self.reject); form.addRow(buttons)
        self.employee_id = None
        if employee:
            self.employee_id = employee[0]
            widgets = [self.number, self.ar_first, self.ar_last, self.fr_first, self.fr_last, self.national_id, self.social]
            for widget, value in zip(widgets, employee[1:8]): widget.setText(value or "")
            if employee[8]: self.hire.setDate(QDate(employee[8].year, employee[8].month, employee[8].day))
            self.contract.setCurrentIndex(max(0, self.contract.findData(employee[9] or "")))
            self.job.setText(employee[10] or "")
            self.department.setCurrentIndex(max(0, self.department.findData(str(employee[11]) if employee[11] else None)))
            self.bank.setText(employee[12] or ""); self.account.setText(employee[13] or "")
            self.salary.setValue(float(employee[14] or 0)); self.status.setCurrentIndex(max(0, self.status.findData(employee[15] or "active")))

    def validate(self):
        if not self.number.text().strip() or not any(w.text().strip() for w in [self.ar_first, self.ar_last, self.fr_first, self.fr_last]):
            QMessageBox.warning(self, "بيانات ناقصة", "الرقم المهني والاسم إلزاميان.")
            return
        self.accept()

    def values(self):
        return {"employee_number": self.number.text().strip(), "first_name_ar": self.ar_first.text().strip() or None, "last_name_ar": self.ar_last.text().strip() or None, "first_name_fr": self.fr_first.text().strip() or None, "last_name_fr": self.fr_last.text().strip() or None, "national_id": self.national_id.text().strip() or None, "social_security_number": self.social.text().strip() or None, "hire_date": self.hire.date().toPython(), "contract_type": self.contract.currentData() or None, "job_title": self.job.text().strip() or None, "department_id": self.department.currentData() or None, "bank_name": self.bank.text().strip() or None, "bank_account_iban": self.account.text().strip() or None, "base_salary": self.salary.value(), "employment_status": self.status.currentData()}
