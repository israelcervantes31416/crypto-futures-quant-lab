# Carta del proyecto

**Estado:** ACTIVE_CANONICAL
**Canónico para:** propósito, alcance, autoridad y criterios de éxito del proyecto
**Autoridad:** D-01, D-02, D-03, D-04, D-14, D-15 y D-17…D-19
**Última revisión:** 2026-07-14
**Sustituye:** `01_EXECUTIVE_SUMMARY.md` en su función de definición estable; secciones estables de `README.md`
**No contiene:** estado operativo detallado, decisiones abiertas, parámetros científicos ni instrucciones de implementación

## Objetivo y definición de éxito

El proyecto investiga un laboratorio profesional y reproducible de futuros de criptomonedas en Python. Su valor demostrable es la calidad del método: datos trazables, inferencia honesta, simulación auditable, control de riesgo y comunicación explícita de incertidumbre. No promete rentabilidad ni presume alpha.

Éxito significa que un tercero puede reconstruir qué se decidió, qué información estaba disponible, qué ensayos se ejecutaron y por qué una conclusión positiva, negativa o inconclusa es defendible. Una hipótesis rechazada con rigor es un resultado válido.

## Alcance

- [DECISIÓN] Investigación LONG/SHORT/FLAT sobre derivados/futuros cripto; el MVP usa perpetuo lineal USDT con margen aislado conceptual (D-15/D-20).
- [DECISIÓN] Binance queda condicionado a revalidación humana de elegibilidad para México y OKX es fallback automático; fuentes oficiales gratuitas son primarias (D-17/D-21).
- [DECISIÓN] Frecuencia primaria 4h y control daily; scalping y 1h/15m/5m quedan fuera del MVP (D-22).
- [DECISIÓN] El trabajo progresa por gates G0–G10. Ningún cierre o artefacto autoriza el siguiente gate salvo el acto humano exigido por el roadmap.

## Exclusiones actuales

El proyecto MUST NOT usar dinero real, conectar rutas de trading, emitir órdenes, operar testnet antes de G7, entrenar modelos, descargar mercado antes de G3 ni ejecutar backtests antes de G4. G9/G10 requieren un mandato humano nuevo y una revisión de seguridad independiente.

## Restricciones

- Jurisdicción declarada: México; la situación del venue MUST revalidarse con fuente oficial fechada antes de G7 y G9 (D-17).
- Presupuesto operativo: máximo 1,000 MXN/mes; libros quedan fuera de ese límite y todo gasto requiere aprobación (D-18).
- Dedicación de referencia: aproximadamente 40 h/semana; es capacidad, no compromiso de calendario (D-19).
- Material privado, libros y capturas MUST permanecer fuera de Git salvo las dos fuentes históricas expresamente permitidas.

## Principios de reproducibilidad

Datos, configuraciones y artefactos MUST tener versión, linaje y checksum; el reloj de información MUST ser explícito; todos los ensayos MUST registrarse; los resultados MUST reportarse brutos y netos; los fallos y resultados negativos MUST conservarse. Hechos, decisiones, inferencias, supuestos, limitaciones y pendientes MUST distinguirse.

## Autoridad humana

Solo el usuario ratifica O-xx, modifica una decisión ratificada mediante ADR, autoriza el test bloqueado, congela una preinscripción o habilita un gate. Los agentes preparan evidencia, contratos, pruebas y diagnósticos; nunca sustituyen ese acto.

## Límites de producción

Testnet, shadow y producción son evidencias diferentes. Testnet no demuestra fills económicos; shadow no autoriza órdenes; un backtest no prueba desempeño futuro. Producción permanece fuera del alcance hasta G9/G10.
