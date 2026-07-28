"""B22 — políticas: el incumbent reproducido y las hipótesis nuevas.

El incumbent se reproduce aquí, no se importa, por una razón concreta: su código
consume objetos ``Kline`` y diccionarios del runtime, y adaptarlos al panel
introduciría más riesgo de divergencia que reescribir la regla desde su
definición. La reproducción se verifica con un test que compara la señal contra
la del runtime sobre las mismas barras.

Lo que la auditoría del incumbent encontró, y que gobierna el diseño de B22:

``gross_edge = |conviccion| * 0.001``.

Es decir, **el incumbent no pronostica nada**. Su "ventaja bruta" es la convicción
—un z-score— multiplicada por una constante de 10 puntos básicos elegida a mano, y
su ``net_edge = gross_edge - costo`` es por tanto una comparación entre un z-score
reescalado y un costo real. Eso explica por qué el borde es delgado y por qué
muere entre ×2 y ×3 de costos: no hay ninguna estimación de cuánto se espera
ganar, sólo un umbral sobre la señal disfrazado de economía.

De ahí sale la hipótesis central de B22: sustituir el score heurístico por un
**pronóstico calibrado de retorno neto con incertidumbre**, y exigir que la
entrada sólo ocurra cuando el límite inferior de ese pronóstico supere el costo.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

BARS_PER_DAY = 96
BARS_PER_HOUR = 4


class Policy:
    """Interfaz mínima que el motor necesita."""

    name = "abstract"
    hypothesis = ""

    def prepare(self, view, first_bar: int, last_bar: int) -> None:
        raise NotImplementedError

    def entries(self, bar: int, eligible) -> list:
        return []

    def manage(self, bar: int, position) -> tuple:
        return "HOLD", "", 0.0


class FlatPolicy(Policy):
    """No hacer nada. El primer baseline que hay que superar."""

    name = "BASELINE_FLAT"
    hypothesis = "no operar; cualquier candidato debe superar esto"

    def prepare(self, view, first_bar, last_bar):
        return None


class AlwaysLongPolicy(Policy):
    """Comprar y mantener el universo, rotando por hard cap.

    Es el segundo baseline obligatorio: si una estrategia no supera a estar
    largo, lo que ha encontrado es la deriva del mercado en la muestra.
    """

    name = "BASELINE_LONG"
    hypothesis = "exposicion larga constante al universo point-in-time"

    def prepare(self, view, first_bar, last_bar):
        self.view = view

    def entries(self, bar, eligible):
        return [
            (column, 1, "BASELINE_LONG", 1.0, BARS_PER_DAY)
            for column in eligible[:3]]

    def manage(self, bar, position):
        return "HOLD", "", 0.0


@dataclass
class IncumbentPolicy(Policy):
    """Reproducción de ``FrozenChampion`` del runtime B21.3.3.

    Dos motores, tal como están congelados:

    * ``DAY_TSMOM`` sólo en el cierre de las 16:00 UTC: z del retorno del día
      frente a la volatilidad diaria implícita, umbral 1.10 en el código del
      runtime (el contrato declara 1.25 para el candidato C0; el candidato
      seleccionado C2 usa 1.25 con top-k mayor, y la señal cruda del runtime
      filtra en 1.10).
    * ``BREAKOUT`` entre las 4 y las 20 UTC, sólo con volatilidad comprimida
      frente a su media de 30 días, contra el rango de las 96 barras previas.

    La salida es temporal: horizonte central de 4 horas y hard cap de 23. No hay
    salida por deterioro del pronóstico porque no hay pronóstico.
    """

    z_entry: float = 1.25
    compression_factor: float = 0.65
    breakout_hours: tuple = tuple(range(4, 21))
    day_hour: int = 16
    top_k: int = 5
    central_horizon_bars: int = 4 * BARS_PER_HOUR
    name: str = "INCUMBENT_B21_3_3"
    hypothesis: str = (
        "momentum diario normalizado por volatilidad a las 16 UTC mas ruptura "
        "de compresion intradia; salida por horizonte")

    def prepare(self, view, first_bar, last_bar):
        self.view = view
        features = view.features
        self.hour = features["hour_utc"][:, 0]
        self.rv24 = features["realised_vol_24h"]
        self.compression = features["vol_compression_ratio"]
        self.breakout_up = features["breakout_up_z"]
        self.breakout_down = features["breakout_down_z"]
        close = view.close
        # z del retorno diario: cierre actual frente al cierre de hace 96
        # barras, normalizado por la volatilidad diaria implicita rv24*sqrt(96).
        day_return = np.full_like(close, np.nan)
        day_return[BARS_PER_DAY:] = (
            close[BARS_PER_DAY:] / np.maximum(close[:-BARS_PER_DAY], 1e-12)
            - 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            self.day_z = day_return / np.maximum(
                self.rv24 * np.sqrt(BARS_PER_DAY), 1e-12)

    def entries(self, bar, eligible):
        hour = int(self.hour[bar])
        candidates = []
        for column in eligible:
            if hour == self.day_hour:
                z = self.day_z[bar, column]
                if np.isfinite(z) and abs(z) >= self.z_entry:
                    candidates.append((
                        column, 1 if z > 0 else -1, "DAY_TSMOM", abs(float(z)),
                        self.central_horizon_bars))
                    continue
            if hour in self.breakout_hours:
                compressed = self.compression[bar, column]
                if not (np.isfinite(compressed)
                        and compressed < self.compression_factor):
                    continue
                up = self.breakout_up[bar, column]
                down = self.breakout_down[bar, column]
                if np.isfinite(up) and up > 0:
                    candidates.append((
                        column, 1, "BREAKOUT", float(up),
                        self.central_horizon_bars))
                elif np.isfinite(down) and down > 0:
                    candidates.append((
                        column, -1, "BREAKOUT", float(down),
                        self.central_horizon_bars))
        candidates.sort(key=lambda row: -row[3])
        return candidates[:self.top_k]

    def manage(self, bar, position):
        held = bar - position.entry_index
        if held >= position.horizon_bars:
            return "EXIT", "EXIT_MAX_HORIZON", 0.0
        return "HOLD", "", 0.0
