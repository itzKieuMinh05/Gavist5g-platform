import os
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile

from flask import g
from sqlalchemy import or_
from sqlalchemy.engine import URL
from superset import db
from superset.app import create_app

# Deterministic UUID matching dashboards/superset/gavist5g_cold_ai_dashboard.zip
# so Superset's dashboard importer binds to the pre-registered Doris connection
# without prompting for or overwriting local DORIS_PASSWORD.
DORIS_DATABASE_UUID = UUID("6e85730b-3840-4744-8110-b701fb7ab1d1")
COLD_AI_DASHBOARD_UUID = UUID("526a60c3-b481-4846-908d-0abdc008ca2b")
COLD_AI_DASHBOARD_SLUG = "gavist5g-luu-luong-ket-qua-ai"
DEFAULT_DASHBOARD_BUNDLE = Path(
    os.getenv(
        "SUPERSET_COLD_DASHBOARD_ZIP",
        "/etc/superset-dashboards/gavist5g_cold_ai_dashboard.zip",
    )
)


def register_database(name, driver, host, port, database, username, password, fixed_uuid=None):
    from superset.models.core import Database

    uri = URL.create(
        drivername=driver,
        username=username,
        password=password,
        host=host,
        port=int(port),
        database=database,
    ).render_as_string(hide_password=False)
    model = db.session.query(Database).filter_by(database_name=name).one_or_none()
    if model is None and fixed_uuid is not None:
        model = db.session.query(Database).filter_by(uuid=fixed_uuid).one_or_none()
    if model is None:
        model = Database(database_name=name, sqlalchemy_uri=uri)
        if fixed_uuid is not None:
            model.uuid = fixed_uuid
    else:
        model.database_name = name
        model.sqlalchemy_uri = uri
        if fixed_uuid is not None and model.uuid != fixed_uuid:
            conflict = db.session.query(Database).filter_by(uuid=fixed_uuid).one_or_none()
            if conflict is None:
                model.uuid = fixed_uuid
    model.expose_in_sqllab = True
    model.allow_run_async = False
    db.session.add(model)
    return model


def import_default_cold_dashboard(admin_user, doris_db_name):
    from superset.commands.dashboard.importers.v1 import ImportDashboardsCommand
    from superset.commands.importers.v1.utils import get_contents_from_bundle
    from superset.models.dashboard import Dashboard

    if not DEFAULT_DASHBOARD_BUNDLE.is_file():
        print(f"Default dashboard bundle not found at {DEFAULT_DASHBOARD_BUNDLE}; skipping auto-import.")
        return

    existing = (
        db.session.query(Dashboard)
        .filter(
            or_(
                Dashboard.uuid == COLD_AI_DASHBOARD_UUID,
                Dashboard.slug == COLD_AI_DASHBOARD_SLUG,
            )
        )
        .first()
    )
    if existing is not None:
        print(f"Dashboard '{existing.dashboard_title}' already exists (id={existing.id}); skipping auto-import.")
        return

    with ZipFile(DEFAULT_DASHBOARD_BUNDLE) as bundle:
        contents = get_contents_from_bundle(bundle)

    if doris_db_name and doris_db_name != "gavist5g_warehouse":
        updated_contents = {}
        for path, text in contents.items():
            if path.startswith("datasets/"):
                text = text.replace("schema: gavist5g_warehouse", f"schema: {doris_db_name}")
            updated_contents[path] = text
        contents = updated_contents

    g.user = admin_user
    ImportDashboardsCommand(contents, overwrite=False).run()
    print(f"Auto-imported default COLD + AI dashboard from {DEFAULT_DASHBOARD_BUNDLE}.")


app = create_app()
with app.app_context():
    security_manager = app.appbuilder.sm
    username = os.getenv("SUPERSET_ADMIN_USERNAME", "admin")
    admin_user = security_manager.find_user(username=username)
    if admin_user is None:
        admin_role = security_manager.find_role("Admin")
        if admin_role is None:
            raise RuntimeError("Superset Admin role is not initialized")
        admin_user = security_manager.add_user(
            username=username,
            first_name=os.getenv("SUPERSET_ADMIN_FIRSTNAME", "Admin"),
            last_name=os.getenv("SUPERSET_ADMIN_LASTNAME", "User"),
            email=os.getenv("SUPERSET_ADMIN_EMAIL", "admin@example.com"),
            role=admin_role,
            password=os.environ["SUPERSET_ADMIN_PASSWORD"],
        )
        if not admin_user:
            raise RuntimeError(f"Could not create Superset admin user {username!r}")

    doris_db_name = os.getenv("DORIS_DB", "gavist5g_warehouse")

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
        doris_db_name,
        os.environ["DORIS_USER"],
        os.environ["DORIS_PASSWORD"],
        fixed_uuid=DORIS_DATABASE_UUID,
    )
    db.session.commit()

    import_default_cold_dashboard(admin_user, doris_db_name)
