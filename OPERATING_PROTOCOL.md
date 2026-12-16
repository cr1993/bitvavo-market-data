# Protocolo operativo de continuidad
Versión 1.0 — 2026-12-16. Fuente: acuerdos del proyecto. No sustituye sus instrucciones privadas.

## Lectura obligatoria antes de cada análisis (incluidas conversaciones nuevas y tareas programadas)
1. Leer README.md, PROJECT_STATE.md, este protocolo y TRADING_STRATEGY.md desde la rama principal. Consultar CHANGELOG.md cuando haya cambios.
2. Recuperar latest.json o latest.md mediante el conector de GitHub. No buscar primero cotizaciones genéricas ni pedir capturas.
3. Verificar fecha UTC de generación, antigüedad respecto a la consulta, estado completo/parcial, cobertura, incidencias, datos por activo y cierre de velas. Mostrar fuente, hora Europe/Berlin y antigüedad. Las consultas son secuenciales: la marca global no garantiza que todos los datos sean simultáneos. Distinguir última transacción, bid/ask y precio de ejecución.
4. Si hay datos faltantes, descartar únicamente los pares afectados cuando sea posible. Si el conjunto es antiguo, incompleto para el análisis o incoherente, informar y no emitir una entrada operativa. Una recopilación periódica no es tiempo real. Como control de infraestructura, más de 90 minutos de antigüedad con frecuencia horaria esperada constituye una alerta de retraso, no un permiso para ejecutar dentro de ese intervalo.
5. Contrastar mercado, tendencia, liquidez, spread, costes y riesgo. Usar fuentes externas verificables para macroeconomía cuando proceda; no sustituir silenciosamente el precio de Bitvavo por agregadores.
6. Consultar el estado de posiciones, historial y límites en el contexto privado autorizado. Si no están verificados, declarar desconocidos; nunca asumir cartera vacía, pérdidas cero ni saldo disponible. No recomendar abrir una nueva posición si no puede verificarse el límite de posiciones simultáneas. No publicar datos de cartera en este repositorio público.
7. Si falta un dato indispensable, intentar recuperar primero la fuente documentada. Pedir al usuario solo lo imprescindible cuando no exista otra vía; no solicitar capturas de mercado rutinarias. Para ejecutar una orden, verificar precio y condiciones vigentes en la plataforma; el snapshot no es precio de ejecución.
8. Presentar conclusión comprar/esperar/vender, con fecha, fundamento, incertidumbre y limitaciones. Para una propuesta válida incluir entrada, tamaño, stop, objetivo, beneficio/pérdida netos estimados, costes e invalidación. No inventar valores. No ejecutar órdenes.
9. Registrar cambios técnicos no sensibles en CHANGELOG.md y decisiones privadas/operaciones en registro privado autorizado; no cambiar límites o estrategia sin autorización explícita.

## Fallo de continuidad
Si GitHub no está disponible, identificar el fallo, no simular una consulta y no presentar datos históricos como actuales. Si falta documentación privada, mantener los límites conocidos y abstenerse de una decisión operativa que requiera información ausente.
