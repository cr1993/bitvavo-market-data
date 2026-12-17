# Estado del proyecto
Fecha de documentación: 2026-12-16.

- Repositorio público de datos de mercado de Bitvavo. Rama principal: main.
- Fuente operativa: latest.json o latest.md, generados por el colector periódico. No contienen una garantía de ejecución ni de tiempo real.
- Frecuencia esperada según la configuración acordada: horaria; comprobar la marca temporal real en cada consulta.
- Datos disponibles según el último resumen inspeccionado: cotizaciones EUR, volumen, velas cerradas e indicadores técnicos (EMA20/50, RSI, ATR, máximos/mínimos), bid/ask, spread y estado de integridad. La cobertura puede ser parcial.
- Último snapshot inspeccionado al documentar: 2026-12-16T01:19:21.317Z, estado partial, 417 pares, 32 seleccionados y 13 incidencias. Es un registro histórico, no una cotización actual.
- Procedimiento obligatorio: OPERATING_PROTOCOL.md. Reglas generales: TRADING_STRATEGY.md. Historial técnico: CHANGELOG.md.
- Estado de cartera, operaciones, saldos y límites exactos: mantener en contexto/registro privado autorizado. No consta aquí el estado de posiciones; no inferirlo.
- Las instrucciones permanentes del proyecto ChatGPT son necesarias para iniciar la lectura; un archivo del repositorio por sí solo no garantiza que un asistente lo consulte.
- No se ha modificado el colector, la frecuencia de recopilación ni el código de ejecución con esta actualización documental.

- Requisito nuevo: cotizaciones de Bitvavo obtenidas durante cada solicitud; snapshot horario solo para contexto. Estado de acceso bajo demanda: no verificado; la consulta REST desde la herramienta web no devolvió datos y el conector GitHub disponible no expone lanzamiento de workflows. No declarar resuelto el acceso en directo hasta probarlo. Ver OPERATING_PROTOCOL.md v1.1.

- Actualización v1.2: colector rápido independiente live_quotes.py y .github/workflows/live_quotes.yml, activado por commit en live_request.json. Devuelve live_quotes.json. Primera prueba real exitosa el 2026-12-16T02:10:14.435Z: 417 pares válidos, dos incidencias, lista completa. No se garantiza latencia de GitHub Actions; verificar coincidencia y antigüedad en cada consulta. El escaneo completo existente se activa mediante market_request.json y escribe operational_latest.json. La afirmación previa de que no había vía bajo demanda queda corregida: sí existe vía mediante commits, aunque no hay acción directa workflow_dispatch en el conector.

- Automatizaciones sincronizadas el 2026-12-16 con protocolo v1.2: vigilancia condicional cada 4 h e informe diario 08:00 Europe/Berlin; ambas activas tras verificación. Solo archivos activadores autorizados. No había registro visible de la revisión prevista a las 04:00. Próxima ejecución prevista a las 08:00; funcionamiento efectivo pendiente de comprobar mediante historial y resultados, sin garantía de puntualidad.

## 2026-12-17 — Proyecto suspendido a petición del usuario
- Se desactivaron las dos tareas de ChatGPT (vigilancia e informe diario).
- Se retiran los disparadores automáticos de GitHub Actions (horarios y push); los workflows quedan únicamente para ejecución manual explícita, sin borrar código ni históricos.
- Se suspende toda revisión y recomendación operativa automatizada, incluida la investigación prospectiva y el paper trading. No reactivar sin autorización del usuario.
- Sin acceso a la cuenta Bitvavo: no se modifican órdenes, posiciones ni fondos.
