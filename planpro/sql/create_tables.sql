-- PlanPro: структура базы данных (PostgreSQL)
-- Названия таблиц и первичных ключей сохранены из исходного дампа (izdeliya, operatsii, resursy, zakazy).
-- Порядок создания: сначала таблицы, на которые ссылаются, затем ссылающиеся.
-- Скрипт безопасен для повторного запуска (CREATE TABLE IF NOT EXISTS).

-- Ресурсы (станки, линии, стенды)
CREATE TABLE IF NOT EXISTS resursy (
    id_resursa  SERIAL PRIMARY KEY,
    nazvanie    VARCHAR(100) NOT NULL,
    tip         VARCHAR(50)  NOT NULL,          -- тип ресурса: совпадает с operatsii.tip_resursa
    opisanie    TEXT
);

-- Виды изделий
CREATE TABLE IF NOT EXISTS izdeliya (
    id_izdeliya SERIAL PRIMARY KEY,
    nazvanie    VARCHAR(100) NOT NULL,
    opisanie    TEXT
);

-- Операции техпроцесса (один вид изделия -> много операций)
CREATE TABLE IF NOT EXISTS operatsii (
    id_operatsii   SERIAL PRIMARY KEY,
    id_izdeliya    INTEGER      NOT NULL REFERENCES izdeliya(id_izdeliya) ON DELETE CASCADE,
    poryadok       INTEGER      NOT NULL CHECK (poryadok > 0),
    nazvanie       VARCHAR(150) NOT NULL,
    dlitelnost_min INTEGER      NOT NULL CHECK (dlitelnost_min > 0),   -- минуты
    tip_resursa    VARCHAR(50)  NOT NULL,
    UNIQUE (id_izdeliya, poryadok)
);

-- Заказы (один вид изделия -> много заказов)
CREATE TABLE IF NOT EXISTS zakazy (
    id_zakaza   SERIAL PRIMARY KEY,
    zakazchik   VARCHAR(100) NOT NULL,
    id_izdeliya INTEGER      NOT NULL REFERENCES izdeliya(id_izdeliya),
    kolichestvo INTEGER      NOT NULL CHECK (kolichestvo > 0),
    srok        TIMESTAMP    NOT NULL,                                 -- «закончить не позднее»
    ves         INTEGER      NOT NULL DEFAULT 1 CHECK (ves BETWEEN 1 AND 5),  -- важность заказа
    ne_ranshe   TIMESTAMP,                                             -- «начать не ранее» (может быть пустым)
    status      VARCHAR(20)  NOT NULL DEFAULT 'Новый'
                CHECK (status IN ('Новый', 'В работе', 'Выполнен'))
);

-- Элементы расписания. Хранится только результат последнего расчёта.
CREATE TABLE IF NOT EXISTS schedule_item (
    id_item      SERIAL PRIMARY KEY,
    id_zakaza    INTEGER     NOT NULL REFERENCES zakazy(id_zakaza)       ON DELETE CASCADE,
    id_operatsii INTEGER     NOT NULL REFERENCES operatsii(id_operatsii) ON DELETE CASCADE,
    id_resursa   INTEGER              REFERENCES resursy(id_resursa)     ON DELETE SET NULL, -- станок (может быть пустым)
    sotrudnik    VARCHAR(100),                                           -- назначенный сотрудник (справочника сотрудников нет — не заполняется)
    nachalo      TIMESTAMP   NOT NULL,
    konets       TIMESTAMP   NOT NULL,
    pravilo      VARCHAR(10) NOT NULL CHECK (pravilo IN ('FIFO', 'EDD', 'SPT', 'LPT', 'WSPT')),
    CHECK (konets > nachalo)
);
