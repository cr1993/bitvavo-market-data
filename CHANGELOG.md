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
