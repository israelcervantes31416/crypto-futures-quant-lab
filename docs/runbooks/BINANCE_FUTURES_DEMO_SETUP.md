# Configuración local de Binance Futures Demo para B8

**Estado:** ACTIVE_CANONICAL
**Canónico para:** habilitar `DEMO_READONLY` y un único `DEMO_CANARY`
**Autoridad:** contrato B8 y mandato USER de credenciales Demo 2026-07-22
**Última revisión:** 2026-07-22
**Sustituye:** ninguna guía Demo previa
**No contiene:** credenciales, mainnet trading, dinero real ni autorización de canary

## Frontera de seguridad

B8 acepta exclusivamente una API key creada en Binance Futures Demo/Testnet.
El adaptador tiene fijados `https://demo-fapi.binance.com` y
`wss://demo-fstream.binance.com`; no admite override ni fallback. Nunca use una
key mainnet y nunca pegue valores en chat, tickets, logs o archivos bajo
OneDrive.

## Preparar el archivo fuera del repositorio

En PowerShell, desde la raíz del repositorio:

```powershell
$demoSecretDir = 'C:\Users\israe\TradingSecrets\crypto-futures-quant-lab'
New-Item -ItemType Directory -Path $demoSecretDir -Force
Copy-Item -LiteralPath '.\secrets\binance-demo.env.example' -Destination "$demoSecretDir\binance-demo.env"
notepad "$demoSecretDir\binance-demo.env"
```

Complete localmente solo estas dos variables:

```text
BINANCE_DEMO_API_KEY=<DEMO solamente>
BINANCE_DEMO_API_SECRET=<DEMO solamente>
```

Los nombres ambiguos `BINANCE_API_KEY` y `BINANCE_API_SECRET` son rechazados.
El archivo real no debe copiarse, versionarse ni moverse a OneDrive.

## Fase readonly obligatoria

```powershell
python -m b8realtime.cli --mode demo-readonly --run-id b8-demo-readonly-local
```

Debe validar reloj, cuenta, position mode, posiciones, órdenes, user data
stream, keepalive y reconciliación sin enviar ninguna orden. Si falla, no arme
el canary.

## Canary deliberado, una sola vez

Antes de ejecutarlo, confirme manualmente que la cuenta es Demo, está en modo
one-way y no tiene posiciones u órdenes. La cantidad mínima calculada desde
`exchangeInfo` debe quedar bajo el hard cap de 25 USDT Demo; si no cabe, B8 se
detiene y el cap no se eleva.

```powershell
$env:DEMO_ORDER_CONFIRMATION = 'TESTNET_ONLY_NO_REAL_MONEY'
python -m b8realtime.cli --mode demo-canary --arm-demo-canary --run-id b8-demo-canary-local
Remove-Item Env:DEMO_ORDER_CONFIRMATION
```

El flujo permitido es exactamente una apertura MARKET mínima en BTCUSDT y un
cierre `reduceOnly`. Termina con posición cero, cero open orders y
reconciliación PASS, o queda `HALTED`. No repita el canary para mejorar un
resultado.

## Respuesta cuando faltan credenciales

La CLI devuelve `B8_DEMO_READY_FOR_DEMO_CREDENTIALS` y no crea una corrida
autenticada. Esa respuesta significa implementación lista, no Demo completado.
