# main_window.py
from datetime import datetime
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QMessageBox,
    QLabel, QSpinBox, QDialog, QFormLayout, QComboBox, QDateTimeEdit, QDoubleSpinBox,
    QCheckBox, QFileDialog
)
from PyQt5.QtCore import QDateTime
from PyQt5.QtGui import QBrush, QColor
from db_helper import DB, DB_CONFIG

# 메인 테이블 컬럼
COLUMNS = ["ID", "대상업체", "PM10", "PM25", "CO2", "HCHO", "BACT", "CO", "NO2", "RN", "TVOC", "MOLD"]
MAINTENANCE_COLS = ["PM10","PM25","CO2","HCHO","BACT","CO"]
RECOMMENDED_COLS = ["NO2","RN","TVOC","MOLD"]

# 헤더 툴팁(요약) — 가시적으로 "검색란 아래" 표시는 제거했고, 툴팁은 유지
THRESHOLD_TIPS = {
    "PM10":  "유지(일반) ≤ 100 µg/m³ | 민감 ≤ 75",
    "PM25":  "유지(일반) ≤ 50 µg/m³ | 민감 ≤ 35",
    "CO2":   "유지 ≤ 1000 ppm",
    "HCHO":  "유지(일반) ≤ 100 µg/m³ | 민감 ≤ 80",
    "BACT":  "유지 ≤ 800 CFU/m³",
    "CO":    "유지 ≤ 10 ppm",
    "NO2":   "권고 ≤ 0.1 ppm (민감 0.05)",
    "RN":    "권고 ≤ 148 Bq/m³",
    "TVOC":  "권고 ≤ 500 µg/m³",
    "MOLD":  "권고 ≤ 500 CFU/m³",
}

# 판정 기준 (일반, 민감) — 메인 표 “적합/부적합” 계산에 사용
LIMITS = {
    "PM10":  (100.0, 75.0),
    "PM25":  (50.0, 35.0),
    "CO2":   (1000.0, 1000.0),
    "HCHO":  (100.0, 80.0),
    "BACT":  (800.0, 800.0),
    "CO":    (10.0, 10.0),
    "NO2":   (0.1, 0.05),
    "RN":    (148.0, 148.0),
    "TVOC":  (500.0, 500.0),
    "MOLD":  (500.0, 500.0),
}

# 기준표(상세) 데이터 (표시는 '적합: ≤ x' / '부적합: > x' 로 명확히)
IAQ_THRESHOLDS = {
    "유지기준(일반)": [
        ("PM10", 100, "µg/m³"),
        ("PM2.5", 50, "µg/m³"),
        ("CO₂", 1000, "ppm"),
        ("HCHO(폼알데하이드)", 100, "µg/m³"),
        ("총부유세균", 800, "CFU/m³"),
        ("CO(일산화탄소)", 10, "ppm"),
    ],
    "유지기준(민감시설)": [
        ("PM10", 75, "µg/m³"),
        ("PM2.5", 35, "µg/m³"),
        ("CO₂", 1000, "ppm"),
        ("HCHO(폼알데하이드)", 80, "µg/m³"),
        ("총부유세균", 800, "CFU/m³"),
        ("CO(일산화탄소)", 10, "ppm"),
    ],
    "권고기준": [
        ("NO₂(이산화질소)", "일반 0.1 / 민감 0.05", "ppm"),
        ("라돈", 148, "Bq/m³"),
        ("TVOC", 500, "µg/m³"),
        ("곰팡이", 500, "CFU/m³"),
    ],
}

def eval_pass(code: str, value, sensitive: bool):
    """값을 code 기준으로 평가 → (표시문자, 배경색, 툴팁)"""
    if value is None:
        return ("", QColor(255, 230, 230), "값 없음")
    try:
        v = float(value)
    except Exception:
        return ("", QColor(255, 230, 230), "값 없음")
    if code not in LIMITS:
        return (str(v), QColor(240, 240, 240), "기준 없음")
    limit = LIMITS[code][1 if sensitive else 0]
    ok = v <= limit
    text = "적합" if ok else "부적합"
    bg = QColor(230, 255, 230) if ok else QColor(255, 225, 225)
    tip = f"측정값: {v} / 기준 ≤ {limit} ({'민감' if sensitive else '일반'})"
    return (text, bg, tip)

class AddTargetDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("업체 추가")
        self.name = QLineEdit(); self.name.setPlaceholderText("업체명(필수)")
        self.city = QLineEdit(); self.city.setPlaceholderText("도시(선택)")
        self.typ  = QLineEdit(); self.typ.setPlaceholderText("유형(선택)")
        btn = QPushButton("저장"); btn.clicked.connect(self.accept)
        lay = QFormLayout(self)
        lay.addRow("업체명", self.name)
        lay.addRow("도시", self.city)
        lay.addRow("유형", self.typ)
        lay.addRow(btn)

    def get_values(self):
        n = self.name.text().strip()
        if not n:
            QMessageBox.warning(self, "알림", "업체명은 필수입니다."); return None
        return n, (self.city.text().strip() or None), (self.typ.text().strip() or None)

class AddReadingDialog(QDialog):
    def __init__(self, db: DB, target_name: str, parent=None, initial=None):
        """
        initial 예: dict(id=..., pollutant_code='PM25', measured_at='2025-04-10 10:00:00', value=42.0, note='...')
        id가 있으면 '수정' 모드, 없으면 '추가' 모드
        """
        super().__init__(parent)
        self.setWindowTitle(("측정값 수정 - " if initial else "측정값 입력 - ") + target_name)
        self.db = db
        self.initial = initial or {}
        self.pollutants = self.db.list_pollutants()  # [(code, name_ko, unit), ...]

        self.poll_combo = QComboBox()
        for code, name_ko, unit in self.pollutants:
            self.poll_combo.addItem(f"{name_ko} ({code}) [{unit}]", (code, unit))

        self.group_combo = QComboBox()
        self.group_combo.addItems(["일반", "민감"])

        self.dt = QDateTimeEdit(QDateTime.currentDateTime())
        self.dt.setCalendarPopup(True)

        self.val = QDoubleSpinBox()
        self.val.setDecimals(3)
        self.val.setRange(-1_000_000, 1_000_000)

        self.note = QLineEdit(); self.note.setPlaceholderText("비고(선택)")
        self.result_label = QLabel("판정: —"); self.result_label.setStyleSheet("font-weight:bold;")

        # 초기값 세팅(수정 모드)
        if self.initial:
            if self.initial.get("pollutant_code"):
                codes = [t[0] for t in self.pollutants]
                try:
                    idx = codes.index(self.initial["pollutant_code"])
                except ValueError:
                    idx = 0
                self.poll_combo.setCurrentIndex(idx)
            if self.initial.get("measured_at"):
                self.dt.setDateTime(QDateTime.fromString(self.initial["measured_at"], "yyyy-MM-dd HH:mm:ss"))
            if self.initial.get("value") not in (None, ""):
                self.val.setValue(float(self.initial["value"]))
            if self.initial.get("note"):
                self.note.setText(self.initial["note"])

        btn = QPushButton("저장"); btn.clicked.connect(self.accept)

        lay = QFormLayout(self)
        lay.addRow("항목", self.poll_combo)
        lay.addRow("판정기준", self.group_combo)
        lay.addRow("측정시각", self.dt)
        lay.addRow("값", self.val)
        lay.addRow("비고", self.note)
        lay.addRow(self.result_label)
        lay.addRow(btn)

        # 즉시 판정
        self.val.valueChanged.connect(self.update_result)
        self.poll_combo.currentIndexChanged.connect(self.update_result)
        self.group_combo.currentIndexChanged.connect(self.update_result)
        self.update_result()

    def update_result(self):
        code, _ = self.poll_combo.currentData()
        sensitive = (self.group_combo.currentText() == "민감")
        value = float(self.val.value())
        ok, limit = True, None
        if code in LIMITS:
            limit = LIMITS[code][1 if sensitive else 0]
            ok = value <= limit
        if limit is None:
            self.result_label.setText("판정: —")
            self.result_label.setStyleSheet("font-weight:bold; color:#333;")
        else:
            if ok:
                self.result_label.setText(f"판정: 적합 (≤ {limit})")
                self.result_label.setStyleSheet("font-weight:bold; color:#0a7f00;")
            else:
                self.result_label.setText(f"판정: 부적합 (> {limit})")
                self.result_label.setStyleSheet("font-weight:bold; color:#b00020;")

    def get_values(self):
        code, unit = self.poll_combo.currentData()
        measured_at = self.dt.dateTime().toString("yyyy-MM-dd HH:mm:ss")
        value = float(self.val.value())
        note = self.note.text().strip()
        return code, measured_at, value, note

class ReadingManagerDialog(QDialog):
    HEAD = ["ID","항목코드","항목명","단위","측정시각","값","비고"]

    def __init__(self, db: DB, target_id: int, target_name: str, year: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"측정값 관리 - {target_name} ({year})")
        self.db = db
        self.target_id = target_id
        self.year = year
        self.target_name = target_name

        v = QVBoxLayout(self)
        self.chk_sensitive = QCheckBox("민감 기준으로 판정")
        self.chk_sensitive.stateChanged.connect(self.reload)
        v.addWidget(self.chk_sensitive)

        self.table = QTableWidget(0, len(self.HEAD))
        self.table.setHorizontalHeaderLabels(self.HEAD)
        v.addWidget(self.table)

        h = QHBoxLayout()
        btn_add = QPushButton("추가");   btn_add.clicked.connect(self.on_add)
        btn_edit = QPushButton("수정");  btn_edit.clicked.connect(self.on_edit)
        btn_del = QPushButton("삭제");   btn_del.clicked.connect(self.on_delete)
        btn_close = QPushButton("닫기"); btn_close.clicked.connect(self.accept)
        h.addWidget(btn_add); h.addWidget(btn_edit); h.addWidget(btn_del); h.addStretch(1); h.addWidget(btn_close)
        v.addLayout(h)

        self.reload()

    def current_row_id(self):
        r = self.table.currentRow()
        if r < 0: return None
        return int(self.table.item(r, 0).text())

    def reload(self):
        rows = self.db.fetch_readings(self.target_id, year=self.year)
        self.table.setRowCount(0)
        sensitive = self.chk_sensitive.isChecked()
        for r, (rid, pcode, pname, unit, ts, val, note) in enumerate(rows):
            self.table.insertRow(r)
            items = [
                QTableWidgetItem(str(rid)),
                QTableWidgetItem(str(pcode)),
                QTableWidgetItem(str(pname)),
                QTableWidgetItem(str(unit)),
                QTableWidgetItem(str(ts)),
                QTableWidgetItem("" if val is None else str(val)),
                QTableWidgetItem("" if note is None else str(note)),
            ]
            for c, it in enumerate(items):
                self.table.setItem(r, c, it)

            # 값 셀 강조 & 툴팁
            val_item = self.table.item(r, 5)
            if pcode in LIMITS and val is not None:
                limit = LIMITS[pcode][1 if sensitive else 0]
                ok = float(val) <= limit
                val_item.setToolTip(f"기준(≤ {limit}) · 판정: {'적합' if ok else '부적합'}")
                val_item.setBackground(QBrush(QColor(230, 255, 230) if ok else QColor(255, 225, 225)))
        self.table.resizeColumnsToContents()

    def on_add(self):
        dlg = AddReadingDialog(self.db, self.target_name, self)
        if dlg.exec_():
            code, measured_at, value, note = dlg.get_values()
            ok, err = self.db.insert_reading(self.target_id, code, measured_at, value, note)
            if ok:
                QMessageBox.information(self, "완료", "추가되었습니다.")
                self.reload()
            else:
                QMessageBox.warning(self, "실패", err or "추가 실패")

    def on_edit(self):
        rid = self.current_row_id()
        if not rid:
            QMessageBox.warning(self, "알림", "수정할 행을 선택하세요."); return
        r = self.table.currentRow()
        initial = dict(
            id = rid,
            pollutant_code = self.table.item(r,1).text(),
            measured_at    = self.table.item(r,4).text(),
            value          = self.table.item(r,5).text() or None,
            note           = self.table.item(r,6).text() or ""
        )
        dlg = AddReadingDialog(self.db, self.target_name, self, initial=initial)
        if dlg.exec_():
            _, measured_at, value, note = dlg.get_values()
            ok, err = self.db.update_reading(rid, measured_at, value, note)
            if ok:
                QMessageBox.information(self, "완료", "수정되었습니다.")
                self.reload()
            else:
                QMessageBox.warning(self, "실패", err or "수정 실패")

    def on_delete(self):
        rid = self.current_row_id()
        if not rid:
            QMessageBox.warning(self, "알림", "삭제할 행을 선택하세요."); return
        if QMessageBox.question(self, "확인", f"ID={rid} 항목을 삭제할까요?") != QMessageBox.Yes:
            return
        ok, err = self.db.delete_reading(rid)
        if ok:
            QMessageBox.information(self, "완료", "삭제되었습니다.")
            self.reload()
        else:
            QMessageBox.warning(self, "실패", err or "삭제 실패")

# 기준표(상세) — ‘적합/부적합’ 규칙을 컬럼으로 명확히
class StandardDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("실내공기질 기준표")

        v = QVBoxLayout(self)
        note = QLabel(
            "※ 적합: ‘≤ 기준값’, 부적합: ‘> 기준값’\n"
            "※ 유지기준은 법정 기준(점검 초과 시 행정조치/과태료 가능), 권고기준은 쾌적성 기준(개선 권고)\n"
            "※ 시설군별 세부/최신 기준은 지자체 조례·고시를 확인하세요."
        )
        note.setStyleSheet("color:#555;")
        v.addWidget(note)

        def add_section(title_text, rows):
            title = QLabel(f"■ {title_text}")
            title.setStyleSheet("font-weight:bold; margin-top:10px;")
            v.addWidget(title)

            table = QTableWidget(len(rows), 4)
            table.setHorizontalHeaderLabels(["항목", "적합", "부적합", "단위"])
            table.verticalHeader().setVisible(False)
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            table.setSelectionMode(QTableWidget.NoSelection)
            table.setAlternatingRowColors(True)

            for r, (item, limit, unit) in enumerate(rows):
                # limit이 숫자거나(예: 100), 문자열일 수 있음(예: "일반 0.1 / 민감 0.05")
                if isinstance(limit, (int, float)):
                    ok_text = f"≤ {limit}"
                    ng_text = f"> {limit}"
                else:
                    # 권고 NO2 같은 혼합 표기
                    ok_text = f"≤ {limit}"
                    ng_text = f"> {limit}"
                table.setItem(r, 0, QTableWidgetItem(str(item)))
                table.setItem(r, 1, QTableWidgetItem(ok_text))
                table.setItem(r, 2, QTableWidgetItem(ng_text))
                table.setItem(r, 3, QTableWidgetItem(unit))
            table.resizeColumnsToContents()
            v.addWidget(table)

        for section, rows in IAQ_THRESHOLDS.items():
            add_section(section, rows)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("측정대상업체 관리")
        self.resize(1280, 700)
        self.db = DB(**DB_CONFIG)

        central = QWidget(); self.setCentralWidget(central)
        v = QVBoxLayout(central)

        # 상단: 연도/검색 + 판정기준 + 버튼/토글
        top = QHBoxLayout()
        self.year = QSpinBox(); self.year.setRange(2000, 2100); self.year.setValue(datetime.now().year)
        self.search = QLineEdit(); self.search.setPlaceholderText("업체명 검색")

        self.judge_combo = QComboBox()
        self.judge_combo.addItems(["일반", "민감"])
        self.judge_combo.currentIndexChanged.connect(self.load_table)

        btn_refresh = QPushButton("새로고침"); btn_refresh.clicked.connect(self.load_table)
        btn_add_target = QPushButton("업체 추가"); btn_add_target.clicked.connect(self.on_add_target)
        btn_add_reading = QPushButton("측정값 입력"); btn_add_reading.clicked.connect(self.on_add_reading)
        btn_manage_readings = QPushButton("측정값 관리"); btn_manage_readings.clicked.connect(self.on_manage_readings)
        btn_export = QPushButton("CSV 내보내기"); btn_export.clicked.connect(self.export_csv)
        btn_standard = QPushButton("기준표"); btn_standard.clicked.connect(self.show_standard)

        self.chk_maint = QCheckBox("유지"); self.chk_maint.setChecked(True)
        self.chk_recom = QCheckBox("권고"); self.chk_recom.setChecked(True)
        self.chk_maint.stateChanged.connect(self.update_column_visibility)
        self.chk_recom.stateChanged.connect(self.update_column_visibility)

        top.addWidget(QLabel("연도")); top.addWidget(self.year)
        top.addWidget(QLabel("업체명")); top.addWidget(self.search, 2)
        top.addWidget(QLabel("판정기준")); top.addWidget(self.judge_combo)
        top.addWidget(btn_refresh)
        top.addWidget(btn_add_target)
        top.addWidget(btn_add_reading)
        top.addWidget(btn_manage_readings)
        top.addWidget(btn_export)
        top.addWidget(self.chk_maint)
        top.addWidget(self.chk_recom)
        top.addWidget(btn_standard)
        v.addLayout(top)

        # ⛔️ 요청대로: 검색란 아래 “기준 요약 리본” 완전히 제거

        # 메인 테이블
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        v.addWidget(self.table)
        self.set_header_tooltips()

        self.search.textChanged.connect(self.load_table)
        self.year.valueChanged.connect(self.load_table)

        self.load_table()

    def set_header_tooltips(self):
        for name in COLUMNS:
            idx = COLUMNS.index(name)
            it = self.table.horizontalHeaderItem(idx)
            if it and name in THRESHOLD_TIPS:
                it.setToolTip(THRESHOLD_TIPS[name])

    def load_table(self):
        sensitive = (self.judge_combo.currentText() == "민감")
        try:
            # 연도별 최신값 피벗으로 불러와 적합/부적합 표기
            rows = self.db.fetch_yearly_latest_values(self.year.value(), self.search.text())
        except Exception as e:
            QMessageBox.critical(self, "DB 오류", str(e)); return

        self.table.setRowCount(0)
        for r, row in enumerate(rows):
            self.table.insertRow(r)
            for c, val in enumerate(row):
                if c < 2:
                    item = QTableWidgetItem("" if val is None else str(val))
                    self.table.setItem(r, c, item)
                else:
                    code = COLUMNS[c]
                    text, bg, tip = eval_pass(code, val, sensitive)
                    item = QTableWidgetItem(text)
                    item.setBackground(QBrush(bg))
                    if tip: item.setToolTip(tip)
                    self.table.setItem(r, c, item)

        self.table.resizeColumnsToContents()
        self.update_column_visibility()

    def get_selected_target(self):
        r = self.table.currentRow()
        if r < 0: return None
        tid = int(self.table.item(r, 0).text())
        tname = self.table.item(r, 1).text()
        return tid, tname

    def on_add_target(self):
        dlg = AddTargetDialog(self)
        if dlg.exec_():
            vals = dlg.get_values()
            if not vals: return
            ok, err = self.db.insert_target(*vals)
            if ok:
                QMessageBox.information(self, "완료", "업체가 추가되었습니다.")
                self.load_table()
            else:
                QMessageBox.warning(self, "실패", err or "추가 실패")

    def on_add_reading(self):
        sel = self.get_selected_target()
        if not sel:
            QMessageBox.warning(self, "알림", "측정값을 입력할 업체를 선택하세요."); return
        tid, tname = sel
        dlg = AddReadingDialog(self.db, tname, self)
        if dlg.exec_():
            code, measured_at, value, note = dlg.get_values()
            ok, err = self.db.insert_reading(tid, code, measured_at, value, note)
            if ok:
                QMessageBox.information(self, "완료", "측정값이 저장되었습니다.")
                self.load_table()
            else:
                QMessageBox.warning(self, "실패", err or "저장 실패")

    def on_manage_readings(self):
        sel = self.get_selected_target()
        if not sel:
            QMessageBox.warning(self, "알림", "업체를 먼저 선택하세요."); return
        tid, tname = sel
        dlg = ReadingManagerDialog(self.db, tid, tname, self.year.value(), self)
        dlg.exec_()
        self.load_table()

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "CSV로 내보내기", "", "CSV Files (*.csv)")
        if not path: return
        import csv
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f)
            wr.writerow([self.table.horizontalHeaderItem(col).text() for col in range(self.table.columnCount())])
            for r in range(self.table.rowCount()):
                row = []
                for c in range(self.table.columnCount()):
                    it = self.table.item(r, c)
                    row.append("" if it is None else it.text())
                wr.writerow(row)
        QMessageBox.information(self, "완료", "CSV로 저장했습니다.")

    def update_column_visibility(self):
        show_maint = self.chk_maint.isChecked()
        show_recom = self.chk_recom.isChecked()
        def set_cols(names, visible):
            for name in names:
                if name in COLUMNS:
                    idx = COLUMNS.index(name)
                    self.table.setColumnHidden(idx, not visible)
        set_cols(MAINTENANCE_COLS, show_maint)
        set_cols(RECOMMENDED_COLS, show_recom)

    def show_standard(self):
        dlg = StandardDialog(self)
        dlg.exec_()



