"""Вывод расписания в консоль и экспорт в CSV."""
import csv
from pathlib import Path
from typing import List, Sequence

from models import DATETIME_FORMAT, Evaluation, ScheduleRow


def format_table(headers: Sequence[str], rows: Sequence[Sequence]) -> str:
    """Простая текстовая таблица с выравниванием по ширине колонок."""
    text_rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in text_rows)) if text_rows else len(h)
              for i, h in enumerate(headers)]
    line = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    out = [line, "| " + " | ".join(h.ljust(w) for h, w in zip(headers, widths)) + " |", line]
    out += ["| " + " | ".join(c.ljust(w) for c, w in zip(r, widths)) + " |" for r in text_rows]
    out.append(line)
    return "\n".join(out)


def _row_cells(r: ScheduleRow):
    return [f"№{r.order_id} {r.customer}", f"{r.seq}. {r.operation_name}", r.employee or "—", r.resource_name or "—",
            r.start.strftime(DATETIME_FORMAT), r.end.strftime(DATETIME_FORMAT),
            "ДА" if r.is_late else "нет"]


def print_schedule(rows: List[ScheduleRow]) -> None:
    if not rows:
        print("Расписание пусто. Постройте его командой: python main.py plan --rule EDD")
        return
    print(f"Расписание (правило приоритета: {rows[0].rule}), операций: {len(rows)}")
    print(format_table(["Заказ", "Операция", "Сотрудник", "Станок", "Начало", "Конец", "Просрочка"],
                       [_row_cells(r) for r in rows]))


def export_schedule_csv(rows: List[ScheduleRow], path="schedule.csv", delimiter: str = ";") -> Path:
    """Экспорт в CSV. utf-8-sig (с BOM) и «;» — Excel открывает без искажения кириллицы."""
    path = Path(path)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=delimiter)
        w.writerow(["Заказ", "Операция", "Сотрудник", "Станок", "Начало", "Окончание", "Просрочка"])
        for r in rows:
            c = _row_cells(r)
            w.writerow([c[0], c[1], c[2], c[3], c[4], c[5], "Да" if r.is_late else "Нет"])
    return path


def print_evaluation(ev: Evaluation) -> None:
    makespan = ev.makespan.strftime(DATETIME_FORMAT) if ev.makespan else "—"
    print(f"Суммарный взвешенный штраф: {ev.total_penalty:.1f} | просрочено заказов: {ev.late_orders} | "
          f"макс. просрочка: {ev.max_lateness_h:.1f} ч | конец последней операции: {makespan}")
