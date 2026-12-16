# bitvavo-market-data
Automated Bitvavo market data collector and technical analysis.

## Continuidad operativa

Antes de analizar el mercado, consultar [PROJECT_STATE.md](PROJECT_STATE.md), [OPERATING_PROTOCOL.md](OPERATING_PROTOCOL.md) y [TRADING_STRATEGY.md](TRADING_STRATEGY.md). Datos: [latest.md](latest.md) y [latest.json](latest.json). Cambios: [CHANGELOG.md](CHANGELOG.md). Instrucciones para asistentes: [AGENTS.md](AGENTS.md).

El repositorio es público: [TRADE_HISTORY.json](TRADE_HISTORY.json) es exclusivamente un esquema sin datos reales de cartera. Los límites exactos y operaciones personales se mantienen en el ámbito privado autorizado. Los datos periódicos no son cotizaciones en tiempo real; verificar fecha, integridad y cobertura antes de analizarlos.

## Cotizaciones actuales bajo demanda

Actualizar [live_request.json](live_request.json) para iniciar el [workflow rápido](.github/workflows/live_quotes.yml). Leer [live_quotes.json](live_quotes.json) y verificar identidad de solicitud y antigüedad por el [protocolo](OPERATING_PROTOCOL.md). Para el análisis técnico completo, existe market_request.json y operational_latest.json. No utilizar cotizaciones caducadas.
