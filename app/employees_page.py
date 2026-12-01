from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox
from PySide6.QtCore import Qt
from .employee_repository import EmployeeRepository
from .employee_dialog import EmployeeDialog

class EmployeesPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.repo = EmployeeRepository()
        self.rows = []
        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        title = QLabel("إدارة الموظفين")
        title.setObjectName("pageTitle")
        self.search = QLineEdit()
        self.search.setPlaceholderText("ابحث بالاسم أو الرقم المهني...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.load)
        add_button = QPushButton("+ إضافة موظف")
        add_button.setObjectName("primaryButton")
        add_button.clicked.connect(self.add)
        edit_button = QPushButton("تعديل المحدد")
        edit_button.clicked.connect(self.edit)
        bar.addWidget(title); bar.addStretch(); bar.addWidget(self.search); bar.addWidget(add_button); bar.addWidget(edit_button)
        layout.addLayout(bar)
        self.info = QLabel("قائمة الموظفين")
        self.info.setObjectName("muted")
        layout.addWidget(self.info)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["الرقم المهني", "الاسم بالعربية", "Nom / Prénom", "المنصب", "القسم", "الأجر الأساسي", "الحالة"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.doubleClicked.connect(self.edit)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, 1)
        self.load()

    def load(self):
        try:
            self.rows = self.repo.list_employees(self.search.text().strip())
            self.table.setRowCount(len(self.rows))
            for row, item in enumerate(self.rows):
                values = [item[1], item[2], item[3], item[4], item[5], f"{float(item[7]):,.2f}", {"active": "نشط", "suspended": "معلّق", "terminated": "منتهية العلاقة"}.get(item[8], item[8])]
                for col, value in enumerate(values):
                    cell = QTableWidgetItem(str(value or ""))
                    if col in (0, 5): cell.setTextAlignment(Qt.AlignCenter)
                    self.table.setItem(row, col, cell)
            self.info.setText(f"عدد الموظفين المعروضين: {len(self.rows)}")
        except Exception as exc:
            self.rows = []
            self.table.setRowCount(0)
            self.info.setText("تعذر الاتصال. راجع PostgreSQL وبيانات المؤسسة في .env.")
            self.info.setToolTip(str(exc))

    def add(self):
        try:
            dialog = EmployeeDialog(self.repo.departments(), parent=self)
            if dialog.exec():
                self.repo.save(dialog.values())
                self.load()
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", str(exc))

    def edit(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.rows):
            QMessageBox.information(self, "تحديد موظف", "حدد موظفاً أولاً.")
            return
        try:
            employee = self.repo.get(self.rows[row][0])
            dialog = EmployeeDialog(self.repo.departments(), employee, self)
            if dialog.exec():
                self.repo.save(dialog.values(), employee[0])
                self.load()
        except Exception as exc:
            QMessageBox.critical(self, "خطأ", str(exc))
