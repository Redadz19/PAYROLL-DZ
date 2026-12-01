from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QWidget, QLabel,
    QPushButton, QComboBox, QDateEdit, QDoubleSpinBox, QLineEdit,
    QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox, QMessageBox,
)
from .database import get_connection
from .work_calendar import (
    WEEKDAYS_AR, load_employee_calendar, save_employee_calendar,
    get_month_holidays, classify_overtime_day,
)


def _employee_combo(parent):
    combo = QComboBox(parent)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id,employee_number,first_name,last_name FROM employees ORDER BY employee_number"
        ).fetchall()
    for row in rows:
        combo.addItem(
            f"{row['employee_number']} — {row['first_name']} {row['last_name']}",
            int(row["id"]),
        )
    return combo


class WorkCalendarDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("إعداد أيام العمل والإضافي — PAYROLL DZ")
        self.resize(850, 650)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QVBoxLayout(self)

        settings_form = QFormLayout()
        self.employee = _employee_combo(self)
        self.employee.currentIndexChanged.connect(self.load_settings)
        self.basis = QComboBox()
        self.basis.addItem("راتب شهري على أساس 30 يوماً", "30")
        self.basis.addItem("راتب على أساس أيام العمل الفعلية", "actual_workdays")
        settings_form.addRow("الموظف", self.employee)
        settings_form.addRow("طريقة حساب الراتب", self.basis)
        root.addLayout(settings_form)

        root.addWidget(QLabel("أيام الراحة الأسبوعية — يمكن تحديد أكثر من يوم"))
        days_row = QHBoxLayout()
        self.rest_checks = []
        for index, name in enumerate(WEEKDAYS_AR):
            check = QCheckBox(name)
            check.setProperty("weekday_index", index)
            self.rest_checks.append(check)
            days_row.addWidget(check)
        root.addLayout(days_row)
        save_settings = QPushButton("حفظ إعدادات الموظف")
        save_settings.clicked.connect(self.save_settings)
        root.addWidget(save_settings)

        root.addWidget(QLabel("العطل الرسمية"))
        holiday_form = QHBoxLayout()
        self.holiday_date = QDateEdit(QDate.currentDate())
        self.holiday_date.setCalendarPopup(True)
        self.holiday_date.setDisplayFormat("yyyy-MM-dd")
        self.holiday_name = QLineEdit()
        self.holiday_name.setPlaceholderText("اسم العطلة")
        add_holiday = QPushButton("إضافة عطلة")
        add_holiday.clicked.connect(self.add_holiday)
        holiday_form.addWidget(self.holiday_date)
        holiday_form.addWidget(self.holiday_name)
        holiday_form.addWidget(add_holiday)
        root.addLayout(holiday_form)
        self.holiday_table = QTableWidget(0, 2)
        self.holiday_table.setHorizontalHeaderLabels(["التاريخ", "العطلة الرسمية"])
        self.holiday_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.holiday_table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self.holiday_table)

        root.addWidget(QLabel("تسجيل العمل في يوم راحة أو عطلة"))
        overtime_form = QFormLayout()
        self.overtime_date = QDateEdit(QDate.currentDate())
        self.overtime_date.setCalendarPopup(True)
        self.overtime_date.setDisplayFormat("yyyy-MM-dd")
        self.overtime_hours = QDoubleSpinBox()
        self.overtime_hours.setRange(0, 24)
        self.overtime_hours.setDecimals(2)
        self.overtime_days = QDoubleSpinBox()
        self.overtime_days.setRange(0, 1)
        self.overtime_days.setSingleStep(0.5)
        self.overtime_days.setDecimals(2)
        self.overtime_amount = QDoubleSpinBox()
        self.overtime_amount.setRange(0, 999999999)
        self.overtime_amount.setDecimals(2)
        self.overtime_amount.setSuffix(" دج")
        self.overtime_notes = QLineEdit()
        overtime_form.addRow("تاريخ العمل", self.overtime_date)
        overtime_form.addRow("الساعات الإضافية", self.overtime_hours)
        overtime_form.addRow("الأيام الإضافية", self.overtime_days)
        overtime_form.addRow("قيمة الإضافية (يدوياً)", self.overtime_amount)
        overtime_form.addRow("ملاحظات", self.overtime_notes)
        root.addLayout(overtime_form)
        add_overtime = QPushButton("حفظ العمل الإضافي")
        add_overtime.clicked.connect(self.save_overtime)
        root.addWidget(add_overtime)

        close = QPushButton("إغلاق")
        close.clicked.connect(self.accept)
        root.addWidget(close)
        self.load_settings()
        self.load_holidays()

    def load_settings(self, *_):
        employee_id = self.employee.currentData()
        if employee_id is None:
            return
        with get_connection() as conn:
            settings = load_employee_calendar(conn, employee_id)
        index = self.basis.findData(settings["calculation_basis"])
        self.basis.setCurrentIndex(max(index, 0))
        for check in self.rest_checks:
            check.setChecked(int(check.property("weekday_index")) in settings["rest_days"])

    def save_settings(self):
        employee_id = self.employee.currentData()
        if employee_id is None:
            QMessageBox.warning(self, "إعدادات الموظف", "أضف موظفاً أولاً.")
            return
        days = [
            int(check.property("weekday_index"))
            for check in self.rest_checks if check.isChecked()
        ]
        try:
            with get_connection() as conn:
                save_employee_calendar(conn, employee_id, self.basis.currentData(), days)
            QMessageBox.information(self, "إعدادات الموظف", "تم حفظ طريقة الحساب وأيام الراحة.")
        except Exception as exc:
            QMessageBox.critical(self, "إعدادات الموظف", str(exc))

    def add_holiday(self):
        name = self.holiday_name.text().strip()
        if not name:
            QMessageBox.warning(self, "العطل الرسمية", "أدخل اسم العطلة.")
            return
        day = self.holiday_date.date().toString("yyyy-MM-dd")
        try:
            with get_connection() as conn:
                conn.execute(
                    "INSERT INTO official_holidays(holiday_date,holiday_name) VALUES(?,?)",
                    (day, name),
                )
            self.holiday_name.clear()
            self.load_holidays()
        except Exception as exc:
            QMessageBox.warning(self, "العطل الرسمية", f"تعذر إضافة العطلة: {exc}")

    def load_holidays(self):
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT holiday_date,holiday_name FROM official_holidays ORDER BY holiday_date DESC"
            ).fetchall()
        self.holiday_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            self.holiday_table.setItem(i, 0, QTableWidgetItem(row["holiday_date"]))
            self.holiday_table.setItem(i, 1, QTableWidgetItem(row["holiday_name"]))

    def save_overtime(self):
        employee_id = self.employee.currentData()
        if employee_id is None:
            QMessageBox.warning(self, "الإضافي", "حدد موظفاً أولاً.")
            return
        day = self.overtime_date.date().toString("yyyy-MM-dd")
        with get_connection() as conn:
            settings = load_employee_calendar(conn, employee_id)
            holidays = [row["holiday_date"] for row in conn.execute(
                "SELECT holiday_date FROM official_holidays WHERE holiday_date=?",
                (day,),
            ).fetchall()]
            day_type = classify_overtime_day(day, settings["rest_days"], holidays)
            if day_type == "ordinary":
                QMessageBox.warning(
                    self, "الإضافي",
                    "هذا التاريخ ليس يوم راحة أسبوعية ولا عطلة رسمية للموظف المحدد.",
                )
                return
            conn.execute(
                """INSERT INTO overtime_entries(
                       employee_id,work_date,overtime_hours,overtime_days,day_type,amount,notes
                   ) VALUES(?,?,?,?,?,?,?)""",
                (employee_id, day, self.overtime_hours.value(), self.overtime_days.value(),
                 day_type, self.overtime_amount.value(), self.overtime_notes.text().strip()),
            )
        QMessageBox.information(self, "الإضافي", "تم تسجيل العمل الإضافي بصورة مستقلة.")
