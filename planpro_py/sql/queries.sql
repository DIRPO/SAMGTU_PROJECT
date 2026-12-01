-- Проверка количества строк
SELECT 'resursy' AS tablitsa, COUNT(*) FROM resursy
UNION ALL SELECT 'izdeliya',  COUNT(*) FROM izdeliya
UNION ALL SELECT 'operatsii', COUNT(*) FROM operatsii
UNION ALL SELECT 'zakazy',    COUNT(*) FROM zakazy;

-- 1. Все заказы, отсортированные по сроку «закончить не позднее»
SELECT * FROM zakazy ORDER BY srok;

-- 2. Операции одного техпроцесса (изделие №3) по порядку
SELECT poryadok, nazvanie, dlitelnost_min, tip_resursa
FROM operatsii WHERE id_izdeliya = 3 ORDER BY poryadok;

-- 3. Все ресурсы заданного типа
SELECT * FROM resursy WHERE tip = 'Механообработка';

-- 4. Количество заказов по каждому виду изделий
SELECT id_izdeliya, COUNT(*) AS kolichestvo_zakazov
FROM zakazy GROUP BY id_izdeliya ORDER BY id_izdeliya;

-- 5. Заказы вместе с названием изделия (JOIN)
SELECT z.id_zakaza, z.zakazchik, i.nazvanie AS izdelie, z.kolichestvo, z.srok, z.ves
FROM zakazy z JOIN izdeliya i ON i.id_izdeliya = z.id_izdeliya
ORDER BY z.id_zakaza;

-- 6. Суммарная длительность техпроцесса каждого изделия (JOIN + GROUP BY + SUM)
SELECT i.nazvanie, SUM(o.dlitelnost_min) AS summa_min
FROM izdeliya i JOIN operatsii o ON o.id_izdeliya = i.id_izdeliya
GROUP BY i.id_izdeliya, i.nazvanie ORDER BY i.id_izdeliya;

-- Проверка защиты базы: обе команды ДОЛЖНЫ завершиться ошибкой
-- (а) заказ с несуществующим видом изделия -> нарушение FOREIGN KEY
INSERT INTO zakazy (zakazchik, id_izdeliya, kolichestvo, srok)
VALUES ('Тест', 999, 1, '2026-10-20 12:00:00');
-- (б) операция с нулевой длительностью -> нарушение CHECK
INSERT INTO operatsii (id_izdeliya, poryadok, nazvanie, dlitelnost_min, tip_resursa)
VALUES (1, 9, 'Тестовая операция', 0, 'Сборка');
