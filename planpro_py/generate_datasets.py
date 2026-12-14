"""Генератор наборов данных: малый (5 заказов), средний (15), большой (30).

Запуск: python generate_datasets.py
Результат: папки data/small, data/medium, data/large с четырьмя CSV в каждой.
random.seed задан — при каждом запуске файлы получаются одинаковыми.
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

from models import DATETIME_FORMAT

SEED = 2026
PLAN_START = datetime(2026, 9, 28, 9, 0)      # понедельник, начало планирования
DATA_DIR = Path(__file__).resolve().parent / "data"

# (папка, число заказов, число изделий)
DATASETS = [("small", 5, 3), ("medium", 15, 5), ("large", 30, 6)]

RESOURCES = [
    ("Станок токарный Т-100", "Механообработка", "Токарная обработка"),
    ("Станок фрезерный F-200", "Механообработка", "Фрезеровка"),
    ("Покрасочная камера С-10", "Покраска", "Порошковая окраска"),
    ("Линия сборки Л-1", "Сборка", "Конвейерная сборка"),
    ("Линия сборки Л-2", "Сборка", "Ручная сборка"),
    ("Стенд тестирования Т-1", "Тестирование", "Проверка изделий"),
]
# Типы ресурсов в порядке технологической цепочки
CHAIN = ["Механообработка", "Покраска", "Сборка", "Тестирование"]
DURATIONS = [30, 45, 60, 75, 90, 120, 150]


def _write(path: Path, header, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";", lineterminator="\r\n")
        w.writerow(header)
        w.writerows(rows)


def _workday_deadline(rng: random.Random, days: int) -> datetime:
    day = PLAN_START.date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, rng.randint(12, 18), 0)


def generate(name: str, n_orders: int, n_products: int, seed: int = SEED) -> Path:
    rng = random.Random(seed + n_orders)      # у каждого набора свой, но фиксированный поток
    out = DATA_DIR / name
    out.mkdir(parents=True, exist_ok=True)

    _write(out / "resources.csv", ["id", "name", "type", "description"],
           [(i, *r) for i, r in enumerate(RESOURCES, 1)])

    products, operations, op_id = [], [], 1
    for pid in range(1, n_products + 1):
        products.append((pid, f"Изделие {pid}", f"Случайное изделие {pid}"))
        types = [t for t in CHAIN]
        if rng.random() < 0.5:                # техпроцесс из 3 или 4 операций
            types.remove(rng.choice(CHAIN[1:3]))
        for seq, rtype in enumerate(types, 1):
            operations.append((op_id, pid, seq, f"{rtype}, изд. {pid}", rng.choice(DURATIONS), rtype))
            op_id += 1
    _write(out / "products.csv", ["id", "name", "description"], products)
    _write(out / "operations.csv",
           ["id", "product_id", "seq", "name", "duration_min", "resource_type"], operations)

    orders = []
    horizon = max(1, round(n_orders * 0.15))  # срок: от 0 до horizon дней после старта (жёсткие сроки)
    product_ids = [i % n_products + 1 for i in range(n_orders)]   # все изделия представлены в заказах
    rng.shuffle(product_ids)
    for oid in range(1, n_orders + 1):
        deadline = _workday_deadline(rng, rng.randint(0, horizon))
        orders.append((oid, f"Заказчик {oid}", product_ids[oid - 1], rng.randint(5, 100),
                       deadline.strftime(DATETIME_FORMAT), rng.randint(1, 5), ""))
    _write(out / "orders.csv",
           ["id", "customer", "product_id", "qty", "deadline", "weight", "earliest_start"], orders)
    return out


if __name__ == "__main__":
    for name, n_orders, n_products in DATASETS:
        print(f"Создан набор '{name}': {n_orders} заказов -> {generate(name, n_orders, n_products)}")
