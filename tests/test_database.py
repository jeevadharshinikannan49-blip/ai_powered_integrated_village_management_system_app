import os
import ssl
import unittest
from unittest.mock import patch

import pymysql

from backend.database import DatabaseUnavailable, get_connection


class DatabaseConnectionTests(unittest.TestCase):
    @patch("backend.database.pymysql.connect")
    def test_database_url_is_parsed_and_takes_precedence(self, connect):
        with patch.dict(
            os.environ,
            {
                "DATABASE_URL": (
                    "mysql+pymysql://resident:p%40ss@db.example:3307/village%20records"
                    "?ssl-mode=REQUIRED"
                ),
                "MYSQL_HOST": "ignored.example",
            },
            clear=True,
        ):
            get_connection()

        options = connect.call_args.kwargs
        self.assertEqual("db.example", options["host"])
        self.assertEqual(3307, options["port"])
        self.assertEqual("resident", options["user"])
        self.assertEqual("p@ss", options["password"])
        self.assertEqual("village records", options["database"])
        self.assertIsInstance(options["ssl"], ssl.SSLContext)
        self.assertEqual(ssl.CERT_REQUIRED, options["ssl"].verify_mode)
        self.assertTrue(options["ssl"].check_hostname)

    @patch("backend.database.pymysql.connect")
    def test_individual_mysql_variables_remain_supported(self, connect):
        with patch.dict(
            os.environ,
            {
                "MYSQL_HOST": "mysql.internal",
                "MYSQL_USER": "app",
                "MYSQL_PASSWORD": "test-password",
                "MYSQL_DATABASE": "village_management",
            },
            clear=True,
        ):
            get_connection()

        options = connect.call_args.kwargs
        self.assertEqual("mysql.internal", options["host"])
        self.assertEqual(3306, options["port"])
        self.assertEqual("village_management", options["database"])

    def test_invalid_database_url_fails_without_exposing_credentials(self):
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "postgres://private-user:private-password@db.example/data"},
            clear=True,
        ):
            with self.assertRaises(DatabaseUnavailable) as raised:
                get_connection()

        self.assertNotIn("private-password", str(raised.exception))

    def test_missing_or_blank_mysql_settings_explain_database_url_fallback(self):
        with patch.dict(
            os.environ,
            {
                "MYSQL_HOST": " ",
                "MYSQL_USER": "",
                "MYSQL_PASSWORD": "",
                "MYSQL_DATABASE": "",
            },
            clear=True,
        ):
            with self.assertRaises(DatabaseUnavailable) as raised:
                get_connection()

        message = str(raised.exception)
        for name in ("MYSQL_HOST", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE"):
            self.assertIn(name, message)
        self.assertIn("Set DATABASE_URL", message)

    def test_ssl_ca_can_be_enabled_for_cloud_mysql(self):
        with (
            patch("backend.database.pymysql.connect") as connect,
            patch("backend.database.ssl.create_default_context", return_value=ssl.create_default_context()) as create_context,
            patch.dict(
                os.environ,
                {
                    "MYSQL_HOST": "mysql.internal",
                    "MYSQL_USER": "app",
                    "MYSQL_PASSWORD": "test-password",
                    "MYSQL_DATABASE": "village_management",
                    "MYSQL_SSL": "true",
                    "MYSQL_SSL_CA": "ca.pem",
                },
                clear=True,
            ),
        ):
            get_connection()

        self.assertIsInstance(connect.call_args.kwargs["ssl"], ssl.SSLContext)
        self.assertEqual(ssl.CERT_REQUIRED, connect.call_args.kwargs["ssl"].verify_mode)
        create_context.assert_called_once_with(cafile="ca.pem")

    def test_invalid_ssl_ca_fails_with_safe_configuration_error(self):
        with patch.dict(
            os.environ,
            {
                "MYSQL_HOST": "mysql.internal",
                "MYSQL_USER": "app",
                "MYSQL_PASSWORD": "test-password",
                "MYSQL_DATABASE": "village_management",
                "MYSQL_SSL": "true",
                "MYSQL_SSL_CA": "missing-private-ca.pem",
            },
            clear=True,
        ):
            with self.assertRaises(DatabaseUnavailable) as raised:
                get_connection()

        self.assertNotIn("missing-private-ca.pem", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
