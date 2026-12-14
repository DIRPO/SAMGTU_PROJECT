"""Планировщик: правила приоритета, построение и оценка расписания (перенос Sheduler.cs)."""
from datetime import datetime, timedelta
from typing import Dict, List

from models import Evaluation, Operation, Order, Resource, ScheduleItem

RULES = ("FIFO", "EDD", "SPT", "LPT", "WSPT")

# Рабочий день, как в исходной C#-версии: 9:00–18:00
WORK_START_H = 9
WORK_END_H = 18


# ---------------------------------------------------------------- правила приоритета
def sort_orders(orders: List[Order], rule: str) -> List[Order]:
    """Возвращает заказы в порядке, заданном правилом приоритета.

    FIFO — по номеру заказа; EDD — по возрастанию срока; SPT/LPT — по суммарной
    длительности техпроцесса (коротким/длинным вперёд); WSPT — по убыванию вес/длительность.
    При равенстве ключей порядок определяется номером заказа (результат детерминирован).
    """
    rule = rule.upper()
    if rule == "FIFO":
        key = lambda o: (o.id,)
    elif rule == "EDD":
        key = lambda o: (o.deadline, o.id)
    elif rule == "SPT":
        key = lambda o: (o.total_minutes, o.id)
    elif rule == "LPT":
        key = lambda o: (-o.total_minutes, o.id)
    elif rule == "WSPT":
        key = lambda o: (-o.weight / max(o.total_minutes, 1), o.id)
    else:
        raise ValueError(f"Неизвестное правило '{rule}'. Допустимо: {', '.join(RULES)}")
    return sorted(orders, key=key)


# ---------------------------------------------------------------- рабочий календарь
def _snap_to_work_time(dt: datetime) -> datetime:
    """Сдвигает момент в рабочее время (не раньше 9:00, не позже 18:00)."""
    if dt.hour < WORK_START_H:
        return dt.replace(hour=WORK_START_H, minute=0, second=0, microsecond=0)
    if dt.hour >= WORK_END_H:
        return (dt + timedelta(days=1)).replace(hour=WORK_START_H, minute=0, second=0, microsecond=0)
    return dt


def _add_work_minutes(start: datetime, minutes: int) -> datetime:
    """Прибавляет рабочие минуты; операция, не влезающая в день, продолжается на следующий."""
    cur = start
    while True:
        day_end = cur.replace(hour=WORK_END_H, minute=0, second=0, microsecond=0)
        available = (day_end - cur).total_seconds() / 60
        if minutes <= available:
            return cur + timedelta(minutes=minutes)
        minutes -= available
        cur = (cur + timedelta(days=1)).replace(hour=WORK_START_H, minute=0, second=0, microsecond=0)


# ---------------------------------------------------------------- построение расписания
def build_schedule(resources: List[Resource],
                   operations_by_product: Dict[int, List[Operation]],
                   orders: List[Order],
                   rule: str,
                   plan_start: datetime,
                   preserve_order: bool = False) -> List[ScheduleItem]:
    """Строит расписание конструктивной эвристикой.

    Заказы обрабатываются в порядке правила; каждая операция ставится на тот ресурс
    нужного типа, на котором она закончится раньше всего. Операции заказа идут строго
    по порядку (seq). Длительность операции в техпроцессе задана на 1 изделие, поэтому операция заказа
    длится duration_min * qty (вся партия проходит операцию на одном ресурсе).
    """
    free_at: Dict[int, datetime] = {r.id: plan_start for r in resources}
    items: List[ScheduleItem] = []

    ordered = list(orders) if preserve_order else sort_orders(orders, rule)
    for order in ordered:
        ops = sorted(operations_by_product.get(order.product_id, []), key=lambda o: o.seq)
        current = plan_start
        if order.earliest_start and order.earliest_start > current:
            current = order.earliest_start

        for op in ops:
            candidates = [r for r in resources if r.type == op.resource_type]
            if not candidates:
                print(f"[ПЛАН] Не найден ресурс типа '{op.resource_type}' "
                      f"для операции '{op.name}' (заказ №{order.id}) — операция пропущена")
                continue

            best = None  # (конец, начало, ресурс)
            for r in candidates:
                start = _snap_to_work_time(max(current, free_at[r.id]))
                end = _add_work_minutes(start, op.duration_min * order.qty)
                if best is None or end < best[0]:
                    best = (end, start, r)

            end, start, resource = best
            items.append(ScheduleItem(order.id, op.id, resource.id, start, end))
            free_at[resource.id] = end
            current = end

    return items


# ---------------------------------------------------------------- оценка
def evaluate_schedule(items: List[ScheduleItem], orders: List[Order]) -> Evaluation:
    """Оценка расписания.

    Заказ считается законченным, когда закончилась его последняя операция.
    Штраф заказа = часы просрочки * вес заказа.
    """
    orders_by_id = {o.id: o for o in orders}
    finish: Dict[int, datetime] = {}
    for it in items:
        if it.order_id not in finish or it.end > finish[it.order_id]:
            finish[it.order_id] = it.end

    total_penalty = 0.0
    late_orders = 0
    max_late = 0.0
    for oid, end in finish.items():
        order = orders_by_id[oid]
        late_h = max(0.0, (end - order.deadline).total_seconds() / 3600)
        if late_h > 0:
            late_orders += 1
            total_penalty += late_h * order.weight
            max_late = max(max_late, late_h)

    makespan = max((it.end for it in items), default=None)
    return Evaluation(round(total_penalty, 2), late_orders, round(max_late, 2), makespan)


# ---------------------------------------------------------------- simulated annealing
import math
import random
import time


def plan(order_list, resource_list, operations_by_product, plan_start,
         rule="EDD", max_iterations=500, time_limit_seconds=2.0,
         initial_temperature=1000.0, cooling_rate=0.97, seed=42):
    """Базовая имитация отжига: оптимизирует перестановку заказов по взвешенному штрафу.

    Останавливается при достижении max_iterations ИЛИ time_limit_seconds.
    Возвращает расписание и метаданные поиска.
    """
    if not order_list:
        return [], {"iterations": 0, "elapsed_seconds": 0.0, "penalty": 0.0}
    rng = random.Random(seed)
    started = time.perf_counter()
    current_order = sort_orders(order_list, rule)
    current_items = build_schedule(resource_list, operations_by_product, current_order, rule, plan_start, preserve_order=True)
    current_score = evaluate_schedule(current_items, order_list).total_penalty
    best_order, best_items, best_score = list(current_order), current_items, current_score
    temperature = max(float(initial_temperature), 1e-9)
    iterations = 0
    while iterations < max(1, int(max_iterations)) and time.perf_counter() - started < max(0.01, float(time_limit_seconds)):
        candidate = list(current_order)
        if len(candidate) > 1:
            i, j = rng.sample(range(len(candidate)), 2)
            candidate[i], candidate[j] = candidate[j], candidate[i]
        candidate_items = build_schedule(resource_list, operations_by_product, candidate, rule, plan_start, preserve_order=True)
        candidate_score = evaluate_schedule(candidate_items, order_list).total_penalty
        delta = candidate_score - current_score
        if delta <= 0 or rng.random() < math.exp(-delta / max(temperature, 1e-9)):
            current_order, current_items, current_score = candidate, candidate_items, candidate_score
        if candidate_score < best_score:
            best_order, best_items, best_score = candidate, candidate_items, candidate_score
        temperature *= min(max(float(cooling_rate), 0.0001), 0.999999)
        iterations += 1
    elapsed = time.perf_counter() - started
    return best_items, {"iterations": iterations, "elapsed_seconds": round(elapsed, 4), "penalty": best_score}
