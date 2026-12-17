# Informe de la ampliación del corpus

- Modo: completo. Inicio: 2026-12-17 00:00. Fin: 2026-12-17 00:42 (41.4 min).
- Log completo: `logs/pipeline_20261217_0000.log`.

## Pasos

| Paso | Estado | Duración | Detalle |
|---|---|---|---|
| Medición de partida | ok | 0.0 min | se reutiliza pruebas/resultados/medicion_antes.json |
| Descarga de series | ok | 0.7 min |  |
| Descarga de Wikipedia | ok | 4.8 min | 56 nuevos, 28 ya estaban, 0 descartados, 0 fallidos |
| Carga de DuckDB y comprobaciones | ok | 0.3 min |  |
| Reconstrucción del índice | ok | 29.4 min |  |
| Medición final | ok | 2.1 min |  |
| Validación | ok | 3.9 min | pruebas/resultados/validacion_20261217_0039_low_gen-desactivado_comp-adaptativo_int-desactivado.xlsx |

## Series y observaciones por fuente

- Descarga Banco Mundial: nuevos NY.GDP.MKTP.KD.ZG, NY.GDP.PCAP.KD, NY.GDP.MKTP.CD, FP.CPI.TOTL.ZG, SL.UEM.TOTL.ZS, GC.DOD.TOTL.GD.ZS, NE.EXP.GNFS.ZS, NE.IMP.GNFS.ZS, NE.TRD.GNFS.ZS, NY.GDP.MKTP.KD, NY.GDP.PCAP.PP.KD, SP.POP.TOTL, BN.CAB.XOKA.GD.ZS, NY.GDP.DEFL.KD.ZG; ya estaban —; fallidos —.
- Descarga Maddison: nuevos —; ya estaban MPD2023; fallidos —.
- Descarga FRED: nuevos M0892AUSM156SNBR, FEDFUNDS, GFDEGDQ188S; ya estaban UNRATE, CPIAUCNS, GDPC1, WTISPLC; fallidos —.
- Descarga FMI: nuevos HPD; ya estaban WEO; fallidos —.

| Fuente | Indicadores antes | Indicadores después | Observaciones antes | Observaciones después | Añadidas |
|---|---:|---:|---:|---:|---:|
| BM_BN.CAB.XOKA.GD.ZS | 0 | 1 | 0 | 1,438 | +1,438 |
| BM_FP.CPI.TOTL.ZG | 1 | 1 | 1,061 | 2,306 | +1,245 |
| BM_GC.DOD.TOTL.GD.ZS | 1 | 1 | 174 | 461 | +287 |
| BM_NE.EXP.GNFS.ZS | 0 | 1 | 0 | 2,380 | +2,380 |
| BM_NE.IMP.GNFS.ZS | 0 | 1 | 0 | 2,388 | +2,388 |
| BM_NE.TRD.GNFS.ZS | 0 | 1 | 0 | 2,349 | +2,349 |
| BM_NY.GDP.DEFL.KD.ZG | 0 | 1 | 0 | 2,500 | +2,500 |
| BM_NY.GDP.MKTP.CD | 1 | 1 | 1,254 | 2,575 | +1,321 |
| BM_NY.GDP.MKTP.KD | 0 | 1 | 0 | 2,581 | +2,581 |
| BM_NY.GDP.MKTP.KD.ZG | 1 | 1 | 1,235 | 2,541 | +1,306 |
| BM_NY.GDP.PCAP.KD | 1 | 1 | 1,254 | 2,581 | +1,327 |
| BM_NY.GDP.PCAP.PP.KD | 0 | 1 | 0 | 1,404 | +1,404 |
| BM_SL.UEM.TOTL.ZS | 1 | 1 | 665 | 1,400 | +735 |
| BM_SP.POP.TOTL | 0 | 1 | 0 | 2,640 | +2,640 |
| EUROSTAT_gov_10dd_edpt1 | 1 | 1 | 242 | 242 | +0 |
| EUROSTAT_prc_hicp_ainr | 1 | 1 | 83 | 83 | +0 |
| EUROSTAT_prc_hicp_minr | 1 | 1 | 84 | 84 | +0 |
| FMI_HPD | 0 | 1 | 0 | 8,806 | +8,806 |
| FMI_WEO | 0 | 4 | 0 | 26,280 | +26,280 |
| FRED_CPIAUCNS | 1 | 1 | 112 | 112 | +0 |
| FRED_FEDFUNDS | 0 | 1 | 0 | 71 | +71 |
| FRED_GDPC1 | 1 | 1 | 79 | 79 | +0 |
| FRED_GFDEGDQ188S | 0 | 1 | 0 | 60 | +60 |
| FRED_M0892AUSM156SNBR | 0 | 1 | 0 | 12 | +12 |
| FRED_UNRATE | 1 | 1 | 77 | 77 | +0 |
| FRED_WTISPLC | 0 | 1 | 0 | 80 | +80 |
| MPD2023 | 2 | 2 | 3,197 | 30,441 | +27,244 |
| **Total** | 14 | 31 | 9,517 | 95,971 | +86,454 |

Ámbitos: 23 antes, 227 después.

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

- WEO: series sin LATEST_ACTUAL_ANNUAL_DATA, no se cargan: MAC-GGXWDG_NGDP
- FMI WEO: el ámbito LIE no tiene nombre en español en CL_COUNTRY; se usa 'Liechtenstein, Principality of'

## Artículos de Wikipedia

- Añadidos respecto a la situación de partida: 59.
- En esta ejecución: 56 nuevos, 28 ya estaban, 0 descartados (menos de 300 palabras), 0 fallidos.

| Artículo | Bloque | Resultado |
|---|---|---|
| Economía de España durante el período de autarquía | H10 | añadido |
| Plan de Estabilización de 1959 | H10 | añadido |
| Milagro económico español | H10 | añadido |
| Reconversión industrial | H10 | añadido |
| Adhesión de España a las Comunidades Europeas | H10 | añadido |
| Crisis económica en España de 1993 | H10 | añadido |
| Burbuja inmobiliaria en España | H10 | añadido |
| Historia económica de España | H10 | añadido |
| Historia económica de los Estados Unidos | H11 | añadido |
| Felices años veinte | H11 | añadido |
| Ley Hawley-Smoot | H11 | añadido |
| Ley Glass-Steagall | H11 | añadido |
| Sistema de la Reserva Federal | H11 | añadido |
| Reaganomía | H11 | añadido |
| Paul Volcker | H11 | añadido |
| Gran Moderación | H11 | añadido |
| Burbuja puntocom | H11 | añadido |
| Economía de la Unión Soviética | H12 | añadido |
| Comunismo de guerra | H12 | añadido |
| Plan Quinquenal (Unión Soviética) | H12 | añadido |
| Colectivización en la Unión Soviética | H12 | añadido |
| Perestroika | H12 | añadido |
| Terapia de choque | H12 | añadido |
| Crisis financiera en Rusia de 1998 | H12 | añadido |
| Economía de Rusia | H12 | añadido |
| Sanciones internacionales durante la guerra ruso-ucraniana | H12 | añadido |
| Milagro económico alemán | H13 | añadido |
| Tratados de Roma | H13 | añadido |
| Sistema Monetario Europeo | H13 | añadido |
| Tratado de Maastricht | H13 | añadido |
| Thatcherismo | H13 | añadido |
| Banco Central Europeo | H13 | añadido |
| Milagro económico japonés | H14 | añadido |
| Burbuja financiera e inmobiliaria en Japón | H14 | añadido |
| Década perdida (Japón) | H14 | añadido |
| Reforma económica china | H14 | añadido |
| Gran Salto Adelante | H14 | añadido |
| Cuatro tigres asiáticos | H14 | añadido |
| Crisis financiera asiática | H14 | añadido |
| Industrialización por sustitución de importaciones | H15 | añadido |
| Crisis económica en México de 1994 | H15 | añadido |
| Crisis de diciembre de 2001 en Argentina | H15 | añadido |
| Consenso de Washington | H15 | añadido |
| Keynesianismo | H16 | añadido |
| Monetarismo | H16 | añadido |
| Neoliberalismo | H16 | añadido |
| Estado del bienestar | H16 | añadido |
| Fondo Monetario Internacional | H16 | añadido |
| Banco Mundial | H16 | añadido |
| Acuerdo General sobre Aranceles Aduaneros y Comercio | H16 | añadido |
| Organización Mundial del Comercio | H16 | añadido |
| Organización de Países Exportadores de Petróleo | H16 | añadido |
| Aumento de la inflación de 2021-2023 | H17 | añadido |
| Crisis energética mundial de 2021-2023 | H17 | añadido |
| Impacto económico de la invasión rusa de Ucrania | H17 | añadido |
| Guerra comercial entre China y Estados Unidos | H17 | añadido |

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
| H10 | España 1939-2007 | 9 | 0 | 0 | 0 |
| H11 | EE. UU. | 9 | 0 | 0 | 0 |
| H12 | Rusia y URSS | 10 | 0 | 0 | 0 |
| H13 | Europa | 7 | 0 | 0 | 0 |
| H14 | Asia | 7 | 0 | 0 | 0 |
| H15 | América Latina | 4 | 0 | 0 | 0 |
| H16 | Ideas e instituciones | 9 | 0 | 0 | 0 |
| H17 | Pospandemia | 4 | 0 | 0 | 0 |

## Indexación

```
=== Informe de indexación ===
Fragmentos: 14,341
Tokens por fragmento (con prefijo, cabecera y tokens especiales; límite del modelo 128): media 107.9, percentil 95 126, máximo 127, en el límite o por encima: 0
Tokens fijos por fragmento (prefijo + cabecera + especiales): media 34.4, máximo 74
Palabras de texto por fragmento (sin cabecera): media 52.1, mínimo 1, máximo 96

Fragmentos por tipo de fuente
               fuentes  fragmentos  tokens_medios
tipo                                             
academico            3        1249          111.5
institucional       13        4334          110.5
primaria             8         649          108.4
secundaria          84        8109          106.0

Fragmentos por fuente
                                                      fuente_id          tipo  fragmentos  tokens_medios  maximo
                                                            P04     academico         249          110.3     127
                                                            P06     academico         704          112.1     127
                                                            P18     academico         296          110.8     127
                                                            P01 institucional         512          111.0     127
                                                            P02 institucional          59          110.8     127
                                                            P05 institucional         384          111.1     127
                                                            P07 institucional         507          110.7     127
                                                            P08 institucional         387          109.7     127
                                                            P09 institucional         198          108.7     127
                                                            P11 institucional         323          111.0     127
                                                            P12 institucional         195          110.6     127
                                                            P13 institucional         125          105.7     127
                                                            P14 institucional         561          112.0     127
                                                            P15 institucional         532          109.5     127
                                                            P16 institucional         309          108.9     127
                                                            P17 institucional         242          112.7     127
                                                             D1      primaria          33          106.7     127
                                                             D2      primaria          52          111.0     127
                                                             D3      primaria         136          106.9     127
                                                             D4      primaria          94          108.9     127
                                                             D5      primaria          32          111.1     127
                                                             D6      primaria          29          110.7     127
                                                             D7      primaria         137          110.2     127
                                                             D8      primaria         136          106.1     127
                                 WIKI_ACUERDOS_DE_BRETTON_WOODS    secundaria          41          102.1     126
      WIKI_ACUERDO_GENERAL_SOBRE_ARANCELES_ADUANEROS_Y_COMERCIO    secundaria          34          107.2     127
             WIKI_ADHESION_DE_ESPANA_A_LAS_COMUNIDADES_EUROPEAS    secundaria         205          107.1     127
                      WIKI_AUMENTO_DE_LA_INFLACION_DE_2021_2023    secundaria          38          100.6     127
                                     WIKI_BANCO_CENTRAL_EUROPEO    secundaria          73          109.5     127
                                             WIKI_BANCO_MUNDIAL    secundaria         103          107.2     127
                WIKI_BURBUJA_FINANCIERA_E_INMOBILIARIA_EN_JAPON    secundaria          33          105.4     127
                            WIKI_BURBUJA_INMOBILIARIA_EN_ESPANA    secundaria         307          106.2     127
                                          WIKI_BURBUJA_PUNTOCOM    secundaria          71          105.3     127
                     WIKI_COLECTIVIZACION_EN_LA_UNION_SOVIETICA    secundaria         129          106.0     127
                                       WIKI_COMUNISMO_DE_GUERRA    secundaria          55          106.2     127
                              WIKI_CONFERENCIA_DE_BRETTON_WOODS    secundaria          43          110.3     127
     WIKI_CONSECUENCIAS_ECONOMICAS_DE_LA_PRIMERA_GUERRA_MUNDIAL    secundaria          62          107.5     126
                                    WIKI_CONSENSO_DE_WASHINGTON    secundaria         190          104.0     127
                                               WIKI_CRAC_DEL_29    secundaria          94          106.6     127
                                           WIKI_CRISIS_DEL_EURO    secundaria         310          104.9     127
                               WIKI_CRISIS_DEL_PETROLEO_DE_1973    secundaria          64          110.9     126
                               WIKI_CRISIS_DEL_PETROLEO_DE_1979    secundaria           7          105.4     123
                  WIKI_CRISIS_DE_DICIEMBRE_DE_2001_EN_ARGENTINA    secundaria         104          106.2     127
                          WIKI_CRISIS_DE_LAS_HIPOTECAS_SUBPRIME    secundaria         114          104.7     127
                        WIKI_CRISIS_DE_LA_DEUDA_LATINOAMERICANA    secundaria          25          104.3     127
                     WIKI_CRISIS_DE_LA_DEUDA_SOBERANA_EN_GRECIA    secundaria         130          106.2     127
                        WIKI_CRISIS_ECONOMICA_EN_ESPANA_DE_1993    secundaria          30          105.7     127
                        WIKI_CRISIS_ECONOMICA_EN_MEXICO_DE_1994    secundaria          64          104.4     127
                       WIKI_CRISIS_ECONOMICA_ESPANOLA_2008_2014    secundaria         163          103.9     127
                    WIKI_CRISIS_ENERGETICA_MUNDIAL_DE_2021_2023    secundaria          49          101.4     127
                                WIKI_CRISIS_FINANCIERA_ASIATICA    secundaria         120          109.1     127
                            WIKI_CRISIS_FINANCIERA_DE_2007_2008    secundaria         114          106.0     127
                        WIKI_CRISIS_FINANCIERA_EN_RUSIA_DE_1998    secundaria          46          105.7     127
                                   WIKI_CUATRO_TIGRES_ASIATICOS    secundaria          31          103.9     124
                          WIKI_DECADA_PERDIDA_DE_AMERICA_LATINA    secundaria          87          101.3     127
                                      WIKI_DECADA_PERDIDA_JAPON    secundaria          47          100.7     127
        WIKI_ECONOMIA_DE_ESPANA_DURANTE_EL_PERIODO_DE_AUTARQUIA    secundaria         219          106.5     127
                            WIKI_ECONOMIA_DE_LA_UNION_SOVIETICA    secundaria         413          108.3     127
                                         WIKI_ECONOMIA_DE_RUSIA    secundaria         182          106.9     127
                                      WIKI_ESTADO_DEL_BIENESTAR    secundaria         148          105.7     127
                                              WIKI_ESTANFLACION    secundaria          32          107.0     127
                                                      WIKI_EURO    secundaria         130          108.4     127
                                       WIKI_FELICES_ANOS_VEINTE    secundaria          32          108.7     127
                             WIKI_FONDO_MONETARIO_INTERNACIONAL    secundaria          73          105.0     127
                                             WIKI_GLOBALIZACION    secundaria         172          106.0     127
                                            WIKI_GRAN_DEPRESION    secundaria         191          106.3     127
                                           WIKI_GRAN_MODERACION    secundaria          16           95.1     118
                                             WIKI_GRAN_RECESION    secundaria         237          105.8     127
                                       WIKI_GRAN_SALTO_ADELANTE    secundaria          51          107.7     127
             WIKI_GUERRA_COMERCIAL_ENTRE_CHINA_Y_ESTADOS_UNIDOS    secundaria          64          104.1     126
                  WIKI_HIPERINFLACION_EN_LA_REPUBLICA_DE_WEIMAR    secundaria          40          100.2     127
                              WIKI_HISTORIA_ECONOMICA_DE_ESPANA    secundaria         215          105.8     127
                  WIKI_HISTORIA_ECONOMICA_DE_LOS_ESTADOS_UNIDOS    secundaria         153          105.6     127
          WIKI_IMPACTO_ECONOMICO_DE_LA_INVASION_RUSA_DE_UCRANIA    secundaria          29          104.0     124
         WIKI_IMPACTO_SOCIOECONOMICO_DE_LA_PANDEMIA_DE_COVID_19    secundaria          37          107.6     127
        WIKI_INDUSTRIALIZACION_POR_SUSTITUCION_DE_IMPORTACIONES    secundaria          80          104.8     127
                                             WIKI_KEYNESIANISMO    secundaria         167          106.2     127
                                        WIKI_LEY_GLASS_STEAGALL    secundaria          15           91.3     116
                                          WIKI_LEY_HAWLEY_SMOOT    secundaria          38          102.9     126
                                           WIKI_MIERCOLES_NEGRO    secundaria           7          101.9     125
                                  WIKI_MILAGRO_ECONOMICO_ALEMAN    secundaria          48          109.4     127
                                 WIKI_MILAGRO_ECONOMICO_ESPANOL    secundaria          61          101.4     126
                                 WIKI_MILAGRO_ECONOMICO_JAPONES    secundaria          38          101.9     127
                                               WIKI_MONETARISMO    secundaria         155          106.9     127
                                            WIKI_NEOLIBERALISMO    secundaria         248          102.4     127
                                                  WIKI_NEW_DEAL    secundaria         244          108.1     127
                                  WIKI_NUEVA_POLITICA_ECONOMICA    secundaria         205          108.9     127
           WIKI_ORGANIZACION_DE_PAISES_EXPORTADORES_DE_PETROLEO    secundaria         110          104.8     127
                         WIKI_ORGANIZACION_MUNDIAL_DEL_COMERCIO    secundaria          67          104.3     127
                                      WIKI_PACTOS_DE_LA_MONCLOA    secundaria          18           95.6     125
                                                WIKI_PATRON_ORO    secundaria         129          108.0     127
                                              WIKI_PAUL_VOLCKER    secundaria          71          105.7     127
                                               WIKI_PERESTROIKA    secundaria          56          109.8     126
                            WIKI_PLAN_DE_ESTABILIZACION_DE_1959    secundaria          32          108.5     126
                                             WIKI_PLAN_MARSHALL    secundaria         202          106.7     127
                           WIKI_PLAN_QUINQUENAL_UNION_SOVIETICA    secundaria          65          107.4     127
                                                WIKI_REAGANOMIA    secundaria          86          107.1     127
                      WIKI_RECESION_POR_LA_PANDEMIA_DE_COVID_19    secundaria          14          101.9     125
                                   WIKI_RECONVERSION_INDUSTRIAL    secundaria          60          105.0     127
                                   WIKI_REFORMA_ECONOMICA_CHINA    secundaria         163          106.9     127
WIKI_SANCIONES_INTERNACIONALES_DURANTE_LA_GUERRA_RUSO_UCRANIANA    secundaria          38          110.2     127
                             WIKI_SISTEMA_DE_LA_RESERVA_FEDERAL    secundaria          25          103.6     126
                                 WIKI_SISTEMA_MONETARIO_EUROPEO    secundaria          26          105.7     126
                                         WIKI_TERAPIA_DE_CHOQUE    secundaria          68          103.5     127
                                              WIKI_THATCHERISMO    secundaria          60          102.2     125
                                          WIKI_TRATADOS_DE_ROMA    secundaria          32          106.8     127
                                     WIKI_TRATADO_DE_MAASTRICHT    secundaria          22          107.4     127
           WIKI_UNION_ECONOMICA_Y_MONETARIA_DE_LA_UNION_EUROPEA    secundaria          42          103.9     126

Fragmentos por hito (un fragmento con varios hitos cuenta en cada uno)
tipo   academico  institucional  primaria  secundaria  total
hito                                                        
H1           296            512       137         231   1176
H10            0              0         0        1147   1147
H11            0              0         0         507    507
H12            0              0         0        1257   1257
H13            0              0         0         268    268
H14            0              0         0         483    483
H15            0              0         0         438    438
H16            0              0         0        1105   1105
H17            0              0         0         180    180
H2           296            571       169         529   1565
H3           249            384        52         286    971
H4           704            507         0         103   1314
H5             0            585         0         112    697
H6             0            323        94         344    761
H7             0            832       136         465   1433
H8             0           1218        32         603   1853
H9             0            551        29          51    631
total       1545           5483       649        8109  15786

Tiempos
  carga del modelo: 29.3 s
  troceado: 80.0 s
  embeddings: 1610.2 s
  inserción en ChromaDB: 28.2 s

Índice guardado en indice/ (colección 'documentos', espacio coseno, 384 dimensiones)
```

## Validación

Resultados completos: `pruebas/resultados/validacion_20261217_0039_low_gen-desactivado_comp-adaptativo_int-desactivado.xlsx` (y el .txt con las respuestas).

| ID | Tipo esperado | Tipo detectado | Abstención | Fuentes citadas | Alertas | Latencia (s) | Similitud antes | Similitud después | Mejor fuente después |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| V01 | cualitativa | cualitativa | no | 7 | 0 | 15.3 | 0.7864 | 0.7864 | P02 |
| V02 | cualitativa | cualitativa | no | 3 | 0 | 5.2 | 0.8333 | 0.8333 | P04 |
| V03 | mixta | mixta | no | 11 | 0 | 23.0 | 0.7403 | 0.7403 | P01 |
| V04 | cuantitativa | cuantitativa | no | 2 | 0 | 4.5 | 0.8766 | 0.8766 | WIKI_CRISIS_ECONOMICA_ESPANOLA_2008_2014 |
| V05 | cualitativa | mixta | no | 8 | 1 | 11.3 | 0.8159 | 0.8159 | WIKI_ESTANFLACION |
| V06 | cuantitativa | mixta | no | 3 | 0 | 5.7 | 0.7845 | 0.7845 | WIKI_GRAN_RECESION |
| V07 | cuantitativa | cuantitativa | no | 1 | 1 | 9.8 | 0.7632 | 0.7632 | P17 |
| V08 | cuantitativa | cuantitativa | no | 1 | 1 | 9.2 | 0.8224 | 0.827 | WIKI_ADHESION_DE_ESPANA_A_LAS_COMUNIDADES_EUROPEAS |
| V09 | cualitativa | cualitativa | no | 4 | 0 | 5.7 | 0.7877 | 0.7877 | WIKI_PATRON_ORO |
| V10 | cualitativa | cualitativa | no | 4 | 0 | 4.5 | 0.886 | 0.886 | WIKI_CRISIS_DE_LA_DEUDA_LATINOAMERICANA |
| V11 | cualitativa | cualitativa | no | 4 | 0 | 4.8 | 0.784 | 0.784 | WIKI_CRISIS_DEL_EURO |
| V12 | mixta | mixta | no | 9 | 1 | 33.1 | 0.8647 | 0.8647 | WIKI_CRISIS_DEL_EURO |
| V13 | cuantitativa | cuantitativa | no | 4 | 0 | 4.7 | 0.7171 | 0.7774 | WIKI_BURBUJA_INMOBILIARIA_EN_ESPANA |
| V14 | abstencion | cuantitativa | sí | 0 | 1 | 2.1 | 0.6274 | 0.6274 | WIKI_CRAC_DEL_29 |
| V15 | abstencion | fuera_de_alcance | sí | 0 | 1 | 1.4 | 0.4286 | 0.4286 | WIKI_CRISIS_ECONOMICA_ESPANOLA_2008_2014 |
| V16 | abstencion | fuera_de_alcance | sí | 0 | 1 | 1.2 | 0.8135 | 0.8135 | WIKI_CRISIS_ECONOMICA_ESPANOLA_2008_2014 |
| V17 | parcial | cuantitativa | no | 2 | 1 | 8.0 | 0.8662 | 0.8662 | WIKI_CRISIS_ECONOMICA_ESPANOLA_2008_2014 |
| V18 | cualitativa | cualitativa | no | 3 | 0 | 3.4 | 0.6366 | 0.7025 | WIKI_HISTORIA_ECONOMICA_DE_ESPANA |
| V19 | cualitativa | cualitativa | no | 5 | 0 | 4.7 | 0.6551 | 0.7646 | WIKI_PLAN_DE_ESTABILIZACION_DE_1959 |
| V20 | cualitativa | cualitativa | no | 4 | 0 | 4.4 | 0.6636 | 0.7725 | WIKI_NUEVA_POLITICA_ECONOMICA |
| V21 | cualitativa | cualitativa | no | 4 | 0 | 5.3 | 0.7131 | 0.8312 | WIKI_ECONOMIA_DE_LA_UNION_SOVIETICA |
| V22 | cuantitativa | cuantitativa | no | 2 | 0 | 4.8 | 0.6448 | 0.8437 | WIKI_ECONOMIA_DE_RUSIA |
| V23 | cuantitativa | mixta | no | 2 | 1 | 10.0 | 0.8157 | 0.8157 | WIKI_GRAN_DEPRESION |
| V24 | mixta | mixta | no | 4 | 0 | 6.3 | 0.7424 | 0.7475 | WIKI_ORGANIZACION_DE_PAISES_EXPORTADORES_DE_PETROLEO |
| V25 | mixta | mixta | no | 4 | 0 | 6.1 | 0.7571 | 0.7571 | WIKI_EURO |

Latencia media: 7.8 s; coste total: 0.0401 USD.

## Router (interpretar): tamaño del prompt y latencia

| | Antes | Después |
|---|---:|---:|
| Indicadores | 14 | 31 |
| Ámbitos | 23 | 227 |
| Observaciones | 9,517 | 95,971 |
| Caracteres del catálogo | 6,614 | 49,643 |
| Caracteres del prompt del router | 11,569 | 54,971 |
| Tokens de entrada por llamada (media) | 7707 | 33813 |
| Latencia mediana (s, sin la 1.ª llamada) | 1.611 | 1.753 |
| Latencia media (s, sin la 1.ª llamada) | 1.63 | 1.909 |
| Latencia de la 1.ª llamada (s, escribe la caché) | 2.676 | 3.195 |
| Coste de la medición (USD) | 0.00632 | 0.01595 |
