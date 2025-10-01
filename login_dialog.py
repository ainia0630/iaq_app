# login_dialog.py
from PyQt5.QtWidgets import (
    QDialog, QLineEdit, QPushButton, QFormLayout, QMessageBox, QHBoxLayout
)
from db_helper import DB, DB_CONFIG

class SignupDialog(QDialog):
    def __init__(self, db: DB, parent=None):
        super().__init__(parent)
        self.setWindowTitle("회원가입")
        self.db = db
        self._created = (None, None)  # (username, password)

        self.user_edit = QLineEdit()
        self.pass_edit = QLineEdit();  self.pass_edit.setEchoMode(QLineEdit.Password)
        self.pass2_edit = QLineEdit(); self.pass2_edit.setEchoMode(QLineEdit.Password)

        btn_signup = QPushButton("가입")
        btn_signup.setAutoDefault(False)
        btn_signup.setDefault(False)
        btn_signup.clicked.connect(self.on_signup)

        lay = QFormLayout(self)
        lay.addRow("아이디", self.user_edit)
        lay.addRow("비밀번호", self.pass_edit)
        lay.addRow("비밀번호 확인", self.pass2_edit)
        lay.addRow(btn_signup)

    def on_signup(self):
        u = self.user_edit.text().strip()
        p1 = self.pass_edit.text().strip()
        p2 = self.pass2_edit.text().strip()

        if not u or not p1 or not p2:
            QMessageBox.warning(self, "알림", "모든 항목을 입력하세요"); return
        if p1 != p2:
            QMessageBox.warning(self, "알림", "비밀번호가 일치하지 않습니다"); return
        if len(u) < 3:
            QMessageBox.warning(self, "알림", "아이디는 3자 이상이어야 합니다"); return

        ok, err = self.db.create_user(u, p1)
        if ok:
            if not self.db.user_exists(u):
                QMessageBox.critical(self, "오류", "사용자 생성 확인에 실패했습니다."); return
            QMessageBox.information(self, "완료", "가입되었습니다. 바로 로그인합니다.")
            self._created = (u, p1)
            self.accept()   # 성공시에만 닫힘
        else:
            QMessageBox.warning(self, "실패", err or "가입에 실패했습니다.")  # 실패면 닫히지 않음

    def get_created_credentials(self):
        return self._created

class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("로그인")
        self.db = DB(**DB_CONFIG)
        # 안전장치: users 테이블 없으면 생성
        try:
            self.db.ensure_users_table()
        except Exception as e:
            QMessageBox.critical(self, "DB 오류", str(e))

        self.user_edit = QLineEdit()
        self.pass_edit = QLineEdit(); self.pass_edit.setEchoMode(QLineEdit.Password)

        btn_login = QPushButton("로그인"); btn_login.clicked.connect(self.on_login)
        btn_signup = QPushButton("회원가입"); btn_signup.clicked.connect(self.on_signup)

        layout = QFormLayout(self)
        layout.addRow("아이디", self.user_edit)
        layout.addRow("비밀번호", self.pass_edit)

        h = QHBoxLayout()
        h.addWidget(btn_login)
        h.addWidget(btn_signup)
        layout.addRow(h)

    def on_login(self):
        u = self.user_edit.text().strip()
        p = self.pass_edit.text().strip()
        if not u or not p:
            QMessageBox.warning(self, "알림", "아이디/비밀번호를 입력하세요"); return
        try:
            if self.db.verify_user(u, p):
                QMessageBox.information(self, "성공", f"로그인 성공: {u}")
                self.accept()
            else:
                QMessageBox.warning(self, "실패", "아이디 또는 비밀번호가 올바르지 않습니다")
        except Exception as e:
            QMessageBox.critical(self, "DB 오류", str(e))

    def on_signup(self):
        dlg = SignupDialog(self.db, self)
        if dlg.exec_() == dlg.Accepted:
            u, p = dlg.get_created_credentials()
            if u and p:
                self.user_edit.setText(u)
                self.pass_edit.setText(p)
                self.on_login()



