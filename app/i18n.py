"""Textos de la interfaz en español e inglés (todos los textos visibles viven aquí).

- `idioma()` devuelve el idioma activo ("es" por defecto), guardado en
  `st.session_state["idioma"]` (persiste al cambiar de página con `st.navigation`).
- `t(clave, **kwargs)` devuelve el texto en el idioma activo, con `str.format(**kwargs)`.
- `traducir_api(texto)` traduce los textos fijos que la API envía en español (notas de moneda
  y de sesgo, ver `ml/montecarlo.py`); los textos dinámicos largos se dejan en español.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

IDIOMAS = ("es", "en")
IDIOMA_PREDETERMINADO = "es"
_FORZADO: dict[str, str | None] = {"idioma": None}
# Último idioma visto dentro de una ejecución de Streamlit: lo usan las funciones de formato
# que se llaman fuera de la ejecución (p. ej. `format_func` evaluada por `AppTest`).
_ULTIMO: dict[str, str | None] = {"idioma": None}


def _estado() -> Any:
    """`st.session_state` si hay una ejecución de Streamlit activa; si no, None."""
    import streamlit as st
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    return st.session_state if get_script_run_ctx() is not None else None


def idioma() -> str:
    """Idioma activo: 'es' (predeterminado) o 'en'."""
    if _FORZADO["idioma"]:
        return _FORZADO["idioma"]
    estado = _estado()
    if estado is None:
        return _ULTIMO["idioma"] or IDIOMA_PREDETERMINADO
    valor = estado.get("idioma", IDIOMA_PREDETERMINADO)
    valor = valor if valor in IDIOMAS else IDIOMA_PREDETERMINADO
    _ULTIMO["idioma"] = valor
    return valor


def olvidar_ultimo_idioma() -> None:
    """Borra el último idioma recordado (aislamiento entre pruebas)."""
    _ULTIMO["idioma"] = None


@contextmanager
def con_idioma(codigo: str) -> Iterator[None]:
    """Fuerza un idioma dentro del bloque (pruebas y funciones puras)."""
    previo = _FORZADO["idioma"]
    _FORZADO["idioma"] = codigo
    try:
        yield
    finally:
        _FORZADO["idioma"] = previo


def t(clave: str, **kwargs: Any) -> str:
    """Texto de `clave` en el idioma activo; si falta la clave devuelve la propia clave.

    Siempre aplica `str.format`: las llaves literales (plantillas de Plotly) van dobles.
    """
    par = TEXTOS.get(clave)
    if par is None:
        return clave
    texto = par[0] if idioma() == "es" else par[1]
    return texto.format(**kwargs)


# --- Textos fijos que llegan de la API en español (ml/montecarlo.py) ---

NOTA_MONEDA_MERCADO = (
    "La proyección usa los cambios de precio del índice en dólares (USD): no incluye "
    "dividendos ni el efecto del tipo de cambio peso-dólar, y el monto se trata como si "
    "se invirtiera directamente en dólares."
)
NOTA_MONEDA_CETES = (
    "La proyección está en pesos mexicanos (MXN) y es nominal: supone que el dinero se "
    "reinvierte cada 28 días a la tasa de CETES vigente hoy, sin descontar inflación ni "
    "impuestos."
)
NOTA_MONEDA_ACCION_USD = (
    "La proyección usa el precio ajustado de la acción en dólares (USD). El ajuste por "
    "dividendos y divisiones (splits) hace que la historia se comporte como si los "
    "dividendos se reinvirtieran en la misma acción (no se reciben en efectivo). No incluye "
    "impuestos, comisiones ni el efecto del tipo de cambio peso-dólar: el monto se trata "
    "como si se invirtiera directamente en dólares."
)
NOTA_MONEDA_ACCION_MXN = (
    "La proyección está en pesos mexicanos (MXN) con el precio ajustado de la acción en la "
    "Bolsa Mexicana de Valores. El ajuste por dividendos y divisiones hace que la historia "
    "se comporte como si los dividendos se reinvirtieran en la misma acción (no se reciben "
    "en efectivo). Es nominal: no descuenta inflación, impuestos ni comisiones."
)
NOTA_SESGO_ACCION = (
    "Acción individual: esta empresa se eligió sabiendo que hoy es exitosa, así que su "
    "historia puede exagerar el rendimiento esperado y ocultar riesgos (sesgo de "
    "supervivencia: las empresas que fracasaron no aparecen). Además, invertir en una sola "
    "empresa concentra el riesgo: puede caer mucho más que un índice y tardar años en "
    "recuperarse, o no hacerlo. Compárala con un índice o con CETES."
)

# Mismas versiones en inglés que `api/services/explicacion.py` (NOTAS_EN); una prueba
# verifica que no se desincronicen.
NOTAS_API_EN: dict[str, str] = {
    NOTA_MONEDA_MERCADO: (
        "The projection uses the index price changes in US dollars (USD): it excludes "
        "dividends and the peso-dollar exchange-rate effect, and the amount is treated as if "
        "it were invested directly in dollars."
    ),
    NOTA_MONEDA_CETES: (
        "The projection is in Mexican pesos (MXN) and nominal: it assumes the money is "
        "reinvested every 28 days at today's CETES rate, before inflation and taxes."
    ),
    NOTA_MONEDA_ACCION_USD: (
        "The projection uses the stock's adjusted price in US dollars (USD). Adjusting for "
        "dividends and splits makes the history behave as if dividends were reinvested in the "
        "same stock (not received in cash). It excludes taxes, fees and the peso-dollar "
        "exchange-rate effect: the amount is treated as if invested directly in dollars."
    ),
    NOTA_MONEDA_ACCION_MXN: (
        "The projection is in Mexican pesos (MXN), using the stock's adjusted price on the "
        "Mexican Stock Exchange. Adjusting for dividends and splits makes the history behave "
        "as if dividends were reinvested in the same stock (not received in cash). It is "
        "nominal: before inflation, taxes and fees."
    ),
    NOTA_SESGO_ACCION: (
        "Single stock: this company was chosen knowing it is successful today, so its history "
        "may overstate the expected return and hide risks (survivorship bias: companies that "
        "failed do not appear). Investing in a single company also concentrates risk: it can "
        "fall much more than an index and take years to recover, or never do. Compare it with "
        "an index or with CETES."
    ),
    # Fuente de /mercado/resumen (api/services/mercado.py).
    "Banxico (SIE) y cierres de mercado procesados por el ETL": (
        "Banxico (SIE) and market closes processed by the ETL"
    ),
    # Supuesto fijo de CETES (largo plazo).
    "Tasa vigente de CETES 28 reinvertida cada 28 días, sin ISR.": (
        "Current CETES 28 rate reinvested every 28 days, before income tax."
    ),
}

# Nombres del catálogo de la API (api/services/catalogo.py) → inglés.
NOMBRES_INSTRUMENTO_EN: dict[str, str] = {
    "Índice S&P 500": "S&P 500 index",
    "Índice Nasdaq Composite": "Nasdaq Composite index",
    "ETF que replica el S&P 500": "ETF tracking the S&P 500",
    "ETF de bajo costo sobre el S&P 500": "Low-cost ETF on the S&P 500",
    "ETF que replica el Nasdaq-100": "ETF tracking the Nasdaq-100",
    "CETES a 28 días": "28-day CETES",
    "Acción individual · empresa de software (EE. UU.)": "Single stock · software company (US)",
    "Acción individual · empresa de semiconductores (EE. UU.)": (
        "Single stock · semiconductor company (US)"
    ),
    "Acción individual · cadena de autoservicio (México, BMV)": (
        "Single stock · retail chain (Mexico, BMV)"
    ),
}


def traducir_api(texto: str | None) -> str:
    """Traduce un texto fijo de la API al idioma activo (los desconocidos quedan igual)."""
    if not texto:
        return ""
    if idioma() == "en":
        return NOTAS_API_EN.get(texto.strip(), texto)
    return texto


def nombre_instrumento(nombre: str | None) -> str:
    """Nombre descriptivo del catálogo en el idioma activo."""
    if not nombre:
        return ""
    return NOMBRES_INSTRUMENTO_EN.get(nombre, nombre) if idioma() == "en" else nombre


# --- Diccionario de textos: clave → (español, inglés) ---

_COMUN: dict[str, tuple[str, str]] = {
    "comun.aviso_legal": (
        "Herramienta educativa. No constituye asesoría financiera.",
        "Educational tool. Not financial advice.",
    ),
    "comun.en_linea": ("EN LÍNEA", "ONLINE"),
    "comun.sin_conexion": ("SIN CONEXIÓN", "OFFLINE"),
    "comun.ticker": ("Cotizaciones del mercado", "Market quotes"),
    "comun.servicio_no_disponible": ("Servicio no disponible", "Service unavailable"),
    "comun.texto_servicio_es": (
        "(texto generado por el servicio, en español)",
        "(service-generated text, in Spanish)",
    ),
    "comun.reintentar": ("Reintentar", "Retry"),
    "comun.cargando": ("Cargando datos…", "Loading data…"),
    "comun.hoy": ("hoy", "today"),
    "comun.y": (" y ", " and "),
    "app.titulo": (
        "ProyectaIA · Proyección de rendimientos",
        "ProyectaIA · Return projections",
    ),
    "nav.historia": ("Historia", "Story"),
    "nav.jurado": ("Para el jurado", "For the jury"),
    "nav.inicio": ("Inicio", "Home"),
    "nav.simulador": ("Simulador", "Simulator"),
    "nav.comparador": ("Comparador", "Comparator"),
    "nav.asistente": ("Asistente IA", "AI assistant"),
    "nav.estrategia": ("Estrategia", "Strategy"),
    "nav.modelo": ("Modelo", "Model"),
    "lateral.preferencias": ("Preferencias", "Preferences"),
    "lateral.idioma": ("Idioma", "Language"),
    "lateral.modo_oscuro": ("Modo oscuro", "Dark mode"),
    "lateral.estado": ("Estado del servicio", "Service status"),
    "lateral.filtros": ("Filtros · {pagina}", "Filters · {pagina}"),
    "estado.api": ("▲ API en línea", "▲ API online"),
    "estado.api_no": ("▼ API sin conexión", "▼ API offline"),
    "estado.modelo": ("▲ Modelo {version}", "▲ Model {version}"),
    "estado.modelo_no": ("▼ Modelo no cargado", "▼ Model not loaded"),
    "estado.bd": ("▲ BD conectada", "▲ DB connected"),
    "estado.bd_no": ("▼ BD sin conexión", "▼ DB offline"),
    "estado.backtest": ("▲ Backtest listo", "▲ Backtest ready"),
    "estado.backtest_no": ("▼ Backtest no disponible", "▼ Backtest unavailable"),
}

_API: dict[str, tuple[str, str]] = {
    "api.sin_conexion": (
        "No pudimos conectar con el servicio de ProyectaIA. Verifica que la API esté encendida "
        "e inténtalo de nuevo en unos segundos.",
        "We could not connect to the ProyectaIA service. Check that the API is running and "
        "try again in a few seconds.",
    ),
    "api.timeout": (
        "La API tardó demasiado en responder. Inténtalo de nuevo.",
        "The API took too long to respond. Please try again.",
    ),
    "api.error_codigo": (
        "La API respondió con un error ({codigo}).",
        "The API returned an error ({codigo}).",
    ),
    "api.invalida": (
        "La API devolvió una respuesta no válida.",
        "The API returned an invalid response.",
    ),
    "api.backtest_no": (
        "El backtest aún no está disponible. Cuando se genere el backtest de la estrategia, "
        "esta página mostrará sus resultados.",
        "The backtest is not available yet. Once the strategy backtest is generated, this "
        "page will show its results.",
    ),
    "api.motivo_corto": (
        "Disponible cuando se entrenen los modelos de corto plazo.",
        "Available once the short-term models are trained.",
    ),
    "horizonte.largo_12m": (
        "Largo plazo (12 meses, proyección a varios años)",
        "Long term (12 months, multi-year projection)",
    ),
    "horizonte.corto_3m": ("Corto plazo · 3 meses", "Short term · 3 months"),
    "horizonte.corto_1m": ("Corto plazo · 1 mes", "Short term · 1 month"),
}

_FORMATO: dict[str, tuple[str, str]] = {
    "unidad.anio": ("{n} año", "{n} year"),
    "unidad.anios": ("{n} años", "{n} years"),
    "unidad.mes": ("{n} mes", "{n} month"),
    "unidad.meses": ("{n} meses", "{n} months"),
    "eje.anios": ("Años", "Years"),
    "eje.meses": ("Meses", "Months"),
    "eje.semanas": ("Semanas", "Weeks"),
    "tipo.indice": ("Índice", "Index"),
    "tipo.etf": ("ETF", "ETF"),
    "tipo.accion": ("Acción individual", "Single stock"),
    "tipo.bancario": ("Bancario", "Bank instrument"),
    "perfil.conservador": ("conservador", "conservative"),
    "perfil.moderado-conservador": ("moderado-conservador", "moderate-conservative"),
    "perfil.moderado": ("moderado", "moderate"),
    "perfil.moderado-agresivo": ("moderado-agresivo", "moderate-aggressive"),
    "perfil.agresivo": ("agresivo", "aggressive"),
    "perfil.muy agresivo": ("muy agresivo", "very aggressive"),
    "perfil.sin perfil": ("sin perfil", "no profile"),
    "sesgo.predeterminada": (
        "Acción individual: esta empresa se eligió sabiendo que hoy es exitosa, así que su "
        "historia puede exagerar el rendimiento esperado y ocultar riesgos (sesgo de "
        "supervivencia: las empresas que fracasaron no aparecen en los datos). Además, "
        "invertir en una sola empresa concentra el riesgo: puede caer mucho más que un índice "
        "y tardar años en recuperarse, o no hacerlo. Compárala con un índice o con CETES.",
        "Single stock: this company was chosen knowing it is successful today, so its history "
        "may overstate the expected return and hide risks (survivorship bias: companies that "
        "failed do not appear in the data). Investing in a single company also concentrates "
        "risk: it can fall much more than an index and take years to recover, or never do. "
        "Compare it with an index or with CETES.",
    ),
    "metrica.rmse_log": ("RMSE (log)", "RMSE (log)"),
    "metrica.r2_log": ("R² (log)", "R² (log)"),
    "metrica.pinball_q10": ("Pinball P10", "Pinball P10"),
    "metrica.pinball_q50": ("Pinball P50", "Pinball P50"),
    "metrica.pinball_q90": ("Pinball P90", "Pinball P90"),
    "metrica.pinball_media": ("Pinball media", "Mean pinball"),
    "metrica.cobertura_p10_p90": ("Cobertura P10–P90", "P10–P90 coverage"),
    "metrica.ancho_medio_log": ("Ancho medio P10–P90 (log)", "Mean P10–P90 width (log)"),
    "sugerencia.usd": (
        "{claves} contra el S&P 500 o el Nasdaq (SPY o QQQ)",
        "{claves} against the S&P 500 or the Nasdaq (SPY or QQQ)",
    ),
    "sugerencia.mxn": (
        "{claves} contra CETES 28 y la inflación",
        "{claves} against CETES 28 and inflation",
    ),
    "sugerencia.texto": ("Sugerencia: compara {partes}.", "Tip: compare {partes}."),
    "inst.sufijo_accion": (" · Acción individual", " · Single stock"),
    "col.instrumento": ("Instrumento", "Instrument"),
    "col.moneda": ("Moneda", "Currency"),
    "col.rend_p10": ("Rend. P10", "Return P10"),
    "col.rend_p50": ("Rend. P50", "Return P50"),
    "col.rend_p90": ("Rend. P90", "Return P90"),
    "col.anual_p50": ("Anual P50", "Annual P50"),
    "col.prob_perdida": ("Prob. pérdida", "Loss prob."),
    "col.metrica": ("Métrica", "Metric"),
    "col.modelo": ("Modelo", "Model"),
    "col.baseline": ("Baseline", "Baseline"),
    "col.mejor": ("Mejor", "Better"),
    "mejor.modelo": ("▲ Modelo", "▲ Model"),
    "mejor.baseline": ("▼ Baseline", "▼ Baseline"),
    "mejor.empate": ("■ Empate", "■ Tie"),
    "sim.etiqueta": (
        "{inst} · {monto} {moneda} · {plazo}{corto} · id {id}",
        "{inst} · {monto} {moneda} · {plazo}{corto} · id {id}",
    ),
    "sim.corto_sufijo": (" (corto plazo)", " (short term)"),
    "alt.baseline": ("(a) Baseline propio", "(a) Own baseline"),
    "alt.modelo": ("(b) Modelo apilado", "(b) Stacked model"),
    "alt.referencia_indices": (
        "(c) Modelo de índices (solo referencia)",
        "(c) Index model (reference only)",
    ),
    "alt.valor.modelo": ("modelo", "model"),
    "alt.valor.baseline": ("baseline", "baseline"),
    "acc.col.accion": ("Acción", "Stock"),
    "acc.global": ("Global (3 acciones)", "Global (3 stocks)"),
    "acc.col.elegida_validacion": ("Elegida en validación", "Chosen in validation"),
    "acc.col.elegida": ("Elegida", "Chosen"),
    "acc.col.pinball_modelo": ("Pinball · modelo", "Pinball · model"),
    "acc.col.pinball_baseline": ("Pinball · baseline", "Pinball · baseline"),
    "acc.col.mejor_test": ("Mejor en test", "Better in test"),
    "acc.col.rmse_modelo": ("RMSE · modelo", "RMSE · model"),
    "acc.col.rmse_baseline": ("RMSE · baseline", "RMSE · baseline"),
    "acc.col.r2_modelo": ("R² · modelo", "R² · model"),
    "acc.col.r2_baseline": ("R² · baseline", "R² · baseline"),
    "acc.col.cob_modelo": ("Cobertura · modelo", "Coverage · model"),
    "acc.col.cob_baseline": ("Cobertura · baseline", "Coverage · baseline"),
    "acc.usa_baseline": ("■ Usa el baseline", "■ Uses the baseline"),
    "acc.lectura.baseline": (
        "■ {a}: usa el baseline histórico propio, porque el modelo no lo superó en validación "
        "(pinball de test del baseline: {vb}).",
        "■ {a}: uses its own historical baseline, because the model did not beat it in "
        "validation (baseline test pinball: {vb}).",
    ),
    "acc.lectura.gana": (
        "▲ {a}: el modelo supera a su baseline en el test único (pinball {vm} vs {vb}, "
        "{mejora} menos de error).",
        "▲ {a}: the model beats its baseline in the single test (pinball {vm} vs {vb}, "
        "{mejora} less error).",
    ),
    "acc.lectura.pierde": (
        "▼ {a}: el modelo se eligió en validación, pero en el test único pierde contra el "
        "baseline (pinball {vm} vs {vb}, {peor} más de error). Se reporta tal cual y no se "
        "reajusta.",
        "▼ {a}: the model was chosen in validation, but in the single test it loses to the "
        "baseline (pinball {vm} vs {vb}, {peor} more error). It is reported as is and not "
        "refitted.",
    ),
    "acc.lectura.empate": (
        "■ {a}: modelo y baseline empatan en el test único.",
        "■ {a}: model and baseline tie in the single test.",
    ),
}

_INICIO: dict[str, tuple[str, str]] = {
    "inicio.subtitulo": (
        "Proyección probabilística de rendimientos con machine learning · Puebla, México",
        "Probabilistic return projections with machine learning · Puebla, Mexico",
    ),
    "inicio.filtros": ("Inicio", "Home"),
    "inicio.desde": ("Año en que empezaste a ahorrar", "Year you started saving"),
    "inicio.desde_ayuda": (
        "Define el inicio de las gráficas históricas.",
        "Sets the start of the historical charts.",
    ),
    "inicio.ahorro": ("Ahorro inicial (MXN)", "Initial savings (MXN)"),
    "inicio.ticker": ("Instrumentos en el ticker", "Instruments in the ticker"),
    "inicio.inflacion_mx": ("INFLACIÓN MX", "MX INFLATION"),
    "inicio.hero": (
        "Tu ahorro <em>▼ pierde valor</em> si solo lo guardas.",
        "Your savings <em>▼ lose value</em> if you just keep them.",
    ),
    "inicio.lead": (
        "En México los precios suben <b>{pi}</b> al año (inflación anual del INPC). Si guardas "
        "tu dinero sin rendimiento, cada año compras menos con él. Invertir puede proteger tu "
        "ahorro, pero todo rendimiento viene con <b>incertidumbre</b>: ProyectaIA no promete "
        "una cifra, te muestra <b>escenarios</b> (pesimista, central y optimista) y la "
        "probabilidad de perder.",
        "In Mexico prices rise <b>{pi}</b> a year (annual CPI inflation). If you keep your "
        "money without any return, every year it buys less. Investing can protect your "
        "savings, but every return comes with <b>uncertainty</b>: ProyectaIA does not promise "
        "a figure, it shows you <b>scenarios</b> (pessimistic, central and optimistic) and the "
        "probability of losing money.",
    ),
    "inicio.indicadores": (
        "Indicadores vigentes · datos al {fecha}",
        "Current indicators · data as of {fecha}",
    ),
    "inicio.kpi.inflacion": ("Inflación anual México", "Mexico annual inflation"),
    "inicio.kpi.inflacion_delta": (
        "▲ precios suben · INPC {fecha}",
        "▲ prices rising · CPI {fecha}",
    ),
    "inicio.kpi.cetes": ("CETES 28 días", "28-day CETES"),
    "inicio.kpi.cetes_delta": (
        "tasa nominal anual · objetivo {objetivo}%",
        "annual nominal rate · policy rate {objetivo}%",
    ),
    "inicio.kpi.real": ("Tasa real CETES", "CETES real rate"),
    "inicio.kpi.real_gana": ("▲ le gana a la inflación", "▲ beats inflation"),
    "inicio.kpi.real_pierde": ("▼ no le gana a la inflación", "▼ does not beat inflation"),
    "inicio.kpi.sp": ("S&P 500 · 12 meses", "S&P 500 · 12 months"),
    "inicio.kpi.nasdaq": ("Nasdaq · 12 meses", "Nasdaq · 12 months"),
    "inicio.kpi.cambio_usd": ("cambio de precio en USD", "price change in USD"),
    "inicio.poder": (
        "¿Qué pasó con {monto} ahorrados desde {desde}?",
        "What happened to {monto} saved since {desde}?",
    ),
    "inicio.sin_historia": (
        "No hay historia de inflación disponible para el periodo elegido.",
        "No inflation history is available for the selected period.",
    ),
    "inicio.kpi.guardado": ("Guardado sin rendimiento", "Kept without return"),
    "inicio.kpi.guardado_delta": (
        "▼ {perdida} de poder de compra",
        "▼ {perdida} purchasing power",
    ),
    "inicio.kpi.guardado_ayuda": (
        "Lo que hoy compra tu ahorro inicial, medido en pesos de aquel año.",
        "What your initial savings buy today, measured in pesos of that year.",
    ),
    "inicio.kpi.cetes_real": ("Reinvertido en CETES 28", "Reinvested in CETES 28"),
    "inicio.kpi.cetes_real_delta": (
        "{valor} real (descontando inflación)",
        "{valor} real (after inflation)",
    ),
    "inicio.nota_calculo": (
        "Cálculo con el INPC nacional (Puebla usa la misma referencia) y la tasa de CETES 28 "
        "de cada mes reinvertida, sin impuestos. Valores en pesos del año inicial.",
        "Computed with the national CPI (Puebla uses the same reference) and each month's "
        "CETES 28 rate reinvested, before taxes. Values in pesos of the starting year.",
    ),
    "inicio.inflacion_cetes": (
        "Inflación vs CETES 28 en el tiempo",
        "Inflation vs CETES 28 over time",
    ),
    "inicio.nota_inflacion_cetes": (
        "Cuando la línea de CETES (azul, discontinua) está por encima de la inflación (ámbar, "
        "continua), el ahorro en CETES gana poder de compra; cuando está por debajo, lo pierde.",
        "When the CETES line (blue, dashed) is above inflation (amber, solid), savings in "
        "CETES gain purchasing power; when it is below, they lose it.",
    ),
    "inicio.como": ("¿Cómo te ayuda ProyectaIA?", "How does ProyectaIA help you?"),
    "inicio.paso1": (
        "Elige monto, plazo e instrumento. Un modelo de machine learning (regresión "
        "cuantílica) estima escenarios P10 / P50 / P90 y un Monte Carlo los proyecta en el "
        "tiempo.",
        "Choose amount, term and instrument. A machine learning model (quantile regression) "
        "estimates P10 / P50 / P90 scenarios and a Monte Carlo projects them over time.",
    ),
    "inicio.paso1_t": ("1 · Simula", "1 · Simulate"),
    "inicio.paso1_l": ("Ir al simulador", "Go to the simulator"),
    "inicio.paso2": (
        "Pon varios instrumentos lado a lado y ubícalos en el mapa riesgo-rendimiento con "
        "perfiles obtenidos por K-Means.",
        "Put several instruments side by side and place them on the risk-return map with "
        "profiles obtained by K-Means.",
    ),
    "inicio.paso2_t": ("2 · Compara", "2 · Compare"),
    "inicio.paso2_l": ("Ir al comparador", "Go to the comparator"),
    "inicio.paso3": (
        "Recibe una explicación en lenguaje sencillo de tu resultado y consulta cómo se "
        "evaluó el modelo.",
        "Get a plain-language explanation of your result and see how the model was evaluated.",
    ),
    "inicio.paso3_t": ("3 · Entiende", "3 · Understand"),
    "inicio.paso3_l": ("Ir al asistente", "Go to the assistant"),
    "inicio.fuente": ("Fuente: {fuente}.", "Source: {fuente}."),
    "graf.guardado": ("▼ Guardado sin rendimiento", "▼ Kept without return"),
    "graf.reinvertido": ("▲ Reinvertido en CETES 28", "▲ Reinvested in CETES 28"),
    "graf.poder_inicial": ("Poder de compra inicial", "Initial purchasing power"),
    "graf.poder_eje": ("Poder de compra (pesos del inicio)", "Purchasing power (starting pesos)"),
    "graf.inflacion_anual": ("Inflación anual (INPC)", "Annual inflation (CPI)"),
    "graf.cetes_anual": ("CETES 28 (% anual)", "CETES 28 (% per year)"),
    "graf.pct_anual": ("% anual", "% per year"),
}

_SIMULADOR: dict[str, tuple[str, str]] = {
    "sim.subtitulo": (
        "Simulador de escenarios · ¿cuánto podría valer tu inversión?",
        "Scenario simulator · how much could your investment be worth?",
    ),
    "sim.filtros": ("Simulador", "Simulator"),
    "filtro.perfil": ("Perfil de riesgo (K-Means)", "Risk profile (K-Means)"),
    "filtro.perfil_todos": ("Todos los perfiles", "All profiles"),
    "filtro.tipo": ("Tipo de instrumento", "Instrument type"),
    "filtro.tipo_todos": ("Todos los tipos", "All types"),
    "filtro.no_disponibles": (
        "No disponibles por ahora: {claves}.",
        "Not available yet: {claves}.",
    ),
    "filtro.ninguno": (
        "Ningún instrumento cumple los filtros; se muestran todos.",
        "No instrument matches the filters; showing all of them.",
    ),
    "sim.comparar_cetes": ("Comparar contra CETES 28", "Compare against CETES 28"),
    "sim.trayectorias": ("Mostrar trayectorias simuladas", "Show simulated paths"),
    "sim.no_acciones": (" · no disponible para acciones", " · not available for stocks"),
    "sim.proximamente": (" · próximamente", " · coming soon"),
    "sim.horizonte": ("Horizonte de la proyección", "Projection horizon"),
    "sim.horizonte_ayuda": (
        "El largo plazo proyecta a varios años; el corto plazo, a 1 o 3 meses. Las acciones "
        "individuales solo admiten el largo plazo.",
        "Long term projects several years ahead; short term, 1 or 3 months. Single stocks "
        "only support the long term.",
    ),
    "sim.nota_solo_largo": (
        "Las acciones individuales solo tienen proyección de largo plazo (modelo de 12 "
        "meses): sus modelos de 1 y 3 meses no se entrenaron. Te mostramos el largo plazo; "
        "para el corto plazo elige un índice, un ETF o CETES.",
        "Single stocks only have a long-term projection (12-month model): their 1- and "
        "3-month models were not trained. We show you the long term; for the short term pick "
        "an index, an ETF or CETES.",
    ),
    "sim.nota_solo_largo_t": (
        "{h} · solo índices, ETFs y CETES",
        "{h} · indices, ETFs and CETES only",
    ),
    "sim.corto_no_disp": (
        "{motivo} Mientras tanto, elige «{largo}» para proyectar tu inversión.",
        "{motivo} Meanwhile, choose “{largo}” to project your investment.",
    ),
    "sim.aun_no_disp": ("{h} · aún no disponible", "{h} · not available yet"),
    "sim.instrumento": ("Instrumento", "Instrument"),
    "sim.monto": ("Monto a invertir ({moneda})", "Amount to invest ({moneda})"),
    "sim.monto_ayuda": (
        "Se interpreta en la moneda del instrumento (USD o MXN).",
        "Interpreted in the instrument's currency (USD or MXN).",
    ),
    "sim.plazo_fijo": ("Plazo (fijo en corto plazo)", "Term (fixed in short term)"),
    "sim.plazo_fijo_ayuda": (
        "En corto plazo el plazo es el propio horizonte del modelo.",
        "In the short term the term is the model's own horizon.",
    ),
    "sim.plazo": ("Plazo (años)", "Term (years)"),
    "sim.simular": ("Simular", "Simulate"),
    "sim.simulando": ("Simulando 10,000 escenarios…", "Simulating 10,000 scenarios…"),
    "sim.corto_fallo": (
        "{motivo} Por ahora el servicio no pudo calcular «{h}»; prueba con el largo plazo.",
        "{motivo} The service could not compute “{h}” for now; try the long term.",
    ),
    "sim.corto_no_disp_t": ("Corto plazo · aún no disponible", "Short term · not available yet"),
    "sim.resultado": (
        "Resultado · {inst} · {monto} · {plazo}",
        "Result · {inst} · {monto} · {plazo}",
    ),
    "sim.badge_corto": ("Horizonte corto · {plazo}", "Short horizon · {plazo}"),
    "sim.badge_largo": ("Horizonte largo · 12 meses", "Long horizon · 12 months"),
    "sim.badge_largo_plazo": ("Horizonte largo · {plazo}", "Long horizon · {plazo}"),
    "sim.badge_accion": ("Acción individual", "Single stock"),
    "sim.badge_perfil": ("Perfil {perfil}", "{perfil} profile"),
    "sim.badge_anio1_modelo": ("Año 1: modelo ML", "Year 1: ML model"),
    "sim.badge_anio1_baseline": ("Año 1: baseline histórico", "Year 1: historical baseline"),
    "sim.badge_modelo": ("Modelo {v}", "Model {v}"),
    "sim.badge_condiciones": ("Condiciones al {fecha}", "Conditions as of {fecha}"),
    "sim.badge_escenarios": ("{n} escenarios", "{n} scenarios"),
    "sim.titulo_sesgo": (
        "Acción individual · sesgo de supervivencia y riesgo concentrado",
        "Single stock · survivorship bias and concentrated risk",
    ),
    "kpi.p10": ("Pesimista (P10)", "Pessimistic (P10)"),
    "kpi.p50": ("Central (P50)", "Central (P50)"),
    "kpi.p90": ("Optimista (P90)", "Optimistic (P90)"),
    "kpi.total": ("{v} total", "{v} total"),
    "kpi.en_plazo": ("{v} en {plazo}", "{v} in {plazo}"),
    "kpi.total_anual": ("{v} total · {a} anual", "{v} total · {a} per year"),
    "kpi.p10_ayuda": (
        "Solo 1 de cada 10 escenarios termina por debajo de este valor.",
        "Only 1 in 10 scenarios ends below this value.",
    ),
    "kpi.p50_ayuda": (
        "La mitad de los escenarios termina arriba y la mitad abajo.",
        "Half of the scenarios end above and half below.",
    ),
    "kpi.p90_ayuda": (
        "Solo 1 de cada 10 escenarios termina por encima de este valor.",
        "Only 1 in 10 scenarios ends above this value.",
    ),
    "kpi.prob": ("Probabilidad de perder", "Probability of loss"),
    "kpi.prob_delta": (
        "{f} {n} de cada 10 escenarios terminan con menos de lo invertido",
        "{f} {n} in 10 scenarios end below the amount invested",
    ),
    "sim.moneda_t": ("Moneda · {moneda}", "Currency · {moneda}"),
    "sim.horizonte_t": ("Horizonte · {h}", "Horizon · {h}"),
    "sim.largo_plazo": ("largo plazo", "long term"),
    "sim.expl_largo": (
        "Proyección a varios años: el primer año usa el modelo de 12 meses con las condiciones "
        "actuales y los siguientes, cuantiles históricos. El rango P10–P90 se ensancha con el "
        "plazo, pero por año la incertidumbre relativa es menor: los años buenos y malos "
        "tienden a compensarse.",
        "Multi-year projection: the first year uses the 12-month model with current "
        "conditions and the following years, historical quantiles. The P10–P90 range widens "
        "with the term, but per year the relative uncertainty is lower: good and bad years "
        "tend to offset each other.",
    ),
    "sim.expl_corto": (
        "El corto plazo usa un modelo distinto, entrenado para el rendimiento de 1 o 3 meses "
        "con variables técnicas (impulso de las últimas semanas, RSI, distancia a la media de "
        "20 días, volatilidad reciente, correlación y beta). El rango en dinero es más "
        "estrecho porque hay menos tiempo, pero la incertidumbre relativa es mayor: en pocas "
        "semanas domina el ruido del mercado y la mediana dice poco; fíjate en el rango "
        "P10–P90 y en la probabilidad de perder.",
        "The short term uses a different model, trained for 1- or 3-month returns with "
        "technical variables (momentum of recent weeks, RSI, distance to the 20-day average, "
        "recent volatility, correlation and beta). The money range is narrower because there "
        "is less time, but relative uncertainty is higher: over a few weeks market noise "
        "dominates and the median says little; focus on the P10–P90 range and the "
        "probability of loss.",
    ),
    "sim.vs": ("¿Le gana a la inflación y a CETES?", "Does it beat inflation and CETES?"),
    "sim.kpi.necesitas": (
        "Necesitas para no perder poder de compra",
        "Needed to keep purchasing power",
    ),
    "sim.kpi.necesitas_delta": (
        "inflación México {pi} anual × {plazo}",
        "Mexico inflation {pi} per year × {plazo}",
    ),
    "sim.kpi.necesitas_ayuda": (
        "Monto que compra lo mismo que hoy al final del plazo.",
        "Amount that buys the same as today at the end of the term.",
    ),
    "sim.kpi.vs_inflacion": ("Escenario central vs inflación", "Central scenario vs inflation"),
    "sim.kpi.le_gana": ("▲ Le gana", "▲ Beats it"),
    "sim.kpi.no_le_gana": ("▼ No le gana", "▼ Does not beat it"),
    "sim.kpi.real_plazo": ("{v} real en el plazo", "{v} real over the term"),
    "sim.kpi.valor_real": ("Valor real final (CETES)", "Final real value (CETES)"),
    "sim.kpi.valor_real_delta": (
        "tasa {tasa}% descontando inflación",
        "rate {tasa}% after inflation",
    ),
    "sim.kpi.vs_cetes": ("Central vs CETES 28", "Central vs CETES 28"),
    "sim.kpi.pts": ("{f} {v} pts", "{f} {v} pts"),
    "sim.kpi.vs_cetes_delta": ("{inst} {a} vs CETES {b}", "{inst} {a} vs CETES {b}"),
    "sim.kpi.activa": (
        "activa la comparación en los filtros",
        "turn on the comparison in the filters",
    ),
    "tabla.escenario": ("Escenario", "Scenario"),
    "tabla.p10": ("Pesimista P10", "Pessimistic P10"),
    "tabla.p50": ("Central P50", "Central P50"),
    "tabla.p90": ("Optimista P90", "Optimistic P90"),
    "tabla.valor_final": ("Valor final ({moneda})", "Final value ({moneda})"),
    "tabla.rend_total": ("Rend. total", "Total return"),
    "tabla.rend_real": ("Rend. real", "Real return"),
    "tabla.vs_inflacion": ("vs inflación", "vs inflation"),
    "tabla.vs_cetes": ("vs CETES 28", "vs CETES 28"),
    "tabla.gana": ("▲ gana", "▲ beats"),
    "tabla.pierde": ("▼ pierde", "▼ loses"),
    "sim.nota_monedas": (
        "La comparación contra CETES y contra la inflación de México se hace en porcentaje "
        "con el mismo monto: CETES está en pesos y este instrumento en dólares, sin efecto "
        "del tipo de cambio.",
        "The comparison against CETES and Mexican inflation is made in percent with the same "
        "amount: CETES is in pesos and this instrument in dollars, without the exchange-rate "
        "effect.",
    ),
    "sim.supuestos": ("Supuestos del cálculo", "Calculation assumptions"),
    "sim.id": ("Id de la simulación: {id}", "Simulation id: {id}"),
    "sim.ir_asistente": (
        "Pide al asistente que te lo explique",
        "Ask the assistant to explain it",
    ),
    "graf.trayectorias": ("Trayectorias simuladas", "Simulated paths"),
    "graf.rango": (
        "Rango P10–P90 (8 de cada 10 escenarios)",
        "P10–P90 range (8 in 10 scenarios)",
    ),
    "graf.p90": ("▲ Optimista (P90)", "▲ Optimistic (P90)"),
    "graf.p10": ("▼ Pesimista (P10)", "▼ Pessimistic (P10)"),
    "graf.p50": ("● Central (P50)", "● Central (P50)"),
    "graf.inflacion": (
        "Inflación México (mismo poder de compra)",
        "Mexico inflation (same purchasing power)",
    ),
    "graf.cetes": ("CETES 28 (mismo monto, MXN)", "CETES 28 (same amount, MXN)"),
    "graf.monto_inicial": ("Monto inicial", "Initial amount"),
    "graf.valor": ("Valor ({moneda})", "Value ({moneda})"),
}

_COMPARADOR: dict[str, tuple[str, str]] = {
    "comp.subtitulo": (
        "Comparador · mismos monto y plazo, distintos instrumentos",
        "Comparator · same amount and term, different instruments",
    ),
    "comp.filtros": ("Comparador", "Comparator"),
    "comp.titulo_sesgo": (
        "Acciones individuales · sesgo de supervivencia y riesgo concentrado",
        "Single stocks · survivorship bias and concentrated risk",
    ),
    "comp.orden": ("Ordenar resultados por", "Sort results by"),
    "comp.orden.p50": ("Central (P50)", "Central (P50)"),
    "comp.orden.prob": ("Probabilidad de pérdida", "Probability of loss"),
    "comp.orden.p10": ("Pesimista (P10)", "Pessimistic (P10)"),
    "comp.ninguno": (
        "Ningún instrumento cumple los filtros elegidos. Quita alguno para continuar.",
        "No instrument matches the selected filters. Remove one to continue.",
    ),
    "comp.corto_usa_largo": (
        "{motivo} Mientras tanto, la comparación usa el largo plazo.",
        "{motivo} Meanwhile, the comparison uses the long term.",
    ),
    "comp.instrumentos": ("Instrumentos a comparar", "Instruments to compare"),
    "comp.monto": ("Monto", "Amount"),
    "comp.comparar": ("Comparar", "Compare"),
    "comp.omitidas": (
        "Las acciones individuales solo tienen proyección de largo plazo; se omiten de esta "
        "comparación de corto plazo: {claves}. Elige el largo plazo para verlas junto a los "
        "demás instrumentos.",
        "Single stocks only have a long-term projection; they are left out of this "
        "short-term comparison: {claves}. Choose the long term to see them alongside the "
        "other instruments.",
    ),
    "comp.omitidas_t": ("Acciones · solo largo plazo", "Stocks · long term only"),
    "comp.elige": (
        "Elige al menos un instrumento y presiona «Comparar».",
        "Choose at least one instrument and press “Compare”.",
    ),
    "comp.simulando": (
        "Simulando escenarios de cada instrumento…",
        "Simulating scenarios for each instrument…",
    ),
    "comp.lado": (
        "Lado a lado · monto {monto} · {plazo}",
        "Side by side · amount {monto} · {plazo}",
    ),
    "comp.corto_sufijo": (" · corto plazo", " · short term"),
    "comp.accion": (" · acción", " · stock"),
    "comp.kpi_delta": (
        "{v} central · prob. pérdida {p}",
        "{v} central · loss prob. {p}",
    ),
    "comp.mezcla": (
        "Mezclas instrumentos en dólares (USD) y en pesos (MXN): compáralos por el "
        "rendimiento en porcentaje, no por el valor final. Los índices y ETFs no incluyen "
        "dividendos ni el efecto del tipo de cambio.",
        "You are mixing instruments in dollars (USD) and pesos (MXN): compare them by percent "
        "return, not by final value. Indices and ETFs exclude dividends and the "
        "exchange-rate effect.",
    ),
    "comp.mezcla_acciones": (
        " Los precios de las acciones sí incluyen dividendos reinvertidos.",
        " Stock prices do include reinvested dividends.",
    ),
    "comp.mapa": (
        "Mapa riesgo-rendimiento · perfiles por K-Means",
        "Risk-return map · K-Means profiles",
    ),
    "comp.km_nota": (
        "Se agruparon ventanas móviles de 3 años de cada instrumento con K-Means (k = {k}) "
        "usando rendimiento, volatilidad, caída máxima y Sharpe. {just}",
        "Rolling 3-year windows of each instrument were clustered with K-Means (k = {k}) "
        "using return, volatility, maximum drawdown and Sharpe. {just}",
    ),
    "comp.km_t": ("¿Cómo se obtiene el perfil?", "How is the profile obtained?"),
    "comp.km_adv": ("Advertencia del agrupamiento", "Clustering warning"),
    "comp.km_no": (
        "Las métricas del agrupamiento no están disponibles en este momento.",
        "The clustering metrics are not available right now.",
    ),
    "comp.mapa_nota": (
        "Cada punto es un instrumento: más a la derecha = más volátil (más riesgo); más arriba "
        "= más rendimiento histórico. El color y la forma indican el perfil: {leyenda}. "
        "Rendimientos pasados no garantizan rendimientos futuros.",
        "Each point is an instrument: further right = more volatile (more risk); higher = "
        "more historical return. Color and shape show the profile: {leyenda}. Past returns "
        "do not guarantee future returns.",
    ),
    "graf.rango_corto": ("Rango P10–P90", "P10–P90 range"),
    "graf.central": ("Central (P50)", "Central (P50)"),
    "graf.rend_total_eje": (
        "Rendimiento total al final del plazo (%)",
        "Total return at the end of the term (%)",
    ),
    "graf.perfil": ("Perfil {perfil}", "{perfil} profile"),
    "graf.hover_mapa": (
        "<b>%{{text}}</b> · %{{customdata[2]}}<br>Volatilidad %{{x:.1f}}%<br>"
        "Rendimiento %{{y:.1f}}%<br>Sharpe %{{customdata[0]:.2f}}<br>"
        "Caída máx. %{{customdata[1]:.1%}}<extra></extra>",
        "<b>%{{text}}</b> · %{{customdata[2]}}<br>Volatility %{{x:.1f}}%<br>"
        "Return %{{y:.1f}}%<br>Sharpe %{{customdata[0]:.2f}}<br>"
        "Max drawdown %{{customdata[1]:.1%}}<extra></extra>",
    ),
    "graf.riesgo_eje": ("Riesgo: volatilidad anual (%)", "Risk: annual volatility (%)"),
    "graf.rend_eje": ("Rendimiento anual histórico (%)", "Historical annual return (%)"),
    "graf.ventanas": ("% de ventanas de 3 años", "% of 3-year windows"),
    "graf.hover_ventanas": (
        "%{{y}}: %{{x:.0f}}% de las ventanas",
        "%{{y}}: %{{x:.0f}}% of windows",
    ),
}

_ASISTENTE: dict[str, tuple[str, str]] = {
    "asis.subtitulo": (
        "Asistente IA · tu resultado explicado en lenguaje sencillo",
        "AI assistant · your result explained in plain language",
    ),
    "asis.filtros": ("Asistente", "Assistant"),
    "asis.filtro_inst": ("Instrumento", "Instrument"),
    "asis.todos": ("Todos", "All"),
    "asis.id": ("Abrir simulación por id", "Open simulation by id"),
    "asis.id_ph": ("p. ej. 3f2b8c1e-6a4d-…", "e.g. 3f2b8c1e-6a4d-…"),
    "asis.id_ayuda": (
        "El id aparece en «Supuestos del cálculo» del simulador.",
        "The id appears under “Calculation assumptions” in the simulator.",
    ),
    "asis.id_invalido": (
        "El id no tiene un formato válido (debe ser un UUID).",
        "The id does not have a valid format (it must be a UUID).",
    ),
    "asis.no_encontrada": ("No se encontró la simulación", "Simulation not found"),
    "asis.sin_sim": (
        "Aún no hay simulaciones en esta sesión",
        "There are no simulations in this session yet",
    ),
    "asis.sin_sim_nota": (
        "Haz una simulación rápida aquí o en el Simulador y el asistente te la explicará.",
        "Run a quick simulation here or in the Simulator and the assistant will explain it.",
    ),
    "asis.sin_coincidencias": (
        "Ninguna simulación de la sesión coincide con el filtro de instrumento.",
        "No simulation in this session matches the instrument filter.",
    ),
    "asis.simulacion": ("Simulación a explicar", "Simulation to explain"),
    "asis.resultado": ("Resultado que se explica", "Result being explained"),
    "asis.sesgo_t": (
        "Acción individual · sesgo de supervivencia",
        "Single stock · survivorship bias",
    ),
    "asis.prob": ("Prob. de perder", "Prob. of loss"),
    "asis.alta": ("▼ alta", "▼ high"),
    "asis.baja": ("▲ baja", "▲ low"),
    "asis.explicacion": ("Explicación", "Explanation"),
    "asis.redactando": ("Redactando la explicación…", "Writing the explanation…"),
    "asis.badge_llm": ("Generado con IA (Gemini)", "AI-generated (Gemini)"),
    "asis.badge_plantilla": (
        "Explicación automática (plantilla)",
        "Automatic explanation (template)",
    ),
    "asis.pie_llm": (
        "Texto redactado por un modelo de lenguaje a partir de los números de la simulación.",
        "Text written by a language model from the simulation's numbers.",
    ),
    "asis.pie_plantilla": (
        "Explicación automática generada con una plantilla a partir de los números de la "
        "simulación (el modelo de lenguaje no está disponible en este momento).",
        "Automatic explanation generated from a template using the simulation's numbers (the "
        "language model is not available right now).",
    ),
    "asis.regenerar": ("Volver a generar", "Regenerate"),
}

_MODELO: dict[str, tuple[str, str]] = {
    "mod.subtitulo": (
        "Cómo se construyó y evaluó el modelo · transparencia para el jurado",
        "How the model was built and evaluated · transparency for the jury",
    ),
    "mod.filtros": ("Modelo", "Model"),
    "mod.grupo.global": ("Global (ambos índices)", "Global (both indices)"),
    "mod.grupo.^GSPC": ("S&P 500", "S&P 500"),
    "mod.grupo.^IXIC": ("Nasdaq", "Nasdaq"),
    "mod.indice": ("Índice evaluado", "Evaluated index"),
    "mod.conjuntos": ("Conjuntos de variables", "Feature sets"),
    "mod.rango_k": ("Rango de k (K-Means)", "Range of k (K-Means)"),
    "mod.top_shap": ("Variables en SHAP", "Variables in SHAP"),
    "mod.b.produccion": ("Producción: {v}", "Production: {v}"),
    "mod.b.validas": ("Métricas válidas: {v}", "Valid metrics: {v}"),
    "mod.b.test": ("Test {a} → {b}", "Test {a} → {b}"),
    "mod.b.objetivo": ("Objetivo: {v}", "Target: {v}"),
    "mod.pocas": ("En pocas palabras", "In a nutshell"),
    "mod.lectura_t": (
        "Lectura honesta del desempeño en test",
        "Honest reading of test performance",
    ),
    "mod.nota_t": (
        "¿Por qué producción usa otra versión?",
        "Why does production use another version?",
    ),
    "mod.kpi.pinball": ("Pinball media (↓ mejor)", "Mean pinball (↓ better)"),
    "mod.kpi.p10": ("Pinball P10 · cola baja", "Pinball P10 · lower tail"),
    "mod.kpi.p90": ("Pinball P90 · cola alta", "Pinball P90 · upper tail"),
    "mod.kpi.cob": ("Cobertura P10–P90 (meta 80 %)", "P10–P90 coverage (target 80%)"),
    "mod.kpi.delta": ("{v} · baseline {b}", "{v} · baseline {b}"),
    "mod.glosario_t": (
        "¿Qué significa cada métrica? (explicación sencilla)",
        "What does each metric mean? (plain explanation)",
    ),
    "mod.glosario": (
        "- **Baseline:** predecir con los cuantiles históricos del índice (lo que pasó en el "
        "pasado), sin machine learning. Es la vara contra la que se mide el modelo.\n"
        "- **RMSE:** error promedio de la predicción central; menor es mejor.\n"
        "- **R²:** qué tanto explica el modelo la variación; 1 es perfecto, 0 equivale a "
        "predecir el promedio y negativo significa peor que el promedio del periodo.\n"
        "- **Pinball loss:** error propio de los cuantiles (P10, P50, P90): castiga más "
        "quedarse corto en el lado equivocado. Menor es mejor.\n"
        "- **Cobertura P10–P90:** porcentaje de casos reales que cayeron dentro del rango "
        "pesimista-optimista. Lo ideal es 80 %: mucho más significa un rango demasiado ancho "
        "(poco informativo) y mucho menos, uno demasiado optimista.",
        "- **Baseline:** predicting with the index's historical quantiles (what happened in "
        "the past), without machine learning. It is the yardstick the model is measured "
        "against.\n"
        "- **RMSE:** average error of the central prediction; lower is better.\n"
        "- **R²:** how much of the variation the model explains; 1 is perfect, 0 equals "
        "predicting the average and negative means worse than the period average.\n"
        "- **Pinball loss:** the error specific to quantiles (P10, P50, P90): it penalizes "
        "falling short on the wrong side more. Lower is better.\n"
        "- **P10–P90 coverage:** percentage of real cases that fell inside the "
        "pessimistic-optimistic range. The ideal is 80%: much more means a range that is too "
        "wide (not informative) and much less, one that is too optimistic.",
    ),
    "mod.test_t": (
        "Test fuera de muestra · {grupo} · modelo vs baseline",
        "Out-of-sample test · {grupo} · model vs baseline",
    ),
    "mod.leyenda_mejor": (
        "▲ Modelo = el modelo es mejor en esa métrica · ▼ Baseline = el baseline es mejor.",
        "▲ Model = the model is better on that metric · ▼ Baseline = the baseline is better.",
    ),
    "mod.pinball_eje": ("Pinball loss (↓ mejor)", "Pinball loss (↓ better)"),
    "mod.wf_t": (
        "Validación walk-forward (sin mezclar futuro con pasado)",
        "Walk-forward validation (no mixing of future and past)",
    ),
    "mod.sin_val": (
        "No hay métricas de validación disponibles.",
        "No validation metrics are available.",
    ),
    "mod.wf_nota": (
        "El modelo se entrenó con datos del pasado y se validó en ventanas posteriores, en "
        "orden cronológico (TimeSeriesSplit con hueco de 1 año entre entrenamiento y "
        "validación), sin barajar los datos. Así se evita usar información del futuro. Al "
        "final se reservaron los últimos 3 años como test, que no se tocaron hasta el final. "
        "Criterio para elegir variables: {criterio}.",
        "The model was trained on past data and validated on later windows, in chronological "
        "order (TimeSeriesSplit with a 1-year gap between training and validation), without "
        "shuffling. This avoids using information from the future. The last 3 years were "
        "held out as the test set and were not touched until the end. Feature selection "
        "criterion: {criterio}.",
    ),
    "mod.wf_t2": ("¿Cómo se validó?", "How was it validated?"),
    "mod.conj.conjunto": ("Conjunto", "Set"),
    "mod.conj.elegido": (" ★ elegido", " ★ chosen"),
    "mod.conj.variables": ("Variables", "Variables"),
    "mod.conj.val_modelo": ("Validación · modelo", "Validation · model"),
    "mod.conj.val_baseline": ("Validación · baseline", "Validation · baseline"),
    "mod.conj.val_mejor": ("Validación · mejor", "Validation · better"),
    "mod.conj.test_modelo": ("Test · modelo", "Test · model"),
    "mod.conj.test_baseline": ("Test · baseline", "Test · baseline"),
    "mod.conj.test_mejor": ("Test · mejor", "Test · better"),
    "mod.conj.t": (
        "**Conjuntos de variables candidatos · pinball media**",
        "**Candidate feature sets · mean pinball**",
    ),
    "mod.conj.pie": (
        "A: todas las variables · B: sin tasa objetivo (más historia) · C: B sin niveles de "
        "tasas. Se elige en validación, nunca mirando el test.",
        "A: all variables · B: without the policy rate (longer history) · C: B without rate "
        "levels. Chosen in validation, never looking at the test.",
    ),
    "mod.shap_t": (
        "¿Qué variables pesan más? · importancia SHAP global",
        "Which variables matter most? · global SHAP importance",
    ),
    "mod.shap_nota": (
        "SHAP mide cuánto mueve cada variable la predicción del modelo, en promedio. Las "
        "condiciones macro (tipo de cambio, tasas e inflación) dominan sobre las variables de "
        "precio del propio índice.",
        "SHAP measures how much each variable moves the model's prediction, on average. "
        "Macro conditions (exchange rate, interest rates and inflation) dominate over the "
        "index's own price variables.",
    ),
    "mod.shap_leer": ("Cómo leerlo", "How to read it"),
    "mod.shap_sin": ("Sin datos de SHAP.", "No SHAP data."),
    "mod.var_tecnica": ("variable técnica", "technical variable"),
    "var.fix_ret_12m": (
        "Cambio del tipo de cambio peso-dólar en 12 meses",
        "12-month change in the peso-dollar exchange rate",
    ),
    "var.us10y": ("Tasa del bono a 10 años de EUA", "US 10-year bond yield"),
    "var.cetes28": ("Tasa de CETES 28", "CETES 28 rate"),
    "var.spread_mx_us": ("Diferencial de tasas México − EUA", "Mexico − US rate spread"),
    "var.inflacion_anual": ("Inflación anual de México", "Mexico annual inflation"),
    "var.fed_funds": ("Tasa de fondos federales de EUA", "US federal funds rate"),
    "var.tasa_real_mx": (
        "Tasa real de México (CETES − inflación)",
        "Mexico real rate (CETES − inflation)",
    ),
    "var.inflacion_mensual": ("Inflación mensual de México", "Mexico monthly inflation"),
    "var.vix": ("Índice de volatilidad del mercado", "Market volatility index"),
    "var.ret_1m": ("Rendimiento del último mes", "Last month's return"),
    "var.dist_sma50": ("Distancia a la media móvil de 50 días", "Distance to the 50-day average"),
    "var.drawdown_max": ("Caída desde el máximo", "Drawdown from the peak"),
    "mod.corto_t": (
        "Corto plazo · 1 y 3 meses · test único",
        "Short term · 1 and 3 months · single test",
    ),
    "mod.corto_b": (
        "Test evaluado una sola vez, sin recalibrar",
        "Test evaluated once, no recalibration",
    ),
    "mod.corto.horizonte": ("Horizonte", "Horizon"),
    "mod.corto.alternativa": ("Alternativa", "Alternative"),
    "mod.corto.pinball": ("Pinball media (test) ↓", "Mean pinball (test) ↓"),
    "mod.corto.cob_test": ("Cobertura P10–P90 (test)", "P10–P90 coverage (test)"),
    "mod.corto.cob_val": ("Cobertura (validación)", "Coverage (validation)"),
    "mod.corto.rmse": ("RMSE (test)", "RMSE (test)"),
    "mod.corto.r2": ("R² (test)", "R² (test)"),
    "mod.corto.pie": (
        "Cobertura nominal del intervalo P10–P90: {cob}. Conjunto elegido en validación: {lista}.",
        "Nominal coverage of the P10–P90 interval: {cob}. Set chosen in validation: {lista}.",
    ),
    "mod.corto.kpi": ("Pinball {e} · test", "Pinball {e} · test"),
    "mod.corto.lectura": (
        "Lectura honesta · {d} días hábiles",
        "Honest reading · {d} trading days",
    ),
    "mod.corto.mediana": ("Limitación de la mediana (P50)", "Limitation of the median (P50)"),
    "mod.corto.version": ("¿Qué versión se sirve?", "Which version is served?"),
    "mod.acc_t": (
        "Acciones individuales · MSFT, NVDA y WALMEX.MX",
        "Single stocks · MSFT, NVDA and WALMEX.MX",
    ),
    "mod.acc.version": ("Versión {v}", "Version {v}"),
    "mod.acc.solo_largo": ("Solo largo plazo (12 meses)", "Long term only (12 months)"),
    "mod.acc.sesgo": ("Sesgo de supervivencia", "Survivorship bias"),
    "mod.acc.lectura": (
        "Lectura honesta · test único por acción",
        "Honest reading · single test per stock",
    ),
    "mod.acc.val_t": (
        "**Validación walk-forward · pinball media por alternativa (↓ mejor)**",
        "**Walk-forward validation · mean pinball by alternative (↓ better)**",
    ),
    "mod.acc.sin_val": (
        "No hay métricas de validación de acciones.",
        "There are no stock validation metrics.",
    ),
    "mod.acc.val_pie": (
        "(a) cuantiles históricos propios de cada acción · (b) LightGBM apilado de las 3 "
        "acciones · (c) modelo de índices aplicado a la acción, solo como referencia (vio "
        "esos periodos). ★ = alternativa elegida por acción, solo con validación.",
        "(a) each stock's own historical quantiles · (b) LightGBM stacked over the 3 stocks · "
        "(c) index model applied to the stock, as reference only (it saw those periods). ★ = "
        "alternative chosen per stock, using validation only.",
    ),
    "mod.acc.como": (
        "Para cada acción se eligió, solo con la validación walk-forward, entre su baseline "
        "histórico y el modelo apilado. Después se evaluó el test una sola vez, sin reajustar "
        "nada (regla de validación tras usar el test). Por eso se reporta también cuando la "
        "elección resultó peor en test.",
        "For each stock, the choice between its historical baseline and the stacked model "
        "was made using walk-forward validation only. The test was then evaluated once, "
        "without refitting anything (post-test validation rule). That is why it is also "
        "reported when the choice turned out worse in the test.",
    ),
    "mod.acc.como_t": ("¿Cómo se eligió?", "How was it chosen?"),
    "mod.acc.test_t": (
        "**Test único (fuera de muestra) · alternativa elegida vs baseline**",
        "**Single test (out of sample) · chosen alternative vs baseline**",
    ),
    "mod.acc.sin_test": (
        "No hay métricas de test de acciones.",
        "There are no stock test metrics.",
    ),
    "mod.acc.test_pie": (
        "▲ Modelo = el modelo tiene menos pinball que el baseline · ▼ Baseline = el baseline "
        "es mejor · ■ Usa el baseline = la acción no usa modelo.",
        "▲ Model = the model has lower pinball than the baseline · ▼ Baseline = the baseline "
        "is better · ■ Uses the baseline = the stock does not use a model.",
    ),
    "mod.km_t": ("Perfiles de riesgo · K-Means", "Risk profiles · K-Means"),
    "mod.km_con": (" · con acciones", " · with stocks"),
    "mod.km.vigente": ("K-Means vigente: {v}", "Current K-Means: {v}"),
    "mod.km.con_acciones": ("con acciones", "with stocks"),
    "mod.km.k": ("k = {k}", "k = {k}"),
    "mod.km.fijado": (" · fijado por interpretabilidad", " · fixed for interpretability"),
    "mod.km.optimo": ("Óptimo por métricas: k = {k}", "Optimal by metrics: k = {k}"),
    "mod.km.anterior": ("Anterior (sin acciones): k = {k}", "Previous (without stocks): k = {k}"),
    "mod.km.cambio": (
        "El k elegido cambió al agregar las acciones: revisa las métricas por k.",
        "The chosen k changed when the stocks were added: check the metrics by k.",
    ),
    "mod.km.porque": (
        "¿Por qué k = {k} y no el óptimo por métricas?",
        "Why k = {k} and not the metric optimum?",
    ),
    "mod.km.pie": (
        "★ = k usado (k = {k}) · ◇ = óptimo por el criterio combinado de Silueta y "
        "Davies-Bouldin (k = {o}).",
        "★ = k used (k = {k}) · ◇ = optimum by the combined Silhouette and Davies-Bouldin "
        "criterion (k = {o}).",
    ),
    "mod.km.inercia": ("Inercia (codo)", "Inertia (elbow)"),
    "mod.km.silueta": ("Silueta ↑", "Silhouette ↑"),
    "mod.km.db": ("Davies-Bouldin ↓", "Davies-Bouldin ↓"),
    "mod.km.elegido": ("Elegido", "Chosen"),
    "mod.km.usado": ("★ usado", "★ used"),
    "mod.km.optimo_c": ("◇ óptimo", "◇ optimal"),
    "mod.km.nota": (
        "{just} Variables: {vars}. Codo: dónde agregar grupos deja de reducir mucho la "
        "inercia. Silueta (más alta = grupos mejor separados) y Davies-Bouldin (más bajo = "
        "grupos más compactos y distintos).",
        "{just} Variables: {vars}. Elbow: where adding clusters stops reducing inertia much. "
        "Silhouette (higher = better separated clusters) and Davies-Bouldin (lower = more "
        "compact and distinct clusters).",
    ),
    "mod.km.elegido_t": ("k elegido = {k}", "chosen k = {k}"),
    "mod.km.col.instrumento": ("instrumento", "instrument"),
    "mod.km.col.perfil": ("perfil", "profile"),
    "mod.km.col.rend": ("rendimiento anual", "annual return"),
    "mod.km.col.vol": ("volatilidad anual", "annual volatility"),
    "mod.km.col.sharpe": ("sharpe", "sharpe"),
    "mod.km.col.perfil_ant": ("perfil anterior", "previous profile"),
    "mod.km.previo": (
        "K-Means anterior, sin acciones (k = {k})",
        "Previous K-Means, without stocks (k = {k})",
    ),
    "mod.cob_pie": (
        "Cobertura nominal del intervalo P10–P90: {cob}.",
        "Nominal coverage of the P10–P90 interval: {cob}.",
    ),
    "graf.modelo": ("Modelo (LightGBM)", "Model (LightGBM)"),
    "graf.baseline": ("Baseline (histórico)", "Baseline (historical)"),
    "graf.objetivo80": ("Objetivo 80 %", "Target 80%"),
    "graf.casos": ("% de casos dentro de P10–P90", "% of cases inside P10–P90"),
    "graf.shap_eje": (
        "Impacto medio en la predicción |SHAP| (log-rendimiento)",
        "Mean impact on the prediction |SHAP| (log-return)",
    ),
    "graf.codo": ("Codo · inercia (★ = k elegido)", "Elbow · inertia (★ = chosen k)"),
    "graf.silueta": ("Silueta (↑ mejor)", "Silhouette (↑ better)"),
    "graf.db": ("Davies-Bouldin (↓ mejor)", "Davies-Bouldin (↓ better)"),
    "graf.k_elegido": ("k elegido = {k}", "chosen k = {k}"),
    "graf.k_optimo": ("óptimo por métricas = {k}", "metric optimum = {k}"),
}

_ESTRATEGIA: dict[str, tuple[str, str]] = {
    "est.subtitulo": (
        "Estrategia con el escenario pesimista (P10) · backtest histórico educativo",
        "Strategy with the pessimistic scenario (P10) · educational historical backtest",
    ),
    "est.filtros": ("Estrategia", "Strategy"),
    "est.activo": ("Activo", "Asset"),
    "est.moneda": ("Moneda", "Currency"),
    "est.moneda_ayuda": (
        "MXN es el caso principal; USD es una aproximación porque CETES sigue en pesos.",
        "MXN is the main case; USD is an approximation because CETES stays in pesos.",
    ),
    "est.periodo": ("Periodo", "Period"),
    "est.no_disp_t": ("Backtest · aún no disponible", "Backtest · not available yet"),
    "est.combinacion": (
        "La combinación elegida no está en el backtest ({msg}). Prueba con otro activo o moneda.",
        "The selected combination is not in the backtest ({msg}). Try another asset or currency.",
    ),
    "est.combinacion_t": ("Combinación no disponible", "Combination not available"),
    "est.b.regla": ("Regla: P10 a {h} > {u}", "Rule: {h} P10 > {u}"),
    "est.b.fuera": ("Predicciones fuera de muestra", "Out-of-sample predictions"),
    "est.b.umbral": ("Umbral elegido solo con validación", "Threshold chosen with validation only"),
    "est.b.version": ("Versión {v}", "Version {v}"),
    "est.regla_t": ("La regla, en pocas palabras", "The rule, in a nutshell"),
    "est.regla": (
        "Cada fin de mes se mira el escenario pesimista (P10) que el modelo predice para los "
        "próximos {h} del {activo}. Si ese P10 es mejor que {u}, el dinero se queda invertido "
        "en el índice; si es peor, se pasa a CETES 28 hasta el siguiente mes. Cada cambio "
        "entre índice y CETES cuesta 0.1 %.\n"
        "Las predicciones son fuera de muestra: el modelo se reentrena cada año solo con "
        "datos que ya existían en cada fecha. El horizonte y el umbral se eligieron "
        "únicamente con el periodo de validación; el test se evaluó una sola vez con esa "
        "regla congelada.",
        "At each month end we look at the pessimistic scenario (P10) the model predicts for "
        "the next {h} of the {activo}. If that P10 is better than {u}, the money stays "
        "invested in the index; if it is worse, it moves to CETES 28 until the next month. "
        "Each switch between the index and CETES costs 0.1%.\n"
        "Predictions are out of sample: the model is retrained every year using only data "
        "that already existed at each date. The horizon and the threshold were chosen using "
        "the validation period only; the test was evaluated once with that frozen rule.",
    ),
    "est.regla_t2": ("¿Cómo decide la estrategia?", "How does the strategy decide?"),
    "est.usd": (
        "Vista en dólares: es una aproximación de sensibilidad, porque CETES sigue siendo un "
        "instrumento en pesos. El caso principal es MXN.",
        "Dollar view: it is a sensitivity approximation, because CETES is still a peso "
        "instrument. The main case is MXN.",
    ),
    "est.usd_t": ("USD es aproximado", "USD is approximate"),
    "est.indicadores": ("Indicadores · {p}", "Indicators · {p}"),
    "est.ver.empata": ("■ Empata", "■ Ties"),
    "est.ver.gana": ("▲ Gana", "▲ Wins"),
    "est.ver.pierde": ("▼ Pierde", "▼ Loses"),
    "est.ver.sin": ("— Sin datos", "— No data"),
    "est.kpi.vs": (
        "Estrategia vs comprar y mantener ({p})",
        "Strategy vs buy and hold ({p})",
    ),
    "est.kpi.vs_delta": ("Rend. anual {a} vs {b}", "Annual return {a} vs {b}"),
    "est.kpi.sharpe": ("Sharpe de la estrategia", "Strategy Sharpe"),
    "est.kpi.igual": ("■ igual", "■ equal"),
    "est.kpi.mayor": ("▲ mayor", "▲ higher"),
    "est.kpi.menor": ("▼ menor", "▼ lower"),
    "est.kpi.ref": ("{j} · comprar y mantener {v}", "{j} · buy and hold {v}"),
    "est.kpi.caida": ("Caída máxima de la estrategia", "Strategy max drawdown"),
    "est.kpi.menor_caida": ("▲ menor caída", "▲ smaller drawdown"),
    "est.kpi.mayor_caida": ("▼ mayor", "▼ larger"),
    "est.kpi.salidas": ("Salidas del mercado", "Market exits"),
    "est.kpi.salidas_delta": (
        "{m} meses en CETES · {o} operaciones",
        "{m} months in CETES · {o} trades",
    ),
    "est.kpi.nunca": ("Nunca salió del índice.", "Never left the index."),
    "est.lectura_t": (
        "Lectura honesta (generada desde los números)",
        "Honest reading (generated from the numbers)",
    ),
    "est.lectura_tit": ("{p} · {activo} en {moneda}", "{p} · {activo} in {moneda}"),
    "est.clave_filtro": (
        "El P10 funciona como filtro de estrés extremo, no como market timing: la regla casi "
        "nunca opera y solo saca el dinero del índice cuando el escenario pesimista es muy "
        "malo. Umbrales más exigentes (más cercanos a 0 %) generan muchas operaciones y, "
        "después de costos, empeoran el resultado en validación.",
        "The P10 works as an extreme-stress filter, not as market timing: the rule almost "
        "never trades and only takes the money out of the index when the pessimistic "
        "scenario is very bad. Stricter thresholds (closer to 0%) generate many trades and, "
        "after costs, worsen the validation result.",
    ),
    "est.clave_timing": (
        "Con este activo y moneda la regla opera con frecuencia: se parece más a market "
        "timing que a un filtro de estrés extremo. Revisa la tabla: cada cambio cuesta 0.1 %.",
        "With this asset and currency the rule trades often: it looks more like market "
        "timing than an extreme-stress filter. Check the table: each switch costs 0.1%.",
    ),
    "est.clave_t": ("La idea clave", "The key idea"),
    "est.conclusion_t": ("Conclusión del backtest (API)", "Backtest conclusion (API)"),
    "est.curva_t": ("Curva de capital · base 100 · {p}", "Equity curve · base 100 · {p}"),
    "est.curva_pie": (
        "Franjas ámbar y marcas ■: meses en que la estrategia estuvo en CETES (fuera del índice). ",
        "Amber bands and ■ marks: months when the strategy was in CETES (out of the index). ",
    ),
    "est.curva_pie_ambos": (
        "Con ambos periodos, el test continúa desde el último valor de validación (los meses "
        "entre ambos se omiten por la purga del horizonte) y el eje está en escala "
        "logarítmica.",
        "With both periods, the test continues from the last validation value (the months in "
        "between are skipped because of the horizon purge) and the axis is logarithmic.",
    ),
    "est.metricas_t": (
        "Métricas · ▲▼ respecto a comprar y mantener",
        "Metrics · ▲▼ relative to buy and hold",
    ),
    "est.metricas_periodo": ("**{p}** · {a} → {b} · {n} meses", "**{p}** · {a} → {b} · {n} months"),
    "est.metricas_pie": (
        "▲ mejor / ▼ peor / = igual frente a comprar y mantener. En volatilidad, menor es "
        "mejor; en caída máxima, más cercana a 0 % es mejor. El Sharpe de CETES no aplica (es "
        "la tasa libre de riesgo).",
        "▲ better / ▼ worse / = equal versus buy and hold. For volatility, lower is better; "
        "for max drawdown, closer to 0% is better. CETES Sharpe does not apply (it is the "
        "risk-free rate).",
    ),
    "est.rejilla_t": (
        "Cómo se eligió el umbral · rejilla de validación",
        "How the threshold was chosen · validation grid",
    ),
    "est.rejilla_pie": (
        "Cada punto es una regla candidata evaluada solo en validación (Sharpe en MXN). El "
        "criterio suaviza entre umbrales vecinos y penaliza operar más de 4 veces al año.",
        "Each point is a candidate rule evaluated only in validation (Sharpe in MXN). The "
        "criterion smooths across neighboring thresholds and penalizes trading more than 4 "
        "times a year.",
    ),
    "est.supuestos_t": ("Supuestos del backtest", "Backtest assumptions"),
    "est.sup.moneda": (
        "- **Moneda:** el caso principal es MXN (índice convertido con el tipo de cambio FIX y "
        "CETES en pesos); USD es una aproximación.",
        "- **Currency:** the main case is MXN (index converted with the FIX exchange rate and "
        "CETES in pesos); USD is an approximation.",
    ),
    "est.sup.indice": (
        "- **Índice de precio:** S&P 500 y Nasdaq sin dividendos; la estrategia y comprar y "
        "mantener quedan por debajo de un fondo real, lo que favorece relativamente a CETES.",
        "- **Price index:** S&P 500 and Nasdaq without dividends; the strategy and buy and "
        "hold fall below a real fund, which relatively favors CETES.",
    ),
    "est.sup.costos": (
        "- **Costos:** 0.1 % por cada cambio entre índice y CETES; sin impuestos ni comisiones "
        "de custodia.",
        "- **Costs:** 0.1% per switch between the index and CETES; no taxes or custody fees.",
    ),
    "est.periodo.ambos": ("Validación + test", "Validation + test"),
    "est.periodo.validacion": (
        "Validación (elección del umbral)",
        "Validation (threshold selection)",
    ),
    "est.periodo.test": ("Test (evaluado una sola vez)", "Test (evaluated only once)"),
    "est.nombre.validacion": ("Validación", "Validation"),
    "est.nombre.test": ("Test", "Test"),
    "est.serie.estrategia": ("Estrategia P10", "P10 strategy"),
    "est.serie.comprar_mantener": ("Comprar y mantener", "Buy and hold"),
    "est.serie.cetes": ("100 % CETES", "100% CETES"),
    "est.metrica.rendimiento_anualizado": ("Rendimiento anualizado", "Annualized return"),
    "est.metrica.volatilidad_anualizada": ("Volatilidad anualizada", "Annualized volatility"),
    "est.metrica.sharpe": ("Sharpe (sobre CETES)", "Sharpe (over CETES)"),
    "est.metrica.caida_maxima": ("Caída máxima", "Max drawdown"),
    "est.metrica.operaciones": ("Operaciones", "Trades"),
    "est.metrica.pct_meses_invertido": ("% de meses invertido", "% of months invested"),
    "est.metrica.rendimiento_acumulado": ("Rendimiento acumulado", "Cumulative return"),
    "est.cmp.mejor": ("▲ mejor", "▲ better"),
    "est.cmp.peor": ("▼ peor", "▼ worse"),
    "est.cmp.igual": ("= igual", "= equal"),
    "est.episodio": (
        "{n} {unidad} en CETES ({rango}; señal al cierre de {senal})",
        "{n} {unidad} in CETES ({rango}; signal at the close of {senal})",
    ),
    "est.rango": ("{a} a {b}", "{a} to {b}"),
    "est.unidad.mes": ("mes", "month"),
    "est.unidad.meses": ("meses", "months"),
    "est.cetes.ambas": (
        "Ambas superan a CETES ({c} anual).",
        "Both beat CETES ({c} per year).",
    ),
    "est.cetes.ninguna": (
        "Ninguna supera a CETES ({c} anual) en este periodo.",
        "Neither beats CETES ({c} per year) in this period.",
    ),
    "est.cetes.solo": (
        "Solo «{g}» supera a CETES ({c} anual).",
        "Only “{g}” beats CETES ({c} per year).",
    ),
    "est.lec.sin": (
        "{p}: el backtest no trae métricas para este periodo.",
        "{p}: the backtest has no metrics for this period.",
    ),
    "est.lec.cabecera": ("{p} ({rango}, {n} meses):", "{p} ({rango}, {n} months):"),
    "est.lec.detalle": (
        "Sharpe {se} vs {sb}; caída máxima {ce} vs {cb}.",
        "Sharpe {se} vs {sb}; max drawdown {ce} vs {cb}.",
    ),
    "est.lec.empata": (
        "■ la estrategia EMPATA con comprar y mantener.",
        "■ the strategy TIES with buy and hold.",
    ),
    "est.lec.gana": (
        "▲ la estrategia le GANA a comprar y mantener.",
        "▲ the strategy BEATS buy and hold.",
    ),
    "est.lec.pierde": (
        "▼ la estrategia PIERDE contra comprar y mantener.",
        "▼ the strategy LOSES to buy and hold.",
    ),
    "est.lec.nunca": (
        "La señal nunca se activó: estuvo 100 % invertida todo el periodo, por eso las dos "
        "curvas son la misma.",
        "The signal never triggered: it was 100% invested the whole period, which is why "
        "both curves are the same.",
    ),
    "est.lec.una": ("Salió del mercado una sola vez: {ep}.", "It left the market only once: {ep}."),
    "est.lec.diferencia": (
        "Toda la diferencia viene de ese episodio.",
        "The whole difference comes from that episode.",
    ),
    "est.lec.varias": (
        "Salió del mercado {n} veces ({m} meses en CETES en total); la primera: {ep}.",
        "It left the market {n} times ({m} months in CETES in total); the first: {ep}.",
    ),
    "est.lec.ojo": (
        "Ojo: esta ventaja está sobreestimada, porque el umbral se eligió con este mismo "
        "periodo; la prueba justa es el test.",
        "Note: this advantage is overstated, because the threshold was chosen on this same "
        "period; the fair check is the test.",
    ),
    "est.graf.hover": (
        "{serie} · {p}: %{{y:,.1f}}<extra></extra>",
        "{serie} · {p}: %{{y:,.1f}}<extra></extra>",
    ),
    "est.graf.fuera": ("■ Mes en CETES (fuera del índice)", "■ Month in CETES (out of the index)"),
    "est.graf.fuera_hover": (
        "■ En CETES: %{{customdata}}<extra></extra>",
        "■ In CETES: %{{customdata}}<extra></extra>",
    ),
    "est.graf.inicio_test": (
        "Inicio del test (evaluado una vez) │",
        "Test start (evaluated once) │",
    ),
    "est.graf.capital": ("Capital (base 100, {moneda})", "Capital (base 100, {moneda})"),
    "est.graf.fin_mes": ("Fin de mes", "Month end"),
    "est.graf.horizonte": ("Horizonte {h}", "Horizon {h}"),
    "est.graf.elegido": (" (elegido)", " (chosen)"),
    "est.graf.hover_rejilla": (
        "Umbral P10 > %{{x:.1f}}%<br>Sharpe %{{y:.2f}}<br>Operaciones %{{customdata}}"
        "<extra></extra>",
        "P10 threshold > %{{x:.1f}}%<br>Sharpe %{{y:.2f}}<br>Trades %{{customdata}}<extra></extra>",
    ),
    "est.graf.elegido_ann": ("▲ Elegido: P10 > {u}%", "▲ Chosen: P10 > {u}%"),
    "est.graf.cm": ("Comprar y mantener ({s})", "Buy and hold ({s})"),
    "est.graf.sharpe_val": ("Sharpe en validación", "Validation Sharpe"),
    "est.graf.puntaje_val": ("Puntaje en validación", "Validation score"),
    "est.graf.umbral": ("Umbral del P10 predicho (%)", "Predicted P10 threshold (%)"),
}

# Modo básico: lenguaje cotidiano para personas sin experiencia invirtiendo.
_BASICO: dict[str, tuple[str, str]] = {
    "nav.basico": ("Menú", "Menu"),
    "lateral.pagina_principal": ("‹ Volver a la página principal", "‹ Back to the home page"),
    "lateral.modo_basico": ("Modo básico", "Basic mode"),
    "lateral.modo_basico_ayuda": (
        "Muestra solo lo esencial, con palabras sencillas y botones grandes. "
        "Apágalo para volver al modo profesional.",
        "Shows only the essentials, in plain words and with big buttons. "
        "Turn it off to go back to professional mode.",
    ),
    "basico.banner": (
        "Modo básico: solo lo esencial, en palabras sencillas.",
        "Basic mode: just the essentials, in plain words.",
    ),
    "basico.volver": ("Modo profesional", "Professional mode"),
    "basico.ayuda_t": ("Cómo usar esta pantalla", "How to use this screen"),
    # Simulador
    "basico.sim.pasos": (
        "1. Elige en qué quieres invertir.\n2. Escribe cuánto dinero.\n"
        "3. Elige por cuántos años y presiona «Calcular».",
        "1. Choose what you want to invest in.\n2. Type how much money.\n"
        "3. Choose for how many years and press «Calculate».",
    ),
    "basico.sim.instrumento": ("¿En qué quieres invertir?", "What do you want to invest in?"),
    "basico.sim.instrumento_ayuda": (
        "CETES es lo más seguro: es un préstamo al gobierno de México. Los índices (como el "
        "S&P 500) suelen crecer más con los años, pero algunos años bajan.",
        "CETES is the safest: it is a loan to the Mexican government. Indexes (like the "
        "S&P 500) usually grow more over the years, but some years they go down.",
    ),
    "basico.sim.monto": ("¿Cuánto dinero? ({moneda})", "How much money? ({moneda})"),
    "basico.sim.monto_ayuda": (
        "Escribe una cantidad que no vayas a necesitar pronto.",
        "Type an amount you won't need soon.",
    ),
    "basico.sim.plazo": ("¿Por cuántos años?", "For how many years?"),
    "basico.sim.plazo_ayuda": (
        "Entre más años dejes tu dinero, menos probable es que pierdas.",
        "The longer you leave your money, the less likely you are to lose.",
    ),
    "basico.sim.calcular": ("Calcular", "Calculate"),
    "basico.sim.resultado": (
        "{monto} en {inst} durante {plazo}",
        "{monto} in {inst} for {plazo}",
    ),
    "basico.kpi.mal": ("Si te va mal", "If it goes badly"),
    "basico.kpi.mal_ayuda": (
        "En 1 de cada 10 casos podrías terminar con esta cantidad o menos.",
        "In 1 out of 10 cases you could end up with this amount or less.",
    ),
    "basico.kpi.normal": ("Lo más probable", "Most likely"),
    "basico.kpi.normal_ayuda": (
        "La mitad de los casos termina por arriba de esta cantidad y la otra mitad por debajo.",
        "Half of the cases end above this amount and the other half below.",
    ),
    "basico.kpi.bien": ("Si te va bien", "If it goes well"),
    "basico.kpi.bien_ayuda": (
        "En 1 de cada 10 casos podrías terminar con esta cantidad o más.",
        "In 1 out of 10 cases you could end up with this amount or more.",
    ),
    "basico.kpi.perder": ("¿Podrías perder dinero?", "Could you lose money?"),
    "basico.kpi.perder_delta": ("{n} de cada 10 veces", "{n} out of 10 times"),
    "basico.sim.lectura_t": ("En pocas palabras", "In a nutshell"),
    "basico.sim.lectura": (
        "Lo más probable es que termines con {p50}. Si te va mal, podrías quedarte con {p10}; "
        "si te va bien, llegar a {p90}. Hay {prob} de probabilidad de terminar con menos de "
        "lo que invertiste.",
        "Most likely you will end up with {p50}. If it goes badly you could keep {p10}; if it "
        "goes well, reach {p90}. There is a {prob} chance of ending with less than you "
        "invested.",
    ),
    "basico.sim.asistente": ("Pide a la IA que te lo explique", "Ask the AI to explain it"),
    # Comparador
    "basico.comp.pasos": (
        "1. Elige 2 o 3 opciones para comparar.\n2. Escribe cuánto dinero y por cuántos años."
        "\n3. Presiona «Comparar» y mira cuál te deja más y cuál es más arriesgada.",
        "1. Choose 2 or 3 options to compare.\n2. Type how much money and for how many years."
        "\n3. Press «Compare» and see which leaves you more and which is riskier.",
    ),
    "basico.comp.instrumentos": ("¿Qué quieres comparar?", "What do you want to compare?"),
    "basico.comp.instrumentos_ayuda": (
        "Puedes elegir hasta 6 opciones; con 2 o 3 es más fácil comparar.",
        "You can choose up to 6 options; 2 or 3 are easier to compare.",
    ),
    "basico.comp.comparar": ("Comparar", "Compare"),
    # Inicio y asistente
    "basico.inicio.pasos": (
        "Esta pantalla te muestra por qué guardar el dinero sin invertir hace que pierda valor. "
        "Después ve al «Simulador» para ver cuánto podrías ganar o perder.",
        "This screen shows why keeping money without investing makes it lose value. Then go "
        "to the «Simulator» to see how much you could gain or lose.",
    ),
    "basico.asis.pasos": (
        "Elige una de tus simulaciones y la IA te explicará el resultado con palabras sencillas.",
        "Choose one of your simulations and the AI will explain the result in plain words.",
    ),
}

TEXTOS: dict[str, tuple[str, str]] = {
    **_COMUN,
    **_API,
    **_FORMATO,
    **_INICIO,
    **_SIMULADOR,
    **_COMPARADOR,
    **_ASISTENTE,
    **_MODELO,
    **_ESTRATEGIA,
    **_BASICO,
}
