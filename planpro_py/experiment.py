"""Эксперимент: 5 правил приоритета x 3 набора данных = 15 строк."""
import csv
import time
from pathlib import Path

import database
from generate_datasets import DATASETS, DATA_DIR, PLAN_START
from models import DATETIME_FORMAT
from reports import format_table
from scheduler import RULES, build_schedule, evaluate_schedule

RESULTS_DIR = Path(__file__).resolve().parent / "results"
HEADERS = ["Правило", "Набор", "Штраф (взвеш.)", "Просрочено заказов", "Макс. просрочка, ч",
           "Конец последней операции", "Время работы, мс"]


def run_experiment(use_db: bool = True, plan_start=PLAN_START):
    """use_db=True: каждый набор грузится в БД тем же механизмом init_from_csv, данные читаются из БД,
    результат сохраняется save_schedule. use_db=False: считается прямо по CSV, без БД."""
    table = []
    for name, _, _ in DATASETS:
        folder = DATA_DIR / name
        if use_db:
            database.reset_data()
            database.init_db(folder)
            resources, orders = database.get_resources(), database.get_orders()
            ops = database.get_all_operations()
        else:
            ds = database.read_csv_dataset(folder)
            resources, orders, ops = ds.resources, ds.orders, ds.operations_by_product()

        for rule in RULES:
            t0 = time.perf_counter()
            items = build_schedule(resources, ops, orders, rule, plan_start)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            ev = evaluate_schedule(items, orders)
            if use_db:
                database.save_schedule(items, rule)
            table.append([rule, f"{name} ({len(orders)})", f"{ev.total_penalty:.1f}", ev.late_orders,
                          f"{ev.max_lateness_h:.1f}", ev.makespan.strftime(DATETIME_FORMAT),
                          f"{elapsed_ms:.2f}"])
    return table


def save_results(table) -> None:
    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULTS_DIR / "comparison.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(HEADERS)
        w.writerows(table)
    md = ["| " + " | ".join(HEADERS) + " |", "|" + "---|" * len(HEADERS)]
    md += ["| " + " | ".join(map(str, r)) + " |" for r in table]
    (RESULTS_DIR / "comparison.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def print_results(table) -> None:
    print(format_table(HEADERS, table))
