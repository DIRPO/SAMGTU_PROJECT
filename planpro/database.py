"""Все обращения к базе данных PostgreSQL и загрузка CSV.

Ни одного SQL-запроса за пределами этого модуля быть не должно.
Параметры подключения читаются из config/db_config.ini (файл в .gitignore)
либо из файла, путь к которому задан в переменной окружения PLANPRO_DB_CONFIG.
"""
import configparser
import csv
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import psycopg2
from psycopg2 import sql as pg_sql

from models import (DATETIME_FORMAT, Operation, Order, Product, Resource,
                    ScheduleItem, ScheduleRow)

BASE_DIR = Path(__file__).resolve().parent
if getattr(sys, "frozen", False):          # запуск из PlanPro.exe (PyInstaller)
    APP_DIR = Path(sys.executable).resolve().parent   # рядом с exe лежит config/
    RES_DIR = Path(sys._MEIPASS)                      # вшитые sql/ и data/
else:
    APP_DIR = RES_DIR = BASE_DIR
DEFAULT_CONFIG = APP_DIR / "config" / "db_config.ini"
CREATE_SCRIPT = RES_DIR / "sql" / "create_tables.sql"
DEFAULT_DATA_DIR = RES_DIR / "data"

TABLES = ("resursy", "izdeliya", "operatsii", "zakazy", "schedule_item")


# =============================================================== подключение
def _load_config() -> dict:
    path = Path(os.environ.get("PLANPRO_DB_CONFIG", DEFAULT_CONFIG))
    if not path.exists():
        raise FileNotFoundError(
            f"Не найден файл настроек БД: {path}\n"
            "Скопируйте config/db_config.example.ini в config/db_config.ini и впишите пароль.")
    parser = configparser.ConfigParser()
    parser.read(path, encoding="utf-8")
    return dict(parser["postgresql"])


def explain_connect_error(e: Exception, user: str = "") -> str:
    """Короткое понятное объяснение ошибки подключения к PostgreSQL.

    Важно: на русской Windows сервер отвечает на неверный пароль сообщением в кодировке cp1251,
    и psycopg2 падает с UnicodeDecodeError — в 99% случаев это именно неверный пароль.
    """
    who = f" пользователя {user}" if user else ""
    text = str(e).lower()
    if isinstance(e, UnicodeDecodeError) or any(m in text for m in (
            "password authentication", "парол", "подлинност", "authentication failed", "28p01")):
        return f"Неверный пароль{who}. Проверьте пароль и попробуйте ещё раз."
    if any(m in text for m in ("connection refused", "could not connect", "timeout", "отказано", "refused")):
        return "PostgreSQL не отвечает. Проверьте, что служба PostgreSQL запущена, а адрес и порт указаны верно."
    if "does not exist" in text or "не существует" in text:
        return "Не найдена база данных или пользователь. Запустите первую настройку заново."
    return "Не удалось подключиться к PostgreSQL: " + (str(e).strip().splitlines()[0] if str(e).strip() else repr(e))


def create_app_database(host: str, port: str, admin_password: str, app_user: str, app_db: str, app_password: str) -> None:
    """Первичная настройка: создаёт пользователя и базу данных (под учётной записью postgres).

    Нужна, пока файла config/db_config.ini ещё нет, поэтому подключается напрямую, а не через get_connection().
    Ошибки psycopg2 пробрасываются вызывающему коду.
    """
    conn = psycopg2.connect(host=host, port=port, dbname="postgres", user="postgres", password=admin_password)
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (app_user,))
        action = "ALTER ROLE {} LOGIN PASSWORD {}" if cur.fetchone() else "CREATE ROLE {} LOGIN PASSWORD {}"
        cur.execute(pg_sql.SQL(action).format(pg_sql.Identifier(app_user), pg_sql.Literal(app_password)))
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (app_db,))
        if not cur.fetchone():
            cur.execute(pg_sql.SQL("CREATE DATABASE {} OWNER {}").format(pg_sql.Identifier(app_db),
                                                                          pg_sql.Identifier(app_user)))
    finally:
        conn.close()


@contextmanager
def get_connection():
    """Соединение с транзакцией: commit при успехе, rollback при любой ошибке."""
    conn = psycopg2.connect(**_load_config())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _fetchall(sql: str, params=()) -> list:
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params or None)
        return cur.fetchall()


def _execute(sql: str, params=(), returning: bool = False):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, params or None)
        return cur.fetchone()[0] if returning else cur.rowcount


# =============================================================== ресурсы (CRUD)
def get_resources() -> List[Resource]:
    rows = _fetchall("SELECT id_resursa, nazvanie, tip, COALESCE(opisanie, '') "
                     "FROM resursy ORDER BY id_resursa")
    return [Resource(*r) for r in rows]


def add_resource(name: str, type_: str, description: str = "") -> int:
    return _execute("INSERT INTO resursy (nazvanie, tip, opisanie) VALUES (%s, %s, %s) "
                    "RETURNING id_resursa", (name, type_, description), returning=True)


def update_resource(resource_id: int, name: str, type_: str, description: str = "") -> int:
    return _execute("UPDATE resursy SET nazvanie=%s, tip=%s, opisanie=%s WHERE id_resursa=%s",
                    (name, type_, description, resource_id))


def delete_resource(resource_id: int) -> int:
    return _execute("DELETE FROM resursy WHERE id_resursa=%s", (resource_id,))


# =============================================================== изделия (CRUD)
def get_products() -> List[Product]:
    rows = _fetchall("SELECT id_izdeliya, nazvanie, COALESCE(opisanie, '') "
                     "FROM izdeliya ORDER BY id_izdeliya")
    return [Product(*r) for r in rows]


def add_product(name: str, description: str = "") -> int:
    return _execute("INSERT INTO izdeliya (nazvanie, opisanie) VALUES (%s, %s) "
                    "RETURNING id_izdeliya", (name, description), returning=True)


def update_product(product_id: int, name: str, description: str = "") -> int:
    return _execute("UPDATE izdeliya SET nazvanie=%s, opisanie=%s WHERE id_izdeliya=%s",
                    (name, description, product_id))


def delete_product(product_id: int) -> int:
    """Удаляет изделие вместе с операциями. Если есть заказы на него — БД вернёт ошибку FK."""
    return _execute("DELETE FROM izdeliya WHERE id_izdeliya=%s", (product_id,))


# =============================================================== операции (CRUD)
_OP_COLUMNS = "id_operatsii, id_izdeliya, poryadok, nazvanie, dlitelnost_min, tip_resursa"


def get_operations(product_id: int) -> List[Operation]:
    rows = _fetchall(f"SELECT {_OP_COLUMNS} FROM operatsii WHERE id_izdeliya=%s ORDER BY poryadok",
                     (product_id,))
    return [Operation(*r) for r in rows]


def get_all_operations() -> Dict[int, List[Operation]]:
    """Все операции, сгруппированные по изделиям: {id_изделия: [операции по порядку]}."""
    rows = _fetchall(f"SELECT {_OP_COLUMNS} FROM operatsii ORDER BY id_izdeliya, poryadok")
    result: Dict[int, List[Operation]] = {}
    for r in rows:
        op = Operation(*r)
        result.setdefault(op.product_id, []).append(op)
    return result


def add_operation(product_id: int, seq: int, name: str, duration_min: int, resource_type: str) -> int:
    return _execute("INSERT INTO operatsii (id_izdeliya, poryadok, nazvanie, dlitelnost_min, tip_resursa) "
                    "VALUES (%s, %s, %s, %s, %s) RETURNING id_operatsii",
                    (product_id, seq, name, duration_min, resource_type), returning=True)


def update_operation(operation_id: int, seq: int, name: str, duration_min: int, resource_type: str) -> int:
    return _execute("UPDATE operatsii SET poryadok=%s, nazvanie=%s, dlitelnost_min=%s, tip_resursa=%s "
                    "WHERE id_operatsii=%s", (seq, name, duration_min, resource_type, operation_id))


def delete_operation(operation_id: int) -> int:
    return _execute("DELETE FROM operatsii WHERE id_operatsii=%s", (operation_id,))


# =============================================================== заказы (CRUD)
_ORDERS_SQL = """
    SELECT z.id_zakaza, z.zakazchik, z.id_izdeliya, z.kolichestvo, z.srok, z.ves,
           z.ne_ranshe, z.status, i.nazvanie, COALESCE(SUM(o.dlitelnost_min), 0) * z.kolichestvo
    FROM zakazy z
    JOIN izdeliya i ON i.id_izdeliya = z.id_izdeliya
    LEFT JOIN operatsii o ON o.id_izdeliya = z.id_izdeliya
    {where}
    GROUP BY z.id_zakaza, z.kolichestvo, i.nazvanie
    ORDER BY z.id_zakaza
"""


def _row_to_order(r) -> Order:
    return Order(id=r[0], customer=r[1], product_id=r[2], qty=r[3], deadline=r[4], weight=r[5],
                 earliest_start=r[6], status=r[7], product_name=r[8], total_minutes=int(r[9]))


def get_orders() -> List[Order]:
    return [_row_to_order(r) for r in _fetchall(_ORDERS_SQL.format(where=""))]


def get_order(order_id: int) -> Optional[Order]:
    rows = _fetchall(_ORDERS_SQL.format(where="WHERE z.id_zakaza = %s"), (order_id,))
    return _row_to_order(rows[0]) if rows else None


def add_order(customer: str, product_id: int, qty: int, deadline: datetime,
              weight: int = 1, earliest_start: Optional[datetime] = None) -> int:
    return _execute("INSERT INTO zakazy (zakazchik, id_izdeliya, kolichestvo, srok, ves, ne_ranshe) "
                    "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id_zakaza",
                    (customer, product_id, qty, deadline, weight, earliest_start), returning=True)


def update_order(order_id: int, customer: str, product_id: int, qty: int, deadline: datetime,
                 weight: int, earliest_start: Optional[datetime], status: str = "Новый") -> int:
    return _execute("UPDATE zakazy SET zakazchik=%s, id_izdeliya=%s, kolichestvo=%s, srok=%s, "
                    "ves=%s, ne_ranshe=%s, status=%s WHERE id_zakaza=%s",
                    (customer, product_id, qty, deadline, weight, earliest_start, status, order_id))


def delete_order(order_id: int) -> int:
    return delete_orders([order_id])


def delete_orders(order_ids: List[int]) -> int:
    """Удаляет сразу несколько заказов одной транзакцией. Возвращает, сколько удалено."""
    if not order_ids:
        return 0
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM zakazy WHERE id_zakaza = ANY(%s)", (list(order_ids),))
        deleted = cur.rowcount
        # счётчик id ставим на MAX(id)+1: если заказов не осталось — нумерация начнётся с 1
        _fix_sequence(cur, "zakazy", "id_zakaza")
        return deleted


# =============================================================== расписание
def save_schedule(items: List[ScheduleItem], rule: str) -> None:
    """Заменяет сохранённое расписание новым ОДНОЙ транзакцией.

    DELETE и все INSERT выполняются в одной транзакции: если запись прервётся ошибкой,
    произойдёт rollback — старое расписание останется нетронутым, а новое не запишется.
    """
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM schedule_item")
        cur.execute("ALTER SEQUENCE schedule_item_id_item_seq RESTART WITH 1")
        for it in items:
            cur.execute("INSERT INTO schedule_item (id_zakaza, id_operatsii, id_resursa, sotrudnik, nachalo, konets, pravilo) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        (it.order_id, it.operation_id, it.resource_id, it.employee, it.start, it.end, rule))


def get_last_schedule() -> List[ScheduleRow]:
    """Последнее расписание, упорядоченное по номеру заказа, затем по порядку операций."""
    rows = _fetchall("""
        SELECT z.id_zakaza, z.zakazchik, i.nazvanie, o.poryadok, o.nazvanie,
               r.nazvanie, s.nachalo, s.konets, z.srok, s.pravilo, s.sotrudnik
        FROM schedule_item s
        JOIN zakazy    z ON z.id_zakaza    = s.id_zakaza
        JOIN izdeliya  i ON i.id_izdeliya  = z.id_izdeliya
        JOIN operatsii o ON o.id_operatsii = s.id_operatsii
        LEFT JOIN resursy r ON r.id_resursa = s.id_resursa
        ORDER BY z.id_zakaza, o.poryadok
    """)
    return [ScheduleRow(*r) for r in rows]


# =============================================================== служебное
def count_rows() -> Dict[str, int]:
    """Количество строк в каждой таблице (для проверок и отчёта)."""
    with get_connection() as conn, conn.cursor() as cur:
        result = {}
        for t in TABLES:
            cur.execute(f"SELECT COUNT(*) FROM {t}")
            result[t] = cur.fetchone()[0]
        return result


def _existing_tables() -> set:
    rows = _fetchall("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
    return {r[0] for r in rows}


def reset_data() -> None:
    """Очищает все таблицы и сбрасывает счётчики id (структура остаётся)."""
    _execute("TRUNCATE schedule_item, zakazy, operatsii, izdeliya, resursy RESTART IDENTITY CASCADE")


# =============================================================== чтение и проверка CSV
@dataclass
class CsvDataset:
    """Проверенные данные из комплекта CSV-файлов."""
    resources: List[Resource] = field(default_factory=list)
    products: List[Product] = field(default_factory=list)
    operations: List[Operation] = field(default_factory=list)
    orders: List[Order] = field(default_factory=list)

    def operations_by_product(self) -> Dict[int, List[Operation]]:
        result: Dict[int, List[Operation]] = {}
        for op in sorted(self.operations, key=lambda o: (o.product_id, o.seq)):
            result.setdefault(op.product_id, []).append(op)
        return result


def _text(row: dict, col: str) -> str:
    value = (row.get(col) or "").strip()
    if not value:
        raise ValueError(f"пустое обязательное поле '{col}'")
    return value


def _int(row: dict, col: str, min_value: Optional[int] = None, max_value: Optional[int] = None) -> int:
    raw = _text(row, col)
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"нечисловое значение '{raw}' в поле '{col}'")
    if min_value is not None and value < min_value:
        raise ValueError(f"значение {value} в поле '{col}' меньше {min_value}")
    if max_value is not None and value > max_value:
        raise ValueError(f"значение {value} в поле '{col}' больше {max_value}")
    return value


def _datetime(row: dict, col: str, required: bool = True) -> Optional[datetime]:
    raw = (row.get(col) or "").strip()
    if not raw:
        if required:
            raise ValueError(f"пустое обязательное поле '{col}'")
        return None
    try:
        return datetime.strptime(raw, DATETIME_FORMAT)
    except ValueError:
        raise ValueError(f"неверный формат даты '{raw}' в поле '{col}' (нужен ГГГГ-ММ-ДД ЧЧ:ММ)")


def _read_file(path: Path, required_cols: List[str], parse_row):
    """Читает CSV, проверяя колонки. Некорректные строки пропускает с сообщением в консоль."""
    result = []
    if not path.exists():
        print(f"[CSV] {path.name}: файл не найден — пропущен")
        return result
    with open(path, newline="", encoding="utf-8-sig") as f:
        first = f.readline()
        f.seek(0)
        delim = ";" if first.count(";") > first.count(",") else ","   # поддерживаем оба разделителя
        reader = csv.DictReader(f, delimiter=delim)
        missing = [c for c in required_cols if c not in (reader.fieldnames or [])]
        if missing:
            print(f"[CSV] {path.name}: отсутствует обязательная колонка {', '.join(missing)} — файл пропущен")
            return result
        for row in reader:
            line = reader.line_num
            try:
                result.append(parse_row(row))
            except ValueError as e:
                print(f"[CSV] {path.name}, строка {line}: {e} — строка пропущена")
    return result


def read_csv_dataset(data_dir=DEFAULT_DATA_DIR) -> CsvDataset:
    """Читает resources/products/operations/orders.csv из папки и проверяет данные.

    Порядок чтения совпадает с порядком загрузки: сначала справочники, на которые
    ссылаются другие файлы (ресурсы, изделия), затем операции и заказы.
    """
    d = Path(data_dir)
    ds = CsvDataset()

    ds.resources = _read_file(d / "resources.csv", ["id", "name", "type"], lambda r: Resource(
        _int(r, "id", 1), _text(r, "name"), _text(r, "type"), (r.get("description") or "").strip()))

    ds.products = _read_file(d / "products.csv", ["id", "name"], lambda r: Product(
        _int(r, "id", 1), _text(r, "name"), (r.get("description") or "").strip()))
    product_ids = {p.id for p in ds.products}

    seen_ops = set()

    def parse_op(r):
        op = Operation(_int(r, "id", 1), _int(r, "product_id", 1), _int(r, "seq", 1), _text(r, "name"),
                       _int(r, "duration_min", 1), _text(r, "resource_type"))
        if op.product_id not in product_ids:
            raise ValueError(f"ссылка на несуществующее изделие product_id={op.product_id}")
        if (op.product_id, op.seq) in seen_ops:
            raise ValueError(f"повторяющийся порядок операции seq={op.seq} у изделия {op.product_id}")
        seen_ops.add((op.product_id, op.seq))
        return op

    ds.operations = _read_file(d / "operations.csv",
                               ["id", "product_id", "seq", "name", "duration_min", "resource_type"], parse_op)

    def parse_order(r):
        o = Order(id=_int(r, "id", 1), customer=_text(r, "customer"), product_id=_int(r, "product_id", 1),
                  qty=_int(r, "qty", 1), deadline=_datetime(r, "deadline"), weight=_int(r, "weight", 1, 5),
                  earliest_start=_datetime(r, "earliest_start", required=False))
        if o.product_id not in product_ids:
            raise ValueError(f"ссылка на несуществующее изделие product_id={o.product_id}")
        return o

    ds.orders = _read_file(d / "orders.csv",
                           ["id", "customer", "product_id", "qty", "deadline", "weight"], parse_order)

    totals: Dict[int, int] = {}
    for op in ds.operations:
        totals[op.product_id] = totals.get(op.product_id, 0) + op.duration_min
    names = {p.id: p.name for p in ds.products}
    for o in ds.orders:
        o.total_minutes = totals.get(o.product_id, 0) * o.qty
        o.product_name = names.get(o.product_id, "")
    return ds


# =============================================================== инициализация БД
def _insert_rows(cur, label: str, sql: str, rows: list) -> int:
    """Вставляет строки по одной; строка, отвергнутая БД, откатывается через SAVEPOINT и пропускается."""
    loaded = 0
    for row in rows:
        cur.execute("SAVEPOINT row_insert")
        try:
            cur.execute(sql, row)
            cur.execute("RELEASE SAVEPOINT row_insert")
            loaded += 1
        except psycopg2.Error as e:
            cur.execute("ROLLBACK TO SAVEPOINT row_insert")
            reason = str(e).strip().splitlines()[0]
            print(f"[CSV] {label}, id={row[0]}: БД отклонила строку ({reason}) — пропущена")
    return loaded


def _fix_sequence(cur, table: str, column: str) -> None:
    """После вставки с явными id ставит счётчик SERIAL на MAX(id)+1."""
    cur.execute(f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'), "
                f"COALESCE(MAX({column}), 0) + 1, false) FROM {table}")


def init_from_csv(data_dir=DEFAULT_DATA_DIR) -> Dict[str, int]:
    """Наполняет из CSV только ПУСТЫЕ таблицы — повторный запуск данные не дублирует.

    Порядок загрузки: resursy, izdeliya -> operatsii, zakazy (иначе FK не даст вставить строки).
    Возвращает {таблица: сколько строк загружено}.
    """
    counts = count_rows()
    todo = [t for t in ("resursy", "izdeliya", "operatsii", "zakazy") if counts[t] == 0]
    loaded: Dict[str, int] = {}
    if not todo:
        return loaded

    ds = read_csv_dataset(data_dir)
    with get_connection() as conn, conn.cursor() as cur:
        if "resursy" in todo:
            loaded["resursy"] = _insert_rows(
                cur, "resources.csv",
                "INSERT INTO resursy (id_resursa, nazvanie, tip, opisanie) VALUES (%s, %s, %s, %s)",
                [(r.id, r.name, r.type, r.description) for r in ds.resources])
            _fix_sequence(cur, "resursy", "id_resursa")
        if "izdeliya" in todo:
            loaded["izdeliya"] = _insert_rows(
                cur, "products.csv",
                "INSERT INTO izdeliya (id_izdeliya, nazvanie, opisanie) VALUES (%s, %s, %s)",
                [(p.id, p.name, p.description) for p in ds.products])
            _fix_sequence(cur, "izdeliya", "id_izdeliya")
        if "operatsii" in todo:
            loaded["operatsii"] = _insert_rows(
                cur, "operations.csv",
                "INSERT INTO operatsii (id_operatsii, id_izdeliya, poryadok, nazvanie, dlitelnost_min, tip_resursa) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                [(o.id, o.product_id, o.seq, o.name, o.duration_min, o.resource_type) for o in ds.operations])
            _fix_sequence(cur, "operatsii", "id_operatsii")
        if "zakazy" in todo:
            loaded["zakazy"] = _insert_rows(
                cur, "orders.csv",
                "INSERT INTO zakazy (id_zakaza, zakazchik, id_izdeliya, kolichestvo, srok, ves, ne_ranshe) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(o.id, o.customer, o.product_id, o.qty, o.deadline, o.weight, o.earliest_start)
                 for o in ds.orders])
            _fix_sequence(cur, "zakazy", "id_zakaza")
    return loaded


def init_db(data_dir=DEFAULT_DATA_DIR) -> Dict[str, int]:
    """Инициализация при старте: нет таблиц — создать по create_tables.sql; пусты — загрузить из CSV."""
    if not set(TABLES) <= _existing_tables():
        print("[БД] Таблицы не найдены — создаю по sql/create_tables.sql")
        _execute(CREATE_SCRIPT.read_text(encoding="utf-8"))
    # база, созданная старой версией скрипта, получает недостающую колонку
    _execute("ALTER TABLE schedule_item ADD COLUMN IF NOT EXISTS sotrudnik VARCHAR(100)")
    # триггер на уровне БД: после любого удаления заказов номера продолжаются с MAX(id)+1
    # (при пустой таблице — с 1), даже если удаление выполнено не из приложения (pgAdmin, psql)
    _execute("""
        CREATE OR REPLACE FUNCTION zakazy_sync_seq() RETURNS trigger AS $$
        BEGIN
            PERFORM setval(pg_get_serial_sequence('zakazy', 'id_zakaza'),
                           COALESCE((SELECT MAX(id_zakaza) FROM zakazy), 0) + 1, false);
            RETURN NULL;
        END $$ LANGUAGE plpgsql;
        DROP TRIGGER IF EXISTS trg_zakazy_sync_seq ON zakazy;
        CREATE TRIGGER trg_zakazy_sync_seq AFTER DELETE OR TRUNCATE ON zakazy
            FOR EACH STATEMENT EXECUTE FUNCTION zakazy_sync_seq();
    """)
    loaded = init_from_csv(data_dir)
    if loaded:
        print("[БД] Загружено из CSV: " + ", ".join(f"{t}={n}" for t, n in loaded.items()))
    return loaded


# =============================================================== создание (выгрузка) CSV
def write_csv_dataset(dataset: CsvDataset, data_dir) -> Dict[str, int]:
    """Записывает комплект CSV (resources, products, operations, orders) в папку.

    Формат читает read_csv_dataset: UTF-8 с BOM, разделитель «;» (для Excel), первая строка — заголовки,
    дата «ГГГГ-ММ-ДД ЧЧ:ММ». Папка создаётся, если её нет. Возвращает {файл: число строк}.
    """
    d = Path(data_dir)
    d.mkdir(parents=True, exist_ok=True)

    def write(name, header, rows):
        with open(d / name, "w", newline="", encoding="utf-8-sig") as f:   # BOM — чтобы Excel узнал UTF-8
            w = csv.writer(f, delimiter=";", lineterminator="\r\n")
            w.writerow(header)
            w.writerows(rows)
        return len(rows)

    fmt = lambda dt: dt.strftime(DATETIME_FORMAT) if dt else ""
    return {
        "resources.csv": write("resources.csv", ["id", "name", "type", "description"],
                               [(r.id, r.name, r.type, r.description) for r in dataset.resources]),
        "products.csv": write("products.csv", ["id", "name", "description"],
                              [(p.id, p.name, p.description) for p in dataset.products]),
        "operations.csv": write("operations.csv",
                                ["id", "product_id", "seq", "name", "duration_min", "resource_type"],
                                [(o.id, o.product_id, o.seq, o.name, o.duration_min, o.resource_type)
                                 for o in sorted(dataset.operations, key=lambda o: o.id)]),
        "orders.csv": write("orders.csv",
                            ["id", "customer", "product_id", "qty", "deadline", "weight", "earliest_start"],
                            [(o.id, o.customer, o.product_id, o.qty, fmt(o.deadline), o.weight,
                              fmt(o.earliest_start)) for o in dataset.orders]),
    }


def export_csv(data_dir) -> Dict[str, int]:
    """Создаёт CSV-файлы из текущего содержимого базы данных."""
    ops = [op for ops in get_all_operations().values() for op in ops]
    ds = CsvDataset(resources=get_resources(), products=get_products(), operations=ops, orders=get_orders())
    return write_csv_dataset(ds, data_dir)
