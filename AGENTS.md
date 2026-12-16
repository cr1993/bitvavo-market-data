# Instrucciones de continuidad para asistentes
Antes de analizar el mercado, evaluar operaciones o proponer cambios, leer PROJECT_STATE.md, OPERATING_PROTOCOL.md y TRADING_STRATEGY.md, además de latest.json o latest.md. Consultar CHANGELOG.md para cambios.
Aplicar los límites exactos del proyecto privado. El repositorio es público; no escribir datos de cartera o información personal. TRADE_HISTORY.json es solo un esquema público, no prueba de ausencia de operaciones.
Si faltan datos o no se puede comprobar su actualidad, informar expresamente y no emitir una entrada ejecutable. No modificar la estrategia sin autorización. No confundir snapshot con cotización en tiempo real.

Para cada revisión obtener cotizaciones EUR de Bitvavo nuevas durante la solicitud y validar antigüedad según OPERATING_PROTOCOL.md v1.1. Si no es posible, indicar «datos actuales no verificables»; no presentar el snapshot horario como actualización ni pedir capturas rutinarias.

Procedimiento v1.2: ante cada revisión, actualizar live_request.json con identificador único y hora UTC actual; recuperar live_quotes.json y verificar request_id, trigger_sha, captura y timestamps individuales <=60 s. Leer la sección de implementación de OPERATING_PROTOCOL.md. No aceptar una respuesta previa o caducada. Para contexto técnico consultar latest.json y operational_latest.json.
