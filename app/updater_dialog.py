"""In-app updater for PAYROLL DZ Windows builds."""
import hashlib
import json
import os
import tempfile
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal, QProcess
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QProgressBar,
    QMessageBox, QTextBrowser
)

APP_VERSION = "1.0.1"
LATEST_RELEASE_API = "https://api.github.com/repos/Redadz19/PAYROLL-DZ/releases/latest"


class DownloadWorker(QThread):
    progress = Signal(int)
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, url, expected_sha256, parent=None):
        super().__init__(parent)
        self.url = url
        self.expected_sha256 = expected_sha256.lower()

    def run(self):
        try:
            request = urllib.request.Request(
                self.url, headers={"User-Agent": "PAYROLL-DZ-Updater"}
            )
            digest = hashlib.sha256()
            fd, filename = tempfile.mkstemp(
                prefix="payroll-dz-update-", suffix=".exe"
            )
            os.close(fd)
            target = Path(filename)
            try:
                with urllib.request.urlopen(request, timeout=40) as response, target.open("wb") as output:
                    total = int(response.headers.get("Content-Length", "0") or 0)
                    received = 0
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        if total:
                            self.progress.emit(min(100, int(received * 100 / total)))
                if self.expected_sha256 and digest.hexdigest().lower() != self.expected_sha256:
                    raise ValueError("فشل التحقق من سلامة ملف التحديث (SHA-256).")
                self.completed.emit(str(target))
            except Exception:
                target.unlink(missing_ok=True)
                raise
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تحديث PAYROLL DZ")
        self.setMinimumWidth(520)
        self.setLayoutDirection(__import__("PySide6.QtCore", fromlist=["Qt"]).Qt.RightToLeft)
        self.manifest = None
        self.worker = None
        self.installer_path = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"الإصدار المثبت: {APP_VERSION}"))
        self.status = QLabel("اضغط للتحقق من وجود إصدار جديد.")
        layout.addWidget(self.status)
        self.notes = QTextBrowser()
        self.notes.setMaximumHeight(150)
        layout.addWidget(self.notes)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.check_button = QPushButton("التحقق من التحديثات")
        self.check_button.clicked.connect(self.check_updates)
        layout.addWidget(self.check_button)
        self.install_button = QPushButton("تنزيل التحديث وتثبيته")
        self.install_button.setEnabled(False)
        self.install_button.clicked.connect(self.download_update)
        layout.addWidget(self.install_button)
        close = QPushButton("إغلاق")
        close.clicked.connect(self.reject)
        layout.addWidget(close)

    def check_updates(self):
        self.check_button.setEnabled(False)
        self.status.setText("جارٍ التحقق من خادم التحديثات...")
        try:
            request = urllib.request.Request(
                LATEST_RELEASE_API,
                headers={"User-Agent": "PAYROLL-DZ-Updater", "Accept": "application/vnd.github+json"}
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                release = json.loads(response.read().decode("utf-8"))
            manifest_asset = next(
                (asset for asset in release.get("assets", [])
                 if asset.get("name") == "PAYROLL-DZ-Update.json"), None
            )
            if not manifest_asset:
                raise ValueError("الإصدار المنشور لا يحتوي على ملف معلومات التحديث.")
            manifest_request = urllib.request.Request(
                manifest_asset["browser_download_url"],
                headers={"User-Agent": "PAYROLL-DZ-Updater"}
            )
            with urllib.request.urlopen(manifest_request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
            required = ("version", "download_url", "sha256")
            if any(not data.get(key) for key in required):
                raise ValueError("ملف معلومات التحديث غير مكتمل.")
            if not data["sha256"] or len(data["sha256"]) != 64:\n                raise ValueError("ملف التحديث لا يحتوي على بصمة SHA-256 صالحة.")\n            self.manifest = data
            self.notes.setPlainText(data.get("changelog", "لا توجد تفاصيل للتحديث."))
            if self._version_tuple(data["version"]) > self._version_tuple(APP_VERSION):
                self.status.setText(f"يتوفر الإصدار الجديد: {data['version']}")
                self.install_button.setEnabled(True)
            else:
                self.status.setText("أنت تستخدم أحدث إصدار متاح.")
                self.install_button.setEnabled(False)
        except Exception as exc:
            self.status.setText(f"تعذر التحقق: {exc}")
        finally:
            self.check_button.setEnabled(True)

    @staticmethod
    def _version_tuple(value):
        try:
            return tuple(int(part) for part in value.strip().lstrip("v").split("."))
        except Exception:
            return (0,)

    def download_update(self):
        if not self.manifest:
            return
        self.install_button.setEnabled(False)
        self.check_button.setEnabled(False)
        self.progress.setValue(0)
        self.status.setText("جارٍ تنزيل التحديث...")
        self.worker = DownloadWorker(
            self.manifest["download_url"], self.manifest["sha256"], self
        )
        self.worker.progress.connect(self.progress.setValue)
        self.worker.completed.connect(self._download_complete)
        self.worker.failed.connect(self._download_failed)
        self.worker.start()

    def _download_failed(self, message):
        self.status.setText("فشل تنزيل التحديث.")
        self.check_button.setEnabled(True)
        self.install_button.setEnabled(True)
        QMessageBox.critical(self, "التحديث", message)

    def _download_complete(self, installer):
        self.installer_path = installer
        self.status.setText("اكتمل التنزيل والتحقق من الملف.")
        answer = QMessageBox.question(
            self, "تثبيت التحديث",
            "سيغلق البرنامج مؤقتاً لتثبيت الإصدار الجديد. لن تُحذف قاعدة بيانات الموظفين. هل تريد المتابعة؟"
        )
        if answer != QMessageBox.Yes:
            self.check_button.setEnabled(True)
            self.install_button.setEnabled(True)
            return
        self._launch_installer()

    def _launch_installer(self):
        install_dir = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PAYROLL DZ"
        exe_path = install_dir / "PAYROLL DZ.exe"
        script = Path(tempfile.gettempdir()) / "payroll-dz-update.cmd"
        pid = os.getpid()
        script.write_text(
            "@echo off\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f"taskkill /PID {pid} /F >nul 2>&1\r\n"
            "timeout /t 2 /nobreak >nul\r\n"
            f'"{self.installer_path}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS\r\n'
            f'if exist "{exe_path}" start "" "{exe_path}"\r\n'
            f'del "{self.installer_path}" >nul 2>&1\r\n'
            'del "%~f0" >nul 2>&1\r\n',
            encoding="utf-8"
        )
        if not QProcess.startDetached("cmd.exe", ["/c", str(script)]):
            QMessageBox.critical(self, "التحديث", "تعذر تشغيل برنامج تثبيت التحديث.")
            return
        self.accept()
