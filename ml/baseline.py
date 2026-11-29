"""Baseline: cuantiles históricos del rendimiento a 12 meses, sin look-ahead.

En la fecha t solo se conocen los rendimientos de 12 meses que ya terminaron: el target
de la fila t-h (h = 252) es ln(close[t] / close[t-h]) y se realiza justamente en t.
Por eso, para predecir en la posición i se usan los targets de las posiciones <= i-h
del mismo índice. La ventana es expansiva (toda la historia disponible del índice, p. ej.
^GSPC desde 1928) o móvil de `ventana` días si se configura.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


def nombre_cuantil(alpha: float) -> str:
    """0.1 -> 'q10'."""
    return f"q{round(alpha * 100)}"


def cuantiles_historicos(
    target: pd.Series,
    alphas: list[float],
    horizonte: int,
    ventana: int | None = None,
    min_obs: int = 252,
) -> pd.DataFrame:
    """Cuantiles en cada fecha usando solo targets realizados (posiciones <= i - horizonte).

    `target` debe ser la serie de UN instrumento, ordenada por fecha y en su calendario
    completo (incluidas las últimas filas en NaN).
    """
    y = target.astype("float64")
    columnas = {}
    for a in alphas:
        if ventana is None:
            q = y.expanding(min_periods=min_obs).quantile(a)
        else:
            q = y.rolling(ventana, min_periods=min_obs).quantile(a)
        columnas[nombre_cuantil(a)] = q.shift(horizonte)
    return pd.DataFrame(columnas, index=target.index)


@dataclass
class BaselineHistorico:
    """Baseline de cuantiles históricos por índice (serializable con joblib)."""

    alphas: list[float]
    horizonte: int = 252
    ventana: int | None = None
    min_obs: int = 252
    series: dict[str, pd.Series] = field(default_factory=dict)

    def fit(self, df: pd.DataFrame, columna_target: str) -> "BaselineHistorico":
        """Guarda la serie completa del target de cada ticker (formato largo)."""
        for ticker, g in df.groupby("ticker"):
            self.series[str(ticker)] = g[columna_target].sort_index().astype("float64")
        return self

    def predecir(self, ticker: str, fechas: pd.DatetimeIndex) -> pd.DataFrame:
        """Cuantiles del baseline en las fechas pedidas para un ticker."""
        tabla = cuantiles_historicos(
            self.series[ticker], self.alphas, self.horizonte, self.ventana, self.min_obs
        )
        return tabla.reindex(pd.DatetimeIndex(fechas))

    def predecir_filas(self, filas: pd.DataFrame) -> pd.DataFrame:
        """Predicción para filas con columnas `fecha` y `ticker` (mismo orden)."""
        partes = []
        for ticker, g in filas.groupby("ticker", sort=False):
            pred = self.predecir(str(ticker), pd.DatetimeIndex(g["fecha"]))
            pred.index = g.index
            partes.append(pred)
        return pd.concat(partes).loc[filas.index]

    def cuantiles_actuales(self, ticker: str) -> dict[str, float]:
        """Cuantiles con todos los targets ya realizados (los no nulos) del ticker."""
        y = self.series[ticker].dropna()
        if self.ventana is not None:
            y = y.iloc[-self.ventana :]
        return {nombre_cuantil(a): float(np.quantile(y, a)) for a in self.alphas}
