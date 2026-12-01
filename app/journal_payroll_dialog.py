"""Monthly payroll journal based on JOURNAL DE PAIE 2026.ods."""
from decimal import Decimal
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QSpinBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QAbstractItemView, QInputDialog
)
from .database import get_connection

MONTHS = [
    "جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان",
    "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"
]

def decimal_value(value):
    return Decimal(str(value or 0))

def format_amount(value):
    return f"{float(value):,.2f}"

def calculate_journal_pay(salary, absence_days, advance=0, extra=0):
    """Workbook formulas: presence=30-absence; due=salary/30*presence; rest=due-advance+extra."""
    salary = decimal_value(salary)
    absence = decimal_value(absence_days)
    advance = decimal_value(advance)
    extra = decimal_value(extra)
    if salary < 0:
        raise ValueError("الراتب لا يمكن أن يكون سالباً.")
    if absence < 0 or absence > 30:
        raise ValueError("عدد أيام الغياب يجب أن يكون بين 0 و30.")
    if absence * 2 != (absence * 2).to_integral_value():
        raise ValueError("يسمح بإدخال الغياب بنصف يوم فقط.")
    if advance < 0 or extra < 0:
        raise ValueError("التسبيق والإضافي لا يمكن أن يكونا سالبين.")
    presence = Decimal("30") - absence
    day_rate = salary / Decimal("30")
    due = salary if presence == Decimal("30") else (salary * presence) / Decimal("30")
    rest = due - advance + extra
    return {
        "presence": presence,
        "day_rate": day_rate,
        "salary_due": due,
        "rest": rest,
    }

def _number(item, default=0):
    if item is None or not item.text().strip():
        return default
    return float(item.text().replace(" ", "").replace(",", "."))

class JournalPayrollDialog(QDialog):
    """Monthly payroll journal with independent main and transport sections."""
    INPUT_COLUMNS = {2, 3, 7, 8, 10, 11}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PAYROLL DZ — سجل الرواتب الشهري")
        self.resize(1550, 780)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QVBoxLayout(self)

        header = QHBoxLayout()
        header.addWidget(QLabel("السنة"))
        self.year = QSpinBox()
        self.year.setRange(2000, 2100)
        self.year.setValue(2026)
        header.addWidget(self.year)
        header.addWidget(QLabel("الشهر"))
        self.month = QComboBox()
        for index, name in enumerate(MONTHS, 1):
            self.month.addItem(name, index)
        header.addWidget(self.month)
        header.addWidget(QLabel("القسم"))
        self.section = QComboBox()
        self.section.addItem("الأجور الرئيسية", "MAIN")
        self.section.addItem("النقل", "TRANSPORT")
        header.addWidget(self.section)
        self.add_transport_btn = QPushButton("إضافة موظف إلى النقل")
        self.add_transport_btn.clicked.connect(self.add_transport_employee)
        header.addWidget(self.add_transport_btn)
        header.addStretch()
        self.summary = QLabel("")
        header.addWidget(self.summary)
        root.addLayout(header)

        note = QLabel(
            "معادلات السجل: الحضور = 30 − الغياب؛ قيمة اليوم = الراتب ÷ 30؛ "
            "الراتب المستحق = قيمة اليوم × الحضور؛ الباقي = المستحق − التسبيق + الإضافي. "
            "صافي الدفع NET A PAYER مستقل ويمكن إدخاله يدوياً."
        )
        note.setWordWrap(True)
        root.addWidget(note)

        self.table = QTableWidget(0, 12)
        self.table.setHorizontalHeaderLabels([
            "رقم", "الموظف", "الراتب", "الغياب", "الحضور",
            "قيمة اليوم", "الراتب المستحق", "التسبيق", "الإضافي",
            "الباقي RESTE", "الصافي NET A PAYER", "ملاحظات"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.itemChanged.connect(self.recalculate_row)
        root.addWidget(self.table)

        footer = QHBoxLayout()
        recalc = QPushButton("إعادة الحساب")
        recalc.clicked.connect(self.recalculate_all)
        footer.addWidget(recalc)
        footer.addStretch()
        save = QPushButton("حفظ سجل القسم")
        save.clicked.connect(self.save_month)
        close = QPushButton("إغلاق")
        close.clicked.connect(self.accept)
        footer.addWidget(save)
        footer.addWidget(close)
        root.addLayout(footer)

        self.year.valueChanged.connect(self.load_month)
        self.month.currentIndexChanged.connect(self.load_month)
        self.section.currentIndexChanged.connect(self.on_section_changed)
        self.setStyleSheet("""
            QDialog{background:#F2F5F7;color:#263640;font-family:'Segoe UI';font-size:10pt}
            QPushButton{background:white;border:1px solid #C8D3D9;border-radius:6px;padding:8px 14px}
            QPushButton:hover{background:#E5EEF2}
            QTableWidget{background:white;gridline-color:#E6ECEF}
            QHeaderView::section{background:#E4EDF1;padding:8px;border:0;font-weight:600}
        """)
        self.on_section_changed()

    def on_section_changed(self, *_):
        is_transport = self.section.currentData() == "TRANSPORT"
        self.add_transport_btn.setVisible(is_transport)
        self.load_month()

    def _table_name(self):
        return "journal_payroll_transport" if self.section.currentData() == "TRANSPORT" else "journal_payroll_lines"

    def load_month(self, *_):
        year, month = self.year.value(), self.month.currentData()
        section = self.section.currentData()
        with get_connection() as conn:
            if section == "MAIN":
                rows = conn.execute(
                    """SELECT e.id,e.employee_number,e.first_name,e.last_name,e.base_salary,
                              j.salary_snapshot,j.absence_days,j.advance_amount,j.extra_amount,
                              j.net_override,j.notes
                       FROM employees e
                       LEFT JOIN journal_payroll_lines j
                         ON j.employee_id=e.id AND j.year=? AND j.month=?
                       WHERE e.status='نشط' OR j.id IS NOT NULL
                       ORDER BY e.employee_number""",
                    (year, month)
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT e.id,e.employee_number,e.first_name,e.last_name,e.base_salary,
                              j.salary_snapshot,j.absence_days,j.advance_amount,j.extra_amount,
                              j.net_override,j.notes
                       FROM journal_payroll_transport j
                       JOIN employees e ON e.id=j.employee_id
                       WHERE j.year=? AND j.month=?
                       ORDER BY e.employee_number""",
                    (year, month)
                ).fetchall()

        blocker = QSignalBlocker(self.table)
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            salary = row["salary_snapshot"] if row["salary_snapshot"] is not None else row["base_salary"]
            values = [
                row["employee_number"], f'{row["first_name"]} {row["last_name"]}',
                f"{float(salary):.2f}", str(row["absence_days"] or 0), "", "", "",
                str(row["advance_amount"] or 0), str(row["extra_amount"] or 0), "",
                "" if row["net_override"] is None else str(row["net_override"]),
                row["notes"] or ""
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, int(row["id"]))
                if col not in self.INPUT_COLUMNS:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(row_index, col, item)
            self.recalculate_row(self.table.item(row_index, 3))
        del blocker
        self.update_summary()

    def add_transport_employee(self):
        with get_connection() as conn:
            employees = conn.execute(
                """SELECT id,employee_number,first_name,last_name,base_salary
                   FROM employees WHERE status='نشط' ORDER BY employee_number"""
            ).fetchall()
        existing = {
            self.table.item(row, 0).data(Qt.UserRole)
            for row in range(self.table.rowCount())
        }
        available = [e for e in employees if int(e["id"]) not in existing]
        if not available:
            QMessageBox.information(self, "قسم النقل", "لا يوجد موظفون إضافيون لإدراجهم في قسم النقل.")
            return
        labels = [f'{e["employee_number"]} — {e["first_name"]} {e["last_name"]}' for e in available]
        chosen, ok = QInputDialog.getItem(self, "إضافة موظف للنقل", "اختر الموظف:", labels, 0, False)
        if not ok or not chosen:
            return
        employee = available[labels.index(chosen)]
        blocker = QSignalBlocker(self.table)
        row = self.table.rowCount()
        self.table.insertRow(row)
        values = [
            employee["employee_number"], f'{employee["first_name"]} {employee["last_name"]}',
            f'{float(employee["base_salary"]):.2f}', "0", "", "", "", "0", "0", "", "", ""
        ]
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setData(Qt.UserRole, int(employee["id"]))
            if col not in self.INPUT_COLUMNS:
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, col, item)
        del blocker
        self.recalculate_row(self.table.item(row, 3))

    def recalculate_row(self, item):
        if item is None:
            return
        row = item.row()
        try:
            result = calculate_journal_pay(
                _number(self.table.item(row, 2)),
                _number(self.table.item(row, 3)),
                _number(self.table.item(row, 7)),
                _number(self.table.item(row, 8))
            )
            calculated = {
                4: f'{float(result["presence"]):g}',
                5: format_amount(result["day_rate"]),
                6: format_amount(result["salary_due"]),
                9: format_amount(result["rest"])
            }
            blocker = QSignalBlocker(self.table)
            for col, value in calculated.items():
                self.table.item(row, col).setText(value)
            del blocker
        except (ValueError, ArithmeticError) as exc:
            self.summary.setText(f"تحقق من بيانات السطر {row + 1}: {exc}")
        self.update_summary()

    def recalculate_all(self):
        for row in range(self.table.rowCount()):
            self.recalculate_row(self.table.item(row, 3))

    def update_summary(self):
        rest_total = 0.0
        net_total = 0.0
        net_entered = 0
        advance_total = 0.0
        for row in range(self.table.rowCount()):
            try:
                rest_total += float(self.table.item(row, 9).text().replace(" ", "").replace(",", "."))
                net_text = self.table.item(row, 10).text().strip()
                if net_text:
                    net_total += float(net_text.replace(" ", "").replace(",", "."))
                    net_entered += 1
                advance_total += _number(self.table.item(row, 7))
            except (ValueError, AttributeError):
                continue
        self.summary.setText(
            f"الموظفون: {self.table.rowCount()} | إجمالي RESTE: {rest_total:,.2f} دج | "
            f"NET A PAYER المدخل ({net_entered}): {net_total:,.2f} دج | "
            f"التسبيقات: {advance_total:,.2f} دج"
        )

    def save_month(self):
        year, month = self.year.value(), self.month.currentData()
        table_name = self._table_name()
        try:
            records = []
            for row in range(self.table.rowCount()):
                employee_id = self.table.item(row, 0).data(Qt.UserRole)
                salary = _number(self.table.item(row, 2))
                absence = _number(self.table.item(row, 3))
                advance = _number(self.table.item(row, 7))
                extra = _number(self.table.item(row, 8))
                calculate_journal_pay(salary, absence, advance, extra)
                net_text = self.table.item(row, 10).text().strip()
                net_override = None if not net_text else float(net_text.replace(" ", "").replace(",", "."))
                if net_override is not None and net_override < 0:
                    raise ValueError("الصافي للدفع لا يمكن أن يكون سالباً.")
                records.append((
                    year, month, employee_id, salary, absence, advance, extra,
                    net_override, self.table.item(row, 11).text()
                ))
            if records:
                with get_connection() as conn:
                    conn.executemany(
                        f"""INSERT INTO {table_name}
                           (year,month,employee_id,salary_snapshot,absence_days,advance_amount,
                            extra_amount,net_override,notes,updated_at)
                           VALUES(?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
                           ON CONFLICT(year,month,employee_id) DO UPDATE SET
                             salary_snapshot=excluded.salary_snapshot,
                             absence_days=excluded.absence_days,
                             advance_amount=excluded.advance_amount,
                             extra_amount=excluded.extra_amount,
                             net_override=excluded.net_override,
                             notes=excluded.notes,updated_at=CURRENT_TIMESTAMP""",
                        records
                    )
            QMessageBox.information(self, "سجل الرواتب", "تم حفظ سجل القسم بنجاح.")
            self.update_summary()
        except Exception as exc:
            QMessageBox.critical(self, "تعذر حفظ سجل الرواتب", str(exc))
