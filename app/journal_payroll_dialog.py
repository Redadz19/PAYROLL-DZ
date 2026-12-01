"""Monthly payroll journal matching JOURNAL DE PAIE 2026.ods."""
from decimal import Decimal, ROUND_HALF_UP
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QSpinBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QAbstractItemView
)
from .database import get_connection

MONTHS = [
    "جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان",
    "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"
]

def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def calculate_journal_pay(salary, absence_days, advance=0, extra=0):
    """Apply the workbook's 30-day basis and RESTE = SALAIRE DÛ - AVANCE + EXTRA."""
    salary = money(salary)
    absence = Decimal(str(absence_days or 0))
    if absence < 0 or absence > 30:
        raise ValueError("عدد أيام الغياب يجب أن يكون بين 0 و30.")
    if absence * 2 != (absence * 2).to_integral_value():
        raise ValueError("يسمح بإدخال الغياب بنصف يوم فقط.")
    presence = Decimal("30") - absence
    day_rate = salary / Decimal("30")
    due = money(day_rate * presence)
    advance = money(advance)
    extra = money(extra)
    if advance < 0 or extra < 0:
        raise ValueError("التسبيق والإضافي لا يمكن أن يكونا سالبين.")
    rest = money(due - advance + extra)
    return {"presence": presence, "day_rate": money(day_rate), "salary_due": due, "rest": rest}

def _number(item, default=0):
    if item is None or not item.text().strip():
        return default
    return float(item.text().replace(" ", "").replace(",", "."))

class JournalPayrollDialog(QDialog):
    """Editable monthly journal; manual NET A PAYER remains distinct from RESTE."""
    INPUT_COLUMNS = {3, 7, 8, 10, 11}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("PAYROLL DZ — سجل الرواتب الشهري")
        self.resize(1500, 760)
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
        header.addStretch()
        self.summary = QLabel("أدخل الغياب والتسبيقات والإضافات ثم احفظ السجل.")
        header.addWidget(self.summary)
        root.addLayout(header)

        note = QLabel(
            "يعتمد هذا السجل طريقة JOURNAL DE PAIE: الشهر الحسابي 30 يوماً، "
            "والغياب بنصف يوم، والتسبيق والإضافي، مع إمكانية إدخال NET A PAYER يدوياً."
        )
        note.setWordWrap(True)
        root.addWidget(note)

        self.table = QTableWidget(0, 12)
        self.table.setHorizontalHeaderLabels([
            "رقم", "الموظف", "الراتب", "الغياب", "الحضور",
            "قيمة اليوم", "الراتب المستحق", "التسبيق", "الإضافي",
            "الباقي", "الصافي للدفع", "ملاحظات"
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
        save = QPushButton("حفظ سجل الشهر")
        save.clicked.connect(self.save_month)
        close = QPushButton("إغلاق")
        close.clicked.connect(self.accept)
        footer.addWidget(save)
        footer.addWidget(close)
        root.addLayout(footer)

        self.year.valueChanged.connect(self.load_month)
        self.month.currentIndexChanged.connect(self.load_month)
        self.setStyleSheet("""
            QDialog{background:#F2F5F7;color:#263640;font-family:'Segoe UI';font-size:10pt}
            QPushButton{background:white;border:1px solid #C8D3D9;border-radius:6px;padding:8px 14px}
            QPushButton:hover{background:#E5EEF2}
            QTableWidget{background:white;gridline-color:#E6ECEF}
            QHeaderView::section{background:#E4EDF1;padding:8px;border:0;font-weight:600}
        """)
        self.load_month()

    def load_month(self, *_):
        year, month = self.year.value(), self.month.currentData()
        with get_connection() as conn:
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
                5: f'{float(result["day_rate"]):.2f}',
                6: f'{float(result["salary_due"]):.2f}',
                9: f'{float(result["rest"]):.2f}'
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
        total = 0.0
        for row in range(self.table.rowCount()):
            try:
                raw = self.table.item(row, 10).text().strip()
                total += float(raw.replace(" ", "").replace(",", ".")) if raw else float(self.table.item(row, 9).text())
            except (ValueError, AttributeError):
                continue
        self.summary.setText(f"عدد الموظفين: {self.table.rowCount()} | إجمالي الصافي: {total:,.2f} دج")

    def save_month(self):
        year, month = self.year.value(), self.month.currentData()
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
            with get_connection() as conn:
                conn.executemany(
                    """INSERT INTO journal_payroll_lines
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
            QMessageBox.information(self, "سجل الرواتب", "تم حفظ سجل الرواتب الشهري بنجاح.")
            self.update_summary()
        except Exception as exc:
            QMessageBox.critical(self, "تعذر حفظ سجل الرواتب", str(exc))
