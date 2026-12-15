"""
Tests unitarios del flujo de registro y recuperación de contraseña.

Verifican que:
- El origen del dominio del proyecto esté permitido por CORS (evita 400 en preflight).
- Los enlaces de los correos de registro y recuperación usen FRONTEND_URL.
- El registro y la recuperación/restablecimiento funcionen correctamente.
"""

import re

from app.core.rate_limiting import limiter
from app.database.config import FRONTEND_URL
from app.database.security import create_access_token, hash_password, verify_password
from app.models.user import UserModel
from app.routes import user as user_routes


PROJECT_DOMAIN = "https://hgtecpan.duckdns.org"


def _user_payload(**overrides):
    payload = {
        "nombre": "Usuario Prueba",
        "username": "usuario_prueba",
        "email": "usuario@example.com",
        "password": "Abcdef1$",
        "role": "estandar",
        "estado": "A",
        "servicio_id": None,
    }
    payload.update(overrides)
    return payload


def _patch_mail(monkeypatch):
    """Reemplaza FastMail para capturar los correos sin enviarlos por SMTP."""
    sent: list = []

    class FakeFastMail:
        def __init__(self, conf):
            self.conf = conf

        async def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(user_routes, "FastMail", FakeFastMail)
    return sent


def _create_user(db_session, **overrides):
    data = {
        "nombre": "Usuario Existente",
        "username": "existente",
        "email": "existente@example.com",
        "password": hash_password("OldPass1$"),
        "role": "estandar",
        "estado": "A",
        "servicio_id": None,
        "reset_token_version": 0,
    }
    data.update(overrides)
    user = UserModel(**data)
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


class TestFrontendDomainConfig:
    def test_frontend_url_is_project_domain(self):
        assert FRONTEND_URL == PROJECT_DOMAIN

    def test_cors_origins_include_project_domain(self):
        from main import CORS_ORIGINS

        assert PROJECT_DOMAIN in CORS_ORIGINS
        assert all(not origin.endswith("/") for origin in CORS_ORIGINS)

    def test_build_cors_origins_strips_paths_and_duplicates(self):
        from main import _build_cors_origins

        origins = _build_cors_origins(
            "https://hgtecpan.duckdns.org/cartelera/",
            "http://localhost:4200/, https://hgtecpan.duckdns.org/",
        )

        assert "https://hgtecpan.duckdns.org" in origins
        assert "http://localhost:4200" in origins
        assert origins.count("https://hgtecpan.duckdns.org") == 1
        assert all(not origin.endswith("/") for origin in origins)

    def test_cors_preflight_allows_project_domain(self, client):
        response = client.options(
            "/fad/user/registro",
            headers={
                "Origin": PROJECT_DOMAIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == PROJECT_DOMAIN

    def test_cors_preflight_allows_project_domain_for_recovery(self, client):
        response = client.options(
            "/fad/user/recuperar-contrasena",
            headers={
                "Origin": PROJECT_DOMAIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == PROJECT_DOMAIN

    def test_cors_preflight_rejects_unknown_origin(self, client):
        response = client.options(
            "/fad/user/registro",
            headers={
                "Origin": "https://origen-no-permitido.example",
                "Access-Control-Request-Method": "POST",
            },
        )

        assert response.status_code == 400


class TestRegistroUsuario:
    def test_registro_exitoso_retorna_201(self, client, monkeypatch):
        sent = _patch_mail(monkeypatch)

        response = client.post("/fad/user/registro", json=_user_payload())

        assert response.status_code == 201
        assert response.json()["usuario"]["email"] == "usuario@example.com"
        assert len(sent) == 1

    def test_correo_bienvenida_usa_dominio_del_proyecto(self, client, monkeypatch):
        sent = _patch_mail(monkeypatch)

        response = client.post("/fad/user/registro", json=_user_payload())

        assert response.status_code == 201
        body = sent[0].body
        assert f"{PROJECT_DOMAIN}/cartelera/eventos" in body
        assert "https://www.htecpan.com/cartelera/eventos" not in body

    def test_registro_duplicado_retorna_400(self, client, monkeypatch):
        _patch_mail(monkeypatch)
        payload = _user_payload()

        first = client.post("/fad/user/registro", json=payload)
        second = client.post("/fad/user/registro", json=payload)

        assert first.status_code == 201
        assert second.status_code == 400
        assert "ya está registrado" in second.json()["detail"]

    def test_registro_con_email_invalido_retorna_422(self, client):
        payload = _user_payload(email="correo-invalido")

        response = client.post("/fad/user/registro", json=payload)

        assert response.status_code == 422


class TestRecuperarContrasena:
    def test_correo_recuperacion_usa_dominio_del_proyecto(self, client, db_session, monkeypatch):
        _create_user(db_session)
        sent = _patch_mail(monkeypatch)

        response = client.post(
            "/fad/user/recuperar-contrasena",
            json={"email": "existente@example.com"},
        )

        assert response.status_code == 200
        assert len(sent) == 1
        body = sent[0].body
        assert f"{PROJECT_DOMAIN}/cartelera/restablecer?token=" in body
        assert "https://www.htecpan.com/cartelera/restablecer" not in body

    def test_email_inexistente_no_revela_informacion(self, client, monkeypatch):
        sent = _patch_mail(monkeypatch)

        response = client.post(
            "/fad/user/recuperar-contrasena",
            json={"email": "noexiste@example.com"},
        )

        assert response.status_code == 200
        assert "Si el correo existe" in response.json()["message"]
        assert sent == []

    def test_flujo_completo_recuperar_y_restablecer(self, client, db_session, monkeypatch):
        _create_user(db_session)
        sent = _patch_mail(monkeypatch)

        recovery = client.post(
            "/fad/user/recuperar-contrasena",
            json={"email": "existente@example.com"},
        )
        assert recovery.status_code == 200

        match = re.search(
            r'href="[^"]*/cartelera/restablecer\?token=([^"]+)"',
            sent[0].body,
        )
        assert match is not None
        token = match.group(1)

        reset = client.post(
            "/fad/user/restablecer-contrasena",
            json={
                "token": token,
                "new_password": "NewPass1$",
                "confirm_password": "NewPass1$",
            },
        )

        assert reset.status_code == 200
        db_session.expire_all()
        user = db_session.query(UserModel).filter(UserModel.username == "existente").first()
        assert verify_password("NewPass1$", user.password)

    def test_token_es_de_un_solo_uso(self, client, db_session, monkeypatch):
        _create_user(db_session)
        sent = _patch_mail(monkeypatch)

        client.post(
            "/fad/user/recuperar-contrasena",
            json={"email": "existente@example.com"},
        )
        token = re.search(
            r'href="[^"]*/cartelera/restablecer\?token=([^"]+)"',
            sent[0].body,
        ).group(1)
        body = {
            "token": token,
            "new_password": "NewPass1$",
            "confirm_password": "NewPass1$",
        }

        first = client.post("/fad/user/restablecer-contrasena", json=body)
        limiter.reset()
        second = client.post("/fad/user/restablecer-contrasena", json=body)

        assert first.status_code == 200
        assert second.status_code == 400
        assert "Token inválido o expirado" in second.json()["detail"]


class TestRestablecerContrasena:
    def test_contrasenas_no_coinciden_retorna_400(self, client):
        response = client.post(
            "/fad/user/restablecer-contrasena",
            json={
                "token": "cualquiera",
                "new_password": "NewPass1$",
                "confirm_password": "OtraPass1$",
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "Las contraseñas no coinciden"

    def test_contrasena_menor_a_8_caracteres_retorna_400(self, client):
        response = client.post(
            "/fad/user/restablecer-contrasena",
            json={
                "token": "cualquiera",
                "new_password": "Abc123$",
                "confirm_password": "Abc123$",
            },
        )

        assert response.status_code == 400
        assert "al menos 8 caracteres" in response.json()["detail"]

    def test_token_invalido_retorna_400(self, client):
        response = client.post(
            "/fad/user/restablecer-contrasena",
            json={
                "token": "token-invalido",
                "new_password": "NewPass1$",
                "confirm_password": "NewPass1$",
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "Token inválido o expirado"

    def test_token_con_proposito_incorrecto_retorna_400(self, client):
        token = create_access_token(data={"sub": "existente"}, purpose="otro")
        response = client.post(
            "/fad/user/restablecer-contrasena",
            json={
                "token": token,
                "new_password": "NewPass1$",
                "confirm_password": "NewPass1$",
            },
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "Token inválido"

    def test_restablecer_cambia_password_e_invalida_tokens_previos(
        self, client, db_session, monkeypatch
    ):
        user = _create_user(db_session)
        old_version = user.reset_token_version
        token = create_access_token(
            data={"sub": "existente", "ver": old_version + 1},
            purpose="password_reset",
        )
        user.reset_token_version = old_version + 1
        db_session.commit()

        response = client.post(
            "/fad/user/restablecer-contrasena",
            json={
                "token": token,
                "new_password": "NewPass1$",
                "confirm_password": "NewPass1$",
            },
        )

        assert response.status_code == 200
        db_session.expire_all()
        updated = db_session.query(UserModel).filter(UserModel.username == "existente").first()
        assert verify_password("NewPass1$", updated.password)
        assert updated.reset_token_version == old_version + 2
