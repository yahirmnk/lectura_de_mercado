"""K-Means de perfiles de riesgo de los instrumentos.

Con solo 6 instrumentos (5 de mercado + CETES 28) un K-Means directo no tiene sentido
estadístico (6 puntos, 3 de ellos casi idénticos). Por eso cada observación es una
**ventana móvil instrumento x 3 años** (`kmeans_window_days` = 756 días hábiles) que
avanza cada mes (`kmeans_step_days` = 21), desde `kmeans_start_year`. Variables:
- rendimiento anualizado (CAGR) de la ventana,
- volatilidad anual (desv. est. de log-rendimientos diarios x sqrt(252)),
- drawdown máximo dentro de la ventana,
- Sharpe = (CAGR - CAGR de CETES 28 en la misma ventana) / volatilidad.
CETES 28 se modela como un índice que capitaliza la tasa vigente diariamente: su
drawdown es 0, su volatilidad casi 0 y su Sharpe se define como 0 (exceso nulo).
Se probaron ventanas de 1 año (por año calendario o móvil): agrupan sobre todo años
buenos vs. años de crisis y el codo/silueta/DB no coinciden; con 3 años las tres
métricas coinciden en k=3. Las ventanas se traslapan, lo que infla la silueta.
El perfil de cada instrumento es el cluster más frecuente de sus ventanas (moda); se
guarda también la proporción de ventanas en cada perfil.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import davies_bouldin_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from core.config import Settings
from etl.load import nombre_archivo

VARIABLES = ["rendimiento_anual", "volatilidad_anual", "drawdown_maximo", "sharpe"]
ETIQUETAS: dict[int, list[str]] = {
    2: ["conservador", "agresivo"],
    3: ["conservador", "moderado", "agresivo"],
    4: ["conservador", "moderado", "agresivo", "muy agresivo"],
    5: ["conservador", "moderado-conservador", "moderado", "agresivo", "muy agresivo"],
    6: [
        "conservador",
        "moderado-conservador",
        "moderado",
        "moderado-agresivo",
        "agresivo",
        "muy agresivo",
    ],
}


def indice_cetes(cetes: pd.Series, fechas: pd.DatetimeIndex | None = None) -> pd.Series:
    """Índice de valor de CETES 28 capitalizando la tasa vigente (% anual, base 360)."""
    tasa = cetes.sort_index().astype("float64")
    dias = pd.date_range(tasa.index.min(), tasa.index.max(), freq="D")
    tasa_dia = tasa.reindex(dias).ffill()
    indice = (1.0 + tasa_dia / 36000.0).cumprod()
    if fechas is not None:
        indice = indice.reindex(pd.DatetimeIndex(fechas)).ffill()
    return indice


def metricas_ventanas(
    close: pd.Series,
    ventana: int,
    paso: int,
    rf_indice: pd.Series,
    inicio: pd.Timestamp,
    es_libre_riesgo: bool = False,
) -> pd.DataFrame:
    """Métricas de riesgo-rendimiento en ventanas móviles de `ventana` días (cada `paso`)."""
    close = close.sort_index().astype("float64").dropna()
    close = close[close.index >= inicio]
    filas = []
    anios = ventana / 252
    for fin in range(ventana, len(close), paso):
        w = close.iloc[fin - ventana : fin + 1]
        log_ret = np.log(w).diff().dropna()
        cagr = float((w.iloc[-1] / w.iloc[0]) ** (1 / anios) - 1)
        vol = float(log_ret.std() * np.sqrt(252))
        dd = float(min((w / w.cummax() - 1.0).min(), 0.0))
        rf = float((rf_indice.asof(w.index[-1]) / rf_indice.asof(w.index[0])) ** (1 / anios) - 1)
        sharpe = 0.0 if es_libre_riesgo or vol <= 0 else (cagr - rf) / vol
        filas.append(
            {
                "inicio": w.index[0],
                "fin": w.index[-1],
                "rendimiento_anual": cagr,
                "volatilidad_anual": vol,
                "drawdown_maximo": dd,
                "sharpe": sharpe,
            }
        )
    return pd.DataFrame(filas)


def construir_observaciones(
    precios: dict[str, pd.Series], cetes: pd.Series, settings: Settings
) -> pd.DataFrame:
    """Tabla instrumento-ventana con las 4 variables (incluye CETES 28)."""
    idx_cetes = indice_cetes(cetes)
    inicio = pd.Timestamp(f"{settings.kmeans_start_year}-01-01")
    fin = min(pd.Timestamp(s.dropna().index.max()) for s in precios.values())
    habiles = pd.bdate_range(idx_cetes.index.min(), min(idx_cetes.index.max(), fin))
    series = dict(precios)
    series[settings.cetes_instrument] = idx_cetes.reindex(habiles).ffill()
    partes = []
    for nombre, close in series.items():
        t = metricas_ventanas(
            close,
            settings.kmeans_window_days,
            settings.kmeans_step_days,
            idx_cetes,
            inicio,
            es_libre_riesgo=nombre == settings.cetes_instrument,
        )
        t.insert(0, "instrumento", nombre)
        partes.append(t)
    obs = pd.concat(partes, ignore_index=True)
    return obs.dropna(subset=VARIABLES).reset_index(drop=True)


def cargar_observaciones(settings: Settings, tickers: list[str] | None = None) -> pd.DataFrame:
    """Lee las series limpias del ETL y arma la tabla instrumento-ventana.

    `tickers` por defecto es `settings.yf_tickers` (índices y ETFs, como en v1/v2); con
    acciones se pasa `[*yf_tickers, *yf_acciones]`.
    """
    carpeta = Path(settings.data_dir) / "processed" / "series"
    precios = {
        t: pd.read_parquet(carpeta / f"{nombre_archivo(t)}.parquet")["close"]
        for t in (tickers or settings.yf_tickers)
    }
    cetes = pd.read_parquet(carpeta / "cetes28.parquet")["cetes28"]
    return construir_observaciones(precios, cetes, settings)


def evaluar_k(X: np.ndarray, ks: list[int], semilla: int) -> pd.DataFrame:
    """Inercia (codo), Silueta y Davies-Bouldin para cada k válido (2 <= k < n)."""
    filas = []
    for k in ks:
        if k < 2 or k >= len(X):
            continue
        km = KMeans(n_clusters=k, n_init=20, random_state=semilla).fit(X)
        filas.append(
            {
                "k": k,
                "inercia": float(km.inertia_),
                "silueta": float(silhouette_score(X, km.labels_)),
                "davies_bouldin": float(davies_bouldin_score(X, km.labels_)),
            }
        )
    return pd.DataFrame(filas)


def k_codo(tabla: pd.DataFrame) -> int:
    """k del codo: punto de máxima distancia a la recta entre el primer y último k."""
    k = tabla["k"].to_numpy(dtype=float)
    y = tabla["inercia"].to_numpy(dtype=float)
    if len(k) < 3:
        return int(k[0])
    kn = (k - k.min()) / (k.max() - k.min())
    yn = (y - y.min()) / (y.max() - y.min()) if y.max() > y.min() else y * 0
    # Recta de (0, 1) a (1, 0): distancia proporcional a |x + y - 1|.
    distancia = np.abs(kn + yn - 1.0)
    return int(k[int(np.argmax(distancia))])


def elegir_k(tabla: pd.DataFrame) -> tuple[int, str]:
    """Elige k por rango promedio de Silueta (mayor) y Davies-Bouldin (menor); el codo desempata.

    Devuelve el k y una justificación en texto.
    """
    t = tabla.copy()
    codo = k_codo(t)
    t["rango"] = (t["silueta"].rank(ascending=False) + t["davies_bouldin"].rank(ascending=True)) / 2
    t["dist_codo"] = (t["k"] - codo).abs()
    mejor = t.sort_values(["rango", "dist_codo", "k"]).iloc[0]
    k = int(mejor["k"])
    razon = (
        f"k={k}: mejor rango combinado de Silueta ({mejor['silueta']:.3f}) y Davies-Bouldin "
        f"({mejor['davies_bouldin']:.3f}); codo de la inercia en k={codo}."
    )
    return k, razon


def etiquetar_clusters(centroides: pd.DataFrame) -> dict[int, str]:
    """Etiquetas legibles ordenando clusters por volatilidad del centroide (menor = conservador)."""
    orden = centroides["volatilidad_anual"].sort_values().index.tolist()
    nombres = ETIQUETAS.get(len(orden), [f"perfil_{i + 1}" for i in range(len(orden))])
    return {int(c): nombres[i] for i, c in enumerate(orden)}


def ajustar_perfiles(
    obs: pd.DataFrame, k: int, semilla: int, obs_ajuste: pd.DataFrame | None = None
) -> dict:
    """Ajusta scaler + K-Means y asigna a cada instrumento su perfil de riesgo.

    Si se da `obs_ajuste`, el scaler y el K-Means se ajustan solo con esas ventanas y las de
    `obs` únicamente se clasifican con el modelo ya ajustado (no mueven los centroides).
    Perfil del instrumento = cluster más frecuente entre sus ventanas (moda). También se
    reporta el cluster de su vector promedio y la proporción de ventanas por perfil.
    """
    ajuste = obs if obs_ajuste is None else obs_ajuste
    escalador = StandardScaler().fit(ajuste[VARIABLES])
    km = KMeans(n_clusters=k, n_init=20, random_state=semilla).fit(
        escalador.transform(ajuste[VARIABLES])
    )
    centroides = pd.DataFrame(escalador.inverse_transform(km.cluster_centers_), columns=VARIABLES)
    etiquetas = etiquetar_clusters(centroides)
    clusters = km.predict(escalador.transform(obs[VARIABLES]))
    obs = obs.assign(cluster=clusters, perfil=[etiquetas[int(c)] for c in clusters])
    reparto = pd.crosstab(obs["instrumento"], obs["perfil"], normalize="index")
    orden = ETIQUETAS.get(k, sorted(reparto.columns))
    reparto = reparto.reindex(columns=[e for e in orden if e in reparto.columns])
    promedio = obs.groupby("instrumento")[VARIABLES].mean()
    cluster_prom = km.predict(escalador.transform(promedio[VARIABLES]))
    asignacion = promedio.assign(
        perfil=reparto.idxmax(axis=1).reindex(promedio.index),
        perfil_vector_promedio=[etiquetas[int(c)] for c in cluster_prom],
        n_ventanas=obs.groupby("instrumento").size(),
    ).join(reparto.add_prefix("prop_"))
    return {
        "kmeans": km,
        "scaler": escalador,
        "etiquetas": etiquetas,
        "centroides": centroides.assign(perfil=[etiquetas[i] for i in range(k)]),
        "asignacion": asignacion.reset_index(),
        "observaciones": obs,
    }
