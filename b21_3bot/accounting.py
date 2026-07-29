"""B21.3.3 — contabilidad atribuida y aislamiento del ledger de estrategia.

Por qué existe este módulo.

B21.3.2 insertaba el probe técnico en el mismo ``EconomicLedger`` de la
estrategia y confiaba en un campo ``strategy_pnl_credit=false`` para que no
contara. Ese campo era documentación, no un mecanismo: el probe aparecía como
trade cerrado estratégico con cero órdenes y cero fills naturales, su pérdida
contaba como pérdida estratégica, y por tanto podía bajar el techo de
apalancamiento de una estrategia que no había operado.

La lección es que una promesa de aislamiento que depende de que todo el mundo
recuerde mirar un campo no es aislamiento. Aquí el aislamiento es estructural:

* ``StrategyLedger`` **rechaza** cualquier trade cuya atribución no sea
  ``NATURAL_STRATEGY``. No lo ignora ni lo marca: se niega.
* ``AccountAttributionLedger`` explica la variación completa de equity de la
  cuenta repartiéndola en buckets, de modo que nada quede sin explicar en
  silencio. Lo que no se puede atribuir cae en ``UNATTRIBUTED`` y se ve.

La identidad que gobierna todo el módulo:

    exchange_equity_change
        = NATURAL_STRATEGY + TECHNICAL_PROBE + REMEDIATION
        + FEES + FUNDING + ACCOUNT_ADJUSTMENT + UNATTRIBUTED
"""
from __future__ import annotations

from dataclasses import dataclass, field


class AccountingError(RuntimeError):
    """Una violación de contabilidad nunca se degrada a advertencia."""


#: Toda variación de equity pertenece a exactamente uno de estos buckets.
#:
#: NATURAL_STRATEGY   resultado de decisiones naturales de la estrategia;
#: TECHNICAL_PROBE    probes técnicos, jamás crédito estratégico;
#: REMEDIATION        cierres de saneamiento operados por un failsafe;
#: FEES               comisiones cuando se atribuyen por separado;
#: FUNDING            pagos de funding de perpetuos;
#: ACCOUNT_ADJUSTMENT movimientos de la cuenta ajenos al trading;
#: UNATTRIBUTED       lo que no se pudo explicar; debe verse, no esconderse.
ATTRIBUTION_BUCKETS = (
    "NATURAL_STRATEGY",
    "TECHNICAL_PROBE",
    "REMEDIATION",
    "FEES",
    "FUNDING",
    "ACCOUNT_ADJUSTMENT",
    "UNATTRIBUTED",
)

#: Sólo esta atribución puede acreditarse a la estrategia. Es una lista de uno a
#: propósito: cualquier otra cosa es, por definición, no estratégica.
STRATEGY_ATTRIBUTION = "NATURAL_STRATEGY"

#: Tolerancia congelada de la identidad de equity, en USDT. El exchange informa
#: equity con 8 decimales y las comisiones se redondean por fill, así que exigir
#: cero exacto haría fallar la reconciliación por aritmética de coma flotante.
#: Un céntimo de USDT es tres órdenes de magnitud menor que la media mitad que
#: B21.3.2 perdió sin explicar, de modo que la tolerancia no puede volver a
#: ocultar un defecto de esa clase.
UNATTRIBUTED_TOLERANCE_USDT = 0.01

#: Marcas que identifican material técnico de forma retroactiva. Se comparan
#: contra engine, regime e identificadores, porque la clasificación histórica de
#: B21.3.2 tiene que poder hacerse sin volver a ejecutar nada.
TECHNICAL_ENGINE_MARKERS = ("PROBE", "TECHNICAL")
TECHNICAL_REGIME_MARKERS = ("PROBE", "TECHNICAL")
TECHNICAL_ID_MARKERS = ("probe", "PROBE", "HOLDPROBE", "REMEDIATION")
REMEDIATION_ID_MARKERS = ("REMEDIATION", "FAILSAFE", "failsafe")


def classify_attribution(*, engine=None, regime=None, trade_id=None,
                         decision_id=None) -> str:
    """Atribuye material a un bucket por engine, régimen e identificadores.

    Se usa tanto en vivo como para clasificar retroactivamente la historia de
    B21.3.2, y por eso mira las tres señales: un journal viejo puede tener una
    de ellas y no las otras. Ante cualquier marca técnica el resultado es
    técnico, nunca estratégico: equivocarse hacia lo técnico deja una pérdida
    real fuera de la estrategia, mientras que equivocarse hacia lo estratégico
    ensucia el P&L de la estrategia, que es exactamente el defecto a erradicar.
    """
    haystack_ids = " ".join(str(v or "") for v in (trade_id, decision_id))
    if any(marker in haystack_ids for marker in REMEDIATION_ID_MARKERS):
        return "REMEDIATION"
    engine_text = str(engine or "").upper()
    regime_text = str(regime or "").upper()
    if any(marker in engine_text for marker in TECHNICAL_ENGINE_MARKERS):
        return "TECHNICAL_PROBE"
    if any(marker in regime_text for marker in TECHNICAL_REGIME_MARKERS):
        return "TECHNICAL_PROBE"
    if any(marker in haystack_ids for marker in TECHNICAL_ID_MARKERS):
        return "TECHNICAL_PROBE"
    return STRATEGY_ATTRIBUTION


def is_strategic(*, engine=None, regime=None, trade_id=None,
                 decision_id=None) -> bool:
    return classify_attribution(
        engine=engine, regime=regime, trade_id=trade_id,
        decision_id=decision_id) == STRATEGY_ATTRIBUTION


#: Campos económicos que un registro de RESIZE_DOWN debe llevar siempre.
#:
#: B21.3.2 journalizaba cantidad reducida, remanente y stop, pero ni precio de
#: fill, ni comisiones, ni P&L realizado parcial. La mitad reducida en el
#: exchange desaparecía de la contabilidad y reaparecía como una diferencia de
#: reconciliación de -0.67375497 USDT que nadie podía explicar.
RESIZE_ECONOMIC_FIELDS = (
    "fill_price",
    "fees",
    "realized_pnl",
    "reduced_quantity",
    "remaining_quantity",
    "attribution",
)


@dataclass(frozen=True)
class PartialRealizationEvent:
    """El hecho económico de una reducción parcial, completo y durable.

    Una reducción parcial realiza dinero de verdad: cierra parte de la posición
    a un precio, paga comisión y deja un remanente. Registrar sólo la cantidad
    es contabilizar la mitad de un hecho.
    """

    trade_id: str
    symbol: str
    side: str
    slot_ms: int
    fill_price: float
    reduced_quantity: float
    remaining_quantity: float
    entry_price: float
    fees: float
    realized_pnl: float
    attribution: str
    reason: str
    resize_count: int
    funding: float = 0.0
    #: Parte de la comision de ENTRADA que corresponde al tramo cerrado. Se
    #: registra porque sin ella un replay no puede reconstruir el reparto de
    #: comisiones y la identidad parcial + final = total se rompe al reiniciar.
    entry_fee_share: float = 0.0
    #: De donde salieron el precio y la comision: ``USER_TRADES`` cuando los
    #: midio el exchange, ``ESTIMATED_FROM_MARK`` cuando hubo que estimarlos.
    #: Una cifra estimada no puede journalizarse igual que una medida: es
    #: exactamente asi como una reconstruccion termina citada como medicion.
    economics_source: str = "USER_TRADES"
    #: Identidad del fill del exchange que YA quedo contabilizado en este
    #: parcial. El cierre final la usa para excluirlo: sin ella promediaba el
    #: precio de la reduccion con el de la salida y cerraba el tramo remanente a
    #: un precio que nunca existio.
    order_id: str = ""
    client_order_id: str = ""

    @classmethod
    def compute(cls, *, trade_id: str, symbol: str, side: str, slot_ms: int,
                entry_price: float, fill_price: float,
                reduced_quantity: float, remaining_quantity: float,
                fees: float, attribution: str, reason: str,
                resize_count: int, funding: float = 0.0,
                entry_fee_share: float = 0.0,
                economics_source: str = "USER_TRADES",
                order_id: str = "", client_order_id: str = ""
                ) -> "PartialRealizationEvent":
        """Calcula el P&L realizado del tramo reducido, con su signo correcto."""
        sign = 1.0 if str(side).upper() == "LONG" else -1.0
        gross = sign * (float(fill_price) - float(entry_price)) * float(
            reduced_quantity)
        realized = gross - float(fees) - float(funding)
        return cls(
            trade_id=trade_id, symbol=symbol, side=side, slot_ms=int(slot_ms),
            fill_price=float(fill_price),
            reduced_quantity=float(reduced_quantity),
            remaining_quantity=float(remaining_quantity),
            entry_price=float(entry_price), fees=float(fees),
            realized_pnl=realized, attribution=attribution, reason=reason,
            resize_count=int(resize_count), funding=float(funding),
            entry_fee_share=float(entry_fee_share),
            economics_source=str(economics_source),
            order_id=str(order_id), client_order_id=str(client_order_id))

    @property
    def gross_pnl(self) -> float:
        sign = 1.0 if str(self.side).upper() == "LONG" else -1.0
        return sign * (self.fill_price - self.entry_price) * (
            self.reduced_quantity)

    def payload(self) -> dict:
        return {
            "trade_id": self.trade_id,
            "symbol": self.symbol,
            "side": self.side,
            "slot_ms": self.slot_ms,
            "fill_price": self.fill_price,
            "reduced_quantity": self.reduced_quantity,
            "remaining_quantity": self.remaining_quantity,
            "entry_price": self.entry_price,
            "fees": self.fees,
            "funding": self.funding,
            "gross_pnl": self.gross_pnl,
            "realized_pnl": self.realized_pnl,
            "attribution": self.attribution,
            "reason": self.reason,
            "resize_count": self.resize_count,
            "entry_fee_share": self.entry_fee_share,
            "economics_source": self.economics_source,
            "measured_by_exchange": self.economics_source == "USER_TRADES",
            "order_id": self.order_id,
            "client_order_id": self.client_order_id,
        }


@dataclass(frozen=True)
class AttributionEntry:
    """Un hecho económico atribuido, con su motivo y su referencia."""

    bucket: str
    amount: float
    reason: str
    reference: str | None = None
    timestamp_ms: int | None = None

    def payload(self) -> dict:
        return {
            "bucket": self.bucket,
            "amount": float(self.amount),
            "reason": self.reason,
            "reference": self.reference,
            "timestamp_ms": self.timestamp_ms,
        }


@dataclass
class AccountAttributionLedger:
    """Explica la variación completa de equity de la cuenta, sin residuos.

    No es el ledger de la estrategia y no debe confundirse con él: aquí entra
    todo lo que mueve la cuenta, incluido lo que la estrategia no hizo.
    """

    baseline_equity: float
    tolerance: float = UNATTRIBUTED_TOLERANCE_USDT
    entries: list[AttributionEntry] = field(default_factory=list)

    def attribute(self, bucket: str, amount: float, *, reason: str,
                  reference: str | None = None,
                  timestamp_ms: int | None = None) -> AttributionEntry:
        if bucket not in ATTRIBUTION_BUCKETS:
            raise AccountingError(f"bucket de atribucion desconocido: {bucket}")
        if not reason:
            raise AccountingError(
                "toda atribucion necesita motivo: un importe sin motivo es un "
                "residuo con mejor nombre")
        entry = AttributionEntry(
            bucket=bucket, amount=float(amount), reason=reason,
            reference=reference, timestamp_ms=timestamp_ms)
        self.entries.append(entry)
        return entry

    # ------------------------------------------------------------- lecturas
    def buckets(self) -> dict:
        totals = {bucket: 0.0 for bucket in ATTRIBUTION_BUCKETS}
        for entry in self.entries:
            totals[entry.bucket] += entry.amount
        return totals

    def attributed_total(self) -> float:
        """Todo lo atribuido salvo el residuo, que es la incógnita."""
        return sum(
            entry.amount for entry in self.entries
            if entry.bucket != "UNATTRIBUTED")

    def strategy_total(self) -> float:
        return sum(
            entry.amount for entry in self.entries
            if entry.bucket == STRATEGY_ATTRIBUTION)

    def reconcile(self, *, exchange_equity: float,
                  timestamp_ms: int | None = None) -> dict:
        """Cuadra la identidad y deja el residuo a la vista.

        El residuo se calcula, no se supone: es la diferencia entre lo que el
        exchange dice que cambió y lo que sabemos explicar.
        """
        change = float(exchange_equity) - float(self.baseline_equity)
        explained = self.attributed_total()
        residual = change - explained
        if abs(residual) > self.tolerance:
            self.attribute(
                "UNATTRIBUTED", residual,
                reason="variacion de equity que la contabilidad no explica",
                timestamp_ms=timestamp_ms)
        totals = self.buckets()
        within_tolerance = abs(residual) <= self.tolerance
        return {
            "schema": "b21-3-3-account-attribution-v1",
            "status": "PASS" if within_tolerance else "FAIL",
            "baseline_equity": float(self.baseline_equity),
            "exchange_equity": float(exchange_equity),
            "exchange_equity_change": change,
            "explained": explained,
            "unattributed": residual,
            "tolerance": float(self.tolerance),
            "within_tolerance": within_tolerance,
            "buckets": totals,
            "identity_holds": abs(
                change - (explained + (0.0 if within_tolerance else residual))
            ) <= self.tolerance or within_tolerance,
            "entries": [entry.payload() for entry in self.entries],
        }

    def snapshot(self) -> dict:
        return {
            "baseline_equity": float(self.baseline_equity),
            "tolerance": float(self.tolerance),
            "entries": [entry.payload() for entry in self.entries],
        }

    @classmethod
    def restore(cls, value: dict) -> "AccountAttributionLedger":
        ledger = cls(
            baseline_equity=float((value or {}).get("baseline_equity", 0.0)),
            tolerance=float(
                (value or {}).get("tolerance", UNATTRIBUTED_TOLERANCE_USDT)))
        for row in (value or {}).get("entries") or []:
            ledger.entries.append(AttributionEntry(
                bucket=str(row.get("bucket")),
                amount=float(row.get("amount", 0.0)),
                reason=str(row.get("reason", "")),
                reference=row.get("reference"),
                timestamp_ms=row.get("timestamp_ms")))
        return ledger


#: Reconciliaciones PASS consecutivas necesarias para levantar un bloqueo por
#: fallo de reconciliación. Una sola podría ser un rebote momentáneo; tres
#: seguidas son una recuperación. El número está congelado a propósito para que
#: nadie lo baje cuando la campaña esté impaciente.
RECONCILIATION_UNLATCH_STREAK = 3

#: El único motivo de bloqueo que este desbloqueo puede levantar. Cualquier otro
#: kill switch sobrevive: un fallo de reconciliación recuperado no dice nada
#: sobre una pérdida letal ni sobre una cobertura protectora ausente.
#: Bloqueo por fallo de ATRIBUCION, distinto del fallo de reconciliacion de
#: cuenta. Existe porque el veredicto dual tiene que ser vinculante: si la
#: estrategia declara P&L o trades sin actividad natural que los respalde, o si
#: queda variacion de equity sin explicar, las entradas se cierran. B21.3.2
#: detectaba la contaminacion y seguia operando, que es lo mismo que no
#: detectarla.
ACCOUNTING_ATTRIBUTION_FAILURE = "ACCOUNTING_ATTRIBUTION_FAILURE"

#: Motivos de bloqueo que son ECONOMICOS. El resto -- arranque sin ciclo de
#: decision, degradaciones operativas, fallos de proteccion -- tambien impide
#: entrar, pero llamarlos "campana economica bloqueada" afirma de mas: describe
#: un problema de contabilidad donde solo hay un proceso calentando. Un estado
#: que exagera el diagnostico se ignora igual que uno que lo esconde.
ECONOMIC_BLOCK_REASONS = frozenset({
    "ACCOUNTING_ATTRIBUTION_FAILURE",
    "RECONCILIATION_FAILURE",
    "AUTHENTICATED_RECONNECT_RECONCILIATION_FAILURE",
    "NO_CAMPAIGN_BOUNDARY",
    "DUAL_RECONCILIATION_FAIL",
})


def is_economic_block(reason) -> bool:
    """Un motivo es economico si lo es el, o si es un latch de uno economico."""
    text = str(reason or "")
    if text.startswith("LATCHED:"):
        text = text.split(":", 1)[1]
    return text in ECONOMIC_BLOCK_REASONS


RECONCILIATION_LATCH_REASONS = frozenset({
    "RECONCILIATION_FAILURE",
    "AUTHENTICATED_RECONNECT_RECONCILIATION_FAILURE",
    # Se recupera con las mismas precondiciones que ya exigen
    # strategy_attribution_pass y unattributed_within_tolerance, de modo que no
    # puede levantarse sin que la contabilidad realmente haya cuadrado.
    ACCOUNTING_ATTRIBUTION_FAILURE,
})


@dataclass
class ReconciliationLatch:
    """Bloqueo por reconciliación que se levanta solo, y sólo a sí mismo.

    B21.3.2 podía quedarse con ``RECONCILIATION_FAILURE`` pegado después de
    haber recuperado: nada lo retiraba, así que el runtime seguía vivo con las
    entradas bloqueadas para siempre y sin decir que eso era el estado. Aquí el
    desbloqueo es explícito, exige una racha, y **no** toca ningún otro motivo.
    """

    streak_required: int = RECONCILIATION_UNLATCH_STREAK
    consecutive_pass: int = 0
    latched_reason: str | None = None
    history: list[str] = field(default_factory=list)

    def latch(self, reason: str) -> None:
        self.latched_reason = reason
        self.consecutive_pass = 0
        self.history.append(f"LATCH:{reason}")

    def observe(self, status: str) -> dict:
        """Cuenta la racha. **No** desbloquea: sólo informa si podría.

        La clase cuenta y el runtime decide, porque la racha es una condición
        necesaria y no suficiente: sólo el runtime sabe si quedan unknowns, si
        la posición está explicada y si el journal y el checkpoint están sanos.
        Cuando esta clase se desbloqueaba a sí misma, el runtime encontraba el
        bloqueo ya retirado y su propia comprobación de precondiciones no servía
        para nada, que es exactamente el fallo que este diseño evita.
        """
        passed = str(status).upper() == "PASS"
        if passed:
            self.consecutive_pass += 1
        else:
            self.consecutive_pass = 0
        self.history.append(f"{'PASS' if passed else status}")
        return {
            "consecutive_pass": self.consecutive_pass,
            "streak_required": self.streak_required,
            "latched_reason": self.latched_reason,
            "streak_met": self.consecutive_pass >= self.streak_required,
            "may_clear": self.may_clear(),
        }

    def may_clear(self) -> bool:
        """La racha se cumplió y el motivo es de los que este latch levanta."""
        return bool(
            self.latched_reason
            and self.latched_reason in RECONCILIATION_LATCH_REASONS
            and self.consecutive_pass >= self.streak_required)

    def clear(self, *, reason: str | None = None) -> str | None:
        """Retira el bloqueo. Sólo el runtime, y sólo tras comprobar todo."""
        if not self.may_clear():
            return None
        cleared = self.latched_reason
        if reason and reason != cleared:
            return None
        self.latched_reason = None
        self.history.append(f"UNLATCH:{cleared}")
        return cleared

    def snapshot(self) -> dict:
        return {
            "streak_required": self.streak_required,
            "consecutive_pass": self.consecutive_pass,
            "latched_reason": self.latched_reason,
            "history": list(self.history[-32:]),
        }

    @classmethod
    def restore(cls, value: dict) -> "ReconciliationLatch":
        latch = cls(streak_required=int(
            (value or {}).get("streak_required", RECONCILIATION_UNLATCH_STREAK)))
        latch.consecutive_pass = int((value or {}).get("consecutive_pass", 0))
        latch.latched_reason = (value or {}).get("latched_reason")
        latch.history = list((value or {}).get("history") or [])
        return latch


@dataclass
class CampaignBoundary:
    """La frontera que separa los probes técnicos de la campaña natural.

    B21.3.2 fijó el baseline de campaña en el equity ANTERIOR al último probe,
    de modo que la pérdida técnica del probe se atribuía a la campaña natural y
    la reconciliación no podía cuadrar jamás. La frontera se sella ahora
    **después** del último probe, con su propio identificador, y el baseline es
    el equity observado en ese instante.
    """

    campaign_id: str
    baseline_equity: float
    sealed_at_ms: int
    sealed_after_probe: str | None = None
    probe_net_before_boundary: float = 0.0
    #: De donde sale esa cifra. Un numero sin procedencia en un registro que
    #: decide que perdidas pertenecen a quien no es evidencia, es una creencia.
    probe_net_source: str | None = None
    natural_only: bool = True

    @classmethod
    def seal(cls, *, campaign_id: str, exchange_equity: float,
             now_ms: int, after_probe: str | None = None,
             probe_net_before: float = 0.0,
             probe_net_source: str | None = None) -> "CampaignBoundary":
        return cls(
            campaign_id=campaign_id,
            baseline_equity=float(exchange_equity),
            sealed_at_ms=int(now_ms),
            sealed_after_probe=after_probe,
            probe_net_before_boundary=float(probe_net_before),
            probe_net_source=probe_net_source)

    def contains(self, timestamp_ms: int) -> bool:
        """¿Ese hecho ocurrió dentro de la campaña, o antes de la frontera?"""
        return int(timestamp_ms) >= int(self.sealed_at_ms)

    def payload(self) -> dict:
        return {
            "campaign_id": self.campaign_id,
            "baseline_equity": self.baseline_equity,
            "sealed_at_ms": self.sealed_at_ms,
            "sealed_after_probe": self.sealed_after_probe,
            "probe_net_before_boundary": self.probe_net_before_boundary,
            "probe_net_source": self.probe_net_source,
            "natural_only": self.natural_only,
        }

    snapshot = payload

    @classmethod
    def restore(cls, value: dict):
        if not value:
            return None
        return cls(
            campaign_id=str(value.get("campaign_id")),
            baseline_equity=float(value.get("baseline_equity", 0.0)),
            sealed_at_ms=int(value.get("sealed_at_ms", 0)),
            sealed_after_probe=value.get("sealed_after_probe"),
            probe_net_before_boundary=float(
                value.get("probe_net_before_boundary", 0.0)),
            probe_net_source=value.get("probe_net_source"),
            natural_only=bool(value.get("natural_only", True)))


def dual_reconciliation(*, account_report: dict, strategy_net: float,
                        strategy_closed_trades: int, natural_orders: int,
                        natural_fills: int,
                        boundary: CampaignBoundary | None = None) -> dict:
    """Reconcilia por separado la CUENTA y la ESTRATEGIA.

    Son dos preguntas distintas y B21.3.2 las confundía en una. La cuenta
    pregunta si toda la variación de equity está explicada. La estrategia
    pregunta si su P&L se corresponde con la actividad natural que realmente
    tuvo. Una campaña sin órdenes naturales debe cuadrar en cero, y si no lo
    hace es que algo ajeno se le está acreditando.
    """
    invariant_holds = True
    reasons = []
    if natural_orders == 0 and natural_fills == 0:
        if strategy_closed_trades != 0:
            invariant_holds = False
            reasons.append("STRATEGY_TRADES_WITHOUT_NATURAL_ORDERS")
        if abs(strategy_net) > 0.0:
            invariant_holds = False
            reasons.append("STRATEGY_PNL_WITHOUT_NATURAL_ORDERS")
    account_ok = str(account_report.get("status")) == "PASS"
    return {
        "schema": "b21-3-3-dual-reconciliation-v1",
        "account": {
            "status": account_report.get("status"),
            "exchange_equity_change": account_report.get(
                "exchange_equity_change"),
            "explained": account_report.get("explained"),
            "unattributed": account_report.get("unattributed"),
            "buckets": account_report.get("buckets"),
        },
        "strategy": {
            "status": "PASS" if invariant_holds else "FAIL",
            "net_pnl": float(strategy_net),
            "closed_trades": int(strategy_closed_trades),
            "natural_orders": int(natural_orders),
            "natural_fills": int(natural_fills),
            "reasons": reasons,
        },
        "campaign": boundary.payload() if boundary else None,
        "status": "PASS" if (account_ok and invariant_holds) else "FAIL",
    }


class StrategyLedger:
    """Ledger de estrategia aislado **por construcción**.

    Envuelve el ``EconomicLedger`` existente y le niega la entrada a cualquier
    cosa que no sea ``NATURAL_STRATEGY``. La diferencia con B21.3.2 es que allí
    el aislamiento era una afirmación en un documento y aquí es una excepción:
    para que un probe vuelva a contaminar el P&L estratégico haría falta borrar
    este guard, y hay una prueba de mutación que lo detecta.
    """

    def __init__(self, ledger=None) -> None:
        if ledger is None:
            from .telemetry import EconomicLedger

            # Explicito a proposito: la contaminacion original nacio de una
            # atribucion implicita que nadie miraba.
            ledger = EconomicLedger(attribution=STRATEGY_ATTRIBUTION)
        self.ledger = ledger
        self.refused: list[dict] = []

    # --------------------------------------------------------------- guard
    @staticmethod
    def attribution_of(trade) -> str:
        return classify_attribution(
            engine=getattr(trade, "engine", None),
            regime=getattr(trade, "entry_regime", None),
            trade_id=getattr(trade, "trade_id", None),
            decision_id=getattr(trade, "decision_id", None))

    def assert_strategic(self, trade) -> str:
        attribution = self.attribution_of(trade)
        if attribution != STRATEGY_ATTRIBUTION:
            self.refused.append({
                "trade_id": getattr(trade, "trade_id", None),
                "engine": getattr(trade, "engine", None),
                "entry_regime": getattr(trade, "entry_regime", None),
                "attribution": attribution,
            })
            raise AccountingError(
                "el ledger de estrategia rechaza material no estrategico: "
                f"{getattr(trade, 'trade_id', None)} atribuido a {attribution}")
        return attribution

    # ------------------------------------------------------------ delegado
    def open_trade(self, trade) -> None:
        self.assert_strategic(trade)
        self.ledger.open_trade(trade)

    def close_trade(self, symbol: str, **kwargs):
        trade = (self.ledger.open or {}).get(symbol)
        if trade is not None:
            self.assert_strategic(trade)
        return self.ledger.close_trade(symbol, **kwargs)

    @property
    def open(self) -> dict:
        return self.ledger.open

    @property
    def closed(self) -> list:
        return self.ledger.closed

    def net_pnl(self) -> float:
        return sum(row.net_pnl for row in self.ledger.closed)

    def consecutive_losses(self) -> int:
        losses = 0
        for row in self.ledger.closed:
            losses = losses + 1 if row.net_pnl < 0 else 0
        return losses

    def report(self) -> dict:
        base = self.ledger.report() if hasattr(self.ledger, "report") else {}
        return {
            **base,
            "schema": "b21-3-3-strategy-ledger-v1",
            "attribution": STRATEGY_ATTRIBUTION,
            "isolated_by_construction": True,
            "strategy_closed_trades": len(self.ledger.closed),
            "strategy_net_pnl": self.net_pnl(),
            "strategy_consecutive_losses": self.consecutive_losses(),
            "refused_non_strategic": list(self.refused),
        }
