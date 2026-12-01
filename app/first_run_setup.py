from __future__ import annotations

import secrets

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QLabel, QLineEdit, QSpinBox,
    QPushButton, QMessageBox, QHBoxLayout
)

from .postgres_setup import ENV_FILE, find_psql, provision_database

POSTGRES_DOWNLOAD = "https://www.postgresql.org/download/windows/"


class FirstRunSetupDialog(QDialog):
    """Guided first-run setup. PostgreSQL installation itself requires admin consent."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("إعداد PAYROLL DZ لأول مرة")
        self.setMinimumWidth(520)
        self.setLayoutDirection(Qt.RightToLeft)
        self.organization = QLineEdit()
        self.organization.setPlaceholderText("الاسم القانوني للمؤسسة")
        self.host = QLineEdit("127.0.0.1")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(5432)
        self.admin_user = QLineEdit("postgres")
        self.admin_password = QLineEdit()
        self.admin_password.setEchoMode(QLineEdit.Password)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "مرحباً بك في PAYROLL DZ. سيقوم المعالج بإنشاء قاعدة البيانات "
            "ومستخدم التطبيق وتسجيل المؤسسة الأولى. أدخل كلمة مرور مسؤول PostgreSQL."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QFormLayout()
        form.addRow("اسم المؤسسة:", self.organization)
        form.addRow("عنوان الخادم:", self.host)
        form.addRow("المنفذ:", self.port)
        form.addRow("مستخدم PostgreSQL:", self.admin_user)
        form.addRow("كلمة مرور المسؤول:", self.admin_password)
        layout.addLayout(form)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.install_button = QPushButton("تنزيل PostgreSQL الرسمي")
        self.install_button.clicked.connect(self.open_download)
        self.finish_button = QPushButton("إعداد قاعدة البيانات")
        self.finish_button.setObjectName("primaryButton")
        self.finish_button.clicked.connect(self.finish_setup)
        buttons.addWidget(self.install_button)
        buttons.addWidget(self.finish_button)
        layout.addLayout(buttons)

        if find_psql() is None:
            self.status.setText(
                "لم يتم العثور على أدوات PostgreSQL. نزّل الخادم من الموقع الرسمي "
                "وثبّته، ثم أعد تشغيل PAYROLL DZ."
            )
            self.finish_button.setEnabled(False)

    def open_download(self):
        QDesktopServices.openUrl(QUrl(POSTGRES_DOWNLOAD))

    def finish_setup(self):
        if find_psql() is None:
            QMessageBox.warning(self, "PostgreSQL غير مثبت", "ثبّت PostgreSQL أولاً ثم أعد تشغيل البرنامج.")
            return
        app_password = secrets.token_urlsafe(32)
        try:
            self.status.setText("جارٍ إنشاء قاعدة البيانات والجداول...")
            self.finish_button.setEnabled(False)
            provision_database(
                self.host.text().strip(), self.port.value(),
                self.admin_user.text().strip(), self.admin_password.text(),
                app_password, self.organization.text().strip()
            )
            self.accept()
        except Exception as exc:
            self.finish_button.setEnabled(True)
            self.status.setText("تعذر إكمال الإعداد.")
            QMessageBox.critical(
                self, "فشل إعداد قاعدة البيانات",
                f"لم يكتمل الإعداد. تحقق من تشغيل PostgreSQL وكلمة المرور والمنفذ.\n\nالتفاصيل: {exc}"
            )
