"""Probability Engine — versión D4 es passthrough.

En D4 no calibramos: p_fair = fair_price del edge. En el futuro (post-D5) este
módulo aplicará calibración bayesiana sobre histórico OOS.
"""

from __future__ import annotations

from umbra.edges.overreaction import EdgeOutput


def compute_p_fair(edge: EdgeOutput) -> float:
    """Retorna probabilidad justa de que el contrato (lado YES) se resuelva 1."""
    # Si el side es BUY_NO, queremos comprar NO: p_no = 1 - fair_price del edge
    # Pero el edge.fair_price es siempre la EMA del mid_price (lado YES).
    # Devolvemos siempre la prob del lado YES; el risk engine la interpreta.
    return float(edge.fair_price)
