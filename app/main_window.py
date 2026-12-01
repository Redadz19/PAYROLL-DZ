from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QMessageBox, QFileDialog, QInputDialog)
from .database import get_connection, backup_database, DB_PATH
from .employee_dialog import EmployeeDialog\nfrom .modules_dialog import ModulesDialog

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PAYROLL DZ — تسيير الأجور")
        self.resize(1250, 780)
        self.setMinimumSize(950, 620)
        self.setLayoutDirection(Qt.RightToLeft)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        header = QHBoxLayout()
        title = QLabel("PAYROLL DZ")
        title.setStyleSheet("font-size:24px;font-weight:700;color:#21465B")
        self.org_label = QLabel("نظام تسيير الأجور")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.org_label)
        layout.addLayout(header)
        actions = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو الرقم المهني...")
        self.search.textChanged.connect(self.load_employees)
        add_btn = QPushButton("+ إضافة موظف")
        add_btn.clicked.connect(self.add_employee)
        edit_btn = QPushButton("تعديل")
        edit_btn.clicked.connect(self.edit_employee)
        backup_btn = QPushButton("نسخ احتياطي")
        backup_btn.clicked.connect(self.backup)
        org_btn = QPushButton("بيانات المؤسسة")
        org_btn.clicked.connect(self.set_organization)
        for w in (self.search, add_btn, edit_btn, backup_btn, org_btn):
            actions.addWidget(w)
        layout.addLayout(actions)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["الرقم المهني", "الاسم", "اللقب", "المنصب", "تاريخ التوظيف", "الأجر الأساسي", "الحالة"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.doubleClicked.connect(self.edit_employee)
        layout.addWidget(self.table)
        self.statusBar().showMessage(f"قاعدة البيانات المحلية: {DB_PATH}")
        self.setStyleSheet("""
            QMainWindow,QWidget{background:#F2F5F7;color:#263640;font-family:'Segoe UI';font-size:10pt}
            QLineEdit{background:white;border:1px solid #CCD6DC;border-radius:6px;padding:9px}
            QPushButton{background:white;border:1px solid #C8D3D9;border-radius:6px;padding:9px 14px}
            QPushButton:hover{background:#E5EEF2}
            QTableWidget{background:white;border:1px solid #DCE3E7;gridline-color:#EDF1F3}
            QHeaderView::section{background:#E4EDF1;padding:9px;border:0;font-weight:600}
        """)
        self.ensure_organization()
        self.load_employees()

    def ensure_organization(self):
        with get_connection() as conn:
            row = conn.execute("SELECT name FROM organization WHERE id=1").fetchone()
        if not row:
            self.set_organization(first=True)
        else:
            self.org_label.setText(row["name"])

    def set_organization(self, first=False):
        with get_connection() as conn:
            row = conn.execute("SELECT name FROM organization WHERE id=1").fetchone()
        name, ok = QInputDialog.getText(self, "بيانات المؤسسة", "اسم المؤسسة:", text=row["name"] if row else "")
        if not ok:
            if first:
                QMessageBox.information(self, "إعداد أول تشغيل", "يمكنك إدخال بيانات المؤسسة لاحقاً من زر بيانات المؤسسة.")
            return
        if not name.strip():
            QMessageBox.warning(self, "بيانات ناقصة", "اسم المؤسسة مطلوب.")
            return
        with get_connection() as conn:
            conn.execute("INSERT INTO organization(id,name) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name", (name.strip(),))
        self.org_label.setText(name.strip())

    def load_employees(self):
        query = self.search.text().strip() if hasattr(self, "search") else ""
        pattern = f"%{query}%"
        with get_connection() as conn:
            rows = conn.execute("""SELECT * FROM employees WHERE ?='' OR employee_number LIKE ?
                OR first_name LIKE ? OR last_name LIKE ? ORDER BY employee_number""",
                (query, pattern, pattern, pattern)).fetchall()
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [r["employee_number"], r["first_name"], r["last_name"], r["job_title"],
                    r["hire_date"], f'{r["base_salary"]:,.2f}', r["status"]]
            for col, val in enumerate(vals):
                self.table.setItem(i, col, QTableWidgetItem(str(val or "")))
        self.statusBar().showMessage(f"عدد الموظفين: {len(rows)} | قاعدة البيانات محفوظة محلياً")

    def add_employee(self):
        dialog = EmployeeDialog(parent=self)
        if dialog.exec():
            try:
                with get_connection() as conn:
                    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,first_name_fr,
                        last_name_fr,national_id,social_security_number,hire_date,job_title,base_salary)
                        VALUES(?,?,?,?,?,?,?,?,?,?)""", dialog.values())
                self.load_employees()
            except Exception as exc:
                QMessageBox.critical(self, "تعذر حفظ الموظف", str(exc))

    def selected_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        number = self.table.item(row, 0).text()
        with get_connection() as conn:
            found = conn.execute("SELECT id FROM employees WHERE employee_number=?", (number,)).fetchone()
        return found["id"] if found else None

    def edit_employee(self):
        ident = self.selected_id()
        if ident is None:
            QMessageBox.information(self, "تحديد موظف", "حدد موظفاً أولاً.")
            return
        with get_connection() as conn:
            employee = conn.execute("SELECT * FROM employees WHERE id=?", (ident,)).fetchone()
        dialog = EmployeeDialog(employee, self)
        if dialog.exec():
            try:
                with get_connection() as conn:
                    conn.execute("""UPDATE employees SET employee_number=?,first_name=?,last_name=?,first_name_fr=?,
                        last_name_fr=?,national_id=?,social_security_number=?,hire_date=?,job_title=?,base_salary=?,
                        updated_at=CURRENT_TIMESTAMP WHERE id=?""", dialog.values() + (ident,))
                self.load_employees()
            except Exception as exc:
                QMessageBox.critical(self, "تعذر تحديث الموظف", str(exc))

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "حفظ نسخة احتياطية", "PAYROLL-DZ-backup.sqlite3", "SQLite (*.sqlite3 *.db)")
        if not path:
            return
        try:
            backup_database(path)
            QMessageBox.information(self, "النسخ الاحتياطي", "تم إنشاء النسخة الاحتياطية بنجاح.")
        except Exception as exc:
            QMessageBox.critical(self, "فشل النسخ الاحتياطي", str(exc))
