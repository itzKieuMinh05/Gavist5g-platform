import os

from sqlalchemy.engine import URL
from superset import db
from superset.app import create_app


def register_database(name, driver, host, port, database, username, password):
    uri = URL.create(
        drivername=driver,
        username=username,
        password=password,
        host=host,
        port=int(port),
        database=database,
    ).render_as_string(hide_password=False)
    model = db.session.query(Database).filter_by(database_name=name).one_or_none()
    if model is None:
        model = Database(database_name=name, sqlalchemy_uri=uri)
    else:
        model.sqlalchemy_uri = uri
    model.expose_in_sqllab = True
    model.allow_run_async = False
    db.session.add(model)


app = create_app()
with app.app_context():
    from superset.models.core import Database

    security_manager = app.appbuilder.sm
    username = os.getenv("SUPERSET_ADMIN_USERNAME", "admin")
    if security_manager.find_user(username=username) is None:
        admin_role = security_manager.find_role("Admin")
        if admin_role is None:
            raise RuntimeError("Superset Admin role is not initialized")
        created = security_manager.add_user(
            username=username,
            first_name=os.getenv("SUPERSET_ADMIN_FIRSTNAME", "Admin"),
            last_name=os.getenv("SUPERSET_ADMIN_LASTNAME", "User"),
            email=os.getenv("SUPERSET_ADMIN_EMAIL", "admin@example.com"),
            role=admin_role,
            password=os.environ["SUPERSET_ADMIN_PASSWORD"],
        )
        if not created:
            raise RuntimeError(f"Could not create Superset admin user {username!r}")

    register_database(
        "GAVIST 5G HOT PostgreSQL",
        "postgresql+psycopg2",
        "postgres",
        os.getenv("POSTGRES_PORT", "5432"),
        os.environ["POSTGRES_DB"],
        os.environ["POSTGRES_USER"],
        os.environ["POSTGRES_PASSWORD"],
    )
    register_database(
        "GAVIST 5G COLD Apache Doris",
        "mysql+pymysql",
        "doris-fe",
        os.getenv("DORIS_QUERY_PORT", "9030"),
        os.getenv("DORIS_DB", "gavist5g_warehouse"),
        os.environ["DORIS_USER"],
        os.environ["DORIS_PASSWORD"],
    )
    db.session.commit()
