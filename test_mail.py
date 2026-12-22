# test_mail.py  ← en la raíz del proyecto
import asyncio
import sys
from fastapi_mail import FastMail, MessageSchema, MessageType
from app.config.mail_config import conf

async def enviar_prueba():
    fm = FastMail(conf)
    destinatario = sys.argv[1] if len(sys.argv) > 1 else conf.MAIL_FROM

    message = MessageSchema(
        subject="Prueba exitosa - Hospital Tecpán",
        recipients=[destinatario],
        body="""
        <h2>¡El sistema de correos funciona perfectamente!</h2>
        <p>Este es un mensaje de prueba enviado desde tu backend FastAPI.</p>
        <p>Todo está listo para enviar correos de registro, recuperación de contraseña, etc.</p>
        <br>
        <p><strong>¡Ya puedes seguir con el resto del proyecto!</strong></p>
        """,
        subtype=MessageType.html
    )
    
    await fm.send_message(message)
    print("CORREO ENVIADO CON ÉXITO")

# Ejecutar
asyncio.run(enviar_prueba())