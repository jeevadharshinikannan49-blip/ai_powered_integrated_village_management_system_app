import os
import ssl
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class DatabaseUnavailable(RuntimeError):
    pass


def _environment_bool(name):
    value = os.environ.get(name, "").lower()
    if value in {"", "0", "false", "no", "off"}:
        return False
    if value in {"1", "true", "yes", "on"}:
        return True
    raise DatabaseUnavailable(f"{name} must be set to true or false.")


def _connection_settings():
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if database_url:
        try:
            parsed = urlsplit(database_url)
            if parsed.scheme not in {"mysql", "mysql+pymysql"}:
                raise ValueError
            database = unquote(parsed.path.lstrip("/"))
            host = parsed.hostname
            user = unquote(parsed.username or "")
            password = unquote(parsed.password or "")
            port = parsed.port or 3306
            if not host or not user or not database or "/" in database:
                raise ValueError
            query = parse_qs(parsed.query)
        except (ValueError, UnicodeError):
            raise DatabaseUnavailable(
                "DATABASE_URL must be a valid mysql:// or mysql+pymysql:// URL."
            ) from None

        ssl_mode = query.get(
            "ssl-mode", query.get("ssl_mode", [""])
        )[0].lower()
        ssl_setting = query.get("ssl", [""])[0].lower()
        mysql_ssl = _environment_bool("MYSQL_SSL")
        use_ssl = (
            ssl_mode in {"required", "verify_ca", "verify_identity"}
            or ssl_setting in {"1", "true", "yes", "required"}
            or mysql_ssl
        )
        settings = {
            "host": host,
            "port": port,
            "user": user,
            "password": password,
            "database": database,
        }
    else:
        required = ("MYSQL_HOST", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE")
        values = {name: os.environ.get(name, "") for name in required}
        missing = [name for name in required if not values[name].strip()]
        if missing:
            raise DatabaseUnavailable(
                "Missing MySQL configuration: "
                + ", ".join(missing)
                + ". Set DATABASE_URL or provide all four MYSQL_* values."
            )
        try:
            port = int(os.environ.get("MYSQL_PORT", "3306"))
        except ValueError:
            raise DatabaseUnavailable("MYSQL_PORT must be a valid TCP port.") from None
        if not 1 <= port <= 65535:
            raise DatabaseUnavailable("MYSQL_PORT must be a valid TCP port.")
        settings = {
            "host": values["MYSQL_HOST"].strip(),
            "port": port,
            "user": values["MYSQL_USER"].strip(),
            "password": values["MYSQL_PASSWORD"],
            "database": values["MYSQL_DATABASE"].strip(),
        }
        use_ssl = _environment_bool("MYSQL_SSL")

    ca_file = os.environ.get("MYSQL_SSL_CA")
    if use_ssl:
        settings["ssl"] = ssl.create_default_context(cafile=ca_file)
    return settings


def get_connection():
    try:
        settings = _connection_settings()
        return pymysql.connect(
            charset="utf8mb4",
            cursorclass=DictCursor,
            connect_timeout=5,
            autocommit=False,
            **settings,
        )
    except DatabaseUnavailable:
        raise
    except (pymysql.MySQLError, OSError) as error:
        raise DatabaseUnavailable(
            "Could not connect to the configured MySQL database."
        ) from error