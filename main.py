import sys
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PAYROLL DZ")

    from app.postgres_setup import ENV_FILE
    if not ENV_FILE.exists():
        from app.first_run_setup import FirstRunSetupDialog
        setup = FirstRunSetupDialog()
        if setup.exec() != QDialog.Accepted:
            return 0

    # Import after first-run setup so settings.py reads the newly written .env.
    from app.main_window import MainWindow
    from app.db import test_connection
    try:
        if not test_connection():
            raise RuntimeError("Database health check returned an unexpected result.")
    except Exception as exc:
        QMessageBox.critical(
            None, "تعذر الاتصال بقاعدة البيانات",
            f"لم يتمكن PAYROLL DZ من الاتصال بقاعدة البيانات.\n"
            f"تحقق من تشغيل PostgreSQL وإعدادات الاتصال.\n\nالتفاصيل: {exc}"
        )
        return 1

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
