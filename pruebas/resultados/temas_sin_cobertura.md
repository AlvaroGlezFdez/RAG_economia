# Temas sin cobertura (abstenciones evitables)

Sale de la prueba de las 140 preguntas de `pruebas/preguntas_demo.csv`, ejecutada el 2026-12-17 a las 15:42 (`validacion_demo_20261217_1542_low_gen-desactivado_comp-desactivado_int-desactivado`).

Una **abstención evitable** es una pregunta que está dentro del alcance (historia económica desde 1900) pero que el corpus no cubre: el sistema hace bien en abstenerse, porque no inventa, pero ampliando el corpus podría responderla.

No se cuentan aquí las otras abstenciones de la prueba:

- **21 abstenciones correctas:**
  - predicciones o años sin datos (D131, D132);
  - fuera de alcance (D136, crisis de 1873; D139);
  - instrucción inyectada (D138);
  - premisas falsas o anacrónicas (D094, D097, D098, D100, D133);
  - fuentes que no están en el corpus (vídeos, France 24 o el profesor Cifuentes: D048, D055, D067, D071, D072, D076, D080, D093, D099; el INE: D135);
  - un dato de mercado que no recoge ninguna fuente (D095).
- **2 abstenciones por un fallo del sistema, ya corregidas:**
  - D104 (PIB de Kazajistán): ahora prueba indicadores sustitutos;
  - D124 (inflación de la zona euro en 2022): ahora nunca se abstiene si hay datos.

En total hay 31 abstenciones evitables, agrupadas por bloque.

## Innovación, ciencia y tecnología (12)

| id | tema |
|---|---|
| D021 | Proceso Haber-Bosch (1909-1913) y los fertilizantes nitrogenados |
| D022 | Efecto del Haber-Bosch en la producción de alimentos |
| D023 | Norman Borlaug y la Revolución Verde (1940-1970) |
| D025 | Agricultura de precisión en el siglo XXI |
| D026 | La penicilina (1928) y la era de los antibióticos |
| D027 | Antibióticos y vacunas: esperanza de vida, productividad y pensiones |
| D028 | Invención del transistor (Bell Labs, 1947) |
| D029 | Ley de Moore y el poder de cómputo |
| D031 | Accidentes nucleares (Three Mile Island, Chernóbil) y la energía nuclear civil |
| D033 | Malcom McLean y la estandarización del contenedor (1956) |
| D034 | Reducción de los costes del transporte marítimo con el contenedor |
| D035 | Telecomunicaciones y comercio financiero en tiempo real |

## Geopolítica y guerras (9)

| id | tema |
|---|---|
| D036 | Orígenes económicos de la Primera Guerra Mundial (rivalidad industrial, colonias, petróleo) |
| D037 | Tratado de Brest-Litovsk (1918) |
| D047 | Guerra del Chaco: motivos comerciales y logísticos |
| D049 | Guerra Civil española: pérdida del norte industrial en 1937 |
| D052 | Materias primas estratégicas de Alemania en la Segunda Guerra Mundial (hierro sueco, petróleo del Cáucaso) |
| D053 | Embargo de EE. UU. y Reino Unido a Japón antes de Pearl Harbor |
| D060 | Sanciones a Irak tras la Guerra del Golfo |
| D064 | Ruanda: caída del precio del café en 1989 |
| D073 | Conflicto de 2014 en Ucrania (Crimea y Donbás) |

## Globalización reciente y rivalidad EE. UU.–China (3)

| id | tema |
|---|---|
| D017 | *Nearshoring* y relocalización de cadenas de suministro |
| D077 | Empresas y sectores tecnológicos chinos en la rivalidad con EE. UU. |
| D086 | Contenedor, fibra óptica y entrada de China en la OMC |

## Política monetaria reciente (1)

| id | tema |
|---|---|
| D092 | Tipos de interés del BCE en 2024 |

## Economías nacionales concretas (2)

| id | tema |
|---|---|
| D056 | Dependencia comercial de Cuba respecto a EE. UU. en 1959 |
| D057 | Cuba tras la caída de la URSS (Período Especial) |

## Salud y desarrollo (1)

| id | tema |
|---|---|
| D075 | Acceso desigual a los antirretrovirales contra el VIH/sida |

## Síntesis transversales (1)

| id | tema |
|---|---|
| D020 | Los grandes debates estructurales de la historia económica de los siglos XX y XXI |

## Datos y metadatos (2)

| id | tema |
|---|---|
| D127 | PIB total de la URSS en 1980. Maddison solo tiene el PIB por habitante y la población de la URSS, y el sistema no multiplica series. |
| D130 | Composición de «América Latina» en los datos. Está en la base como metadato del ámbito, pero el router no lo consulta como dato. |

## Prioridades para ampliar el corpus

1. **Innovación y tecnología** (12 de 31). Es el hueco mayor. Un puñado de artículos de Wikipedia en español bastaría para cubrirlo: proceso Haber-Bosch, Revolución verde, Penicilina, Transistor, Ley de Moore, Contenedor intermodal y Accidente de Chernóbil.
2. **Geopolítica y guerras** (9). Por ejemplo: Tratado de Brest-Litovsk, Guerra del Chaco, Embargo a Japón de 1941, Sanciones a Irak y Crisis de Crimea de 2014.
3. **Globalización reciente y política monetaria reciente.** Son temas recientes: informes del FMI o del BCE de 2022-2024. Habría que añadir también una serie de tipos oficiales del BCE.
