import sys
from PySide6.QtWidgets import QApplication, QMessageBox
from app.database import initialize_database
from app.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PAYROLL DZ")
    try:
        initialize_database()
        window = MainWindow()
        window.show()
        return app.exec()
    except Exception as exc:
        QMessageBox.critical(None, "PAYROLL DZ", f"تعذر تشغيل البرنامج:\n{exc}")
        return 1

if __name__ == "__main__":
    sys.exit(main())
