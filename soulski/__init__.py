# Use PyMySQL as the MySQL driver (no C compiler needed on Windows).
try:
    import pymysql

    pymysql.version_info = (2, 2, 1, "final", 0)  # satisfy Django's mysqlclient version check
    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover
    pass

# Celery: background email jobs (see soulski/celery.py)
from .celery import app as celery_app  # noqa: E402

__all__ = ("celery_app",)
