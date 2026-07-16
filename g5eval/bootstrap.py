"""Moving-block bootstrap del contrato estructural congelado (frozen §9, D-27).

Entrada: serie CRONOLÓGICA de retornos simples netos 4h. Cada réplica muestrea
bloques contiguos de 180 con reemplazo hasta alcanzar al menos N, concatena,
trunca exactamente a N, agrupa desde el inicio en conjuntos consecutivos no
solapados de 180, compone geométricamente cada grupo
(R*_k = prod_j(1+r*_j) - 1) y calcula la media aritmética de esos retornos
30d; solo se descarta la cola final incompleta. 10 000 réplicas; percentiles
2.5/97.5. Está PROHIBIDO aplicar la media directamente a retornos 4h.

Estadística en float64 IEEE-754 (permitido por BACKTEST_CONTRACT para
estadística, declarado): determinista entre plataformas. PRNG sha256-counter-v1
(TECH_DECISION TD-02) sembrado con los primeros 64 bits de
SHA-256("G2-CRYPTO-PERP-MVP|O-11|v0.2").
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal

from . import protocol
from .errors import ProtocolViolation


class Sha256Counter:
    """PRNG determinista: SHA-256(seed_be64 || counter_be64) en modo contador."""

    def __init__(self, seed: int) -> None:
        if seed < 0 or seed > 0xFFFFFFFFFFFFFFFF:
            raise ProtocolViolation("seed must fit in 64 bits")
        self._seed = seed.to_bytes(8, "big")
        self._counter = 0

    def next_uint64(self) -> int:
        digest = hashlib.sha256(self._seed + self._counter.to_bytes(8, "big")).digest()
        self._counter += 1
        return int.from_bytes(digest[:8], "big")

    def next_below(self, bound: int) -> int:
        """Entero uniforme en [0, bound) sin sesgo (rechazo determinista)."""
        if bound <= 0:
            raise ProtocolViolation("bound must be positive")
        limit = (1 << 64) - ((1 << 64) % bound)
        while True:
            value = self.next_uint64()
            if value < limit:
                return value % bound


def compose_30d(returns_4h: list[float]) -> list[float]:
    """Agrupa desde el inicio en bloques consecutivos de 180 y compone
    geométricamente; descarta únicamente la cola final incompleta."""
    length = protocol.BOOTSTRAP_BLOCK_LENGTH
    composed: list[float] = []
    for start in range(0, len(returns_4h) - length + 1, length):
        product = 1.0
        for value in returns_4h[start:start + length]:
            product *= (1.0 + value)
        composed.append(product - 1.0)
    return composed


def percentile_linear(sorted_values: list[float], pct: Decimal) -> float:
    """Percentil con interpolación lineal entre estadísticos de orden."""
    if not sorted_values:
        raise ProtocolViolation("empty sample for percentile")
    n = len(sorted_values)
    rank = (float(pct) / 100.0) * (n - 1)
    lower = int(rank)
    upper = min(lower + 1, n - 1)
    fraction = rank - lower
    return sorted_values[lower] + fraction * (sorted_values[upper] - sorted_values[lower])


@dataclass(frozen=True)
class BootstrapResult:
    replications: int
    n_input: int
    lower: float
    upper: float
    seed: int
    generator: str
    mean_of_replica_means: float


def moving_block_bootstrap(net_simple_returns_4h: tuple[Decimal, ...],
                           *, replications: int | None = None,
                           seed: int | None = None) -> BootstrapResult:
    length = protocol.BOOTSTRAP_BLOCK_LENGTH
    n = len(net_simple_returns_4h)
    if n < length:
        raise ProtocolViolation(
            "input shorter than one bootstrap block; result cannot be computed")
    reps = protocol.BOOTSTRAP_REPLICATIONS if replications is None else replications
    rng = Sha256Counter(protocol.bootstrap_seed() if seed is None else seed)
    series = [float(value) for value in net_simple_returns_4h]
    max_start = n - length
    replica_means: list[float] = []
    for _ in range(reps):
        sample: list[float] = []
        while len(sample) < n:
            start = rng.next_below(max_start + 1)
            sample.extend(series[start:start + length])
        del sample[n:]   # truncar exactamente a N
        composed = compose_30d(sample)
        if not composed:
            raise ProtocolViolation("replica produced no complete 30d groups")
        replica_means.append(sum(composed) / len(composed))
    replica_means.sort()
    lower_pct, upper_pct = protocol.BOOTSTRAP_PERCENTILES
    return BootstrapResult(
        replications=reps, n_input=n,
        lower=percentile_linear(replica_means, lower_pct),
        upper=percentile_linear(replica_means, upper_pct),
        seed=protocol.bootstrap_seed() if seed is None else seed,
        generator=protocol.BOOTSTRAP_GENERATOR,
        mean_of_replica_means=sum(replica_means) / len(replica_means),
    )
