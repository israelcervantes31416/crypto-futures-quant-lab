"""B22 — hipótesis candidatas, registradas antes de ejecutar sus resultados.

Cada candidato es una hipótesis económica completa, no un ajuste de umbral. El
protocolo prohíbe expresamente contar como hipótesis distinta lo que sólo cambia
un threshold, un top-k, una ventana o un leverage, así que aquí hay pocos y son
diferentes de verdad.

Lo que la medición previa dejó claro y condiciona todo el diseño:

* el incumbent tiene **bruto negativo** en TRAIN (−2.34 bps por round trip) y
  paga 13.20 bps de costo, así que no hay un borde delgado que afinar: no hay
  borde;
* el IC fuera de fold del pronóstico es pequeño (0.018 a 0.030) y **crece con el
  horizonte**, así que una ventaja neta sólo es aritméticamente posible en
  horizontes largos, donde la dispersión del retorno multiplica ese IC por
  encima del costo;
* ese IC es **inestable entre folds** y cambia de signo en varios, así que
  cualquier candidato tiene que ganar por selectividad y por pocas operaciones,
  no por volumen.

De ahí la forma común: pronosticar, exigir que el **límite inferior** del retorno
neto supere el costo con margen, y operar poco.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .costs import CostModel
from .forecast import fit_forecast, stack_features
from .policies import Policy

BARS_PER_HOUR = 4

#: Bloques de features por familia. Sirven para las ablations: quitar un bloque
#: entero es una pregunta economica ("¿aporta el flujo?"), quitar una feature
#: suelta es casi siempre ruido.
FEATURE_BLOCKS = {
    "momentum": ("return_1h", "return_4h", "return_12h", "return_24h"),
    "volatility": ("realised_vol_24h", "vol_compression_ratio",
                   "vol_of_vol_7d"),
    "breakout": ("breakout_up_z", "breakout_down_z"),
    "flow": ("flow_imbalance_1h", "flow_imbalance_4h", "flow_imbalance_24h",
             "volume_surprise"),
    "carry": ("funding_mean_24h", "basis_mark_index"),
    "residual": ("residual_z_4h", "residual_z_24h", "beta_market_7d"),
    "cross_section": ("cross_sectional_dispersion", "market_breadth"),
    "liquidity": ("log_adv_usd",),
}


def block_features(blocks) -> tuple:
    names: list[str] = []
    for block in blocks:
        names.extend(FEATURE_BLOCKS[block])
    return tuple(names)


@dataclass
class CandidateSpec:
    """Registro de una hipótesis, congelado antes de ver su resultado."""

    candidate_id: str
    hypothesis: str
    economic_rationale: str
    feature_blocks: tuple
    horizons_hours: tuple
    expected_behaviour: str
    rejection_criteria: str
    failure_modes: tuple

    def payload(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "hypothesis": self.hypothesis,
            "economic_rationale": self.economic_rationale,
            "feature_blocks": list(self.feature_blocks),
            "features": list(block_features(self.feature_blocks)),
            "horizons_hours": list(self.horizons_hours),
            "expected_behaviour": self.expected_behaviour,
            "rejection_criteria": self.rejection_criteria,
            "failure_modes": list(self.failure_modes),
        }


class ForecastPolicy(Policy):
    """Política guiada por pronóstico, con límite inferior y salida por edge.

    Diferencias estructurales con el incumbent, y por qué cada una:

    * **hay pronóstico.** Se estima el retorno futuro a varios horizontes en
      lugar de reescalar una convicción por una constante.
    * **la entrada exige límite inferior positivo neto.** No basta que la media
      apunte bien: se descuenta el cuantil bajo del residuo y el costo completo
      de ida y vuelta, y encima se pide un margen de seguridad. Con un IC de 0.02
      la media es casi siempre demasiado optimista para operar directamente.
    * **el horizonte no se fija al entrar.** Se elige el que maximiza valor
      esperado neto, y se revisa mientras la posición vive.
    * **hay salida por deterioro del edge.** El incumbent cierra por tiempo en
      el 99.6 por ciento de los casos y nunca porque la ventaja desapareciera.
      Aquí, si el pronóstico restante deja de cubrir el costo de seguir, se
      cierra.
    """

    def __init__(self, spec: CandidateSpec, *, models: dict,
                 costs: CostModel, safety_margin_bps: float = 4.0,
                 lower_bound_quantile: float = 0.25,
                 maximum_candidates: int = 2,
                 exit_on_edge_decay: bool = True,
                 profit_protection_fraction: float = 0.0,
                 minimum_hold_bars: int = 4):
        self.spec = spec
        self.name = spec.candidate_id
        self.hypothesis = spec.hypothesis
        self.models = models
        self.costs = costs
        self.safety_margin = safety_margin_bps / 10_000.0
        self.lower_bound_quantile = lower_bound_quantile
        self.maximum_candidates = maximum_candidates
        self.exit_on_edge_decay = exit_on_edge_decay
        self.profit_protection_fraction = profit_protection_fraction
        self.minimum_hold_bars = int(minimum_hold_bars)
        self.names = block_features(spec.feature_blocks)

    def prepare(self, view, first_bar, last_bar):
        self.view = view
        self.first_bar = first_bar
        self.last_bar = last_bar
        window = slice(first_bar, last_bar)
        columns = len(view.panel.symbols)
        self.round_trip = self.costs.round_trip_fraction(
            view.spread_bps[window])
        # Pronostico de cada horizonte para todo el tramo evaluado, calculado de
        # una vez porque el modelo esta congelado en este fold.
        self.predictions = {}
        self.lower_bounds = {}
        for horizon_bars, model in self.models.items():
            matrix = stack_features(view.features, self.names, window)
            prediction = model.predict(matrix).reshape(-1, columns)
            lower = model.lower_bound(
                prediction, quantile=self.lower_bound_quantile)
            valid = np.isfinite(matrix).all(axis=1).reshape(-1, columns)
            self.predictions[horizon_bars] = np.where(
                valid, prediction, np.nan)
            self.lower_bounds[horizon_bars] = np.where(valid, lower, np.nan)

    def _net_lower_bound(self, bar: int, column: int, horizon_bars: int,
                         side: int) -> float:
        """Límite inferior del retorno NETO de mantener ese lado ese horizonte."""
        row = bar - self.first_bar
        lower = self.lower_bounds[horizon_bars][row, column]
        upper_side = self.predictions[horizon_bars][row, column]
        if not np.isfinite(lower) or not np.isfinite(upper_side):
            return float("nan")
        # Para un SHORT el limite inferior del retorno de la posicion es el
        # NEGATIVO del limite SUPERIOR del retorno del activo. Reutilizar el
        # mismo cuantil para los dos lados seria tratar una distribucion
        # asimetrica como si fuera simetrica, que es exactamente el error que la
        # calibracion de incertidumbre existe para evitar.
        if side > 0:
            expected = lower
        else:
            spread = upper_side - lower
            expected = -(upper_side + spread)
        cost = float(self.round_trip[row, column])
        return float(expected - cost - self.safety_margin)

    def entries(self, bar: int, eligible) -> list:
        best: list[tuple] = []
        for column in eligible:
            for side in (1, -1):
                scored = [
                    (self._net_lower_bound(bar, column, horizon, side),
                     horizon)
                    for horizon in self.models]
                scored = [row for row in scored if np.isfinite(row[0])]
                if not scored:
                    continue
                value, horizon = max(scored, key=lambda row: row[0])
                if value > 0.0:
                    best.append((column, side, f"FORECAST_LCB", value, horizon))
        best.sort(key=lambda row: -row[3])
        return best[:self.maximum_candidates]

    def manage(self, bar: int, position) -> tuple:
        held = bar - position.entry_index
        remaining = max(1, position.horizon_bars - held)
        if held >= position.horizon_bars:
            return "EXIT", "EXIT_HORIZON_REACHED", 0.0
        if self.profit_protection_fraction > 0:
            row = bar - self.first_bar
            price = float(self.view.close[bar, position.column])
            gain = (
                (price - position.entry_price) / position.entry_price
                * position.side)
            if gain >= self.profit_protection_fraction * float(
                    self.round_trip[row, position.column]) * 10.0:
                return "REDUCE", "PROTECT_PROFIT", 0.5
        if held < self.minimum_hold_bars:
            # Rango operativo del mandato: desde aproximadamente una hora. Salir
            # antes solo se permite por stop o riesgo, que el motor evalua antes
            # de llegar aqui.
            return "HOLD", "", 0.0
        if not self.exit_on_edge_decay:
            return "HOLD", "", 0.0
        # Entrar y seguir NO son la misma pregunta, y usar el mismo umbral para
        # las dos fue un defecto real de la primera version: comparaba el limite
        # inferior del horizonte COMPLETO contra el costo de cerrar, y como ese
        # limite inferior esta a varios por ciento bajo cero por construccion, la
        # posicion se cerraba en la barra siguiente. El resultado era una
        # estrategia de 45 minutos que decia estar probando horizontes de 8 a 23
        # horas: no medía su propia hipotesis.
        #
        # Entrar exige el limite inferior, porque abrir es opcional y conviene
        # ser pesimista. Seguir se juzga con la MEDIA del tramo que queda,
        # porque la exposicion ya existe y la pregunta es si lo que falta cubre
        # el costo de cerrar ahora.
        candidates = [h for h in self.models if h >= remaining]
        horizon = min(candidates) if candidates else max(self.models)
        row = bar - self.first_bar
        mean_full = self.predictions[horizon][row, position.column]
        if not np.isfinite(mean_full):
            return "HOLD", "", 0.0
        # El pronostico es para el horizonte completo; lo que queda es una
        # fraccion de el. Escalar por la raiz del tiempo seria correcto para la
        # dispersion, no para la media: la media se escala linealmente.
        scaled = float(mean_full) * (remaining / max(horizon, 1))
        expected = scaled if position.side > 0 else -scaled
        exit_cost = float(self.round_trip[row, position.column]) / 2.0
        if expected < -exit_cost:
            return "EXIT", "EXIT_EDGE_DECAYED", 0.0
        return "HOLD", "", 0.0


#: Las hipótesis. Registradas aquí antes de ejecutar sus resultados.
CANDIDATE_REGISTRY = (
    CandidateSpec(
        candidate_id="H1_MULTI_HORIZON_FORECAST_LCB",
        hypothesis=(
            "el retorno neto a horizontes largos es parcialmente predecible "
            "con features causales de momentum, volatilidad, flujo, carry y "
            "estructura transversal, y una entrada condicionada al limite "
            "inferior de ese pronostico supera el costo"),
        economic_rationale=(
            "el IC fuera de fold crece con el horizonte porque la dispersion "
            "del retorno crece con la raiz del tiempo mientras el costo de ida "
            "y vuelta es fijo; a 23 horas un IC de 0.03 puede pagar 13 bps, a "
            "1 hora no puede"),
        feature_blocks=("momentum", "volatility", "breakout", "flow", "carry",
                        "residual", "cross_section", "liquidity"),
        horizons_hours=(8, 12, 23),
        expected_behaviour=(
            "pocas operaciones, duracion larga, salidas repartidas entre "
            "horizonte alcanzado y deterioro del edge"),
        rejection_criteria=(
            "bruto por round trip por debajo del costo, o IC fuera de fold "
            "indistinguible de cero, o dependencia de un solo fold"),
        failure_modes=(
            "el IC medio es positivo pero cambia de signo por fold",
            "la seleccion transversal concentra en un simbolo",
            "el limite inferior es demasiado optimista si el residuo cambia "
            "de escala entre folds"),
    ),
    CandidateSpec(
        candidate_id="H2_RESIDUAL_REVERSION",
        hypothesis=(
            "tras neutralizar el movimiento comun de BTC y ETH, las "
            "desviaciones idiosincraticas revierten dentro del dia"),
        economic_rationale=(
            "si el residuo revierte, el retorno esperado es proporcional al "
            "residuo acumulado con signo contrario, y eso es independiente de "
            "la direccion del mercado, que es lo que hace que no sea momentum "
            "disfrazado"),
        feature_blocks=("residual", "cross_section", "volatility", "liquidity"),
        horizons_hours=(4, 8, 12),
        expected_behaviour=(
            "operaciones repartidas entre LONG y SHORT de forma casi simetrica "
            "y beta agregada baja"),
        rejection_criteria=(
            "asimetria fuerte LONG/SHORT, que indicaria que captura direccion "
            "de mercado y no reversion residual"),
        failure_modes=(
            "la beta movil de 7 dias es inestable y el residuo hereda esa "
            "inestabilidad",
            "en un mercado con dispersion baja no hay residuo que operar"),
    ),
    CandidateSpec(
        candidate_id="H3_CARRY_AND_BASIS",
        hypothesis=(
            "el funding y la base contienen informacion sobre el retorno "
            "futuro mas alla de su propio flujo de caja"),
        economic_rationale=(
            "un funding persistentemente alto senala apalancamiento largo "
            "acumulado, que es combustible para una reversion; el carry cobrado "
            "es un ingreso cierto y el movimiento adverso es el riesgo"),
        feature_blocks=("carry", "volatility", "flow", "liquidity"),
        horizons_hours=(8, 12, 23),
        expected_behaviour=(
            "sesgo hacia el lado que cobra funding y duracion larga, porque el "
            "carry se acumula con el tiempo"),
        rejection_criteria=(
            "el resultado depende del funding cobrado y no del retorno de "
            "precio, con bruto de precio negativo"),
        failure_modes=(
            "el funding extremo coincide con volatilidad extrema",
            "el carry positivo se paga con una cola adversa"),
    ),
    CandidateSpec(
        candidate_id="H4_FLOW_CONTINUATION",
        hypothesis=(
            "el desequilibrio de flujo agresivo agregado en ventanas de horas "
            "predice continuacion cuando coincide con expansion de volumen"),
        economic_rationale=(
            "un desequilibrio persistente refleja demanda que todavia no se ha "
            "ejecutado; sin expansion de volumen es ruido de una sola barra"),
        feature_blocks=("flow", "volatility", "momentum", "liquidity"),
        horizons_hours=(4, 8, 12),
        expected_behaviour="duracion media y actividad mayor que H1",
        rejection_criteria=(
            "no mejora al bloque de momentum solo, lo que significaria que el "
            "flujo no aporta nada que el precio no diga ya"),
        failure_modes=(
            "el flujo taker agregado es un proxy pobre sin libro de ordenes",
            "la continuacion de flujo es la parte del momentum ya capturada"),
    ),
)
