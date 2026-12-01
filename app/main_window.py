from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QFrame, QStackedWidget, QMessageBox
from .settings import APP_LANGUAGE
from .employees_page import EmployeesPage

T = {
    "ar": {"subtitle":"نظام تسيير الأجور","dashboard":"لوحة القيادة","employees":"الموظفون","payroll":"إعداد الرواتب","payslips":"كشوف الرواتب","attendance":"الحضور والغيابات","reports":"التقارير","users":"المستخدمون والصلاحيات","settings":"الإعدادات","welcome":"مرحباً بك في PAYROLL DZ","intro":"تسيير أجور المؤسسات الخاصة — الجزائر","warning":"نسخة تطويرية — محرك الحساب القانوني غير مفعّل","language":"Français","later":"سيتم تطوير هذه الوحدة لاحقاً."},
    "fr": {"subtitle":"Gestion de la paie","dashboard":"Tableau de bord","employees":"Employés","payroll":"Préparation de la paie","payslips":"Bulletins de paie","attendance":"Présence et absences","reports":"Rapports","users":"Utilisateurs et rôles","settings":"Paramètres","welcome":"Bienvenue dans PAYROLL DZ","intro":"Gestion de la paie des entreprises privées — Algérie","warning":"Version de développement — calcul légal non activé","language":"العربية","later":"Ce module sera développé ultérieurement."}
}

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.lang = APP_LANGUAGE if APP_LANGUAGE in T else "ar"
        self.t = T[self.lang]
        self.setWindowTitle("PAYROLL DZ")
        self.resize(1300, 800)
        self.setMinimumSize(1080, 700)
        self.setLayoutDirection(Qt.RightToLeft if self.lang == "ar" else Qt.LeftToRight)
        self.build()

    def build(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar_widget = QFrame()
        sidebar_widget.setObjectName("sidebar")
        sidebar_widget.setFixedWidth(245)
        sidebar = QVBoxLayout(sidebar_widget)
        sidebar.setContentsMargins(16, 22, 16, 18)
        brand = QLabel("◈ PAYROLL DZ")
        brand.setObjectName("brand")
        sidebar.addWidget(brand)
        subtitle = QLabel(self.t["subtitle"])
        subtitle.setObjectName("sideSubtitle")
        sidebar.addWidget(subtitle)
        sidebar.addSpacing(20)
        self.stack = QStackedWidget()
        keys = ["dashboard", "employees", "payroll", "payslips", "attendance", "reports", "users", "settings"]
        for index, key in enumerate(keys):
            self.stack.addWidget(EmployeesPage() if key == "employees" else self.make_page(key))
            button = QPushButton(self.t[key])
            button.setObjectName("navButton")
            button.clicked.connect(lambda checked=False, i=index: self.stack.setCurrentIndex(i))
            sidebar.addWidget(button)
        sidebar.addStretch()
        language_button = QPushButton(self.t["language"])
        language_button.setObjectName("languageButton")
        language_button.clicked.connect(lambda: QMessageBox.information(self, "PAYROLL DZ", "غيّر APP_LANGUAGE في ملف .env إلى ar أو fr ثم أعد التشغيل."))
        sidebar.addWidget(language_button)
        content = QWidget()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 24, 28, 22)
        content_layout.addWidget(self.stack)
        outer.addWidget(sidebar_widget)
        outer.addWidget(content, 1)
        self.setStyleSheet(STYLE)

    def make_page(self, key):
        page = QWidget()
        layout = QVBoxLayout(page)
        heading = QLabel(self.t["welcome"] if key == "dashboard" else self.t[key])
        heading.setObjectName("pageTitle")
        layout.addWidget(heading)
        if key == "dashboard":
            intro = QLabel(self.t["intro"])
            intro.setObjectName("muted")
            layout.addWidget(intro)
            cards = QHBoxLayout()
            for label, value in [("عدد الموظفين", "30–100"), ("فترة الرواتب", "—"), ("قاعدة البيانات", "PostgreSQL / LAN")]:
                frame = QFrame()
                frame.setObjectName("metricCard")
                box = QVBoxLayout(frame)
                caption = QLabel(label); caption.setObjectName("muted")
                metric = QLabel(value); metric.setObjectName("metricValue")
                box.addWidget(caption); box.addWidget(metric)
                cards.addWidget(frame)
            layout.addLayout(cards)
            layout.addStretch()
            warning = QLabel(self.t["warning"])
            warning.setObjectName("warning")
            layout.addWidget(warning)
        else:
            note = QLabel(self.t["later"])
            note.setObjectName("muted")
            layout.addWidget(note)
            layout.addStretch()
        return page

STYLE = '''
QMainWindow{background:#F3F5F7}
QWidget{font-family:"Segoe UI","Arial";font-size:10pt;color:#24313B}
#sidebar{background:#1E3442}
#brand{color:white;font-size:21pt;font-weight:700}
#sideSubtitle{color:#B8C7D0}
#navButton{text-align:left;color:#E7EEF2;background:transparent;border:0;padding:12px;border-radius:7px}
#navButton:hover{background:#304B5B}
#languageButton{color:white;background:#304B5B;padding:9px;border-radius:7px}
#content{background:#F3F5F7}
#pageTitle{font-size:22pt;font-weight:700;color:#1D303D}
#muted{color:#74818A}
#metricCard{background:white;border:1px solid #E2E7EB;border-radius:10px;padding:12px;min-height:110px}
#metricValue{font-size:18pt;font-weight:700;color:#1D5268}
#warning{color:#805B16;background:#FFF4D8;padding:11px;border-radius:7px}
QLineEdit,QComboBox,QDateEdit,QDoubleSpinBox{background:white;border:1px solid #D6DEE4;border-radius:6px;padding:7px}
QPushButton{padding:8px 12px;border:1px solid #D3DCE2;border-radius:6px;background:white}
#primaryButton{color:white;background:#1E7185;border:0}
QTableWidget{background:white;border:1px solid #E0E6EA;gridline-color:#EDF0F2}
QHeaderView::section{background:#EAF0F3;padding:9px;border:0}
'''
