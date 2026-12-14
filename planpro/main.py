"""PlanPro — планировщик производства (консольная версия на Python).

Примеры:
  python main.py init                       # создать таблицы и загрузить data/*.csv (если пусто)
  python main.py reset --data data/small    # очистить БД и загрузить другой набор
  python main.py plan --rule EDD            # построить расписание, сохранить в БД
  python main.py show                       # вывести сохранённое расписание
  python main.py export --out schedule.csv  # выгрузить расписание в CSV
  python main.py export-data --out export   # создать resources/products/operations/orders.csv из БД
  python main.py experiment [--no-db]       # 5 правил x 3 набора
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

import database
from experiment import print_results, run_experiment, save_results
from generate_datasets import PLAN_START
from models import DATETIME_FORMAT
from reports import export_schedule_csv, format_table, print_evaluation, print_schedule
from scheduler import RULES, build_schedule, evaluate_schedule


def _dt(text: str) -> datetime:
    return datetime.strptime(text, DATETIME_FORMAT)


def cmd_plan(args):
    resources, orders = database.get_resources(), database.get_orders()
    ops = database.get_all_operations()
    for what, data in (("ресурсов", resources), ("заказов", orders), ("операций", ops)):
        if not data:
            print(f"Нет {what}! Загрузите данные: python main.py init")
            return 1
    items = build_schedule(resources, ops, orders, args.rule, args.start)
    if not items:
        print("Расписание пусто: проверьте, что типы ресурсов совпадают с типами операций.")
        return 1
    database.save_schedule(items, args.rule)
    print(f"Расписание построено по правилу {args.rule} и сохранено в БД ({len(items)} операций).")
    print_evaluation(evaluate_schedule(items, orders))


def cmd_show(args):
    print_schedule(database.get_last_schedule())


def cmd_export(args):
    rows = database.get_last_schedule()
    if not rows:
        print("Нечего выгружать: расписание пусто.")
        return 1
    print(f"Выгружено {len(rows)} строк в {export_schedule_csv(rows, args.out)}")


def cmd_export_data(args):
    for name, n in database.export_csv(args.out).items():
        print(f"{Path(args.out) / name}: {n} строк")


def cmd_reset(args):
    database.reset_data()
    database.init_db(Path(args.data))


def cmd_list(args):
    if args.what == "resources":
        print(format_table(["id", "Название", "Тип"], [(r.id, r.name, r.type) for r in database.get_resources()]))
    elif args.what == "products":
        ops = database.get_all_operations()
        print(format_table(["id", "Название", "Операций", "Длительность, мин"],
                           [(p.id, p.name, len(ops.get(p.id, [])), sum(o.duration_min for o in ops.get(p.id, [])))
                            for p in database.get_products()]))
    else:
        print(format_table(["id", "Заказчик", "Изделие", "Кол-во", "Срок", "Вес"],
                           [(o.id, o.customer, o.product_name, o.qty, o.deadline.strftime(DATETIME_FORMAT), o.weight)
                            for o in database.get_orders()]))


def cmd_add_order(args):
    new_id = database.add_order(args.customer, args.product, args.qty, args.deadline, args.weight)
    print(f"Заказ добавлен, id={new_id}")


def cmd_delete_order(args):
    print("Удалено" if database.delete_order(args.id) else "Заказ с таким id не найден")


def cmd_experiment(args):
    table = run_experiment(use_db=not args.no_db)
    print_results(table)
    save_results(table)
    print("\nТаблица сохранена: results/comparison.csv, results/comparison.md")


def build_parser():
    p = argparse.ArgumentParser(description="PlanPro — планировщик производства")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="создать таблицы и загрузить CSV, если база пуста").set_defaults(func=lambda a: None)
    s = sub.add_parser("reset", help="очистить данные и загрузить набор из папки CSV")
    s.add_argument("--data", default=str(database.DEFAULT_DATA_DIR))
    s.set_defaults(func=cmd_reset)

    s = sub.add_parser("plan", help="построить расписание и сохранить в БД")
    s.add_argument("--rule", choices=RULES, default="EDD")
    s.add_argument("--start", type=_dt, default=PLAN_START, help="начало планирования, ГГГГ-ММ-ДД ЧЧ:ММ")
    s.set_defaults(func=cmd_plan)

    sub.add_parser("show", help="вывести сохранённое расписание").set_defaults(func=cmd_show)
    s = sub.add_parser("export", help="выгрузить расписание в CSV")
    s.add_argument("--out", default="schedule.csv")
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("export-data", help="создать CSV-файлы (ресурсы, изделия, операции, заказы) из БД")
    s.add_argument("--out", default="export", help="папка для CSV-файлов")
    s.set_defaults(func=cmd_export_data)

    s = sub.add_parser("list", help="показать справочник")
    s.add_argument("what", choices=["resources", "products", "orders"])
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("add-order", help="добавить заказ")
    s.add_argument("--customer", required=True)
    s.add_argument("--product", type=int, required=True, help="id изделия")
    s.add_argument("--qty", type=int, default=1)
    s.add_argument("--deadline", type=_dt, required=True, help="ГГГГ-ММ-ДД ЧЧ:ММ")
    s.add_argument("--weight", type=int, default=1, choices=range(1, 6))
    s.set_defaults(func=cmd_add_order)

    s = sub.add_parser("delete-order", help="удалить заказ")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_delete_order)

    s = sub.add_parser("experiment", help="сравнить 5 правил на 3 наборах")
    s.add_argument("--no-db", action="store_true", help="считать прямо по CSV, без БД")
    s.set_defaults(func=cmd_experiment)
    return p


def main():
    args = build_parser().parse_args()
    if not (args.command == "experiment" and args.no_db):
        if args.command != "reset":
            database.init_db()        # при старте: создать таблицы / загрузить CSV, если пусто
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
