"""B22 — registro de features causales.

Cada feature declara qué es, de dónde sale, cuánto warmup necesita y quién la
consume. La regla es simple y se aplica sin excepciones: **una feature calculada
en la barra t sólo puede usar información cerrada en t o antes**. Todo se calcula
sobre matrices (barras × símbolos) y se desplaza una barra cuando corresponde,
porque el bot decide en el cierre confirmado y actúa después.

Una feature sin consumidor se elimina. No es limpieza estética: cada feature
extra es un grado de libertad más y por tanto una oportunidad más de ajustar
ruido, así que la que no la usa nadie sólo aporta riesgo.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BARS_PER_DAY = 96
BARS_PER_HOUR = 4


@dataclass(frozen=True)
class FeatureSpec:
    """Contrato de una feature: sin esto no entra al panel."""

    name: str
    definition: str
    source: str
    warmup_bars: int
    consumers: tuple[str, ...]
    causal_note: str

    def payload(self) -> dict:
        return {
            "name": self.name,
            "definition": self.definition,
            "source": self.source,
            "warmup_bars": self.warmup_bars,
            "consumers": list(self.consumers),
            "causal_note": self.causal_note,
        }


def _rolling_std(values: np.ndarray, window: int) -> np.ndarray:
    """Desviación típica móvil causal, sin mirar la barra futura."""
    out = np.full_like(values, np.nan, dtype=np.float64)
    if values.shape[0] < window:
        return out
    filled = np.nan_to_num(values, nan=0.0)
    valid = np.isfinite(values).astype(np.float64)
    cumulative = np.cumsum(filled, axis=0)
    cumulative_squares = np.cumsum(filled * filled, axis=0)
    counts = np.cumsum(valid, axis=0)
    total = cumulative[window - 1:] - np.vstack(
        [np.zeros((1, values.shape[1])), cumulative[:-window]])
    squares = cumulative_squares[window - 1:] - np.vstack(
        [np.zeros((1, values.shape[1])), cumulative_squares[:-window]])
    n = counts[window - 1:] - np.vstack(
        [np.zeros((1, values.shape[1])), counts[:-window]])
    with np.errstate(invalid="ignore", divide="ignore"):
        safe = np.maximum(n, 1.0)
        mean = total / safe
        variance = np.maximum(squares / safe - mean * mean, 0.0)
    # Una desviacion tipica necesita al menos dos observaciones reales; con
    # menos no hay dispersion que medir, hay ausencia de datos.
    out[window - 1:] = np.where(n >= 2, np.sqrt(variance), np.nan)
    return out


def _rolling_mean(values: np.ndarray, window: int) -> np.ndarray:
    out = np.full_like(values, np.nan, dtype=np.float64)
    if values.shape[0] < window:
        return out
    filled = np.nan_to_num(values, nan=0.0)
    valid = np.isfinite(values).astype(np.float64)
    cumulative = np.cumsum(filled, axis=0)
    counts = np.cumsum(valid, axis=0)
    total = cumulative[window - 1:] - np.vstack(
        [np.zeros((1, values.shape[1])), cumulative[:-window]])
    n = counts[window - 1:] - np.vstack(
        [np.zeros((1, values.shape[1])), counts[:-window]])
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = total / n
    out[window - 1:] = np.where(n > 0, mean, np.nan)
    return out


def _rolling_extreme(values: np.ndarray, window: int, *,
                     maximum: bool) -> np.ndarray:
    """Máximo o mínimo móvil de las ``window`` barras ANTERIORES a t.

    Excluye la barra actual a propósito: un breakout se define contra el rango
    previo, y compararlo contra un máximo que ya incluye el propio cierre es la
    manera más silenciosa de garantizar que la condición se cumpla.
    """
    bars, columns = values.shape
    out = np.full((bars, columns), np.nan)
    if bars <= window:
        return out
    strided = np.lib.stride_tricks.sliding_window_view(
        values, window_shape=window, axis=0)
    reduced = (
        np.nanmax(strided, axis=-1) if maximum else np.nanmin(strided, axis=-1))
    out[window:] = reduced[:-1]
    return out


def log_returns(close: np.ndarray) -> np.ndarray:
    """Retornos logarítmicos barra a barra; la primera fila es NaN."""
    out = np.full_like(close, np.nan, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        out[1:] = np.log(np.maximum(close[1:], 1e-12)
                         / np.maximum(close[:-1], 1e-12))
    return np.where(np.isfinite(out), out, np.nan)


def build_features(panel) -> tuple[dict, tuple[FeatureSpec, ...]]:
    """Construye el panel de features causales y su registro.

    Devuelve ``(features, registro)``. Todas las matrices comparten la forma
    (barras × símbolos) del panel y están alineadas de modo que la fila ``t``
    contenga sólo información cerrada en ``t``.
    """
    close = panel.field("close")
    high = panel.field("high")
    low = panel.field("low")
    volume = panel.field("quote")
    count = panel.field("count")
    taker_buy = panel.field("taker_buy_quote")
    funding = panel.field("funding_applied")
    mark = panel.field("mark_close")
    index = panel.field("index_close")
    premium = panel.field("premium_close")
    adv = panel.field("adv_usd")

    returns = log_returns(close)
    features: dict[str, np.ndarray] = {}
    registry: list[FeatureSpec] = []

    def register(name, matrix, *, definition, source, warmup, consumers, note):
        features[name] = matrix
        registry.append(FeatureSpec(
            name=name, definition=definition, source=source,
            warmup_bars=int(warmup), consumers=tuple(consumers),
            causal_note=note))

    # --- retornos multi-horizonte -------------------------------------------
    for hours in (1, 4, 12, 24):
        window = hours * BARS_PER_HOUR
        matrix = np.full_like(close, np.nan)
        matrix[window:] = (
            close[window:] / np.maximum(close[:-window], 1e-12) - 1.0)
        register(
            f"return_{hours}h", matrix,
            definition=f"retorno simple de las ultimas {hours} horas",
            source="close", warmup=window,
            consumers=("momentum", "reversion", "forecast"),
            note="usa solo cierres hasta t inclusive")

    # --- volatilidad realizada y su dinamica --------------------------------
    rv24 = _rolling_std(returns, BARS_PER_DAY)
    register(
        "realised_vol_24h", rv24,
        definition="desviacion tipica de los retornos de 15m de 24 horas",
        source="close", warmup=BARS_PER_DAY + 1,
        consumers=("regime", "sizing", "forecast", "breakout"),
        note="ventana cerrada en t")
    rv_long = _rolling_mean(rv24, 30 * BARS_PER_DAY)
    register(
        "realised_vol_30d_mean", rv_long,
        definition="media de 30 dias de la volatilidad realizada de 24h",
        source="realised_vol_24h", warmup=31 * BARS_PER_DAY,
        consumers=("regime", "breakout", "forecast"),
        note="requiere el warmup de un mes que el panel reserva")
    with np.errstate(invalid="ignore", divide="ignore"):
        compression = rv24 / np.maximum(rv_long, 1e-12)
    register(
        "vol_compression_ratio", compression,
        definition="vol de 24h dividida por su media de 30 dias",
        source="derivada", warmup=31 * BARS_PER_DAY,
        consumers=("breakout", "regime", "forecast"),
        note="cociente de dos ventanas cerradas en t")
    vol_of_vol = _rolling_std(rv24, 7 * BARS_PER_DAY)
    register(
        "vol_of_vol_7d", vol_of_vol,
        definition="desviacion tipica de la vol de 24h en 7 dias",
        source="realised_vol_24h", warmup=38 * BARS_PER_DAY,
        consumers=("regime", "uncertainty"),
        note="ventana cerrada en t")

    # --- posicion en el rango previo ----------------------------------------
    prior_high = _rolling_extreme(high, BARS_PER_DAY, maximum=True)
    prior_low = _rolling_extreme(low, BARS_PER_DAY, maximum=False)
    with np.errstate(invalid="ignore", divide="ignore"):
        breakout_up = (close / np.maximum(prior_high, 1e-12) - 1.0) / np.maximum(rv24, 1e-9)
        breakout_down = (np.maximum(prior_low, 1e-12) / np.maximum(close, 1e-12) - 1.0) / np.maximum(rv24, 1e-9)
    register(
        "breakout_up_z", breakout_up,
        definition="exceso del cierre sobre el maximo de 24h previo, en vol",
        source="high/close", warmup=BARS_PER_DAY * 2,
        consumers=("breakout", "forecast"),
        note="el maximo EXCLUYE la barra actual")
    register(
        "breakout_down_z", breakout_down,
        definition="defecto del cierre bajo el minimo de 24h previo, en vol",
        source="low/close", warmup=BARS_PER_DAY * 2,
        consumers=("breakout", "forecast"),
        note="el minimo EXCLUYE la barra actual")

    # --- flujo agregado ------------------------------------------------------
    with np.errstate(invalid="ignore", divide="ignore"):
        buy_ratio = taker_buy / np.maximum(volume, 1e-9)
    imbalance = 2.0 * buy_ratio - 1.0
    register(
        "flow_imbalance_15m", imbalance,
        definition="fraccion compradora agresiva reescalada a [-1, 1]",
        source="taker_buy_quote/quote", warmup=1,
        consumers=("flow", "forecast"),
        note="agregado de la propia barra cerrada, sin libro de ordenes")
    for hours in (1, 4, 24):
        window = hours * BARS_PER_HOUR
        register(
            f"flow_imbalance_{hours}h", _rolling_mean(imbalance, window),
            definition=f"desequilibrio de flujo medio de {hours} horas",
            source="flow_imbalance_15m", warmup=window,
            consumers=("flow", "forecast"),
            note="ventana cerrada en t")
    volume_mean = _rolling_mean(volume, 7 * BARS_PER_DAY)
    with np.errstate(invalid="ignore", divide="ignore"):
        volume_surprise = np.log(
            np.maximum(volume, 1.0) / np.maximum(volume_mean, 1.0))
    register(
        "volume_surprise", volume_surprise,
        definition="log del volumen frente a su media de 7 dias",
        source="quote", warmup=7 * BARS_PER_DAY,
        consumers=("breakout", "flow", "forecast"),
        note="ventana cerrada en t")

    # --- carry: funding y basis ---------------------------------------------
    funding_24h = _rolling_mean(funding, BARS_PER_DAY)
    register(
        "funding_rate_applied", funding,
        definition="tasa de funding aplicada en la barra",
        source="funding_applied", warmup=1,
        consumers=("carry", "costs", "forecast"),
        note="dato del exchange en la propia barra")
    register(
        "funding_mean_24h", funding_24h,
        definition="funding medio de 24 horas",
        source="funding_applied", warmup=BARS_PER_DAY,
        consumers=("carry", "forecast"),
        note="ventana cerrada en t")
    with np.errstate(invalid="ignore", divide="ignore"):
        basis = (mark - index) / np.maximum(index, 1e-9)
    register(
        "basis_mark_index", basis,
        definition="prima del mark sobre el index, en fraccion",
        source="mark_close/index_close", warmup=1,
        consumers=("carry", "forecast"),
        note="ambos son cierres de la propia barra")
    register(
        "premium_close", premium,
        definition="premium index publicado por el exchange",
        source="premium_close", warmup=1,
        consumers=("carry", "forecast"),
        note="dato de la propia barra")

    # --- liquidez ------------------------------------------------------------
    with np.errstate(invalid="ignore", divide="ignore"):
        liquidity = np.log(np.maximum(adv, 1.0))
    register(
        "log_adv_usd", liquidity,
        definition="log del volumen medio diario en dolares",
        source="adv_usd", warmup=1,
        consumers=("sizing", "costs", "eligibility"),
        note="dato point-in-time del manifiesto")

    # --- estructura cross-sectional -----------------------------------------
    # Beta y residuo frente a los controles. Neutralizar el movimiento comun es
    # lo que separa "subio porque subio el mercado" de "subio por si mismo", y
    # sin esa separacion una reversion cross-sectional mide el mercado.
    control = _market_return(returns, panel.symbols)
    beta = _rolling_beta(returns, control, window=7 * BARS_PER_DAY)
    register(
        "beta_market_7d", beta,
        definition="beta de 7 dias frente al retorno medio de BTC y ETH",
        source="derivada", warmup=7 * BARS_PER_DAY + 1,
        consumers=("risk", "residual", "forecast"),
        note="regresion sobre ventana cerrada en t")
    residual = returns - beta * control[:, None]
    register(
        "residual_return_15m", residual,
        definition="retorno de 15m con el componente de mercado retirado",
        source="derivada", warmup=7 * BARS_PER_DAY + 1,
        consumers=("residual", "reversion", "forecast"),
        note="usa la beta estimada con datos hasta t")
    for hours in (4, 24):
        window = hours * BARS_PER_HOUR
        cumulative = _rolling_mean(residual, window) * window
        residual_vol = _rolling_std(residual, BARS_PER_DAY) * np.sqrt(window)
        with np.errstate(invalid="ignore", divide="ignore"):
            z = cumulative / np.maximum(residual_vol, 1e-9)
        register(
            f"residual_z_{hours}h", z,
            definition=f"residuo acumulado de {hours}h normalizado por su vol",
            source="residual_return_15m", warmup=8 * BARS_PER_DAY,
            consumers=("reversion", "forecast"),
            note="ventanas cerradas en t")

    valid_per_bar = np.isfinite(returns).sum(axis=1)
    with np.errstate(invalid="ignore"):
        dispersion = np.nanstd(returns, axis=1)
    dispersion = np.where(valid_per_bar >= 3, dispersion, np.nan)
    register(
        "cross_sectional_dispersion",
        np.repeat(dispersion[:, None], close.shape[1], axis=1),
        definition="dispersion transversal de los retornos de 15m",
        source="derivada", warmup=2,
        consumers=("regime", "reversion", "forecast"),
        note="calculada con la seccion transversal de la propia barra")
    with np.errstate(invalid="ignore"):
        breadth = np.nanmean(np.sign(returns), axis=1)
    breadth = np.where(valid_per_bar >= 3, breadth, np.nan)
    register(
        "market_breadth",
        np.repeat(breadth[:, None], close.shape[1], axis=1),
        definition="fraccion neta de simbolos al alza en la barra",
        source="derivada", warmup=2,
        consumers=("regime", "momentum", "forecast"),
        note="seccion transversal de la propia barra")
    register(
        "market_return_15m",
        np.repeat(control[:, None], close.shape[1], axis=1),
        definition="retorno medio de los controles BTC y ETH",
        source="derivada", warmup=2,
        consumers=("residual", "regime", "risk"),
        note="controles de la propia barra")

    # --- hora del dia --------------------------------------------------------
    hours_utc = ((panel.opens // 3_600_000) % 24).astype(np.float64)
    register(
        "hour_utc", np.repeat(hours_utc[:, None], close.shape[1], axis=1),
        definition="hora UTC del cierre de la barra",
        source="opens", warmup=0,
        consumers=("regime", "forecast", "eligibility"),
        note="determinista, sin informacion de mercado")

    return features, tuple(registry)


def _market_return(returns: np.ndarray, symbols) -> np.ndarray:
    """Retorno de mercado: media de los controles BTC y ETH.

    Se usan los mismos controles que el incumbent para que el régimen y la beta
    sean comparables entre ambos. Si faltan, se cae a la media transversal en
    lugar de inventar un factor.
    """
    index = {symbol: i for i, symbol in enumerate(symbols)}
    columns = [index[s] for s in ("BTCUSDT", "ETHUSDT") if s in index]
    with np.errstate(invalid="ignore"):
        if not columns:
            return np.nanmean(returns, axis=1)
        return np.nanmean(returns[:, columns], axis=1)


def _rolling_beta(returns: np.ndarray, control: np.ndarray, *,
                  window: int) -> np.ndarray:
    """Beta móvil causal de cada símbolo frente al control."""
    bars, columns = returns.shape
    out = np.full((bars, columns), np.nan)
    control_matrix = np.repeat(control[:, None], columns, axis=1)
    covariance = _rolling_mean(returns * control_matrix, window)
    mean_returns = _rolling_mean(returns, window)
    mean_control = _rolling_mean(control_matrix, window)
    variance = _rolling_mean(control_matrix * control_matrix, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        beta = (
            (covariance - mean_returns * mean_control)
            / np.maximum(variance - mean_control * mean_control, 1e-12))
    # Sin beta estimable no se inventa una beta de 1: se propaga la ausencia,
    # y el residuo que dependa de ella queda tambien ausente en lugar de
    # aparecer como un residuo nulo perfectamente creible.
    out[:] = np.where(np.isfinite(beta), np.clip(beta, -3.0, 3.0), np.nan)
    return out
