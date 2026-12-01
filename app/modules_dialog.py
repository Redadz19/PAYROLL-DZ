import calendar
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QTabWidget, QWidget,
    QLabel, QPushButton, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox,
    QLineEdit, QTableWidget, QTableWidgetItem, QMessageBox, QCheckBox
)
from .database import get_connection
from .payroll_engine import calculate_employee_pay


def money_box():
    box = QDoubleSpinBox()
    box.setRange(0, 999999999)
    box.setDecimals(2)
    box.setSuffix(" دج")
    return box


def employee_combo(parent):
    combo = QComboBox(parent)
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, employee_number, first_name, last_name FROM employees WHERE status='نشط' ORDER BY employee_number"
        ).fetchall()
    for row in rows:
        combo.addItem(f"{row['employee_number']} — {row['first_name']} {row['last_name']}", row["id"])
    return combo


def table_for(parent, headers):
    table = QTableWidget(0, len(headers), parent)
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectRows)
    table.horizontalHeader().setStretchLastSection(True)
    return table


class ModulesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("وحدات الموارد البشرية والرواتب — PAYROLL DZ")
        self.resize(1050, 720)
        self.setLayoutDirection(Qt.RightToLeft)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        tabs.addTab(self._attendance_tab(), "الحضور والغياب")
        tabs.addTab(self._contracts_tab(), "العقود")
        tabs.addTab(self._components_tab(), "مكونات الأجر")
        tabs.addTab(self._advances_tab(), "السلف")
        tabs.addTab(self._rules_tab(), "قواعد CNAS و IRG")
        tabs.addTab(self._payroll_tab(), "حساب الرواتب")
        close = QPushButton("إغلاق")
        close.clicked.connect(self.accept)
        layout.addWidget(close)

    def _attendance_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.att_employee = employee_combo(self)
        self.att_date = QDateEdit(QDate.currentDate())
        self.att_date.setCalendarPopup(True)
        self.att_date.setDisplayFormat("yyyy-MM-dd")
        self.att_status = QComboBox()
        self.att_status.addItems(["حاضر", "غائب", "عطلة", "مرضية", "مهمة"])
        self.att_hours = QDoubleSpinBox()
        self.att_hours.setRange(0, 24)
        self.att_hours.setDecimals(2)
        self.att_overtime = QDoubleSpinBox()
        self.att_overtime.setRange(0, 24)
        self.att_overtime.setDecimals(2)
        self.att_notes = QLineEdit()
        for label, widget in [
            ("الموظف", self.att_employee), ("التاريخ", self.att_date),
            ("الحالة", self.att_status), ("ساعات العمل", self.att_hours),
            ("الساعات الإضافية", self.att_overtime), ("أيام الغياب (0.5 أو 1)", self.att_absence), ("ملاحظات", self.att_notes)
        ]:
            form.addRow(label, widget)
        layout.addLayout(form)
        save = QPushButton("حفظ سجل الحضور")
        save.clicked.connect(self.save_attendance)
        layout.addWidget(save)
        self.att_table = table_for(self, ["التاريخ", "الرقم المهني", "الموظف", "الحالة", "الساعات", "الإضافي"])
        layout.addWidget(self.att_table)
        self.load_attendance()
        return page

    def save_attendance(self):
        employee_id = self.att_employee.currentData()
        if employee_id is None:
            QMessageBox.warning(self, "الحضور", "أضف موظفاً أولاً.")
            return
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO attendance(employee_id,work_date,status,hours_worked,overtime_hours,notes)
                   VALUES(?,?,?,?,?,?)
                   ON CONFLICT(employee_id,work_date) DO UPDATE SET
                   status=excluded.status,hours_worked=excluded.hours_worked,
                   overtime_hours=excluded.overtime_hours,absence_days=excluded.absence_days,notes=excluded.notes""",
                (employee_id, self.att_date.date().toString("yyyy-MM-dd"),
                 self.att_status.currentText(), self.att_hours.value(),
                 self.att_overtime.value(), self.att_notes.text().strip())
            )
        self.load_attendance()
        QMessageBox.information(self, "الحضور", "تم حفظ سجل الحضور.")

    def load_attendance(self):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT a.work_date,e.employee_number,e.first_name,e.last_name,
                          a.status,a.hours_worked,a.overtime_hours
                   FROM attendance a JOIN employees e ON e.id=a.employee_id
                   ORDER BY a.work_date DESC,a.id DESC LIMIT 200"""
            ).fetchall()
        self.att_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row["work_date"], row["employee_number"],
                      row["first_name"] + " " + row["last_name"], row["status"],
                      row["hours_worked"], row["overtime_hours"]]
            for j, value in enumerate(values):
                self.att_table.setItem(i, j, QTableWidgetItem(str(value)))

    def _contracts_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.contract_employee = employee_combo(self)
        self.contract_type = QComboBox()
        self.contract_type.addItems(["دائم (CDI)", "محدد المدة (CDD)", "تربص", "جزئي", "آخر"])
        self.contract_start = QDateEdit(QDate.currentDate())
        self.contract_start.setCalendarPopup(True)
        self.contract_start.setDisplayFormat("yyyy-MM-dd")
        self.contract_end = QDateEdit(QDate.currentDate())
        self.contract_end.setCalendarPopup(True)
        self.contract_end.setDisplayFormat("yyyy-MM-dd")
        self.contract_end.setSpecialValueText("غير محدد")
        self.contract_end.setDate(QDate(2000, 1, 1))
        self.contract_notes = QLineEdit()
        for label, widget in [
            ("الموظف", self.contract_employee), ("نوع العقد", self.contract_type),
            ("تاريخ البداية", self.contract_start), ("تاريخ النهاية (اختياري)", self.contract_end),
            ("ملاحظات", self.contract_notes)
        ]:
            form.addRow(label, widget)
        layout.addLayout(form)
        save = QPushButton("إضافة عقد")
        save.clicked.connect(self.save_contract)
        layout.addWidget(save)
        self.contract_table = table_for(self, ["الموظف", "نوع العقد", "البداية", "النهاية"])
        layout.addWidget(self.contract_table)
        self.load_contracts()
        return page

    def save_contract(self):
        employee_id = self.contract_employee.currentData()
        if employee_id is None:
            QMessageBox.warning(self, "العقود", "أضف موظفاً أولاً.")
            return
        end = self.contract_end.date().toString("yyyy-MM-dd")
        if self.contract_end.date() == QDate(2000, 1, 1):
            end = None
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO contracts(employee_id,contract_type,start_date,end_date,notes) VALUES(?,?,?,?,?)",
                (employee_id, self.contract_type.currentText(),
                 self.contract_start.date().toString("yyyy-MM-dd"), end,
                 self.contract_notes.text().strip())
            )
        self.load_contracts()
        QMessageBox.information(self, "العقود", "تمت إضافة العقد.")

    def load_contracts(self):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT e.employee_number,e.first_name,e.last_name,c.contract_type,c.start_date,c.end_date
                   FROM contracts c JOIN employees e ON e.id=c.employee_id ORDER BY c.start_date DESC"""
            ).fetchall()
        self.contract_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row["employee_number"] + " — " + row["first_name"] + " " + row["last_name"],
                      row["contract_type"], row["start_date"], row["end_date"] or "مفتوح"]
            for j, value in enumerate(values):
                self.contract_table.setItem(i, j, QTableWidgetItem(str(value)))

    def _components_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.comp_code = QLineEdit()
        self.comp_name = QLineEdit()
        self.comp_name_fr = QLineEdit()
        self.comp_type = QComboBox()
        self.comp_type.addItem("منحة / تعويض", "earning")
        self.comp_type.addItem("اقتطاع", "deduction")
        self.comp_calc = QComboBox()
        self.comp_calc.addItem("مبلغ ثابت", "fixed")
        self.comp_calc.addItem("نسبة من الأجر الأساسي", "percentage")
        self.comp_value = money_box()
        self.comp_cnas = QCheckBox("يدخل في وعاء CNAS")
        self.comp_tax = QCheckBox("يدخل في وعاء IRG")
        for label, widget in [
            ("رمز المكون", self.comp_code), ("التسمية بالعربية", self.comp_name),
            ("التسمية بالفرنسية", self.comp_name_fr), ("النوع", self.comp_type),
            ("طريقة الحساب", self.comp_calc), ("القيمة الافتراضية", self.comp_value),
            ("وعاء الاشتراك", self.comp_cnas), ("الوعاء الضريبي", self.comp_tax)
        ]:
            form.addRow(label, widget)
        layout.addLayout(form)
        save = QPushButton("حفظ مكون الأجر")
        save.clicked.connect(self.save_component)
        layout.addWidget(save)
        self.comp_table = table_for(self, ["الرمز", "التسمية", "النوع", "طريقة الحساب", "القيمة", "CNAS", "IRG"])
        layout.addWidget(self.comp_table)
        assign_form = QFormLayout()
        self.assign_employee = employee_combo(self)
        self.assign_component = QComboBox()
        self.assign_value = money_box()
        self.assign_start = QDateEdit(QDate.currentDate())
        self.assign_start.setCalendarPopup(True)
        self.assign_start.setDisplayFormat("yyyy-MM-dd")
        for label, widget in [
            ("إسناد إلى الموظف", self.assign_employee), ("المكون", self.assign_component),
            ("قيمة الموظف", self.assign_value), ("تاريخ السريان", self.assign_start)
        ]:
            assign_form.addRow(label, widget)
        layout.addLayout(assign_form)
        assign = QPushButton("إسناد المكون للموظف")
        assign.clicked.connect(self.assign_component_to_employee)
        layout.addWidget(assign)
        self.load_components()
        return page

    def save_component(self):
        code, name = self.comp_code.text().strip(), self.comp_name.text().strip()
        if not code or not name:
            QMessageBox.warning(self, "مكونات الأجر", "الرمز والتسمية مطلوبان.")
            return
        try:
            with get_connection() as conn:
                conn.execute(
                    """INSERT INTO salary_components(code,name_ar,name_fr,component_type,calculation_type,
                       default_value,included_in_cnas_base,included_in_taxable_base)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (code, name, self.comp_name_fr.text().strip(), self.comp_type.currentData(),
                     self.comp_calc.currentData(), self.comp_value.value(),
                     int(self.comp_cnas.isChecked()), int(self.comp_tax.isChecked()))
                )
            self.load_components()
        except Exception as exc:
            QMessageBox.critical(self, "مكونات الأجر", str(exc))

    def load_components(self):
        with get_connection() as conn:
            rows = conn.execute("SELECT * FROM salary_components ORDER BY code").fetchall()
        self.comp_table.setRowCount(len(rows))
        self.assign_component.clear()
        for i, row in enumerate(rows):
            values = [row["code"], row["name_ar"], row["component_type"],
                      row["calculation_type"], row["default_value"],
                      "نعم" if row["included_in_cnas_base"] else "لا",
                      "نعم" if row["included_in_taxable_base"] else "لا"]
            for j, value in enumerate(values):
                self.comp_table.setItem(i, j, QTableWidgetItem(str(value)))
            self.assign_component.addItem(f"{row['code']} — {row['name_ar']}", row["id"])

    def assign_component_to_employee(self):
        employee_id, component_id = self.assign_employee.currentData(), self.assign_component.currentData()
        if employee_id is None or component_id is None:
            QMessageBox.warning(self, "إسناد المكون", "اختر موظفاً ومكوناً.")
            return
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO employee_components(employee_id,component_id,value,start_date)
                   VALUES(?,?,?,?) ON CONFLICT(employee_id,component_id,start_date)
                   DO UPDATE SET value=excluded.value""",
                (employee_id, component_id, self.assign_value.value(),
                 self.assign_start.date().toString("yyyy-MM-dd"))
            )
        QMessageBox.information(self, "إسناد المكون", "تم إسناد المكون إلى الموظف.")

    def _advances_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.advance_employee = employee_combo(self)
        self.advance_amount = money_box()
        self.advance_installment = money_box()
        self.advance_date = QDateEdit(QDate.currentDate())
        self.advance_date.setCalendarPopup(True)
        self.advance_date.setDisplayFormat("yyyy-MM-dd")
        self.advance_notes = QLineEdit()
        for label, widget in [
            ("الموظف", self.advance_employee), ("مبلغ السلفة", self.advance_amount),
            ("القسط الشهري", self.advance_installment), ("تاريخ السلفة", self.advance_date),
            ("ملاحظات", self.advance_notes)
        ]:
            form.addRow(label, widget)
        layout.addLayout(form)
        save = QPushButton("تسجيل السلفة")
        save.clicked.connect(self.save_advance)
        layout.addWidget(save)
        self.advance_table = table_for(self, ["الموظف", "المبلغ", "القسط", "المتبقي", "التاريخ"])
        layout.addWidget(self.advance_table)
        self.load_advances()
        return page

    def save_advance(self):
        employee_id, amount = self.advance_employee.currentData(), self.advance_amount.value()
        if employee_id is None or amount <= 0:
            QMessageBox.warning(self, "السلف", "اختر موظفاً وأدخل مبلغاً صحيحاً.")
            return
        with get_connection() as conn:
            conn.execute(
                """INSERT INTO advances(employee_id,amount,issue_date,installment_amount,remaining_amount,notes)
                   VALUES(?,?,?,?,?,?)""",
                (employee_id, amount, self.advance_date.date().toString("yyyy-MM-dd"),
                 self.advance_installment.value(), amount, self.advance_notes.text().strip())
            )
        self.load_advances()

    def load_advances(self):
        with get_connection() as conn:
            rows = conn.execute(
                """SELECT e.employee_number,e.first_name,e.last_name,a.amount,a.installment_amount,
                          a.remaining_amount,a.issue_date FROM advances a
                   JOIN employees e ON e.id=a.employee_id ORDER BY a.issue_date DESC"""
            ).fetchall()
        self.advance_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row["employee_number"] + " — " + row["first_name"] + " " + row["last_name"],
                      row["amount"], row["installment_amount"], row["remaining_amount"], row["issue_date"]]
            for j, value in enumerate(values):
                self.advance_table.setItem(i, j, QTableWidgetItem(str(value)))

    def _rules_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel("أدخل النسب والشرائح بعد التحقق من النصوص الرسمية الجزائرية. لا يضع البرنامج قيماً قانونية افتراضية.")
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        self.rule_code = QComboBox()
        self.rule_code.addItems(["CNAS_EMPLOYEE", "CNAS_EMPLOYER"])
        self.rule_label = QLineEdit()
        self.rule_value = QDoubleSpinBox()
        self.rule_value.setRange(0, 100)
        self.rule_value.setDecimals(4)
        self.rule_value.setSuffix(" %")
        self.rule_date = QDateEdit(QDate.currentDate())
        self.rule_date.setCalendarPopup(True)
        self.rule_date.setDisplayFormat("yyyy-MM-dd")
        for label, widget in [("نوع النسبة", self.rule_code), ("الوصف", self.rule_label),
                              ("النسبة", self.rule_value), ("تاريخ السريان", self.rule_date)]:
            form.addRow(label, widget)
        layout.addLayout(form)
        save_rule = QPushButton("حفظ نسبة CNAS")
        save_rule.clicked.connect(self.save_rule)
        layout.addWidget(save_rule)
        self.rule_table = table_for(self, ["القاعدة", "الوصف", "القيمة", "تاريخ السريان"])
        layout.addWidget(self.rule_table)
        bracket_form = QFormLayout()
        self.bracket_lower = money_box()
        self.bracket_upper = money_box()
        self.bracket_upper.setSpecialValueText("بلا حد أعلى")
        self.bracket_rate = QDoubleSpinBox()
        self.bracket_rate.setRange(0, 100)
        self.bracket_rate.setDecimals(4)
        self.bracket_rate.setSuffix(" %")
        self.bracket_date = QDateEdit(QDate.currentDate())
        self.bracket_date.setCalendarPopup(True)
        self.bracket_date.setDisplayFormat("yyyy-MM-dd")
        for label, widget in [("بداية الشريحة", self.bracket_lower), ("نهاية الشريحة (0 = مفتوحة)", self.bracket_upper),
                              ("النسبة", self.bracket_rate), ("تاريخ السريان", self.bracket_date)]:
            bracket_form.addRow(label, widget)
        layout.addLayout(bracket_form)
        save_bracket = QPushButton("إضافة شريحة IRG")
        save_bracket.clicked.connect(self.save_bracket)
        layout.addWidget(save_bracket)
        self.load_rules()
        return page

    def save_rule(self):
        if not self.rule_label.text().strip():
            QMessageBox.warning(self, "قواعد الحساب", "أدخل وصف النسبة.")
            return
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO tax_rules(rule_code,label,value,unit,effective_from) VALUES(?,?,?,?,?)",
                (self.rule_code.currentText(), self.rule_label.text().strip(),
                 self.rule_value.value(), "percent", self.rule_date.date().toString("yyyy-MM-dd"))
            )
        self.load_rules()

    def save_bracket(self):
        upper = self.bracket_upper.value() or None
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO tax_brackets(rule_code,lower_bound,upper_bound,rate,effective_from) VALUES('IRG',?,?,?,?)",
                (self.bracket_lower.value(), upper, self.bracket_rate.value(),
                 self.bracket_date.date().toString("yyyy-MM-dd"))
            )
        self.load_rules()

    def load_rules(self):
        with get_connection() as conn:
            rows = conn.execute("SELECT * FROM tax_rules ORDER BY effective_from DESC,id DESC").fetchall()
        self.rule_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row["rule_code"], row["label"], row["value"], row["effective_from"]]
            for j, value in enumerate(values):
                self.rule_table.setItem(i, j, QTableWidgetItem(str(value)))

    def _payroll_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QHBoxLayout()
        self.pay_year = QSpinBox()
        self.pay_year.setRange(2000, 2100)
        self.pay_year.setValue(QDate.currentDate().year())
        self.pay_month = QComboBox()
        for month in range(1, 13):
            self.pay_month.addItem(f"{month:02d}", month)
        self.pay_month.setCurrentIndex(QDate.currentDate().month() - 1)
        form.addWidget(QLabel("السنة"))
        form.addWidget(self.pay_year)
        form.addWidget(QLabel("الشهر"))
        form.addWidget(self.pay_month)
        layout.addLayout(form)
        note = QLabel("ينشئ البرنامج مسودة رواتب بعد ضبط نسب CNAS وشرائح IRG. تُخصم أقساط السلف المستحقة وتُسجل في سجل التسديد. لا يتم اعتماد أي كشف تلقائياً. احتسب الأشهر بالتسلسل الزمني.")
        note.setWordWrap(True)
        layout.addWidget(note)
        calculate = QPushButton("احتساب مسودة الرواتب")
        calculate.clicked.connect(self.generate_payroll)
        layout.addWidget(calculate)
        self.pay_table = table_for(self, ["الرقم المهني", "الموظف", "الخام", "CNAS موظف", "IRG", "الصافي"])
        layout.addWidget(self.pay_table)
        self.pay_year.valueChanged.connect(self.load_payroll_records)
        self.pay_month.currentIndexChanged.connect(self.load_payroll_records)
        self.load_payroll_records()
        return page

    def load_payroll_records(self, *_):
        year, month = self.pay_year.value(), self.pay_month.currentData()
        with get_connection() as conn:
            period = conn.execute(
                "SELECT id FROM payroll_periods WHERE year=? AND month=?",
                (year, month)
            ).fetchone()
            rows = []
            if period:
                rows = conn.execute(
                    """SELECT e.employee_number,e.first_name,e.last_name,
                              r.gross_salary,r.cnas_employee,r.irg,r.net_salary
                       FROM payroll_records r
                       JOIN employees e ON e.id=r.employee_id
                       WHERE r.period_id=?
                       ORDER BY e.employee_number""",
                    (period["id"],)
                ).fetchall()
        self.pay_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [
                row["employee_number"],
                row["first_name"] + " " + row["last_name"],
                row["gross_salary"], row["cnas_employee"], row["irg"], row["net_salary"]
            ]
            for j, value in enumerate(values):
                self.pay_table.setItem(i, j, QTableWidgetItem(str(value)))

    def generate_payroll(self):
        year, month = self.pay_year.value(), self.pay_month.currentData()
        last_day = calendar.monthrange(year, month)[1]
        on_date = f"{year:04d}-{month:02d}-{last_day:02d}"
        try:
            with get_connection() as conn:
                conn.execute(
                    "INSERT INTO payroll_periods(year,month,status) VALUES(?,?,'مسودة') ON CONFLICT(year,month) DO NOTHING",
                    (year, month)
                )
                period = conn.execute(
                    "SELECT id,status FROM payroll_periods WHERE year=? AND month=?",
                    (year, month)
                ).fetchone()
                if period["status"] != "مسودة":
                    raise ValueError("فترة الرواتب مغلقة أو معتمدة، ولا يمكن إعادة احتسابها.")
                employees = conn.execute(
                    "SELECT id,employee_number,first_name,last_name FROM employees WHERE status='نشط' ORDER BY employee_number"
                ).fetchall()
                results = []
                for employee in employees:
                    existing = conn.execute(
                        "SELECT id,status FROM payroll_records WHERE period_id=? AND employee_id=?",
                        (period["id"], employee["id"])
                    ).fetchone()
                    # Never alter an approved/closed employee payroll record.
                    if existing and existing["status"] != "مسودة":
                        continue
                    # If this draft is recalculated, first reverse its previous
                    # advance repayments so installments are not deducted twice.
                    if existing:
                        old_repayments = conn.execute(
                            "SELECT advance_id, amount FROM advance_repayments WHERE payroll_record_id=?",
                            (existing["id"],)
                        ).fetchall()
                        for old in old_repayments:
                            conn.execute(
                                "UPDATE advances SET remaining_amount=remaining_amount+? WHERE id=?",
                                (old["amount"], old["advance_id"])
                            )
                        conn.execute(
                            "DELETE FROM advance_repayments WHERE payroll_record_id=?",
                            (existing["id"],)
                        )

                    result = calculate_employee_pay(conn, employee["id"], on_date)
                    conn.execute(
                        """INSERT INTO payroll_records(period_id,employee_id,base_salary,bonuses,deductions,
                           gross_salary,cnas_base,taxable_base,cnas_employee,cnas_employer,irg,net_salary,rules_snapshot,status)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'مسودة')
                           ON CONFLICT(period_id,employee_id) DO UPDATE SET
                           base_salary=excluded.base_salary,bonuses=excluded.bonuses,deductions=excluded.deductions,
                           gross_salary=excluded.gross_salary,cnas_base=excluded.cnas_base,taxable_base=excluded.taxable_base,
                           cnas_employee=excluded.cnas_employee,cnas_employer=excluded.cnas_employer,
                           irg=excluded.irg,net_salary=excluded.net_salary,rules_snapshot=excluded.rules_snapshot
                           WHERE payroll_records.status='مسودة'""",
                        (period["id"], employee["id"], result["base_salary"], result["bonuses"],
                         result["deductions"], result["gross_salary"], result["cnas_base"],
                         result["taxable_base"], result["cnas_employee"], result["cnas_employer"],
                         result["irg"], result["net_salary"], result["rules_snapshot"])
                    )
                    record = conn.execute(
                        "SELECT id FROM payroll_records WHERE period_id=? AND employee_id=?",
                        (period["id"], employee["id"])
                    ).fetchone()
                    conn.execute("DELETE FROM payroll_record_items WHERE payroll_record_id=?", (record["id"],))
                    for item in result["items"]:
                        conn.execute(
                            """INSERT INTO payroll_record_items(payroll_record_id,component_code,component_name,
                               component_type,amount,cnas_included,taxable_included) VALUES(?,?,?,?,?,?,?)""",
                            (record["id"], item["code"], item["name"], item["type"], item["amount"],
                             int(item["cnas_included"]), int(item["taxable_included"]))
                        )
                    for repayment in result["advance_repayments"]:
                        changed = conn.execute(
                            """UPDATE advances SET remaining_amount=remaining_amount-?
                               WHERE id=? AND remaining_amount>=?""",
                            (repayment["amount"], repayment["advance_id"], repayment["amount"])
                        ).rowcount
                        if changed != 1:
                            raise ValueError("تعذر تسجيل قسط السلفة بسبب تغير الرصيد. أعد المحاولة.")
                        conn.execute(
                            """INSERT INTO advance_repayments(advance_id,payroll_record_id,amount)
                               VALUES(?,?,?)""",
                            (repayment["advance_id"], record["id"], repayment["amount"])
                        )
                    results.append((employee, result))
            self.pay_table.setRowCount(len(results))
            for i, (employee, result) in enumerate(results):
                values = [employee["employee_number"],
                          employee["first_name"] + " " + employee["last_name"],
                          result["gross_salary"], result["cnas_employee"], result["irg"], result["net_salary"]]
                for j, value in enumerate(values):
                    self.pay_table.setItem(i, j, QTableWidgetItem(str(value)))
            QMessageBox.information(
                self, "مسودة الرواتب",
                f"تم احتساب {len(results)} موظفاً وحفظ المسودة. تم تجاوز أي كشف معتمد أو مغلق دون تغييره."
            )
        except Exception as exc:
            QMessageBox.critical(self, "تعذر احتساب الرواتب", str(exc))
