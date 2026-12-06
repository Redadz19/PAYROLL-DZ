from __future__ import annotations
import ctypes, os, runpy, secrets, sys, threading, time, webbrowser
from pathlib import Path
APP_URL = "http://127.0.0.1:8765"
def prepare_user_data():
    root = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "PAYROLL-DZ"
    root.mkdir(parents=True, exist_ok=True)
    (root / "documents").mkdir(exist_ok=True)
    (root / "logs").mkdir(exist_ok=True)
    secret_file = root / "secret.key"
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    os.environ["APP_ENV"] = "desktop"
    os.environ["DATABASE_URL"] = "sqlite:///" + (root / "payroll_dz.db").as_posix()
    os.environ["SECRET_KEY"] = secret_file.read_text(encoding="utf-8").strip()
    os.environ["DOCUMENTS_STORAGE_DIR"] = str(root / "documents")
    os.environ["CORS_ORIGINS"] = '["http://127.0.0.1:8765"]'
    return root
def allocate_console():
    if os.name == "nt":
        ctypes.windll.kernel32.AllocConsole()
        sys.stdin = open("CONIN$", "r", encoding="utf-8", errors="replace")
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        sys.stderr = sys.stdout
def show_error(message):
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, message, "PAYROLL-DZ", 0x10)
def main():
    data_dir = prepare_user_data()
    if "--create-admin" in sys.argv:
        allocate_console()
        bootstrap = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "scripts" / "bootstrap_admin.py"
        try:
            namespace = runpy.run_path(str(bootstrap), run_name="payroll_bootstrap")
            namespace["main"]()
        except Exception as exc:
            print(f"تعذر إنشاء المدير: {exc}")
        input("\nاضغط Enter للإغلاق...")
        return
    log_path = data_dir / "logs" / "application.log"
    log_handle = open(log_path, "a", encoding="utf-8")
    sys.stdout = log_handle
    sys.stderr = log_handle
    try:
        import uvicorn
        from app.main import app
        def open_browser():
            time.sleep(1.8)
            webbrowser.open(APP_URL)
        threading.Thread(target=open_browser, daemon=True).start()
        uvicorn.run(app, host="127.0.0.1", port=8765, log_level="warning", access_log=False)
    except Exception as exc:
        log_handle.write(f"\nPAYROLL-DZ startup error: {exc!r}\n")
        log_handle.flush()
        show_error(f"تعذر تشغيل PAYROLL-DZ.\nراجع سجل الأخطاء:\n{log_path}")
if __name__ == "__main__":
    main()
