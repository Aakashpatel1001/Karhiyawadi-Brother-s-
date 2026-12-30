"""Use PyMySQL as the driver when the database is MySQL.

It is pure Python, so it installs on Windows, macOS and Linux without a compiler.
"""
import pymysql

# Django checks for a minimum mysqlclient version; PyMySQL is API-compatible.
pymysql.version_info = (2, 2, 7, "final", 0)
pymysql.install_as_MySQLdb()
