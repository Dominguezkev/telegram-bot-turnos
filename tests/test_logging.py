# tests/test_logging.py
"""Tests de logging: eventos importantes y protección del token.

Requieren pytest por ``caplog`` y ``tmp_path``:

    pytest tests/test_logging.py
"""
import asyncio
import logging
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import bot
import textos
from logger_config import configurar_logging
from telegram.ext import ConversationHandler


class MensajeFalso:
    def __init__(self, texto=None):
        self.text = texto
        self.textos = []

    async def reply_text(self, texto, reply_markup=None):
        self.textos.append((texto, reply_markup))


def update_de(user_id, nombre="Ana"):
    mensaje = MensajeFalso()
    return SimpleNamespace(
        message=mensaje,
        effective_message=mensaje,
        effective_chat=SimpleNamespace(id=user_id),
        effective_user=SimpleNamespace(
            id=user_id, full_name=nombre, username=None
        ),
    ), mensaje


def test_intento_no_autorizado_deja_warning(caplog):
    update, mensaje = update_de(123, nombre="Intruso")

    with patch.object(bot, "OWNER_ID", 999), caplog.at_level(
        logging.WARNING, logger=bot.logger.name
    ):
        asyncio.run(bot.ver_turnos(update, None))

    assert mensaje.textos[0][0] == textos.SOLO_DUENO
    assert any(
        "Intento no autorizado" in registro.getMessage()
        and "user_id=123" in registro.getMessage()
        for registro in caplog.records
    )


def test_turno_guardado_deja_info(caplog):
    context = SimpleNamespace(user_data={"nombre": "Ana", "servicio": "Corte"})
    update, _ = update_de(123)
    fecha = datetime(2026, 12, 1, 15, 0)

    with patch.object(
        bot, "validar_fecha", return_value=(fecha, None)
    ), patch.object(bot, "guardar_turno", return_value=True), patch.object(
        bot, "avisar_dueno", AsyncMock()
    ), caplog.at_level(logging.INFO, logger=bot.logger.name):
        estado = asyncio.run(bot.confirmar(update, context))

    assert estado == ConversationHandler.END
    assert any(
        "Turno guardado: chat_id=123 fecha=2026-12-01 15:00"
        == registro.getMessage()
        for registro in caplog.records
    )


def test_turno_cancelado_deja_info(caplog):
    query = SimpleNamespace(
        data="cancelar_7",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
    )
    update = SimpleNamespace(
        callback_query=query,
        effective_chat=SimpleNamespace(id=123),
        effective_user=SimpleNamespace(id=123, full_name="Ana", username=None),
    )

    with patch.object(
        bot, "turno_de", return_value=("Ana", "Corte", "2026-12-01 15:00")
    ), patch.object(bot, "cancelar_turno", return_value=True), patch.object(
        bot, "avisar_dueno", AsyncMock()
    ), caplog.at_level(logging.INFO, logger=bot.logger.name):
        asyncio.run(bot.cancelar_guardado(update, None))

    assert any(
        "Turno cancelado: id=7 chat_id=123" == registro.getMessage()
        for registro in caplog.records
    )


def test_el_filtro_oculta_el_token_en_el_archivo(tmp_path):
    ruta = tmp_path / "bot.log"
    configurar_logging(ruta)

    logging.getLogger("prueba").warning(
        "POST https://api.telegram.org/bot123456789:AAHsecretoFalso123/getUpdates"
    )
    for handler in logging.getLogger().handlers:
        handler.flush()

    contenido = ruta.read_text(encoding="utf-8")
    assert "AAHsecretoFalso123" not in contenido
    assert "<token oculto>" in contenido


def test_httpx_no_registra_las_urls_con_token(tmp_path):
    configurar_logging(tmp_path / "bot.log")
    httpx = logging.getLogger("httpx")

    assert httpx.level >= logging.WARNING
    assert not httpx.isEnabledFor(logging.INFO)
