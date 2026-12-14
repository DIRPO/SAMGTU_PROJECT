# PlanPro (Python)

Планировщик производства: PostgreSQL + Python. Перенос C#-приложения PlanPro.

## Запуск с нуля (кратко)
Нужны: Python 3.10+, PostgreSQL 14+ (запущен), git.
```bash
git clone https://github.com/DIRPO/SAMGTU_PROJECT.git && cd SAMGTU_PROJECT
pip install -r requirements.txt
# 1) база (psql под суперпользователем):
#    CREATE USER tcm_lab WITH PASSWORD 'ваш_пароль';  CREATE DATABASE planpro OWNER tcm_lab;
# 2) настройки подключения:
cp config/db_config.example.ini config/db_config.ini   # впишите пароль (файл в .gitignore)
# 3) таблицы + загрузка CSV из data/ (без ручных действий):
python main.py init
# 4) сервер и веб-интерфейс:
python api.py                                          # http://localhost:5000
```
Исходные данные (CSV) лежат в `data/` (основной набор) и `data/small|medium|large/`.
Итоговый эксперимент: `python experiment_final.py` → `results/final_experiment.*`.

## Структура
| Файл | Назначение |
|---|---|
| `sql/create_tables.sql` | CREATE TABLE (5 таблиц: PK, FK, NOT NULL, CHECK) |
| `sql/seed_data.sql` | тестовые данные из задания №1 |
| `sql/queries.sql` | 6 запросов и 2 проверки ограничений из задания №1 |
| `database.py` | **весь** SQL, CRUD, чтение/проверка CSV, `init_db`, `save_schedule` |
| `scheduler.py` | `sort_orders(orders, rule)`, `build_schedule`, `evaluate_schedule` |
| `api.py` | REST API (Flask) + раздача веб-интерфейса из `static/` |
| `static/` | веб-страница: таблицы, запуск расчёта, временная шкала (vis-timeline) |
| `experiment_sa.py`, `experiment_final.py` | подбор параметров отжига; итоговый эксперимент (3 подхода × 3 набора × 5 seed) |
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
UTF-8 с BOM, разделитель `;` (при чтении допускается и `,`), дата `ГГГГ-ММ-ДД ЧЧ:ММ`. Порядок загрузки: resources, products → operations, orders.
- `resources.csv`: id, name, type, description
- `products.csv`: id, name, description
- `operations.csv`: id, product_id, seq, name, duration_min, resource_type
- `orders.csv`: id, customer, product_id, qty, deadline, weight (1..5), earliest_start (можно пусто)

Некорректные строки пропускаются с сообщением `[CSV] файл, строка N: причина`.


## REST API (задание №3)

Установите зависимости `pip install -r requirements.txt`, настройте PostgreSQL в
`config/db_config.ini`, затем запустите `python api.py`. Сервер доступен на
`http://localhost:5000`.

- `GET /api/resources`, `POST /api/resources`
- `GET /api/products`, `POST /api/products`
- `GET /api/products/{id}/operations`, `POST /api/operations`
- `GET /api/orders`, `POST /api/orders`, `DELETE /api/orders/{id}`
- `POST /api/{resources|products|operations|orders}/import` — multipart/form-data, поле `file`
- `POST /api/schedule/run` — JSON: `rule` (FIFO/EDD/SPT/LPT/WSPT), `algorithm`
  (`simulated_annealing` или `priority`), `max_iterations`, `time_limit_seconds`,
  `initial_temperature`, `cooling_rate`, `plan_start`
- `GET /api/schedule`, `GET /api/schedule/export`

Пример запуска улучшения:
```bash
curl -X POST http://localhost:5000/api/schedule/run -H "Content-Type: application/json" \
  -d '{"rule":"EDD","algorithm":"simulated_annealing","max_iterations":3000,"time_limit_seconds":2}'
```

## Веб-интерфейс (задание №4)

После настройки PostgreSQL и установки зависимостей запустите `python api.py`, затем откройте `http://localhost:5000`. Веб-интерфейс содержит страницы ресурсов, заказов, техпроцессов и планирования; поддерживаются CSV-импорт, удаление записей, серверная сортировка расписания и экспорт результата.

Подбор параметров имитации отжига воспроизводится командой `python experiment_sa.py`. Результаты эксперимента для среднего набора находятся в `results/sa_parameter_experiment.csv` и `results/sa_parameter_experiment.md`. Описание реализации и блок-схема — в `REPORT_TASK4.md`.

## Задание №5: временная шкала и итоговый эксперимент

На странице «Планирование» после расчёта отображается интерактивная временная шкала vis-timeline: строки соответствуют станкам/производственным ресурсам, интервалы — операциям. Колесо мыши с Ctrl меняет масштаб, перетаскивание прокручивает шкалу. Красным отмечаются просроченные операции. При наведении доступна подсказка с деталями заказа и операции.

Над шкалой показываются штраф, количество просроченных заказов, окончание последней операции и загрузка ресурсов. Данные предоставляет `GET /api/schedule/timeline`. Библиотека vis-timeline загружается из CDN, поэтому браузеру нужен доступ к сети.

В текущей модели сотрудники не назначаются: поле `employee` остаётся пустым. В шкале показываются производственные ресурсы/станки; для полноценного отображения сотрудников потребуется отдельный справочник и алгоритм назначения.

Итоговый эксперимент:

```bash
python experiment_final.py
```

Скрипт выполняет по пять запусков (seed 7, 21, 42, 84, 126) для small (5 заказов), medium (15) и large (30), сравнивая FIFO, EDD и имитацию отжига. Результаты: `results/final_experiment.csv`, `results/final_experiment.md`; выводы — `results/final_conclusions.md`; описание — `REPORT_TASK5.md`.

Параметры имитации отжига в итоговом эксперименте: `initial_temperature=1000`, `cooling_rate=0.97`, `max_iterations=250`, `time_limit_seconds=0.5`.
