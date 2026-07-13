# Solicitudes de adquisición legal

**Versión:** investigación v1.2  
**Fecha:** 2026-07-12  
**Regla:** no se intentó eludir paywalls. El usuario puede aportar una copia adquirida legalmente en `bibliografia/user_provided/`.

**Resueltas en v1.1 (ya no requieren acción del usuario):**

- **Hansen, SPA (2005):** manuscrito aceptado descargado del repositorio institucional de UNC-Chapel Hill (`https://cdr.lib.unc.edu/downloads/zp38wf793`); la versión editorial sigue siendo opcional para verificar paginación.
- **Cederburg et al. (2020):** versión editorial (JFE 138(1):95–117) descargada de la página del coautor Yan en Lehigh (`https://www.lehigh.edu/~xuy219/research/COWY.pdf`).
- **Ledoit y Wolf (2004):** copia de autor localizada y verificada en el servidor de la Universidad de Zúrich (`https://www.econ.uzh.ch/dam/jcr:ffffffff-961c-1dd9-ffff-ffffb4762fbf/honey.pdf`); la descarga automatizada agotó el tiempo de espera — basta descargarla manualmente desde el navegador (P2, no urgente).

**Resueltas el 2026-07-13:**

- **Liu y Tsyvinski, *Risks and Returns of Cryptocurrency*:** NBER WP 24877 descargado desde NBER, SHA-256 y nota manual registrados.
- **Liu, Tsyvinski y Wu, *Common Risk Factors in Cryptocurrency*:** working paper descargado desde Yale Economics, SHA-256 y nota manual registrados.

## P0 - bloqueantes metodológicos

### Tsay - *Analysis of Financial Time Series*, 3rd ed.

- **Referencia verificada:** Ruey S. Tsay (2010), Wiley. Print ISBN `978-0-470-41435-4`; online ISBN `978-0-470-64456-0`; DOI `10.1002/9780470644560`.
- **Secciones necesarias:** caps. 1-3; cap. 11 solo si se evalúan modelos de estado.
- **Razón:** convenciones de retornos, dependencia, heterocedasticidad y diagnóstico de series financieras.
- **Acceso legal:** biblioteca, préstamo institucional, compra Wiley o copia proporcionada por el usuario. Bastan los capítulos indicados.

### López de Prado - *Advances in Financial Machine Learning*

- **Referencia verificada:** Marcos López de Prado (2018), Wiley. Hardcover ISBN `978-1-119-48208-6`; e-book ISBN `978-1-119-48210-9`.
- **Secciones necesarias:** caps. 7, 11, 12 y 14; comprobar la edición del ejemplar.
- **Razón:** purging/embargo, peligros del backtesting, validación por combinaciones y estadísticos de backtest.
- **Acceso legal:** biblioteca, compra Wiley o copia proporcionada por el usuario. No se requiere el libro completo.

### Politis y Romano - “The Stationary Bootstrap”

- **Referencia verificada:** *Journal of the American Statistical Association* 89(428), 1303-1313 (1994). DOI `10.1080/01621459.1994.10476870`.
- **Razón:** definición exacta, supuestos de dependencia débil y alcance de la inferencia por bloques.
- **Fallo de entorno:** el PDF del publisher respondió HTTP 403; no se buscó un mirror.
- **Intentos v1.1 (Claude Code):** la página de publicaciones de D. Politis en UCSD (`mathweb.ucsd.edu/~politis/DPpublication.html`) lista el artículo **sin** enlace a PDF; la página de publicaciones de J. Romano (`statweb.stanford.edu`) no resuelve (DNS); Taylor & Francis mantiene el paywall. No existe copia abierta legalmente defendible.
- **Complemento legal descargado (no sustituto):** Politis (2003), *The Impact of Bootstrap Methods on Time Series Analysis*, *Statistical Science* 18(2), 219–230 — copia del autor en UCSD; abierto también en Project Euclid.
- **Acceso legal:** biblioteca/ASA-Taylor & Francis o copia del usuario. Se necesita el artículo completo (11 pp.). **Sigue siendo el único P0 de artículo sin texto.**

## P1 - importantes para la decisión o validación

### White - “A Reality Check for Data Snooping”

- **Referencia verificada:** *Econometrica* 68(5), 1097-1126 (2000). DOI `10.1111/1468-0262.00152`.
- **Secciones necesarias:** estadístico, bootstrap bajo la nula y limitaciones/potencia.
- **Razón:** corrección de búsqueda sobre múltiples reglas frente a benchmark.
- **Intentos v1.1 (Claude Code):** sin copia abierta defendible; el autor falleció en 2012 y solo existen mirrors personales de terceros (rechazados por política).
- **Acceso legal:** Wiley/Econometric Society, JSTOR, biblioteca o copia del usuario.

### Roll - “A Simple Implicit Measure of the Effective Bid-Ask Spread in an Efficient Market”

- **Referencia verificada:** *The Journal of Finance* 39(4), 1127-1139 (1984). DOI `10.1111/j.1540-6261.1984.tb03897.x`.
- **Fallo de entorno:** el publisher lo marca “Free Access”, pero la descarga automatizada respondió HTTP 403 (v1) y HTTP 402 (v1.1).
- **Razón:** fundamentos y supuestos de medición de spread efectivo.
- **Acceso legal:** descarga manual Wiley/AFA desde navegador (probablemente gratuita) o biblioteca.

### Engle y Granger - “Co-Integration and Error Correction: Representation, Estimation, and Testing”

- **Referencia verificada:** *Econometrica* 55(2), 251-276 (1987). DOI `10.2307/1913236`.
- **Razón:** fuente primaria si pairs trading/cointegración continúa como candidata.
- **Intentos v1.1 (Claude Code):** sin copia abierta legalmente defendible; el artículo de 1987 vive en JSTOR/Econometric Society bajo acceso restringido.
- **Acceso legal:** Econometric Society/JSTOR, biblioteca o copia del usuario. Nota: solo es necesario si el usuario ratifica pairs/cointegración en O-06.

## Cripto/derivados (v1.2)

### Descargas manuales gratuitas (SSRN/ACM/IOSCO bloquean clientes automatizados; el usuario puede bajarlas del navegador en ~2 min c/u y depositarlas en `user_provided/inbox/`)

| Fuente | URL oficial | Prioridad |
|---|---|---|
| Makarov y Schoar (2020), preprint | `https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3171204` | P1 |
| Liu y Tsyvinski (2021), preprint | `https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3226952` | P1 |
| Liu, Tsyvinski y Wu (2022), preprint | `https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3379131` | P1 |
| Soska et al. (2021), WWW '21 (open access ACM) | `https://dl.acm.org/doi/10.1145/3442381.3450059` | P1 |
| Baur y Dimpfl (2019), preprint | SSRN 3171464 | P2 |
| Alexander y Heck (2020), preprint | SSRN 3583843 | P2 |
| Aleti y Mizrach (2021), preprint | SSRN 3459111 | P2 |
| Borri (2019), preprint | SSRN 3162038 | P2 |
| Baur et al. (2019, time-of-day), preprint | SSRN 3088472 | P2 |
| Caporale y Plastun (2019), preprint | SSRN 3082117 | P2 |
| IOSCO (2023) FR/11/23 e IOSCO (2025) FR/13/25 | `iosco.org/library/pubdocs/pdf/IOSCOPD747.pdf` y `.../IOSCOPD801.pdf` | P2 |

### Restringidas (sin versión abierta localizada)

- **Alexander, Choi, Park y Sohn (2020)**, *BitMEX Bitcoin Derivatives…*, JFM 40(1):23–43, DOI `10.1002/fut.22050` — P1 si el análisis de price discovery se vuelve bloqueante; Wiley/biblioteca.
- **Gkillas y Katsiampa (2018)**, EVT en cripto, *Economics Letters* 164:109–111, DOI `10.1016/j.econlet.2018.01.020` — P2; Elsevier/biblioteca.
- **Katsiampa (2017)**, GARCH para Bitcoin, *Economics Letters* 158:3–6, DOI `10.1016/j.econlet.2017.06.023` — P2; Elsevier/biblioteca.

## P2 - consulta selectiva

### Hamilton - *Time Series Analysis*

- **Referencia verificada:** James D. Hamilton (1994), Princeton University Press, 820 pp. ISBN `978-0-691-04289-3`.
- **Secciones:** raíces unitarias, cambio de régimen, modelos de estado; solo si la especificación lo exige.
- **Acceso legal:** biblioteca, compra o capítulos aportados por el usuario.

### Brockwell y Davis - *Introduction to Time Series and Forecasting*, 3rd ed.

- **Referencia verificada:** Peter J. Brockwell y Richard A. Davis (2016), Springer. DOI/e-book ISBN `10.1007/978-3-319-29854-2`; hardcover ISBN `978-3-319-29852-8`.
- **Secciones:** procesos estacionarios, ARMA, series financieras y forecasting; material alternativo a Tsay/Hamilton.
- **Acceso legal:** SpringerLink, biblioteca o compra. No es necesario si Tsay y Hyndman cubren el alcance.

### Ledoit y Wolf - “Honey, I Shrunk the Sample Covariance Matrix”

- **Referencia verificada:** *The Journal of Portfolio Management* 30(4), 110-119 (2004). DOI `10.3905/jpm.2004.110`; working paper SSRN `433840`.
- **Razón:** extensión de cartera multiactivo, no necesaria para la fase inicial.
- **Intentos v1.1 (Claude Code):** copia de autor verificada en el servidor de la Universidad de Zúrich (`https://www.econ.uzh.ch/dam/jcr:ffffffff-961c-1dd9-ffff-ffffb4762fbf/honey.pdf`); la descarga automatizada agotó el tiempo de espera. Descarga manual trivial.
- **Acceso legal:** URL de UZH anterior (recomendada), SSRN autorizado, publisher, biblioteca o copia del usuario.

### Almgren y Chriss - “Optimal Execution of Portfolio Transactions”

- **Referencia verificada:** Robert Almgren y Neil Chriss (2001), *Journal of Risk* 3(2), 5-39. DOI `10.21314/JOR.2001.041`.
- **Secciones:** modelo de impacto temporal/permanente, costo esperado, varianza y frontera eficiente; solo después de elegir mercado y escala.
- **Razón:** marco mínimo para impacto, capacidad y trade-off costo-riesgo; no se usa para prescribir ejecución todavía.
- **Acceso legal:** Journal of Risk/Risk.net, biblioteca o copia proporcionada por el usuario.
