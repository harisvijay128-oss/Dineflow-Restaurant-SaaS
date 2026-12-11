import pytest

from app import create_app
from app.extensions import db as _db
from app.services.auth_service import ensure_roles


@pytest.fixture()
def app():
    app = create_app("testing")
    with app.app_context():
        _db.create_all()
        ensure_roles()
        yield app
        _db.session.remove()
        _db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()
