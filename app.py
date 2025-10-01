# app.py
import sys
from PyQt5.QtWidgets import QApplication
from login_dialog import LoginDialog
from main_window import MainWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)
    dlg = LoginDialog()
    if dlg.exec_() == dlg.Accepted:
        win = MainWindow()
        win.show()
        sys.exit(app.exec_())
