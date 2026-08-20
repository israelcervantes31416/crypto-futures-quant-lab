# Ubicación de datos de quant-lab

**Estado:** registro operativo
**Autoridad de política:** [`../core/LOCAL_DATA_AND_ARTIFACT_POLICY.md`](../core/LOCAL_DATA_AND_ARTIFACT_POLICY.md)
**Fecha:** 2026-08-09

## Resolución

La raíz global es `TRADING_DATA_ROOT`. En esta máquina quedó configurada a nivel
de usuario como `C:\Users\israe\Desktop\TradingData`.

| Contenido | Ruta bajo `TRADING_DATA_ROOT` |
|---|---|
| árbol legado indivisible | `External\crypto-futures-quant-lab-data` |
| datos/artefactos externalizados del repo | `External\crypto-futures-quant-lab-repository-local` |

Los overrides específicos históricos (`B29_DATA_ROOT`, `B30_DATA_ROOT`, etc.)
siguen teniendo precedencia cuando una herramienta los exige. La ruta externa
histórica `C:\Users\israe\TradingData\crypto-futures-quant-lab-data` es una
junction de compatibilidad; preserva scripts y punteros congelados sin duplicar
bytes. No existe junction para `repository-local`.

## Qué pertenece dónde

- Git: código, configs, schemas, documentación, manifests, checksums y evidencia
  pequeña intencionalmente versionada.
- `TRADING_DATA_ROOT`: descargas públicas, datos raw/curados reutilizables,
  derivados grandes y evidencia local del laboratorio legado.
- Nunca Git: secretos, `.env`, caches, entornos, checkpoints y datasets grandes.

La migración movió árboles completos, sin reserializar ni abrir splits sellados.
Los punteros absolutos congelados no fueron modificados.
