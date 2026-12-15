"""
Configuración de pytest para FastAPI Docencia
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.db import Base, get_db
from app.core.rate_limiting import limiter

# Importar los modelos para registrar todas las tablas en Base.metadata
from app.models import actividades as _actividades_model  # noqa: F401
from app.models import asistencia as _asistencia_model  # noqa: F401
from app.models import user as _user_model  # noqa: F401


# ===========================================
# TEST DATABASE
# ===========================================

SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# ===========================================
# FIXTURES
# ===========================================


@pytest.fixture(scope="function")
def db_session():
    """Crea una sesión de base de datos de prueba con tablas limpias."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_session):
    """Crea un cliente de prueba con base de datos en memoria."""
    from main import app

    # Evitar que el rate limiter afecte pruebas consecutivas
    limiter.reset()

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
