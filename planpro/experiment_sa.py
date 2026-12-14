"""Воспроизводимый подбор температуры и коэффициента охлаждения на data/medium."""
import csv
import time
from pathlib import Path
from database import read_csv_dataset
from generate_datasets import DATA_DIR, PLAN_START
from scheduler import build_schedule, evaluate_schedule, plan

RESULTS = Path(__file__).resolve().parent / "results"
COMBINATIONS = [(100, .90), (100, .97), (1000, .90), (1000, .97), (10000, .90), (10000, .97)]

def main():
    ds = read_csv_dataset(DATA_DIR / "medium")
    resources, orders, operations = ds.resources, ds.orders, ds.operations_by_product()
    baseline = evaluate_schedule(build_schedule(resources, operations, orders, "EDD", PLAN_START), orders)
    results = []
    for temperature, cooling in COMBINATIONS:
        started = time.perf_counter()
        schedule, meta = plan(orders, resources, operations, PLAN_START, "EDD", 1500, 5,
                             temperature, cooling, seed=42)
        evaluation = evaluate_schedule(schedule, orders)
        results.append([temperature, cooling, meta["iterations"], 5,
                        evaluation.total_penalty, evaluation.late_orders,
                        round(time.perf_counter() - started, 4)])
    RESULTS.mkdir(exist_ok=True)
    headers = ["Начальная температура", "Коэффициент охлаждения", "Итерации", "Лимит времени, с", "Суммарный штраф", "Просрочено заказов", "Время расчёта, с"]
    with open(RESULTS / "sa_parameter_experiment.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";"); writer.writerow(headers); writer.writerows(results)
    print("Базовый штраф EDD:", baseline.total_penalty)
    for row in results: print(row)

if __name__ == "__main__":
    main()
