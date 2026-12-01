# PlanPro (Python)

Планировщик производства: PostgreSQL + Python. Перенос C#-приложения PlanPro.

## Структура
| Файл | Назначение |
|---|---|
| `sql/create_tables.sql` | CREATE TABLE (5 таблиц: PK, FK, NOT NULL, CHECK) |
| `sql/seed_data.sql` | тестовые данные из задания №1 |
| `sql/queries.sql` | 6 запросов и 2 проверки ограничений из задания №1 |
| `database.py` | **весь** SQL, CRUD, чтение/проверка CSV, `init_db`, `save_schedule` |
| `scheduler.py` | `sort_orders(orders, rule)`, `build_schedule`, `evaluate_schedule` |
| `reports.py` | таблица в консоль, экспорт `schedule.csv` |
| `generate_datasets.py` | наборы small/medium/large (`random.seed`) |
| `experiment.py` | 5 правил × 3 набора |
| `gui.py` | графический интерфейс (tkinter) |
| `main.py` | командная строка |
| `schedule.csv` | пример выгруженного расписания (основной набор, правило EDD) |
| `results/` | `comparison.md/csv` — таблица 5 правил x 3 набора, `conclusions.md` — выводы |
| `data/*.csv`, `data/{small,medium,large}/*.csv` | исходные данные |

## Быстрый старт (Windows)
Дважды щёлкните **start.bat**: он поставит библиотеки, при первом запуске создаст пользователя и базу (спросит пароли) и откроет окно приложения.

## Обычный exe-файл (Windows)
Дважды щёлкните **build_exe.bat** — появится `dist\PlanPro.exe`. Его можно копировать куда угодно и запускать как обычную программу; при первом запуске он сам попросит пароли и создаст базу. Нужен установленный и запущенный PostgreSQL.

## Подготовка вручную
```sql
-- в psql под суперпользователем
CREATE USER tcm_lab WITH PASSWORD 'ваш_пароль';
CREATE DATABASE planpro OWNER tcm_lab;
```
```bash
pip install -r requirements.txt
cp config/db_config.example.ini config/db_config.ini   # впишите пароль; файл в .gitignore
```

## Запуск с интерфейсом
```bash
python gui.py
```
Главное окно: кнопки «Ресурсы», «Изделия», «Заказы» (добавление/правка/удаление), выбор правила приоритета, «Построить расписание», «Экспорт CSV». Просроченные операции подсвечены красным.

## Запуск из командной строки
```bash
python main.py init                        # создаст таблицы и загрузит data/*.csv (если пусто)
python main.py init                        # повторно: данные не дублируются
python main.py plan --rule FIFO            # правила: FIFO EDD SPT LPT WSPT
python main.py show                        # расписание из БД (по заказу, затем по порядку операций)
python main.py plan --rule WSPT            # в БД остаётся только этот расчёт
python main.py show
python main.py export --out schedule.csv   # UTF-8 с BOM, разделитель ';'
python main.py export-data --out export    # создать 4 CSV-файла из текущих данных БД
python main.py reset --data data/medium    # очистить и загрузить другой набор
python main.py experiment                  # таблица из 15 строк -> results/comparison.csv|md
python generate_datasets.py                # пересоздать наборы (результат всегда одинаков)
```
Остальное: `list resources|products|orders`, `add-order`, `delete-order`.

## Формат CSV
UTF-8, разделитель `,`, дата `ГГГГ-ММ-ДД ЧЧ:ММ`. Порядок загрузки: resources, products → operations, orders.
- `resources.csv`: id, name, type, description
- `products.csv`: id, name, description
- `operations.csv`: id, product_id, seq, name, duration_min, resource_type
- `orders.csv`: id, customer, product_id, qty, deadline, weight (1..5), earliest_start (можно пусто)

Некорректные строки пропускаются с сообщением `[CSV] файл, строка N: причина`.
