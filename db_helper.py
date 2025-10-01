# db_helper.py
import pymysql
from pymysql.err import IntegrityError, OperationalError, ProgrammingError

DB_CONFIG = dict(
    host="localhost",
    user="root",
    password="Vnak09rkd!",       # ← 네 MySQL 비밀번호
    database="iaqdb",
    charset="utf8mb4",
    autocommit=True
)

class DB:
    def __init__(self, **config):
        self.config = config or DB_CONFIG

    def connect(self):
        return pymysql.connect(**self.config)

    # ------- 로그인/회원 -------

    def ensure_users_table(self):
        sql = """
        CREATE TABLE IF NOT EXISTS users (
          id INT PRIMARY KEY AUTO_INCREMENT,
          username VARCHAR(50) UNIQUE NOT NULL,
          password VARCHAR(100) NOT NULL
        )
        """
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql)

    def verify_user(self, username, password):
        self.ensure_users_table()
        sql = "SELECT COUNT(*) FROM users WHERE username=%s AND password=%s"
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, (username.strip(), password))
            (count,) = cur.fetchone()
            return count == 1

    def user_exists(self, username):
        self.ensure_users_table()
        sql = "SELECT COUNT(*) FROM users WHERE username=%s"
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, (username.strip(),))
            (count,) = cur.fetchone()
            return count > 0

    def create_user(self, username, password):
        self.ensure_users_table()
        sql = "INSERT INTO users (username, password) VALUES (%s, %s)"
        with self.connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, (username.strip(), password))
                return True, None
            except IntegrityError:
                return False, "이미 존재하는 아이디입니다."
            except (OperationalError, ProgrammingError) as e:
                return False, f"DB 오류: {e}"
            except Exception as e:
                return False, str(e)

    # ------- 관리/측정 -------

    # (기존) 연도별 '측정했는지' O/공백 요약
    def fetch_yearly_status(self, year: int, keyword: str = ""):
        params = [year] * 10
        like = f"%{keyword.strip()}%" if keyword else None

        sql = """
        SELECT
          t.id,
          t.name AS target_name,
          MAX(CASE WHEN r.pollutant_code='PM10' AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS PM10,
          MAX(CASE WHEN r.pollutant_code='PM25' AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS PM25,
          MAX(CASE WHEN r.pollutant_code='CO2'  AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS CO2,
          MAX(CASE WHEN r.pollutant_code='HCHO' AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS HCHO,
          MAX(CASE WHEN r.pollutant_code='BACT' AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS BACT,
          MAX(CASE WHEN r.pollutant_code='CO'   AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS CO,
          MAX(CASE WHEN r.pollutant_code='NO2'  AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS NO2,
          MAX(CASE WHEN r.pollutant_code='RN'   AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS RN,
          MAX(CASE WHEN r.pollutant_code='TVOC' AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS TVOC,
          MAX(CASE WHEN r.pollutant_code='MOLD' AND YEAR(r.measured_at)=%s THEN 'O' ELSE '' END) AS MOLD
        FROM targets t
        LEFT JOIN readings r ON r.target_id = t.id
        """
        if like:
            sql += " WHERE t.name LIKE %s "
            params.append(like)
        sql += " GROUP BY t.id, t.name ORDER BY t.id "

        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    # ✅ 연도별 각 항목의 '최신 측정값'을 피벗으로 조회 (메인 표의 적합/부적합 판정에 사용)
    def fetch_yearly_latest_values(self, year: int, keyword: str = ""):
        params = [year]
        like = f"%{keyword.strip()}%" if keyword else None

        sql = f"""
        SELECT
          t.id,
          t.name,
          MAX(CASE WHEN x.pollutant_code='PM10' THEN x.value END)  AS PM10,
          MAX(CASE WHEN x.pollutant_code='PM25' THEN x.value END)  AS PM25,
          MAX(CASE WHEN x.pollutant_code='CO2'  THEN x.value END)  AS CO2,
          MAX(CASE WHEN x.pollutant_code='HCHO' THEN x.value END)  AS HCHO,
          MAX(CASE WHEN x.pollutant_code='BACT' THEN x.value END)  AS BACT,
          MAX(CASE WHEN x.pollutant_code='CO'   THEN x.value END)  AS CO,
          MAX(CASE WHEN x.pollutant_code='NO2'  THEN x.value END)  AS NO2,
          MAX(CASE WHEN x.pollutant_code='RN'   THEN x.value END)  AS RN,
          MAX(CASE WHEN x.pollutant_code='TVOC' THEN x.value END)  AS TVOC,
          MAX(CASE WHEN x.pollutant_code='MOLD' THEN x.value END)  AS MOLD
        FROM targets t
        LEFT JOIN (
          SELECT r.target_id, r.pollutant_code, r.value
          FROM readings r
          JOIN (
            SELECT target_id, pollutant_code, MAX(measured_at) AS latest_ts
            FROM readings
            WHERE YEAR(measured_at)=%s
            GROUP BY target_id, pollutant_code
          ) m
            ON m.target_id=r.target_id
           AND m.pollutant_code=r.pollutant_code
           AND r.measured_at=m.latest_ts
        ) x
          ON x.target_id=t.id
        """
        if like:
            sql += " WHERE t.name LIKE %s "
            params.append(like)
        sql += " GROUP BY t.id, t.name ORDER BY t.id "

        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    # 타겟/오염물질/측정 CRUD (기존 그대로)
    def insert_target(self, name, city=None, typ=None):
        sql = "INSERT INTO targets (name, city, type) VALUES (%s, %s, %s)"
        with self.connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, (name, city, typ))
                return True, None
            except Exception as e:
                return False, str(e)

    def list_pollutants(self):
        sql = "SELECT code, name_ko, unit FROM pollutants ORDER BY code"
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()

    def insert_reading(self, target_id, pollutant_code, measured_at_str, value=None, note=""):
        sql = """
        INSERT INTO readings (target_id, pollutant_code, measured_at, value, note)
        VALUES (%s, %s, %s, %s, %s)
        """
        with self.connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, (target_id, pollutant_code, measured_at_str, value, note))
                return True, None
            except Exception as e:
                return False, str(e)

    def fetch_readings(self, target_id, year=None, pollutant_code=None):
        sql = """
        SELECT r.id, r.pollutant_code, p.name_ko, p.unit,
               r.measured_at, r.value, r.note
        FROM readings r
        JOIN pollutants p ON p.code = r.pollutant_code
        WHERE r.target_id=%s
        """
        params = [target_id]
        if year:
            sql += " AND YEAR(r.measured_at)=%s"; params.append(year)
        if pollutant_code:
            sql += " AND r.pollutant_code=%s"; params.append(pollutant_code)
        sql += " ORDER BY r.measured_at DESC, r.id DESC"
        with self.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def update_reading(self, reading_id, measured_at_str, value=None, note=""):
        sql = "UPDATE readings SET measured_at=%s, value=%s, note=%s WHERE id=%s"
        with self.connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, (measured_at_str, value, note, reading_id))
                return True, None
            except Exception as e:
                return False, str(e)

    def delete_reading(self, reading_id):
        sql = "DELETE FROM readings WHERE id=%s"
        with self.connect() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, (reading_id,))
                return True, None
            except Exception as e:
                return False, str(e)


