"""Первичная настройка: создаёт пользователя и базу в PostgreSQL и пишет config/db_config.ini.

Из окна приложения вызывается run_setup(); вручную можно запустить: python setup.py
"""
import getpass
import sys

import psycopg2

import database

APP_USER, APP_DB = "tcm_lab", "planpro"


def run_setup(host, port, admin_pw, app_pw):
    """Создаёт пользователя и базу, пишет настройки. Возвращает (успех, сообщение)."""
    try:
        database.create_app_database(host, port, admin_pw, APP_USER, APP_DB, app_pw)
    except (psycopg2.Error, UnicodeDecodeError) as e:
        return False, database.explain_connect_error(e, "postgres")

    cfg = database.DEFAULT_CONFIG
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(f"[postgresql]\nhost = {host}\nport = {port}\ndbname = {APP_DB}\n"
                   f"user = {APP_USER}\npassword = {app_pw}\n", encoding="utf-8")
    return True, f"Настройки сохранены: {cfg}"


def main():
    print("=== Первичная настройка PlanPro ===\n")
    host = input("Адрес PostgreSQL [localhost]: ").strip() or "localhost"
    port = input("Порт [5432]: ").strip() or "5432"
    admin_pw = getpass.getpass("Пароль администратора PostgreSQL (пользователь postgres): ")
    app_pw = ""
    while not app_pw:
        app_pw = getpass.getpass(f"Придумайте пароль для пользователя {APP_USER}: ")
    ok, msg = run_setup(host, port, admin_pw, app_pw)
    print("\n" + msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
