import getpass
import sys

import pymysql
from werkzeug.security import generate_password_hash

from backend.database import DatabaseUnavailable, get_connection


VALID_ROLES = {"admin", "village_officer", "resident"}


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in VALID_ROLES:
        print(
            "Usage: python -m backend.create_user "
            "<username> <admin|village_officer|resident>"
        )
        return 2
    username, role = sys.argv[1], sys.argv[2]
    password = getpass.getpass("Password (minimum 12 characters): ")
    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return 2

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
                    (username, generate_password_hash(password), role),
                )
            connection.commit()
    except DatabaseUnavailable as error:
        print(f"User not created: {error}")
        return 1
    except pymysql.err.IntegrityError:
        print("User not created: that username already exists or the account data is invalid.")
        return 1
    except pymysql.MySQLError:
        print("User not created: a MySQL query failed. Check the schema and database permissions.")
        return 1
    print(f"Created {role} account {username}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
