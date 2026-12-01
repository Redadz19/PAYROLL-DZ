from PySide6.QtWidgets import (QDialog, QFormLayout, QLineEdit, QDoubleSpinBox,
    QDateEdit, QDialogButtonBox, QMessageBox)
from PySide6.QtCore import QDate

class EmployeeDialog(QDialog):
    def __init__(self, employee=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("بيانات الموظف")
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        self.number = QLineEdit()
        self.first = QLineEdit()
        self.last = QLineEdit()
        self.first_fr = QLineEdit()
        self.last_fr = QLineEdit()
        self.national_id = QLineEdit()
        self.social = QLineEdit()
        self.hire = QDateEdit()
        self.hire.setCalendarPopup(True)
        self.hire.setDisplayFormat("yyyy-MM-dd")
        self.hire.setDate(QDate.currentDate())
        self.job = QLineEdit()
        self.salary = QDoubleSpinBox()
        self.salary.setRange(0, 999999999)
        self.salary.setDecimals(2)
        self.salary.setSuffix(" دج")
        for label, widget in [
            ("الرقم المهني *", self.number), ("الاسم *", self.first),
            ("اللقب *", self.last), ("Prénom", self.first_fr), ("Nom", self.last_fr),
            ("رقم التعريف الوطني", self.national_id), ("رقم الضمان الاجتماعي", self.social),
            ("تاريخ التوظيف", self.hire), ("المنصب", self.job), ("الأجر الأساسي", self.salary)
        ]:
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        if employee:
            self.number.setText(employee["employee_number"])
            self.first.setText(employee["first_name"])
            self.last.setText(employee["last_name"])
            self.first_fr.setText(employee["first_name_fr"] or "")
            self.last_fr.setText(employee["last_name_fr"] or "")
            self.national_id.setText(employee["national_id"] or "")
            self.social.setText(employee["social_security_number"] or "")
            self.hire.setDate(QDate.fromString(employee["hire_date"], "yyyy-MM-dd"))
            self.job.setText(employee["job_title"] or "")
            self.salary.setValue(employee["base_salary"])

    def validate(self):
        if not all((self.number.text().strip(), self.first.text().strip(), self.last.text().strip())):
            QMessageBox.warning(self, "بيانات ناقصة", "الرقم المهني والاسم واللقب حقول إلزامية.")
            return
        self.accept()

    def values(self):
        return (
            self.number.text().strip(), self.first.text().strip(), self.last.text().strip(),
            self.first_fr.text().strip(), self.last_fr.text().strip(),
            self.national_id.text().strip(), self.social.text().strip(),
            self.hire.date().toString("yyyy-MM-dd"), self.job.text().strip(),
            self.salary.value()
        )
