"""Модели данных PlanPro (перенос Models.cs)."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

# Единый формат даты и времени для всех CSV-файлов
DATETIME_FORMAT = "%Y-%m-%d %H:%M"


@dataclass
class Resource:
    """Ресурс (станок, линия, стенд)."""
    id: int
    name: str
    type: str
    description: str = ""


@dataclass
class Product:
    """Вид изделия."""
    id: int
    name: str
    description: str = ""


@dataclass
class Operation:
    """Операция технологического процесса."""
    id: int
    product_id: int
    seq: int
    name: str
    duration_min: int
    resource_type: str


@dataclass
class Order:
    """Заказ клиента."""
    id: int
    customer: str
    product_id: int
    qty: int
    deadline: datetime
    weight: int = 1                              # важность 1..5
    earliest_start: Optional[datetime] = None
    status: str = "Новый"
    product_name: str = ""
    total_minutes: int = 0                       # длительность техпроцесса всего заказа (на 1 шт. * qty)

    @property
    def label(self) -> str:
        return f"№{self.id} {self.customer}"


@dataclass
class ScheduleItem:
    """Элемент расписания — результат работы планировщика."""
    order_id: int
    operation_id: int
    resource_id: Optional[int]
    start: datetime
    end: datetime
    employee: Optional[str] = None   # назначенный сотрудник (в данных не задаётся)


@dataclass
class ScheduleRow:
    """Строка сохранённого расписания (с именами из справочников)."""
    order_id: int
    customer: str
    product_name: str
    seq: int
    operation_name: str
    resource_name: Optional[str]
    start: datetime
    end: datetime
    deadline: datetime
    rule: str
    employee: Optional[str] = None

    @property
    def is_late(self) -> bool:
        return self.end > self.deadline


@dataclass
class Evaluation:
    """Итоговая оценка расписания."""
    total_penalty: float      # суммарный взвешенный штраф (часы просрочки * вес)
    late_orders: int          # число просроченных заказов
    max_lateness_h: float     # максимальная просрочка, часы
    makespan: Optional[datetime]  # время окончания последней операции
