"""Safe preview-and-import for monthly payroll ODS journals."""
import re
import unicodedata
from pathlib import Path

from odf.opendocument import load
from odf.table import Table, TableRow, TableCell, CoveredTableCell
from odf.namespaces import OFFICENS, TABLENS
from odf.text import P
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog,
    QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox, QMessageBox
)

MONTHS = {
    "JANVIER": 1, "FEVRIER": 2, "FÉVRIER": 2, "MARS": 3,
    "AVRIL": 4, "MAI": 5, "JUIN": 6, "JUILLET": 7,
    "AOUT": 8, "AOÛT": 8, "SEPTEMBRE": 9, "OCTOBRE": 10,
    "NOVEMBRE": 11, "DECEMBRE": 12, "DÉCEMBRE": 12,
}


def normalize_employee_name(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", value.upper()).split())


def _cell_value(cell):
    value_type = cell.getAttrNS(OFFICENS, "value-type")
    value = cell.getAttrNS(OFFICENS, "value")
    if value_type in ("float", "currency", "percentage") and value is not None:
        try:
            return float(value)
        except (TypeError, ValueError):
            pass
    paragraphs = cell.getElementsByType(P)
    text = " ".join("".join(str(node) for node in p.childNodes) for p in paragraphs).strip()
    return text or None


def _expanded_row(row):
    values = []
    for cell in row.childNodes:
        if getattr(cell, "qname", None) not in (TableCell().qname, CoveredTableCell().qname):
            continue
        value = _cell_value(cell)
        repeated = cell.getAttrNS(TABLENS, "number-columns-repeated")
        count = int(repeated) if repeated else 1
        # Avoid expanding huge trailing empty ODS ranges.
        if value is None and len(values) > 40:
            continue
        values.extend([value] * min(count, 100))
    return values


def parse_ods_journal(file_path):
    """Read workbook rows without changing any employee or existing payroll data."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(path)
    document = load(str(path))
    parsed = []
    for sheet in document.spreadsheet.getElementsByType(Table):
        sheet_name = str(sheet.getAttribute("name") or "").strip().upper()
        month = MONTHS.get(sheet_name)
        if not month:
            continue
        rows = sheet.getElementsByType(TableRow)
        header_index = None
        section = "MAIN"
        year = 2026
        for row_index, row in enumerate(rows):
            values = _expanded_row(row)
            text_values = [str(v).strip().upper() if v is not None else "" for v in values]
            joined = " ".join(text_values)
            year_match = re.search(r"\b(20\d{2})\b", joined)
            if year_match:
                year = int(year_match.group(1))
            if any("TRANSPORT" in v for v in text_values):
                section = "TRANSPORT"
                continue
            if "N°" in text_values and "NOM" in text_values:
                header_index = row_index
                # The source workbook uses the columns N°, NOM, SALAIRE... in this order.
                number_col = text_values.index("N°")
                name_col = text_values.index("NOM")
                continue
            if header_index is None or row_index <= header_index:
                continue
            if len(values) <= name_col or len(values) <= number_col:
                continue
            number = values[number_col]
            name = values[name_col]
            if not isinstance(number, (int, float)) or not name:
                continue
            try:
                salary = float(values[name_col + 1] or 0)
                absence = float(values[name_col + 2] or 0)
                advance = float(values[name_col + 7] or 0)
                extra = float(values[name_col + 8] or 0)
            except (IndexError, TypeError, ValueError):
                continue
            net_value = values[name_col + 9] if len(values) > name_col + 9 else None
            # The workbook's NET A PAYER is the column immediately after RESTE.
            # Index offsets from NOM: salary=1, absence=2, advance=7, extra=8,
            # RESTE=9, NET A PAYER=10.
            net_value = values[name_col + 10] if len(values) > name_col + 10 else None
            if not isinstance(net_value, (int, float)):
                net_value = None
            additional = []
            for col, value in enumerate(values[name_col + 11:], start=name_col + 12):
                if value not in (None, ""):
                    additional.append(f"عمود {col}: {value}")
            parsed.append({
                "year": year, "month": month, "section": section,
                "source_number": str(number), "source_name": str(name).strip(),
                "salary": salary, "absence": absence, "advance": advance,
                "extra": extra, "net_override": net_value,
                "notes": "؛ ".join(additional),
            })
    return parsed


class OdsImportDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("استيراد سجل الرواتب من ODS")
        self.resize(1150, 680)
        self.setLayoutDirection(Qt.RightToLeft)
        self.records = []
        self.setLayout(QVBoxLayout())
        layout = self.layout()

        top = QHBoxLayout()
        self.path_label = QLabel("لم يتم اختيار ملف")
        self.path_label.setWordWrap(True)
        choose = QPushButton("اختيار ملف ODS")
        choose.clicked.connect(self.choose_file)
        top.addWidget(self.path_label, 1)
        top.addWidget(choose)
        layout.addLayout(top)

        layout.addWidget(QLabel(
            "يعرض البرنامج السجلات أولاً. تتم مطابقة الموظفين بالاسم الكامل، "
            "ولا يتم تعديل بيانات الموظفين. السجلات غير المطابقة ستُستثنى من الاستيراد."
        ))
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "الشهر", "القسم", "اسم الموظف في الملف", "الراتب",
            "الغياب", "التسبيق", "الصافي المدخل", "نتيجة المطابقة"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)

        self.overwrite = QCheckBox(
            "استبدال سجل الشهر الموجود إذا كان الموظف والقسم مسجلين مسبقاً"
        )
        self.overwrite.setChecked(False)
        layout.addWidget(self.overwrite)

        bottom = QHBoxLayout()
        self.status = QLabel("اختر ملفاً لعرض معاينة الاستيراد.")
        bottom.addWidget(self.status, 1)
        self.import_button = QPushButton("استيراد السجلات المطابقة")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self.import_records)
        close = QPushButton("إغلاق")
        close.clicked.connect(self.reject)
        bottom.addWidget(self.import_button)
        bottom.addWidget(close)
        layout.addLayout(bottom)

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "اختيار سجل الرواتب", "", "OpenDocument Spreadsheet (*.ods)"
        )
        if not path:
            return
        try:
            self.records = parse_ods_journal(path)
            if not self.records:
                raise ValueError("لم يتم العثور على سجلات رواتب قابلة للاستيراد.")
            self._match_employees()
            self.path_label.setText(path)
            self._render_preview()
        except Exception as exc:
            self.records = []
            self.import_button.setEnabled(False)
            QMessageBox.critical(self, "تعذر قراءة الملف", str(exc))

    def _match_employees(self):
        with __import__("app.database", fromlist=["get_connection"]).get_connection() as conn:
            employees = conn.execute(
                "SELECT id,employee_number,first_name,last_name FROM employees"
            ).fetchall()
        index = {}
        for employee in employees:
            full_name = normalize_employee_name(
                f'{employee["first_name"]} {employee["last_name"]}'
            )
            index.setdefault(full_name, []).append(employee)
        for record in self.records:
            matches = index.get(normalize_employee_name(record["source_name"]), [])
            record["employee_id"] = int(matches[0]["id"]) if len(matches) == 1 else None
            record["employee_number"] = str(matches[0]["employee_number"]) if len(matches) == 1 else ""
            record["match_status"] = (
                "مطابقة" if len(matches) == 1 else
                "اسم غير موجود" if not matches else "مطابقة غير فريدة"
            )

    def _render_preview(self):
        self.table.setRowCount(len(self.records))
        months = ["", "جانفي", "فيفري", "مارس", "أفريل", "ماي", "جوان",
                  "جويلية", "أوت", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
        for i, record in enumerate(self.records):
            values = [
                f'{months[record["month"]]} {record["year"]}',
                "النقل" if record["section"] == "TRANSPORT" else "الأجور الرئيسية",
                record["source_name"], f'{record["salary"]:,.2f}',
                str(record["absence"]), f'{record["advance"]:,.2f}',
                "" if record["net_override"] is None else f'{record["net_override"]:,.2f}',
                record["match_status"],
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 7:
                    item.setForeground(Qt.darkGreen if record["employee_id"] else Qt.red)
                self.table.setItem(i, col, item)
        matched = sum(bool(r["employee_id"]) for r in self.records)
        self.status.setText(
            f"السجلات: {len(self.records)} | المطابقة: {matched} | غير المطابقة: {len(self.records)-matched}"
        )
        self.import_button.setEnabled(matched > 0)

    def import_records(self):
        from .database import get_connection
        imported = skipped = 0
        try:
            with get_connection() as conn:
                for record in self.records:
                    if not record["employee_id"]:
                        skipped += 1
                        continue
                    table = (
                        "journal_payroll_transport"
                        if record["section"] == "TRANSPORT"
                        else "journal_payroll_lines"
                    )
                    exists = conn.execute(
                        f"SELECT id FROM {table} WHERE year=? AND month=? AND employee_id=?",
                        (record["year"], record["month"], record["employee_id"])
                    ).fetchone()
                    if exists and not self.overwrite.isChecked():
                        skipped += 1
                        continue
                    if exists:
                        conn.execute(
                            f"""UPDATE {table} SET salary_snapshot=?,absence_days=?,
                               advance_amount=?,extra_amount=?,net_override=?,notes=?,
                               updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                            (record["salary"], record["absence"], record["advance"],
                             record["extra"], record["net_override"], record["notes"], exists["id"])
                        )
                    else:
                        conn.execute(
                            f"""INSERT INTO {table}
                               (year,month,employee_id,salary_snapshot,absence_days,
                                advance_amount,extra_amount,net_override,notes)
                               VALUES(?,?,?,?,?,?,?,?,?)""",
                            (record["year"], record["month"], record["employee_id"],
                             record["salary"], record["absence"], record["advance"],
                             record["extra"], record["net_override"], record["notes"])
                        )
                    imported += 1
            QMessageBox.information(
                self, "اكتمل الاستيراد",
                f"السجلات المستوردة: {imported}\nالسجلات المتجاوزة: {skipped}\n"
                "لم يتم تعديل بيانات الموظفين أو حذف أي سجل آخر."
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "فشل الاستيراد", str(exc))
