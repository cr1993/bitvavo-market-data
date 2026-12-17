# Historial de cambios técnicos
## 2026-12-16 — Continuidad operativa v1.0
- Se documentan el procedimiento de consulta obligatoria, estado técnico, reglas generales y un esquema de registro de operaciones sin datos privados.
- Motivo: evitar depender de la memoria conversacional y recurrir innecesariamente a capturas.
- Fuente principal de mercado: snapshots de Bitvavo en GitHub. Se exige verificar antigüedad, cobertura e integridad y separar snapshot de precio de ejecución.
- El repositorio es público: no almacenar saldos, operaciones reales, credenciales ni datos personales. Los parámetros financieros exactos permanecen en las instrucciones privadas.
- No se modifican los límites de riesgo, estrategia, colector, horarios ni órdenes.
- Pendiente: verificar por separado acceso a tareas programadas y establecer registro privado persistente; no considerar el esquema público como historial real.

## 2026-12-16 — Requisito de actualidad v1.1
- El usuario exige datos del momento de cada revisión. El snapshot horario deja de ser suficiente para cotizaciones operativas.
- Se añade control provisional de captura en la misma solicitud y antigüedad máxima de 60 s al validar; no se modifica estrategia ni riesgo.
- Acceso bajo demanda pendiente de implementación y prueba: REST web inaccesible y sin acción de lanzamiento de workflows en el conector actual. No se altera el colector ni se afirma acceso en directo.

## 2026-12-16 — Cotizaciones bajo demanda v1.2
- Se identifica el mecanismo preexistente market_request.json -> escaneo completo.
- Se añade live_quotes.py, live_request.json y workflow independiente para una consulta pública getTicker24h con bid/ask, timestamps y validación; no modifica el colector histórico.
- Prueba real: 417 pares válidos, dos inválidos, lista completa; captura 02:10:14.435 UTC. El resultado corresponde al primer commit de prueba. Latencia y repetibilidad sujetas a GitHub Actions; verificar cada solicitud y no usar datos caducados.
- Se documenta el control por request_id/trigger_sha y el límite de 60 segundos al consumir. Sin cambios en estrategia ni riesgos.

## 2026-12-16 — Sincronización de tareas programadas
- Se actualizaron y verificaron las instrucciones de las dos automatizaciones de revisión: vigilancia condicional cada 4 horas e informe diario a las 08:00 Europe/Berlin. Sin cambios de frecuencia ni límites de riesgo.
- Se autoriza en ambas exclusivamente la modificación de los archivos activadores live_request.json y, si corresponde, market_request.json. Verificar identidad y cotizaciones nuevas con antigüedad <=60 s al validar; no sustituir por snapshots históricos.
- Se refuerza el control de libro reciente (<=60 s para entradas) y la notificación de incidencias técnicas relevantes, sin alertas rutinarias de ausencia de oportunidad en vigilancia condicional.
- Tras actualizar, las dos tareas constaban activas y con próxima revisión prevista a las 08:00; la revisión previa de las 04:00 no tenía registro visible. La configuración guardada no demuestra ejecución ni entrega futura. Pendiente comprobar un resultado programado válido.

## 2026-12-17 — Proyecto suspendido a petición del usuario
- Se desactivaron las dos tareas de ChatGPT (vigilancia e informe diario).
- Se retiran los disparadores automáticos de GitHub Actions (horarios y push); los workflows quedan únicamente para ejecución manual explícita, sin borrar código ni históricos.
- Se suspende toda revisión y recomendación operativa automatizada, incluida la investigación prospectiva y el paper trading. No reactivar sin autorización del usuario.
- Sin acceso a la cuenta Bitvavo: no se modifican órdenes, posiciones ni fondos.
