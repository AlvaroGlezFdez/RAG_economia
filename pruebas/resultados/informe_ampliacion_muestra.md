# Informe de la ampliación del corpus (MUESTRA)

- Modo: muestra (2 series, 3 artículos, sin reindexar). Inicio: 2026-12-16 22:46. Fin: 2026-12-16 22:51 (4.6 min).
- Log completo: `logs/pipeline_muestra_20261216_2246.log`.

## Pasos

| Paso | Estado | Duración | Detalle |
|---|---|---|---|
| Medición de partida | ok | 1.7 min |  |
| Descarga de series | ok | 0.3 min |  |
| Descarga de Wikipedia | ok | 0.1 min | 3 nuevos, 0 ya estaban, 0 descartados, 0 fallidos |
| Carga de DuckDB y comprobaciones | ok | 0.5 min |  |
| Medición final | ok | 1.0 min |  |
| Validación | ok | 1.0 min | pruebas/resultados/validacion_20261216_2250_low_gen-desactivado_comp-adaptativo_int-desactivado.xlsx |

## Series y observaciones por fuente

- Descarga FRED: nuevos WTISPLC; ya estaban —; fallidos —.
- Descarga FMI: nuevos WEO; ya estaban —; fallidos —.

| Fuente | Indicadores antes | Indicadores después | Observaciones antes | Observaciones después | Añadidas |
|---|---:|---:|---:|---:|---:|
| BM_FP.CPI.TOTL.ZG | 1 | 1 | 1,061 | 1,061 | +0 |
| BM_GC.DOD.TOTL.GD.ZS | 1 | 1 | 174 | 174 | +0 |
| BM_NY.GDP.MKTP.CD | 1 | 1 | 1,254 | 1,254 | +0 |
| BM_NY.GDP.MKTP.KD.ZG | 1 | 1 | 1,235 | 1,235 | +0 |
| BM_NY.GDP.PCAP.KD | 1 | 1 | 1,254 | 1,254 | +0 |
| BM_SL.UEM.TOTL.ZS | 1 | 1 | 665 | 665 | +0 |
| EUROSTAT_gov_10dd_edpt1 | 1 | 1 | 242 | 242 | +0 |
| EUROSTAT_prc_hicp_ainr | 1 | 1 | 83 | 83 | +0 |
| EUROSTAT_prc_hicp_minr | 1 | 1 | 84 | 84 | +0 |
| FMI_WEO | 0 | 4 | 0 | 26,280 | +26,280 |
| FRED_CPIAUCNS | 1 | 1 | 112 | 112 | +0 |
| FRED_GDPC1 | 1 | 1 | 79 | 79 | +0 |
| FRED_UNRATE | 1 | 1 | 77 | 77 | +0 |
| FRED_WTISPLC | 0 | 1 | 0 | 80 | +80 |
| MPD2023 | 2 | 2 | 3,197 | 30,441 | +27,244 |
| **Total** | 14 | 19 | 9,517 | 63,121 | +53,604 |

Ámbitos: 23 antes, 221 después.

Comprobaciones de DuckDB:

- `OK    duplicados en la clave única: 0`
- `OK    valores no numéricos o no finitos: 0`
- `OK    indicadores sin unidad, tipo_medida o precios: 0`
- `OK    observaciones con indicador inexistente: 0`
- `OK    observaciones con ámbito inexistente: 0`
- `OK    observaciones con fuente inexistente: 0`
- `OK    indicadores con fuente inexistente: 0`
- `OK    observaciones de años futuros: 0`
- `OK    WEO: años posteriores al último observado (estimaciones o proyecciones): 0`

Avisos de la carga:

- falta datos/series/brutos/banco_mundial/indicador_NE.EXP.GNFS.ZS.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_NE.IMP.GNFS.ZS.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_NE.TRD.GNFS.ZS.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_NY.GDP.MKTP.KD.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_NY.GDP.PCAP.PP.KD.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_SP.POP.TOTL.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_BN.CAB.XOKA.GD.ZS.json: se omite (revisa la descarga)
- falta datos/series/brutos/banco_mundial/indicador_NY.GDP.DEFL.KD.ZG.json: se omite (revisa la descarga)
- falta datos/series/brutos/fred/M0892AUSM156SNBR_metadatos.xlsx: se omite (revisa la descarga)
- falta datos/series/brutos/fred/FEDFUNDS_metadatos.xlsx: se omite (revisa la descarga)
- falta datos/series/brutos/fred/GFDEGDQ188S_metadatos.xlsx: se omite (revisa la descarga)
- WEO: series sin LATEST_ACTUAL_ANNUAL_DATA, no se cargan: MAC-GGXWDG_NGDP
- FMI WEO: el ámbito LIE no tiene nombre en español en CL_COUNTRY; se usa 'Liechtenstein, Principality of'
- falta datos/series/brutos/fmi/hpd.xml: se omite (revisa la descarga)

## Artículos de Wikipedia

- Añadidos respecto a la situación de partida: 3.
- En esta ejecución: 3 nuevos, 0 ya estaban, 0 descartados (menos de 300 palabras), 0 fallidos.

| Artículo | Bloque | Resultado |
|---|---|---|
| Pactos de la Moncloa | H10 | añadido |
| Nueva Política Económica | H12 | añadido |
| Miércoles negro | H13 | añadido |

## Matriz de cobertura (documentos de texto por hito y tipo)

| Hito | Nombre | secundaria | institucional | academico | primaria |
|---|---|---:|---:|---:|---:|
| H1 | Patrón oro, Primera Guerra Mundial y entreguerras | 3 | 1 | 1 | 1 |
| H2 | Gran Depresión | 3 | 2 | 1 | 2 |
| H3 | Bretton Woods y reconstrucción de posguerra | 3 | 1 | 1 | 1 |
| H4 | Crisis del petróleo y estanflación | 3 | 1 | 1 | 0 |
| H5 | Crisis de la deuda latinoamericana | 2 | 2 | 0 | 0 |
| H6 | Globalización, integración europea y creación del euro | 3 | 1 | 0 | 1 |
| H7 | Crisis financiera de 2008 | 3 | 3 | 0 | 1 |
| H8 | Crisis de deuda europea | 3 | 3 | 0 | 1 |
| H9 | Consecuencias económicas de la pandemia de COVID-19 | 2 | 2 | 0 | 1 |
| H10 | España 1939-2007 | 1 | 0 | 0 | 0 |
| H11 | EE. UU. | 0 | 0 | 0 | 0 |
| H12 | Rusia y URSS | 1 | 0 | 0 | 0 |
| H13 | Europa | 1 | 0 | 0 | 0 |
| H14 | Asia | 0 | 0 | 0 | 0 |
| H15 | América Latina | 0 | 0 | 0 | 0 |
| H16 | Ideas e instituciones | 0 | 0 | 0 | 0 |
| H17 | Pospandemia | 0 | 0 | 0 | 0 |

## Indexación

No se reconstruyó el índice (modo muestra).

## Validación

Resultados completos: `pruebas/resultados/validacion_20261216_2250_low_gen-desactivado_comp-adaptativo_int-desactivado.xlsx` (y el .txt con las respuestas).

| ID | Tipo esperado | Tipo detectado | Abstención | Fuentes citadas | Alertas | Latencia (s) | Similitud antes | Similitud después | Mejor fuente después |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| V04 | cuantitativa | cuantitativa | no | 1 | 0 | 4.8 | 0.8766 | 0.8766 | WIKI_CRISIS_ECONOMICA_ESPANOLA_2008_2014 |
| V18 | cualitativa | cualitativa | sí | 0 | 0 | 3.1 | 0.6366 | 0.6366 | WIKI_UNION_ECONOMICA_Y_MONETARIA_DE_LA_UNION_EUROPEA |
| V24 | mixta | mixta | no | 4 | 0 | 6.3 | 0.7424 | 0.7424 | WIKI_ESTANFLACION |

Latencia media: 4.7 s; coste total: 0.0027 USD.

## Router (interpretar): tamaño del prompt y latencia

| | Antes | Después |
|---|---:|---:|
| Indicadores | 14 | 19 |
| Ámbitos | 23 | 221 |
| Observaciones | 9,517 | 63,121 |
| Caracteres del catálogo | 6,614 | 37,549 |
| Caracteres del prompt del router | 11,569 | 42,605 |
| Tokens de entrada por llamada (media) | 7707 | 26136 |
| Latencia mediana (s, sin la 1.ª llamada) | 1.611 | 2.191 |
| Latencia media (s, sin la 1.ª llamada) | 1.63 | 2.191 |
| Latencia de la 1.ª llamada (s, escribe la caché) | 2.676 | 2.19 |
| Coste de la medición (USD) | 0.00632 | 0.00415 |

En la muestra, el «después» solo mide sus preguntas; el «antes», todas.
