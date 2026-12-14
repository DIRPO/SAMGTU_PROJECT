"""HTTP REST API PlanPro. Запуск: python api.py"""
import csv
import io
import time
from dataclasses import asdict
from datetime import datetime
from flask import Flask, jsonify, request, Response, send_from_directory
import psycopg2
import database
from generate_datasets import PLAN_START
from models import DATETIME_FORMAT
from scheduler import RULES, build_schedule, evaluate_schedule, plan

app = Flask(__name__, static_folder="static", static_url_path="/static")

@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

def jsonable(value):
    if hasattr(value, "isoformat"):
        return value.strftime(DATETIME_FORMAT)
    if hasattr(value, "__dataclass_fields__"):
        return {k: jsonable(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value

def bad(message, code=400):
    return jsonify({"error": str(message)}), code

def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Тело запроса должно быть JSON-объектом")
    return data

def required(d, *keys):
    missing = [k for k in keys if d.get(k) is None or d.get(k) == ""]
    if missing:
        raise ValueError("Не заполнены обязательные поля: " + ", ".join(missing))

def dt(value, field):
    try:
        return datetime.strptime(value, DATETIME_FORMAT)
    except (TypeError, ValueError):
        raise ValueError(f"Поле {field}: ожидается дата в формате {DATETIME_FORMAT}")

@app.errorhandler(psycopg2.Error)
def db_error(exc):
    return bad("Ошибка базы данных: " + str(exc).splitlines()[0], 400)

@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})

@app.get("/api/resources")
def resources():
    return jsonify(jsonable(database.get_resources()))

@app.post("/api/resources")
def add_resource():
    try:
        d=body(); required(d,"name","type")
        rid=database.add_resource(str(d["name"]),str(d["type"]),str(d.get("description","")))
        return jsonify({"id":rid}),201
    except ValueError as e: return bad(e)

@app.delete("/api/resources/<int:rid>")
def delete_resource(rid):
    if database.delete_resource(rid)==0: return bad("Ресурс с таким id не найден",404)
    return jsonify({"deleted":rid})

@app.get("/api/products")
def products():
    return jsonify(jsonable(database.get_products()))

@app.post("/api/products")
def add_product():
    try:
        d=body(); required(d,"name")
        pid=database.add_product(str(d["name"]),str(d.get("description","")))
        return jsonify({"id":pid}),201
    except ValueError as e: return bad(e)

@app.get("/api/products/<int:pid>/operations")
def product_operations(pid):
    if not any(x.id == pid for x in database.get_products()): return bad("Изделие не найдено",404)
    return jsonify(jsonable(database.get_operations(pid)))

@app.get("/api/operations")
def operations():
    all_ops=database.get_all_operations()
    return jsonify(jsonable([op for values in all_ops.values() for op in values]))

@app.post("/api/operations")
def add_operation():
    try:
        d=body(); required(d,"product_id","seq","name","duration_min","resource_type")
        if not any(x.id == int(d["product_id"]) for x in database.get_products()):
            raise ValueError("Указанное изделие не существует")
        if int(d["seq"])<1 or int(d["duration_min"])<1: raise ValueError("seq и duration_min должны быть положительными")
        oid=database.add_operation(int(d["product_id"]),int(d["seq"]),str(d["name"]),int(d["duration_min"]),str(d["resource_type"]))
        return jsonify({"id":oid}),201
    except (ValueError,TypeError) as e: return bad(e)

@app.delete("/api/operations/<int:oid>")
def delete_operation(oid):
    if database.delete_operation(oid)==0: return bad("Операция с таким id не найдена",404)
    return jsonify({"deleted":oid})

@app.get("/api/orders")
def orders():
    return jsonify(jsonable(database.get_orders()))

@app.post("/api/orders")
def add_order():
    try:
        d=body(); required(d,"customer","product_id","qty","deadline")
        product_id=int(d["product_id"]); qty=int(d["qty"]); weight=int(d.get("weight",1))
        if not any(x.id==product_id for x in database.get_products()): raise ValueError("Указанное изделие не существует")
        if qty<1: raise ValueError("qty должно быть больше нуля")
        if not 1<=weight<=5: raise ValueError("weight должен быть от 1 до 5")
        deadline=dt(d["deadline"],"deadline")
        earliest=dt(d["earliest_start"],"earliest_start") if d.get("earliest_start") else None
        if earliest and deadline<=earliest: raise ValueError("Срок окончания должен быть позже срока начала")
        oid=database.add_order(str(d["customer"]),product_id,qty,deadline,weight,earliest)
        return jsonify({"id":oid}),201
    except (ValueError,TypeError) as e: return bad(e)

@app.delete("/api/orders/<int:oid>")
def delete_order(oid):
    if database.delete_order(oid)==0: return bad("Заказ с таким id не найден",404)
    return jsonify({"deleted":oid})

def import_rows(kind, row):
    if kind=="resources":
        required(row,"name","type"); return database.add_resource(row["name"],row["type"],row.get("description",""))
    if kind=="products":
        required(row,"name"); return database.add_product(row["name"],row.get("description",""))
    if kind=="operations":
        required(row,"product_id","seq","name","duration_min","resource_type")
        if not any(x.id==int(row["product_id"]) for x in database.get_products()): raise ValueError("изделие не существует")
        return database.add_operation(int(row["product_id"]),int(row["seq"]),row["name"],int(row["duration_min"]),row["resource_type"])
    if kind=="orders":
        required(row,"customer","product_id","qty","deadline")
        pid=int(row["product_id"])
        if not any(x.id==pid for x in database.get_products()): raise ValueError("изделие не существует")
        qty=int(row["qty"]); weight=int(row.get("weight") or 1)
        if qty<1 or not 1<=weight<=5: raise ValueError("qty должен быть > 0, weight — от 1 до 5")
        deadline=dt(row["deadline"],"deadline")
        earliest=dt(row["earliest_start"],"earliest_start") if row.get("earliest_start") else None
        if earliest and deadline<=earliest: raise ValueError("deadline должен быть позже earliest_start")
        return database.add_order(row["customer"],pid,qty,deadline,weight,earliest)
    raise ValueError("Неизвестный тип импорта")

@app.post("/api/<kind>/import")
def import_csv(kind):
    if kind not in ("resources","products","operations","orders"): return bad("Неизвестный тип данных")
    upload=request.files.get("file")
    if upload is None: return bad("Передайте CSV-файл в multipart-поле 'file'")
    try:
        stream=io.StringIO(upload.stream.read().decode("utf-8-sig"))
        sample=stream.readline(); stream.seek(0)
        delimiter=";" if sample.count(";")>sample.count(",") else ","
        reader=csv.DictReader(stream,delimiter=delimiter)
        loaded=0; rejected=[]
        for line,row in enumerate(reader, start=2):
            try: import_rows(kind,row); loaded+=1
            except Exception as e: rejected.append({"line":line,"reason":str(e)})
        return jsonify({"loaded":loaded,"rejected":len(rejected),"errors":rejected})
    except UnicodeDecodeError: return bad("Файл должен быть в UTF-8")

@app.post("/api/schedule/run")
def run_schedule():
    try:
        d=request.get_json(silent=True) or {}
        rule=str(d.get("rule","EDD")).upper()
        if rule not in RULES: raise ValueError("rule должен быть одним из: "+", ".join(RULES))
        resources=database.get_resources(); orders=database.get_orders(); ops=database.get_all_operations()
        if not resources or not orders or not ops: return bad("Для планирования нужны ресурсы, заказы и операции",400)
        start=dt(d["plan_start"],"plan_start") if d.get("plan_start") else PLAN_START
        algorithm=str(d.get("algorithm","simulated_annealing")).lower()
        t0=time.perf_counter()
        if algorithm in ("simulated_annealing","annealing","sa"):
            items,meta=plan(orders,resources,ops,start,rule,
                int(d.get("max_iterations",500)),float(d.get("time_limit_seconds",2)),
                float(d.get("initial_temperature",1000)),float(d.get("cooling_rate",0.97)))
        elif algorithm in ("priority","rule"):
            items=build_schedule(resources,ops,orders,rule,start)
            meta={"iterations":0,"elapsed_seconds":round(time.perf_counter()-t0,4),
                  "penalty":evaluate_schedule(items,orders).total_penalty}
        else: raise ValueError("algorithm: simulated_annealing или priority")
        database.save_schedule(items, rule)
        return jsonify({"schedule":jsonable(database.get_last_schedule()),"evaluation":jsonable(evaluate_schedule(items,orders)),
                        "algorithm":algorithm,"rule":rule,"search":meta})
    except (ValueError,TypeError,KeyError) as e: return bad(e)

@app.get("/api/schedule")
def get_schedule():
    rows=database.get_last_schedule()
    if not rows: return bad("Расписание ещё не рассчитывалось",404)
    columns={"order":"order_id", "product":"product_name", "operation":"operation_name",
             "employee":"employee", "resource":"resource_name", "start":"start", "end":"end", "deadline":"deadline"}
    sort=request.args.get("sort", "start")
    if sort not in columns: return bad("Недопустимая колонка сортировки")
    reverse=request.args.get("direction", "asc").lower()=="desc"
    rows=sorted(rows, key=lambda x: (getattr(x, columns[sort]) is None, getattr(x, columns[sort]) or ""), reverse=reverse)
    return jsonify(jsonable(rows))

@app.get("/api/schedule/timeline")
def schedule_timeline():
    """Данные для временной шкалы и сводной статистики последнего расписания."""
    rows = database.get_last_schedule()
    if not rows:
        return bad("Расписание ещё не рассчитывалось", 404)

    resources = database.get_resources()
    orders = database.get_orders()
    order_by_id = {o.id: o for o in orders}
    operations = database.get_all_operations()
    operation_by_key = {(op.product_id, op.seq): op for values in operations.values() for op in values}
    resource_by_name = {r.name: r for r in resources}
    groups = []
    group_ids = {}
    for resource in resources:
        gid = f"resource-{resource.id}"
        group_ids[resource.name] = gid
        groups.append({"id": gid, "content": resource.name, "type": "resource"})

    # В текущей модели сотрудники не назначаются: поле employee остаётся пустым.
    # Если назначение сотрудника появится в данных, для него будет создана отдельная строка.
    for row in rows:
        if row.employee and row.employee not in group_ids:
            gid = f"employee-{len(group_ids) + 1}"
            group_ids[row.employee] = gid
            groups.append({"id": gid, "content": row.employee, "type": "employee"})

    items = []
    busy_minutes = {r.id: 0 for r in resources}
    starts, ends = [], []
    for index, row in enumerate(rows, 1):
        start, end = row.start, row.end
        starts.append(start); ends.append(end)
        resource = resource_by_name.get(row.resource_name)
        gid = group_ids.get(row.resource_name) if row.resource_name else None
        if resource:
            order = order_by_id.get(row.order_id)
            operation = operation_by_key.get((order.product_id, row.seq)) if order else None
            if operation and order:
                busy_minutes[resource.id] += operation.duration_min * order.qty
            else:
                busy_minutes[resource.id] += max(0, int((end - start).total_seconds() // 60))
        is_late = end > row.deadline
        details = (f"Заказ: №{row.order_id} ({row.customer})\n"
                   f"Операция: {row.operation_name}\n"
                   f"Сотрудник: {row.employee or 'не назначен'}\n"
                   f"Станок: {row.resource_name or 'не назначен'}\n"
                   f"Начало: {start.strftime(DATETIME_FORMAT)}\n"
                   f"Окончание: {end.strftime(DATETIME_FORMAT)}")
        items.append({"id": index, "group": gid, "content": f"№{row.order_id} · {row.operation_name}",
                      "start": start.isoformat(), "end": end.isoformat(), "title": details,
                      "className": "timeline-late" if is_late else "timeline-normal",
                      "order_id": row.order_id, "operation": row.operation_name, "late": is_late})

    window_start = min(starts) if starts else None
    window_end = max(ends) if ends else None
    # Доступное время считается по рабочим интервалам 09:00–18:00 каждого календарного дня.
    window_minutes = 0
    if window_start and window_end:
        from datetime import time as dt_time, timedelta
        cursor = window_start.date()
        while cursor <= window_end.date():
            day_start = datetime.combine(cursor, dt_time(9, 0))
            day_end = datetime.combine(cursor, dt_time(18, 0))
            left, right = max(window_start, day_start), min(window_end, day_end)
            if right > left:
                window_minutes += int((right - left).total_seconds() // 60)
            cursor += timedelta(days=1)
    window_minutes = max(1, window_minutes)
    utilization = []
    for resource in resources:
        used = busy_minutes[resource.id]
        utilization.append({"resource": resource.name, "busy_minutes": used,
                           "utilization_percent": round(100 * used / window_minutes, 1)})

    # Штраф и число просрочек рассчитываются по завершению последней операции каждого заказа.
    finish_by_order = {}
    order_by_id = {o.id: o for o in orders}
    for row in rows:
        finish_by_order[row.order_id] = max(finish_by_order.get(row.order_id, row.end), row.end)
    penalty, late_count = 0.0, 0
    for oid, finish in finish_by_order.items():
        order = order_by_id.get(oid)
        if order:
            late_hours = max(0.0, (finish - order.deadline).total_seconds() / 3600)
            if late_hours > 0:
                late_count += 1
                penalty += late_hours * order.weight

    return jsonify({"groups": groups, "items": items,
                    "statistics": {"total_penalty": round(penalty, 2), "late_orders": late_count,
                                   "makespan": window_end.strftime(DATETIME_FORMAT) if window_end else None,
                                   "resource_utilization": utilization,
                                   "window_start": window_start.isoformat() if window_start else None,
                                   "window_end": window_end.isoformat() if window_end else None}})


@app.get("/api/schedule/export")
def export_schedule():
    rows=database.get_last_schedule()
    if not rows: return bad("Расписание ещё не рассчитывалось",404)
    import reports
    path=reports.export_schedule_csv(rows,"/tmp/planpro_schedule_export.csv")
    with open(path,"rb") as f: content=f.read()
    return Response(content,mimetype="text/csv",headers={"Content-Disposition":'attachment; filename="schedule.csv"'})

if __name__=="__main__":
    database.init_db()
    app.run(host="0.0.0.0",port=5000,debug=False)
