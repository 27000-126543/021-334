import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from app.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("竣工资料组卷助手")
    app.setOrganizationName("GZL")

    default_font = QFont("Microsoft YaHei", 9)
    app.setFont(default_font)

    app.setStyleSheet("""
        * {
            font-family: "Microsoft YaHei", "SimSun", sans-serif;
        }
        QToolTip {
            background-color: #ffffff;
            color: #333333;
            border: 1px solid #cccccc;
            padding: 5px;
        }
    """)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
