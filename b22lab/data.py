"""B22 — acceso a datos causal, con TRAIN abierto y el resto sellado.

Por qué este módulo se niega a cosas.

El expediente ya tiene un cargador cómodo, ``b13bot.development.load_known_history``,
que concatena TRAIN + VALIDATION + TEST porque B13 los declaró historia de
desarrollo conocida. Para B22 el mandato vuelve a sellar VALIDATION y TEST, de
modo que ese cargador es exactamente lo que **no** se puede usar durante la
generación de candidatos. Un sello que depende de que nadie llame a la función
equivocada no es un sello, así que aquí el rechazo es estructural: este módulo
sólo sabe leer TRAIN y comprueba que la ventana que devuelve termina antes del
primer milisegundo sellado.

Separación de warmup. El panel empieza un mes antes que TRAIN (2024-12-01 frente
a 2025-01-01) precisamente para que las features con memoria larga tengan de
dónde calentarse sin mirar dentro de la ventana evaluada. Ese mes se marca como
warmup y jamás se evalúa: sólo alimenta.

Universo point-in-time. El manifiesto trae un universo mensual. Usar el universo
final para todo el historial es supervivencia disfrazada de rigor: un símbolo que
hoy es líquido pudo no existir hace ocho meses. ``universe_at`` responde qué
símbolos eran elegibles en un instante, y nada más.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

M15_MS = 900_000
DAY_MS = 86_400_000

#: Campos que el panel TRAIN garantiza por símbolo.
PANEL_FIELDS = (
    "opens", "open", "high", "low", "close", "volume", "quote", "count",
    "taker_buy_base", "taker_buy_quote", "adv_usd", "funding_applied",
    "mark_close", "index_close", "premium_close",
)


class DataGovernanceError(RuntimeError):
    """Una violación del gobierno de datos nunca se degrada a advertencia."""


@dataclass(frozen=True)
class TrainPanel:
    """Panel TRAIN causal, con su frontera sellada explícita.

    ``evaluation_start_ms`` es donde empieza lo que se puede evaluar;
    ``warmup`` es lo anterior, que sólo alimenta features.
    """

    dataset_id: str
    symbols: tuple[str, ...]
    opens: np.ndarray
    fields: dict[str, np.ndarray]
    universe_monthly: dict[int, tuple[str, ...]]
    evaluation_start_ms: int
    sealed_from_ms: int
    manifest_sha256: str

    @property
    def bars(self) -> int:
        return int(self.opens.shape[0])

    @property
    def evaluation_index(self) -> int:
        """Primer índice evaluable; todo lo anterior es warmup."""
        return int(np.searchsorted(self.opens, self.evaluation_start_ms))

    def field(self, name: str) -> np.ndarray:
        """Matriz (barras × símbolos) de un campo del panel."""
        if name not in self.fields:
            raise DataGovernanceError(f"campo ausente del panel TRAIN: {name}")
        return self.fields[name]

    def universe_at(self, timestamp_ms: int) -> tuple[str, ...]:
        """Símbolos elegibles en ese instante, sin mirar el futuro.

        Se elige el bloque mensual más reciente cuyo inicio ya ocurrió. Si no
        hay ninguno, el universo está vacío: preferimos no operar antes que
        operar con un universo reconstruido hacia atrás.
        """
        applicable = [
            start for start in sorted(self.universe_monthly)
            if start <= int(timestamp_ms)]
        if not applicable:
            return ()
        return self.universe_monthly[applicable[-1]]

    def universe_mask(self) -> np.ndarray:
        """Máscara (barras × símbolos) de pertenencia point-in-time."""
        mask = np.zeros((self.bars, len(self.symbols)), dtype=bool)
        index = {symbol: i for i, symbol in enumerate(self.symbols)}
        for row, timestamp in enumerate(self.opens):
            for symbol in self.universe_at(int(timestamp)):
                position = index.get(symbol)
                if position is not None:
                    mask[row, position] = True
        return mask

    def assert_no_sealed_data(self) -> None:
        """El panel no puede contener ni una barra sellada."""
        if self.bars and int(self.opens[-1]) >= int(self.sealed_from_ms):
            raise DataGovernanceError(
                "el panel alcanza datos sellados: generacion abortada")


def load_train_panel(*, verify_hashes: bool = True) -> TrainPanel:
    """Carga EXCLUSIVAMENTE TRAIN y comprueba la frontera sellada.

    Verifica los hashes del manifiesto por defecto: un panel cuyo contenido no
    corresponde al manifiesto no es reproducible, y una investigación no
    reproducible no es evidencia.
    """
    import hashlib
    import json

    from b10alpha import dataset as ds

    bundle = ds.load_train_panel(verify_hashes=verify_hashes)
    config = bundle["config"]
    splits = config["splits"]
    train_end = int(splits["train"]["end_ms_exclusive"])
    # `splits` mezcla definiciones de split con metadatos sueltos (por ejemplo
    # la cadena "proportions"), asi que se filtra por forma y no por nombre.
    sealed_starts = [
        int(value["start_ms"]) for key, value in splits.items()
        if key != "train" and isinstance(value, dict) and value.get("sealed")]
    if not sealed_starts:
        raise DataGovernanceError(
            "el config no declara ningun split sellado: no puedo garantizar "
            "que VALIDATION y TEST sigan cerrados")
    sealed_from = min(sealed_starts)
    if train_end > sealed_from:
        raise DataGovernanceError("TRAIN solapa con un split sellado")

    symbols = tuple(bundle["symbols"])
    opens = np.asarray(bundle["opens"], dtype=np.int64)
    keep = opens < train_end
    opens = opens[keep]
    fields: dict[str, np.ndarray] = {}
    for name in PANEL_FIELDS:
        if name == "opens":
            continue
        columns = []
        for symbol in symbols:
            series = bundle["panel"][symbol].get(name)
            if series is None:
                columns = []
                break
            columns.append(np.asarray(series, dtype=np.float64)[keep])
        if columns:
            fields[name] = np.column_stack(columns)

    universe_monthly = {
        int(start): tuple(members)
        for start, members in bundle["universe"].items()
        if int(start) < train_end}

    panel = TrainPanel(
        dataset_id=str(bundle["dataset_id"]),
        symbols=symbols,
        opens=opens,
        fields=fields,
        universe_monthly=universe_monthly,
        evaluation_start_ms=int(splits["train"]["start_ms"]),
        sealed_from_ms=sealed_from,
        manifest_sha256=hashlib.sha256(
            json.dumps(bundle["manifest"], sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest(),
    )
    panel.assert_no_sealed_data()
    return panel


def forward_return(close: np.ndarray, *, bars_ahead: int) -> np.ndarray:
    """Retorno futuro a ``bars_ahead``, alineado de forma causal.

    La fila ``t`` contiene el retorno entre el cierre de ``t`` y el cierre de
    ``t + bars_ahead``, y las últimas ``bars_ahead`` filas son NaN porque ese
    futuro todavía no existe. Devolver ceros ahí en lugar de NaN es la forma más
    fácil de inventar una ventaja que no está: un cero no es un dato.
    """
    if bars_ahead <= 0:
        raise ValueError("bars_ahead debe ser positivo")
    result = np.full_like(close, np.nan, dtype=np.float64)
    if close.shape[0] <= bars_ahead:
        return result
    result[:-bars_ahead] = (
        close[bars_ahead:] / np.maximum(close[:-bars_ahead], 1e-12) - 1.0)
    return result


def realised_extremes(high: np.ndarray, low: np.ndarray, close: np.ndarray, *,
                      bars_ahead: int, side: int) -> tuple:
    """MFE y MAE futuros de una posición abierta al cierre de la barra ``t``.

    Se necesitan para modelar stops y protección de beneficio sin mirar sólo el
    retorno final: dos trades con el mismo resultado no son equivalentes si uno
    pasó por una pérdida que habría disparado el stop.
    """
    bars, columns = close.shape
    mfe = np.full((bars, columns), np.nan)
    mae = np.full((bars, columns), np.nan)
    for offset in range(1, bars_ahead + 1):
        forward_high = np.full((bars, columns), np.nan)
        forward_low = np.full((bars, columns), np.nan)
        forward_high[:-offset] = high[offset:]
        forward_low[:-offset] = low[offset:]
        if side > 0:
            up = forward_high / np.maximum(close, 1e-12) - 1.0
            down = forward_low / np.maximum(close, 1e-12) - 1.0
        else:
            up = 1.0 - forward_low / np.maximum(close, 1e-12)
            down = 1.0 - forward_high / np.maximum(close, 1e-12)
        mfe = np.fmax(mfe, up)
        mae = np.fmin(mae, down)
    return mfe, mae
