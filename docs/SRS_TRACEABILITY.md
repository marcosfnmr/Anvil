# Trazabilidad del SRS de Cyber Range OT

Revisión del borrador v1.0 frente al checkout local de Anvil en octubre de 2026.
Para entender la arquitectura funcional, el vocabulario de cada subsistema y
la diferencia entre implementación y alcance industrial, empieza por
[Arquitectura funcional y cobertura](SRS_ARCHITECTURE.md) y
[Fidelidad de dispositivos](DEVICE_FIDELITY.md).
El texto fuente está preservado en [`SRS_REQUIREMENTS_v1.md`](SRS_REQUIREMENTS_v1.md).
La comparación con el adjunto original confirma el mismo contenido línea por
línea; los bytes difieren porque el adjunto usa CRLF y no termina con salto de
línea, mientras el archivo versionado usa LF y sí termina con salto de línea.
El SHA-256 del adjunto original es
`3affc6b6be8b6cf2adb00f13aaa77d9907b16c8fb10449965d9f85ceb0d1149c`; el del
archivo versionado es `9325de101a15e292c00046cb27abace79ede0335a25e5e956628aa04683711cf`.
La prueba
de trazabilidad extrae los identificadores de ese documento y comprueba que la
matriz incluya los 84: 43 RF, 16
RNF, 4 RT, 5 IF, 6 DT, 7 CA y 3 SU. La prueba también comprueba que los nombres de pruebas unitarias citados en la matriz resuelvan a funciones o módulos existentes. La cobertura de identificadores significa que cada requisito tiene una fila o grupo trazable; no significa que esté cumplido.
El checkout auditado está en `codex/anvil-functional-mvp`, HEAD `69e3a55`
(`feat: redesign canvas device cards`). La consulta de `git ls-remote` del
2026-10-26 confirma que GitHub mantiene esa rama en `69e3a55` y `main` en
`12a51da`. `git status --short` mostró 193 rutas modificadas o sin seguimiento en la comprobación del 2026-10-26.
No se atribuyen a una persona
ni se descartan; la presencia en el checkout no demuestra publicación ni
despliegue. En esta continuación no se hizo commit/push. El arreglo de calidad
HMI descrito más abajo sí se construyó y desplegó en el preview local aislado
8014; no se desplegó en una VM ni en los previews preexistentes.

**Corte de verificación local (2026-10-26).** La matriz contiene 84/84 IDs: 28
marcados Hecho, 55 Parcial y SU-03 como Procedimiento requerido; esto demuestra
trazabilidad, no cumplimiento. La suite completa backend pasó 658 pruebas en la
revalidación del 2026-10-26. En un intento previo, la prueba de liberación del
terminal participante excedió su espera de 15 s; pasó al repetirla aislada
(0,808 s) y no falló en la suite posterior. La suite incluye la
exportación de mapa CSV para perfiles, las reglas de acceso y las regresiones de
fórmula en hoja de cálculo. `integration/workspace_ui_smoke.py` también pasó en
Microsoft Edge con API y SQLite efímeras; descargó desde el inspector el CSV de
un PLC recién creado y cotejó todas sus direcciones con el perfil JSON, junto
con los recorridos de vistas, borradores y formularios responsive. No tocó los
previews. El smoke de duración de ejercicios verificó además la restauración
automática de una ruta Modbus temporizada en Docker. La prueba completa actual
(658 pruebas) incluye los diagnósticos RF-04, flechas de control PLC y reservas
agregadas RF-28; la suite frontend tiene 80 pruebas. La suite
`plc.tests.test_field_runtime` pasó 82 pruebas, incluida la pérdida configurable
de colector y la capacidad de salida por una topología con distribuidor. También pasaron `py_compile`,
`git diff --check` y `mkdocs build --strict`. Los previews existentes
permanecieron activos. Pasaron además las tres pruebas de trazabilidad SRS, que comprueban los 84 IDs,
referencias a pruebas y enlaces locales. La suite completa descrita corresponde al checkout local, no
a GitHub ni al despliegue de los previews.
**Revalidación local posterior (2026-10-26).** La suite del runtime PLC pasó 83
pruebas; el smoke `integration/field_mixer_loss_smoke.py` construyó una imagen
fresca y pasó con red deshabilitada y sin puertos publicados, incluidas
comprobaciones de pérdida y continuidad de presión en una cadena de dos
colectores. La suite backend volvió a pasar 658 pruebas, incluidas las tres
pruebas de trazabilidad SRS; también pasaron `mkdocs build --strict` y
`git diff --check`. Esta revalidación no ejecutó Docker Gate completo.
Estas verificaciones describen el checkout local; no son resultados del
workflow de GitHub ni validan los previews/VM contra este árbol.

**Revalidación local (2026-10-27).** La suite completa backend pasó 660 pruebas;
la suite `plc.tests.test_field_runtime` pasó 89 y el verificador de trazabilidad
pasó 3, validando los 84 IDs, referencias unitarias y enlaces. La regresión de
calidad HMI añadió una operación Docker Gate de script fijo que solo acepta
direcciones de entrada declaradas en la configuración del dispositivo; pasaron
62 pruebas de API HMI, calidad y política del Gate. `py_compile`,
`git diff --check` y `mkdocs build --strict` también pasaron. Para comprobar el
fallo de ejecución se actualizó únicamente el proyecto Docker Compose aislado
`anvil-demo-current-20261027` en `http://localhost:8014/`, conservando su volumen
y el escenario activo: `/hmi/hmi-water/values` devolvió 7 señales con calidad
`good`, y el escenario permaneció `running`. Antes del arreglo la misma lectura
devolvía HTTP 502 porque el Gate rechazaba el `exec` genérico. Esta comprobación
no se atribuye a GitHub, a los otros previews ni a una VM. La matriz sigue
marcando RF-20/21 parcial: estas pruebas no implementan ni demuestran un solver
nodal general.

**Continuación hidráulica local (2026-10-27).** Se añadió un solver nodal
estacionario y se integró en bifurcaciones compatibles y algunos grafos cíclicos.
Conserva masa en uniones, admite resistencia cuadrática, cabeza estática,
bombas de cabeza constante/cuadrática, límites de caudal y flujo inverso; los
puertos de tanque actualizan el balance de volumen también cuando el flujo
invierte sentido. `test_pump_splits_flow_conservatively_across_parallel_pipe_branches`,
`test_pressure_balanced_splitter_fills_receivers_with_different_static_heads`,
`test_nodal_solver_resolves_recirculating_process_without_pump_suction_port` y
`plc.tests.test_hydraulic_solver` cubren el alcance actual. El smoke Docker
`integration/field_parallel_recombined_smoke.py` pasó en una imagen fresca,
aislada sin red ni puertos; también se actualizó `Dockerfile.field` para incluir
el módulo nuevo. Las series simples siguen por compatibilidad. La aspiración nodal se admite
en la red ramificada verificada, mientras que otras topologías de succión
continúan por compatibilidad. El solver
nodal admite pérdidas Darcy en ramas compatibles y el caso acotado de dos
bombas hacia un divisor `pressure_balanced`. RF-20/21 continúa parcial: faltan
cobertura nodal general, NPSH, accesorios individuales y dinámica transitoria.
La suite PLC, trazabilidad SRS y build estricto pasaron; detalles en
`VALIDATION_LOCAL.md`. Sin commit, push ni actualización de previews.

### RF-20/21 · Darcy en ramas del solver nodal (2026-10-27)

El solver MNA evalúa pérdidas Darcy-Weisbach y K local al caudal de cada
iteración; invierte la ley para obtener un punto inicial estable. `FieldEngine`
ya admite tuberías Darcy en las bifurcaciones nodales compatibles, además del
camino de serie existente. También activa el solver para el divisor
`pressure_balanced` y resuelve conjuntamente dos bombas (una cuadrática y otra
de cabeza constante), colector y dos receptores con distinta presión estática.
`test_darcy_edge_uses_flow_dependent_friction_and_local_loss`,
`test_darcy_weisbach_parallel_branches_balance_at_shared_pressure` y
`test_multiple_sources_feed_pressure_balanced_splitter_receivers` cubren la ley,
el equilibrio y el uso efectivo del solver nodal. El smoke Docker
`integration/field_parallel_recombined_smoke.py` pasó seis escenarios aislados,
sin red ni puertos publicados. RF-20/21 siguen parciales: la succión conectada,
topologías no cubiertas, dinámicas transitorias y límites unilaterales completos
continúan fuera del solver nodal general.

**Continuación RF-20/21: K local en ramas Darcy paralelas (2026-10-27).** Se
amplió `test_darcy_weisbach_parallel_branches_balance_at_shared_pressure` para
comparar una rama estrecha con K=20 y otra de mayor diámetro contra una
referencia Darcy-Weisbach independiente, verificando a la vez la presión común
del colector. `integration/field_parallel_recombined_smoke.py` pasó 11
topologías en un contenedor Docker aislado (`network_mode=none`, sin puertos
publicados); incluye una referencia independiente de ambas pérdidas y confirma
el reparto diferencial de caudal con igualdad de caída de presión. En el mismo
caso, dos sensores de proceso conectados a las salidas de las ramas exponen en
sus lecturas la presión resuelta por el solver, enlazando el modelo hidráulico
con señales utilizables por PLC/HMI/SCADA. K sigue siendo un coeficiente
agregado: no se representan accesorios individuales ni su geometría detallada.
RF-20/21 permanece parcial, incluidos NPSH, transitorios y topologías que no
admite el adaptador nodal.

**RF-11 · presión Darcy en la lógica S7 (2026-10-27).** La regresión
`plc.tests.test_server_cycle.ServerCycleTests.test_darcy_pipe_pressure_sensor_drives_closed_loop_plc_control`
conecta la salida de una tubería Darcy-Weisbach con K=20 a un sensor `process`,
transporta la lectura por un binding de entrada al ciclo S7 y usa un bloque
ON/OFF con histéresis para arrancar/parar la bomba. Comprueba que la presión
medida cambia de 0 a más de 0,2 kPa, coincide con la salida hidráulica y que el
caudal y el volumen reaccionan. El test compone PLC y FieldEngine en proceso con
reloj determinista. Para verificar el transporte y la ejecución en procesos
separados, también se amplió `integration/scada_control_smoke.py` (incluido en
el paso de aceptación Docker de CI): despliega PLC S7 y `field-runtime` en
contenedores distintos, conecta la presión Darcy al REAL DB1.DBD20, ejecuta la
histéresis dentro del PLC y devuelve el feedback de bomba en DB1.DBX25.0. Un
cliente Snap7 en la red interna comprueba presión por debajo/encima de
0,1/0,2 kPa, bomba activa/parada y el endpoint de campo informa calidad `good`.
El 2026-10-27 pasó con imágenes construidas desde este checkout, TestClient y
SQLite en memoria; el escenario se eliminó al finalizar. RF-11 sigue parcial
por simplificaciones físicas y cobertura de escenarios.

Actualización del corte 2026-10-19 para RF-35: la suite backend más las seis
pruebas de `plc/tests/test_protocol_audit.py` pasó 590 pruebas y 216 subtests; el
smoke Docker de persistencia/reemplazo de generación pasó con imagen Modbus local.
La prueba de prerrequisitos rootless tampoco pasó: el chequeo normal aborta al
detectar el daemon rootful accesible y `dockerd-rootless-setuptool.sh --force
check` informa que faltan `newuidmap`/`newgidmap` (`uidmap`). No se instaló el
paquete ni se tocó el daemon.
En una revisión histórica se ejecutó `anvil/backend:srs-v1` en el contenedor
aislado `anvil-srs-preview`, puerto WSL 8005, con SQLite nueva. En la revisión
actual no se comprobó que siga en ejecución.

El preview de demo se documentó históricamente en `http://localhost:8008/`,
administrado por `anvil-demo` y con volumen separado. Su disponibilidad actual no
se verificó; las instrucciones de Compose siguen en `docker-compose.demo.yml` y
[`DEMO_PREVIEW.md`](DEMO_PREVIEW.md). Las pruebas de este checkout se atribuyen
solo al árbol local, nunca a un preview no verificado.

Actualización de plantillas compartidas (2026-10-08): el checkout y 8008 admiten
edición versionada, restauración como nueva revisión y control atómico de edición
obsoleta. La migración añadió la tabla de revisiones a la base existente; la
comparación de recuentos antes/después no encontró cambios en ninguna tabla
existente (el escenario detenido y los demás datos se conservaron). Pasaron 398
pruebas backend, 108 PLC y 27 del gateway; el smoke focal de migración, permisos,
restauración, conflicto de versión, UI y cobertura SRS pasó 4/4. `/api/ready`
indicó DB/Docker `ok`; 8003 y 8005 respondieron HTTP 200. La imagen del preview es
`anvil/backend:srs-rf43-template-revisions-20261008`; no se hicieron commit ni push.

Ampliación de RF-43 a presets de componentes (2026-10-08): la biblioteca permite
editar título, descripción y configuración validada, consultar historial y
restaurar una revisión como nueva, con permisos aplicados en backend y control
atómico de conflictos `409`. La migración aditiva/idempotente también crea una
revisión inicial para presets existentes. Pasaron las 399 pruebas de
`backend/tests` y la compilación de la documentación. Se actualizó únicamente
el backend del preview 8008 a
`anvil/backend:srs-rf43-component-revisions-20261008`; `/api/ready` devolvió
`ready` con DB/Docker `ok`, OpenAPI contiene las rutas de edición, historial y
restauración, y 8003, 8005 y 8009 respondieron HTTP 200. El respaldo
previo está en `/tmp/anvil-demo-pre-component-revisions-20261008.db`. El volumen
de 8008 conservó su cuenta, escenario y auditoría; no hubo escenarios en marcha
ni ejercicios activos. El gateway no se recreó. No se hicieron commit ni push.

Verificación E2E de RF-43 (2026-10-08):
[`component_preset_revisions_ui.cjs`](../integration/component_preset_revisions_ui.cjs)
pasó en Microsoft Edge contra Uvicorn local y una SQLite efímera nueva. Desde la
UI editó título, descripción y configuración; una escritura concurrente avanzó
la revisión y el formulario rechazó el guardado obsoleto con el mensaje actual;
el historial mostró las revisiones y restauró la versión inicial como versión 4.
El smoke eliminó el preset de prueba. No desplegó dispositivos Docker ni usó la
base/cuenta del preview; todavía no se ejecuta en CI.

Verificación de la continuación secuenciador (2026-10-08): backend 357/357, PLC 94/94 y
gateway 24/24 unitarios; `control_logic_smoke.py` pasó con un PLC Docker nuevo y
cliente Snap7, verificando CTU y secuenciador. El preview 8008 se reconstruyó con
la imagen backend/gateway de este checkout y `anvil/plc-s7:demo-20261008-seq1`;
`/api/health` y `/inspector.js` devuelven HTTP 200 y el inspector contiene ambos
bloques. El volumen de datos existente de 8008 se conservó. 8003 y 8005 no se reiniciaron y sus
endpoints de health siguen devolviendo 200.

Actualización de retentividad (2026-10-08): el checkout y el preview 8008 añaden
retención optativa de bloques S7 con volumen Docker por escenario/nodo. El demo
usa `anvil/backend:demo-retention-20261008`, el gateway de igual etiqueta y
`anvil/plc-s7:retention-local-20261008`; `/api/ready` confirma DB y Docker, el
volumen `anvil-demo_demo-data` se mantuvo y 8003/8005 no se recrearon. Pasaron
368 pruebas backend, 101 PLC, 26 del gateway y el smoke Snap7 de recreación y
limpieza. `origin/main` continúa en `12a51da`; estos cambios siguen solo locales.
El estado de acceso difiere por preview: 8008 ya tiene cuenta y pide login; 8005
requiere bootstrap pero no tiene token configurado; 8003 no expone la ruta
`/api/auth/status` de este checkout.

En la revisión previa, los tres puertos devolvían HTTP 200 en `/`. Sin embargo, el proceso de 8005 no representa el checkout actual aunque monte
`backend/`: su OpenAPI no contiene las rutas de autenticación presentes en el
código y una consulta de escenario omitió `network_connections`. No se ha
verificado su contenido funcional actual. Las pruebas del checkout se atribuyen
solo al código local y al preview 8008 reconstruido, no a 8003/8005.

En la continuación de seguridad RNF-08/09 se amplió la suite del gateway a 24
pruebas y se añadió una matriz de denegación por defecto para endpoints Docker
de imágenes, build/commit, volúmenes, plugins, Swarm, servicios y secretos.
`dockerd-rootless-setuptool.sh --force check` confirma que el host no cumple los
prerrequisitos: falta `newuidmap`/`newgidmap` del paquete `uidmap`. No se instaló
software ni se detuvo el daemon rootful; RNF-09 sigue parcial.

En la continuación hidráulica de RF-11/20/21, las bifurcaciones directas de
bombas y variadores conservan el caudal total y lo reparten según los límites y
pérdidas de cada rama. Se añadieron al catálogo visual bloques de distribuidor
con porcentaje configurable y colector de dos entradas; ambos conservan el
balance de caudal. `process_pipe_smoke.py` se desplegó en Docker y verificó en
runtime dos rutas paralelas (50 L/min totales, 33,33/16,67 L/min, caída común) y
un recorrido bomba→distribuidor (30/70)→dos ramas→colector→depósito (15+35=50
L/min). `process_manifold_ui.cjs` en Edge confirmó que ambos bloques aparecen en
el catálogo, que el porcentaje se edita desde el inspector y que se muestran sus
puertos, sin guardar el borrador. En RF-04 el diagnóstico ahora señala las
entradas o salidas que falten en un distribuidor/colector; pruebas de API cubren
topologías incompletas y completas. Las suites completas del checkout pasaron:
347 pruebas backend y 81 pruebas PLC. Se eliminaron escenario y stack temporales. Sigue pendiente el
solver nodal general, presión acoplada en uniones, geometría, retornos y dinámica
distribuida. Los previews 8003 y 8005 respondieron HTTP 200 y no se reiniciaron.

En la verificación posterior del runtime de divisor, `process_pipe_smoke.py`
volvió a pasar sobre una API SQLite efímera en 18004 y una imagen de campo
construida desde el checkout. Además del reparto nominal 15/35 L/min, comprobó
un distribuidor 30/70 con ramas limitadas a 10/20 L/min: el origen se limita a
30 L/min, el caudal no atendido por la rama A se redirige a B y el colector y el
depósito reciben 30 L/min. La imagen, API, base y escenario temporales se
retiraron; los previews no se tocaron. Esta prueba no amplía el modelo a un
solver nodal general.

Evidencia previa de esta revisión: el 2026-10-08 pasaron suites con 290 pruebas
de backend, 67 PLC y 16 de `docker_proxy`. En la continuación de RF-20/21 volvieron
a pasar 321 pruebas de backend, 71 PLC y 18 de `docker_proxy`. Tras endurecer
`exec` para los gateways TCP, la suite de políticas se volvió a ejecutar por
separado y pasó 19 pruebas. La implementación de RNF-14 volvió a pasar 325
backend, 71 PLC y 22 de `docker_proxy`. El smoke de
ejercicios pasó en Docker Engine real, verificando tráfico S7 antes, durante y
después de interrumpir una ruta. Se construyeron imágenes con etiquetas locales
aisladas y no quedaron contenedores ni redes Anvil gestionados recientes.
El terminal participante pasó smokes con Docker Engine/gateway real y navegador
Playwright en backend aislado. En esta revisión se corrigió la limpieza de sesiones
`exec`: conserva la asociación mientras corre, la libera al terminar, cerrar un
túnel interactivo o borrar el contenedor, y aplica expiración de inactividad a los
casos que no consulten estado terminal. El smoke real volvió a pasar con desconexión
abrupta y liberación verificada.
El mismo día `template_onboarding_ui.cjs` pasó en Edge sobre un backend/gateway
aislado: creó y desplegó la plantilla inicial desde la UI, comprobó por S7 que
el PLC leía 50,30 % cuando el tanque llegó a 50,30 L, y observó que paraba bomba
y válvula. Se corrigieron dos fallos que el flujo real descubrió: la
UI cargaba el registro de nodos de campo como otra instancia ES module y el
gateway retiraba el seguimiento de una sesión Docker `exec` antes de consultar
su resultado. Se añadió cobertura para el registro compartido, la limpieza del
smoke y las conexiones de proceso en diagnósticos. Los previews 8003 y 8005 no
se modificaron.
También pasó `process_map_ui.cjs` en Edge contra una imagen backend construida
desde este checkout y un gateway aislado. En la demo creó desde el mapa un enlace
Ethernet lógico, comprobó que se distingue de I/O, S7 y HMI, y verificó que
persiste al guardar y reabrir. Después abrió la plantilla de fábrica, confirmó
cuatro enlaces físicos, tres de señal, dos relaciones de control ON/OFF y dos
de adquisición HMI, añadió el enlace Ethernet y verificó que los tipos siguen
distintos tras guardarlo y reabrirlo. El smoke desplegó la demo original y
comprobó estados en vivo. Se
autenticó con una cuenta efímera, confirmó en el diálogo de preflight el aviso
de salidas PLC sin bloques de control y solo entonces continuó el despliegue;
limpió los escenarios, contenedores y red temporal. Los previews 8003 y 8005
respondieron HTTP 200 antes y después.
En la continuación de RNF-14, las siete imágenes locales se construyeron con
sus bases fijadas y se inventariaron desde los contenedores terminados: se
generaron y validaron siete documentos SPDX 2.3 y un manifiesto de trazabilidad
con sus IDs Docker, referencias base y hashes de entradas/SBOM. La suite backend
pasó 327 pruebas; PLC y gateway, 71 y 22 en esta misma revisión. El workflow que
archiva esos ficheros todavía no ha corrido en GitHub.
`control_logic_smoke.py`
comprobó con Snap7 en Docker la regla ON/OFF, una compuerta BOOL AND y un TON que
respeta su preset y resetea la salida al bajar la entrada. `process_pipe_smoke.py`
pasó de nuevo contra un backend aislado: verificó 40 L/min, una pérdida de
16 kPa y lectura de 84 kPa en el sensor conectado al runtime Docker.
`packet_capture_smoke.py` capturó una lectura Snap7 y
exportó un PCAP válido con TCP/102; `deployment_bundle_smoke.py` levantó el Compose
exportado y comprobó que sobrevive al borrado del escenario de origen. Son
evidencias locales puntuales, no un resultado de CI ni una validación de los
previews.

En la continuación de RF-19/RNF-02 se añadió jitter de respuesta determinista, uniforme o normal en S7 y Modbus TCP, con semilla reproducible y límites configurados; los escenarios anteriores conservan el perfil determinista por defecto. El smoke de protocolo Modbus con PyModbus estándar pasó 40 lecturas por cada perfil estadístico contra el servidor real. En aquella verificación histórica de RF-20, el runtime ya ordenaba redes acíclicas por dependencia, pero el ciclo tanque→válvula→tanque aún no tenía criterio de convergencia ni cálculo de presión de lazo; esa limitación de propagación quedó después cubierta por la prueba de estabilidad descrita en la fila RF-20. Las suites de aquella fase pasaron 351 pruebas backend y 90 PLC. En esa revisión aún faltaba latencia configurable de ruta, ahora cubierta al final de este documento; siguen sin modelarse latencia por paquete, variación del scheduler ni tiempo real.

**RF-09/22 · memoria SR (2026-10-08).** Se añadió una memoria BOOL SET/RESET
configurable con prioridad RESET en el mismo scan. El inspector la configura,
el esquema resuelve y valida sus señales, y el mapa/API protegen su salida frente
a escrituras externas. Pasaron 92 pruebas del runtime PLC y 74 backend enfocadas;
`integration/control_logic_smoke.py` pasó en Docker con Snap7 y verificó que
SET activa, la salida se conserva al retirar SET, RESET la desactiva y RESET
domina cuando ambas entradas están activas. El preview 8008 se actualizó desde
este checkout y los endpoints HTTP principales respondieron 200. La memoria es
volátil por defecto; `retain_logic_state` permite conservarla al recrear el PLC.
Este bloque no convierte Anvil en un editor Ladder/ST ni en runtime IEC 61131-3.

**RF-09/22 · temporizador TOF (2026-10-08).** El bloque de temporización admite
TON (retardo a la conexión, predeterminado y compatible con escenarios
anteriores) y TOF (salida inmediata y retardo al bajar la entrada, cancelable si
la entrada vuelve a subir). Se configura desde el inspector y se valida en el
modelo/API; el estado del retardo puede restaurarse con la opción de retención del
PLC. Las pruebas PLC verifican transición, cancelación, retención y modo inválido;
las pruebas del adaptador confirman que el modo TOF llega a la configuración de
runtime. La temporización sigue limitada al reloj del contenedor y a cada scan.
La suite PLC completa pasó 103 pruebas y el adaptador backend pasó 35; el smoke
Docker/Snap7 verificó TON y TOF en un PLC desplegado localmente. El preview 8008
se actualizó a `anvil/plc-s7:srs-tof-20261008` y
`anvil/backend:srs-tof-20261008`, conservando su volumen de datos. 8003 y 8005
respondieron HTTP 200 antes y después; no había contenedores de escenarios
activos durante la actualización.

**RF-36 · consulta agregada SCADA (2026-10-08).** Se añadió
`GET /history/aggregate`, con rango de hasta siete días, 1.000 intervalos y
100.000 observaciones por consulta. Devuelve media/mínimo/máximo para lecturas
numéricas de calidad `good`, conteos de calidad y estados BOOL; el inspector usa
la media por intervalos de cinco segundos en una ventana de diez minutos. El
endpoint y el filtrado de permisos se cubren en `test_scada.py` y la gráfica en
`test_frontend.py`; pasaron los 385 tests backend y la prueba de matriz SRS. El
runtime actual se desplegó en 8008 como
`anvil/backend:srs-scada-aggregate2-20261008`; `/api/ready` dio `ready` con base
y Docker `ok`, se conservó `anvil-demo_demo-data` y 8003/8005 siguieron HTTP 200.
La falta de muestras durante más tiempo que el buffer SCADA sigue siendo una
limitación documentada.

**RF-09/22 · secuenciador BOOL (2026-10-08).** Se añadió al mismo runtime un
secuenciador one-hot configurable entre 2 y 16 salidas distintas. Cuenta flancos
ascendentes, sostiene el paso terminal y aplica RESET prioritario para volver al
primero; el inspector permite ordenar pasos y editar sus salidas. Las pruebas
unitarias verifican avance por flanco, salida one-hot, saturación terminal,
reset y conflicto de entradas; el smoke Docker/Snap7 también comprueba esos
casos. La posición es volátil al reiniciar por defecto; `retain_logic_state`
permite restaurarla. Ladder/ST y el diagnóstico de calidad de las entradas
siguen pendientes.

## Leyenda

- **Hecho:** hay código y una prueba o flujo operativo que lo respalda.
- **Parcial:** existe una parte, con límites indicados.
- **Pendiente:** no existe una implementación que cumpla el requisito.
- **Futuro:** el propio SRS lo excluye de esta versión.

## Requisitos funcionales

| Req. | Estado | Implementación actual / brecha |
|---|---|---|
| RF-01 | Parcial | Nodos OT y de campo editables. Se crean enlaces de señal, proceso y Ethernet. La acción **Migrar campo a copia** convierte componentes PLC S7 heredados en objetos de campo y canales `io_channel`, manteniendo direcciones y reglas sin alterar el origen. Si el escenario tiene una zona de runtime de campo seleccionada, la copia conserva cada objeto en la zona de su PLC, declara los cruces y los deja bloqueados hasta autorizar explícitamente sus gateways; si no hay selección explícita, mantiene la validación antigua de zona única. `test_preview_keeps_original_and_addresses`, `test_migration_creates_independent_copy_and_preserves_s7_addresses_and_logic`, `test_migration_preserves_both_pump_addresses_and_flow_parameters` y `test_migration_copy_keeps_field_by_plc_and_blocks_cross_zone_gateway` cubren el contrato. La vista previa es de solo lectura e indica el endpoint POST disponible. Con un switch, los enlaces de cada nodo al switch se validan como miembros del segmento L2 compartido del bridge Docker; no hay filtrado por puerto. Sin switch, los enlaces Ethernet son descriptivos. |
| RF-02 | Hecho | Inspectores por tipo para PLC S7, Modbus, HMI, dispositivos virtuales y objetos de campo. |
| RF-03 | Parcial | Enlaces de señal PLC-campo, proceso físico, Ethernet, control S7 y rutas TCP se distinguen con estilos propios. Las flechas de control se derivan de entradas y salidas configuradas en reglas ON/OFF, temporizadores, rungs BOOL (contactos principales, adicionales y ramas paralelas), R_TRIG/F_TRIG, memorias SR/RS, CTU y secuencias (avance/reinicio a cada paso); `test_process_map_renders_links_for_every_plc_logic_block` verifica el módulo servido y su marcador visual; `plc-control-links.test.mjs` comprueba el mapeo funcional de entradas, salidas, ramas y pasos de secuencia. Con switch, los enlaces al switch representan pertenencia al bridge L2 compartido y se validan; sin switch son descriptivos. `process_map_ui.cjs` verifica estilos y persistencia de la topología. No hay filtrado por puerto ni routing IP genérico. |
| RF-04 | Hecho (alcance literal) | Validación de esquema/IP/canales al guardar y revalidación del modelo persistido en el endpoint de despliegue; errores almacenados o legacy devuelven HTTP 422 antes de fijar imágenes o invocar Docker (`test_deploy_revalidates_stored_topology_before_touching_docker`). El endpoint de diagnósticos también convierte configuraciones persistidas inválidas en un informe `valid=false` con rutas de campo accionables, en vez de un error 500 (`test_diagnostics_returns_actionable_errors_for_invalid_stored_topology`). La API rechaza errores de esquema antes de tocar Docker; los avisos de diseño siguen consultivos y la interfaz muestra su detalle y pide confirmación antes de continuar. Las señales estáticas comprueban tipos, unidades y compatibilidad de rangos declarados. Los canales REAL S7 y registros UINT16 Modbus admiten límites opcionales explícitos; lecturas HMI/SCADA/API marcan `out_of_range`, preservan calidad protocolaria y rechazan escrituras fuera de límites, sin alterar el proceso en las lecturas. Unitarios/API cubren límites y valor inicial, lecturas dentro/fuera, calidad mala, rangos omitidos y escritura Modbus fuera de rango. Los límites Modbus aplican al entero raw; no existe conversión de escala. El inspector define límites solo en registros y oculta esos controles para coils/entradas discretas. `range_diagnostics_ui.cjs` verifica configuración y guardado desde UI de rangos S7 REAL y Modbus UINT16. Se corrigió además un fallo del inspector que descartaba `options` de los campos select y una carga de escenario que dejaba obsoleto el selector de dispositivo. El preflight avisa de HMI sin destinos, actuadores/sensores de campo desconectados, puertos de proceso incompletos y fragmentos hidráulicos que no forman un camino continuo desde una fuente a un depósito receptor o válvula terminal; los enlaces de medida de sensores no cuentan como tubería. Los avisos son consultivos: el escenario se puede guardar y el endpoint mantiene `valid=true` si no hay errores de esquema. `process_map_ui.cjs` verifica la topología continua de fábrica y una rama fragmentada. También avisa de zonas aisladas y actuadores sin señal de mando. Para salidas PLC S7 sin lógica, contrasta individualmente el destino de cada bloque (reglas analógicas, lógica BOOL, TON, SR, CTU y pasos de secuencia) con cada actuador heredado o canal independiente enlazado a `command`; avisa explícitamente que el mando manual sigue disponible. Los avisos no bloquean el guardado ni el despliegue. `test_topology_diagnostics_warns_when_independent_actuator_has_no_plc_logic`, `test_topology_diagnostics_accepts_independent_actuator_driven_by_sequence` y `test_topology_diagnostics_checks_each_legacy_actuator_output` cubren salidas sin lógica, controladas por secuencia y actuadores heredados ajenos a otro bloque. El preflight detecta ahora también una señal de sensor de campo conectada a un canal de entrada PLC que ningún bloque lógico consume (`plc_sensor_input_unused`); al añadir la entrada a una regla configurada, el aviso desaparece. `test_topology_diagnostics_warns_when_sensor_input_is_not_used_by_plc_logic` cubre ambos estados y `test_deploy_runs_preflight_and_confirms_warnings` cubre que el editor muestre mensajes de diagnóstico antes de desplegar. También se detecta un canal de salida gobernado por lógica pero no conectado a un actuador de campo (`plc_logic_output_unconnected`); el aviso desaparece al conectar la señal. `test_topology_diagnostics_warns_when_logic_output_is_not_wired_to_field_actuator` cubre ambos casos. El mapa ahora dibuja el control completo para todos los bloques soportados (`test_process_map_renders_links_for_every_plc_logic_block`). Es un aviso consultivo: no infiere automáticamente qué lazo de control debería existir ni impide diseños manuales. Comprueba alcanzabilidad declarada para destinos HMI/SCADA S7/Modbus, remote_input S7 y señales PLC↔campo interzona; detecta rutas deshabilitadas y rutas TCP genéricas que no configuran un cliente de protocolo. En escenarios desplegados contrasta contenedores/healthchecks y sondea cada ruta habilitada desde su origen. Para cada binding PLC↔campo contrasta dirección, objeto y puerto con el estado del bridge del PLC, además de exigir un intercambio correcto en los últimos 2 s. La interfaz presenta resultado por binding y advertencia de rango en HMI/SCADA. Comunicaciones no modeladas siguen pendientes. |
| RF-05 | Hecho (JSON + revisiones) | CRUD, clonado, importación/exportación `schema_version: 2`, migración explícita v1→v2 para completar `network_connections` y revisiones inmutables al guardar cambios, con listado, detalle y restauración auditada. Los documentos legacy sin sobre se interpretan como v1; no hay YAML ni migración de versiones futuras aún no definidas. |
| RF-06 | Parcial | El escenario define zonas Purdue L0–L5/DMZ. Rutas S7/Modbus, PLC receptor→emisor S7, campo HTTP y TCP genéricas por origen/destino/puerto unen zonas mediante proxies por flujo explícitos, restringidos al IP del nodo origen y bloqueables. El runtime central de campo puede seleccionarse en una zona; objetos distribuidos conservan su zona física y cada PLC remoto requiere habilitar el gateway HTTP explícitamente. El routing se limita a esos flujos declarados, no es un router IP genérico. |
| RF-07 | Hecho (biblioteca integrada) | Cinco plantillas empaquetadas y plantillas compartidas publicadas por admin/instructor, con creación directa de escenarios detenidos desde la interfaz/API. Las plantillas compartidas se gestionan según RF-43. |
| RF-08 | Hecho (inventario configurable literal) | El catálogo configurable incluye PLC S7, Modbus TCP/RTU, SCADA, HMI, gateway, estación de participante, estación de ingeniería y switch Ethernet. Los tipos de campo independientes incluyen sensor analógico/digital, motor, válvulas on/off/proporcional, bomba, variador, calentador, depósito, tubería, distribuidor, colector y reactor; sus esquemas se validan en `backend/models/field.py` y se presentan en el catálogo de campo. `test_device_catalog_and_virtual_scenario_configs` verifica los adaptadores y `test_required_process_and_field_component_types_are_configurable` valida conjuntamente el inventario independiente; `test_variable_speed_drive_has_bounded_real_ports_and_physical_flow` y `integration/ethernet_switch_smoke.py` aportan comprobaciones funcionales de VFD y segmento L2. El switch implementa pertenencia a bridge interno Docker; no simula VLAN/STP ni routing IP. El VFD aplica consigna y modelo de flujo/presión simplificado, no dinámica electromecánica ni curva de par. Estas limitaciones de fidelidad no quitan del catálogo los tipos mínimos pedidos por RF-08; se detallan en RF-11 y [fidelidad](DEVICE_FIDELITY.md).
| RF-09 | Hecho (bloques funcionales equivalentes) | El runtime ejecuta ON/OFF con histéresis, rungs AND/OR/XOR con 2–8 contactos NO/NC y hasta siete ramas paralelas (serie principal AND, ramas OR; cada rama admite 1–8 contactos NO/NC), memorias IEC SR (SET prioritaria) y RS (RESET prioritaria), temporizadores TON/TOF/TP, CTU por flanco ascendente y secuenciador BOOL one-hot de 2–16 pasos, y R_TRIG/F_TRIG emiten pulsos BOOL de un scan por flanco ascendente/descendente. `test_iec_edge_triggers_emit_one_scan_pulses_and_retain_input_state` cubre ambos y la restauración del estado previo. TP genera un pulso de duración fija en el flanco ascendente; no se re-dispara hasta que la entrada baje. `test_tp_generates_fixed_pulse_on_rising_edge_and_retriggers_only_after_low` y `test_tp_retained_pulse_resumes_with_remaining_time_after_restart` cubren el ciclo, rearme y retención; `integration/control_logic_smoke.py` verifica la conducta con Snap7 en un PLC Docker. `OnDelayTimerInput` y `ControlTimerConfig` validan los tres modos y la interfaz permite configurarlos. El inspector ofrece `retain_logic_state` por PLC: conserva memoria ON/OFF, SR, tiempo TON/TOF/TP (pausado durante la parada), valor y flanco previo de CTU, detectores R_TRIG/F_TRIG y secuenciador en un volumen Docker gestionado e individual por escenario/nodo. La huella de configuración descarta estados incompatibles; al detener/recrear el PLC se conserva el volumen y al borrar el escenario se elimina. El Docker proxy permite exclusivamente ese montaje en el PLC S7 que lo solicita y filtra volúmenes por propiedad Anvil. `test_rs_latch_sets_holds_and_set_dominates`, `test_plc_logic_editor_assets_are_served`, `plc.tests.test_control_logic`, `plc.tests.test_retained_state`, `docker_proxy.tests.test_policy`, `backend.tests.test_docker_manager` y `integration/retained_state_smoke.py` verifican comportamiento y recreación real. Los bloques ofrecen una forma configurable de lógica equivalente para el runtime S7 y asocian componentes I/O, pero no implementan un editor Ladder/ST arbitrario ni la biblioteca IEC completa. Es un modelo del simulador, no memoria real certificada. Entradas remotas S7 admiten `stale_behavior=hold` (por defecto) o `force_off`; esta última desenergiza las salidas de bloques dependientes durante `waiting/stale` y reinicia sus estados. No hay editor Ladder/ST ni runtime IEC 61131-3. |
| RF-10 | Parcial | DB, marcas M y áreas de proceso I/Q S7 permiten canales BOOL/REAL con offsets automáticos independientes por área o byte/bit explícitos en `io_channel`; el backend rechaza solapes, REAL desalineados, bits sin byte y canales que exceden `db_size`. El inspector permite configurar estos offsets; `test_api.py` confirma guardado, lectura del mapa M4.3/QD6 y rechazo HTTP 422 por colisión. El mapa API/UI, HMI/SCADA y enlaces de campo usan la dirección resuelta. I es de solo lectura desde HMI/SCADA; las salidas Q/M y canales DB autorizados son escribibles. Snap7 registra área y bytes de operaciones DB/M/I/Q; el endpoint y panel de protocolo muestran las cuatro áreas. Los componentes S7 heredados (válvulas, motores, señales discretas, sensores REAL, bombas y entradas remotas BOOL/REAL) también admiten offsets DB byte/bit explícitos, conservando la asignación automática cuando se omiten; bomba reserva mando BOOL y caudal REAL en byte+2. `test_legacy_s7_components_accept_explicit_offsets_and_keep_auto_defaults`, `test_legacy_s7_explicit_offsets_reject_overlap_alignment_and_invalid_bits`, `test_s7_io_map_persists_explicit_offsets_and_rejects_collisions` y `test_legacy_s7_components_expose_optional_db_offsets` verifican mapa, colisiones, alineación e inspector; `integration/s7_explicit_address_smoke.py` construye el runtime desde el adaptador, escribe DB1.DBX2.3 mediante Snap7 sin tocar bits vecinos y lee el REAL configurado en DB1.DBD8 en un contenedor Docker aislado. Los bloques lógicos internos (TON/TOF/TP, contadores y secuencias) aún usan asignación derivada de sus señales; no se emula direccionamiento simbólico TIA ni todo su catálogo de temporizadores. Los cuatro espacios Modbus (coils, discrete inputs, holding e input registers) también son configurables en TCP y RTU; `test_modbus_discrete_input_cannot_be_used_as_actuator_command` verifica que una discrete input de solo lectura no pueda mandar una válvula, mientras `test_boolean_field_input_compiles_to_modbus_discrete_input_binding` permite que el runtime de campo actualice el estado de entrada. |
| RF-11 | Parcial | Bomba, variador, depósito, válvulas on/off/proporcional, sensores y bloques de distribución/unión comparten el balance determinista. El mando REAL del VFD escala velocidad/caudal; bomba/VFD admiten presión nominal configurable; la pérdida cuadrática de tuberías limita el caudal. La capacidad de la válvula on/off se limita al caudal nominal y a cero cerrada; la proporcional aplica caudal nominal × apertura y limita también el flujo de origen, para conservarlo a través del actuador. Las válvulas admiten pérdida nominal `pressure_drop_kpa` a su caudal `flow_rate_lpm`, con pérdida cuadrática y presión de salida observable por un tap de sensor; `test_valve_pressure_loss_reduces_source_flow_and_reaches_downstream_pressure` y `test_proportional_valve_pressure_loss_respects_opening_capacity` comprueban ambos tipos. El valor predeterminado 0 conserva escenarios existentes; no se modela Cv ni curva característica de fabricante. El 2026-10-19 `field_valve_balance_smoke.py` pasó en la imagen `anvil/field:codex-valve-pressure` recién construida, ejecutada con red deshabilitada y sin puertos publicados; verificó la limitación del caudal de origen, ΔP real y lecturas de presión de salida para ambas válvulas. `test_closed_valve_limits_upstream_pump_flow_to_zero`, `test_proportional_valve_capacity_scales_upstream_flow_and_is_conserved` y `test_parallel_closed_valve_branch_does_not_consume_pump_flow` cubren el runtime. Sensores `process` leen el valor calculado del puerto físico compatible (incluidos caudales de bomba/tubería/válvula/depósito y ramas de distribuidor); los taps de medida no dividen caudal ni entran al grafo hidráulico. Las capacidades compartidas después de colectores que reúnen ramas de una misma fuente se propagan al origen; `test_process_splitter_reroutes_capacity_limited_flow_and_mixer_conserves_it` cubre el balance. `test_flow_sensors_read_their_connected_physical_ports` y `test_process_measurement_sensors_can_tap_flow_without_creating_branches` cubren lectura y validación. `integration/field_valve_balance_smoke.py` pasó el 2026-10-16 en un contenedor Docker aislado (`network_mode=none`) y sin publicar puertos; verificó cierre, apertura proporcional al 40 % (24 L/min), conservación de 50 L/min en una rama abierta y otra cerrada, atasco cerrado de una válvula de rama y recuperación al restaurarla, lectura de caudal en un tap y estabilidad de recirculación. Las repeticiones del 2026-10-16 construyeron `anvil/field:rf23-valve-fault` y `anvil/field:rf20-merge-capacity` desde el Dockerfile actual; la última también verificó la restricción de salida común descrita en RF-20. Las bifurcaciones directas conservan caudal y lo reparten según capacidad; el distribuidor explícito divide por porcentaje configurable y el colector suma sus dos entradas con pérdida cuadrática opcional referida a `reference_flow_lpm`; `test_mixer_pressure_loss_reduces_shared_source_flow_and_is_observable`, `test_single_pump_pressure_balance_includes_mixer_loss` e `integration/field_mixer_loss_smoke.py` verifican fuentes compartidas y una fuente en serie, caída y conservación Docker. `process_pipe_smoke.py` verifica en Docker presión/caudal en serie, ramas paralelas y distribuidor→ramas→colector→depósito. Siguen faltando solver general de redes, curvas reales de bomba/válvula, geometría y transitorios; ver [FIELD_OBJECTS.md](FIELD_OBJECTS.md). |
| RF-12 | Parcial | HMI dispone de una vista de operador independiente del inspector, con selección de HMI del escenario, refresco cada 2 s, tarjetas de señales y alarmas, escritura de salidas S7 BOOL/REAL y coils/holding registers solo cuando el mapa y rol autorizan, reconocimiento de alarmas propias y del SCADA asociado en la misma zona y sinóptico gráfico del proceso. Alarmas propias se configuran por tag seleccionado BOOL (estado esperado) o numérico REAL/UINT16 (umbral superior/inferior); el backend las evalúa solo con valores leídos por protocolo desde esa HMI. Cada regla HMI permite configurar `delay_ms` (0 por defecto, hasta 24 h): el estado solo se activa tras observar continuamente la condición con calidad válida; una lectura inválida reinicia una condición aún pendiente. El avance del retardo depende del ciclo de sondeo de la HMI, no de un temporizador independiente. Estado, condición pendiente y reconocimiento persisten en SQLite; transiciones activada/normalizada se conservan y aparecen en el panel (últimas 50). Durante mala calidad o escenario detenido/modificado se conserva la última instantánea, se marca como obsoleta y se deshabilitan mandos y reconocimientos; el panel muestra el estado de operación y hora de lectura. La calidad de proceso enlazada a una entrada PLC se consulta mediante un `exec` fijo permitido por Docker Gate y restringido a las direcciones input declaradas; no permite código arbitrario. El refresco reconcilia el DOM por identidad estable: mantiene tarjetas, sinóptico, acordeones abiertos, foco/consignas editadas y feedback de acciones entre ciclos. La selección de HMI invalida respuestas antiguas en vuelo. El sinóptico dibuja conexiones físicas y solo muestra como telemetría tags PLC/Modbus leídos por esa HMI; los objetos sin tag leído indican “Sin lectura PLC asociada”. Una salida REAL S7 o holding register Modbus con escala explícita puede accionar una válvula proporcional. `test_frontend.py` valida el contrato; el 2026-10-23 pasaron 74 pruebas frontend, 19 pruebas API de operaciones HMI y `integration/workspace_ui.cjs` en Microsoft Edge con API y SQLite efímeras. El smoke navegador cubre selección de HMI y los recorridos principales del workspace, pero no Axe-core en ese corte. En la revisión local del 2026-10-26, las lecturas actuales nombran el tag y alarmas/historial identifican también el controlador y la dirección en cada `<output>`; `test_hmi_live_value_outputs_have_tag_specific_accessible_names` y la suite frontend (82 pruebas) verifican el contrato del markup; `workspace_ui.cjs` confirmó en Edge que el refresco conserva el nombre y el navegador expone el valor con rol status y nombre accesible. El 2026-10-27 la demo aislada `http://localhost:8014/` respondió 200: después de reconstruir backend y Gate, `/hmi/hmi-water/values` entregó 7 señales con calidad de proceso `good` y el escenario conservó estado `running`; antes el endpoint fallaba con 502 por el rechazo del Gate. Siguen faltando expresiones complejas, retención configurable y prueba física con HMI comercial. |
| RF-13 | Parcial | Contenedor SCADA sondea S7, Modbus TCP y Modbus RTU virtual mediante PyModbus SerialClient por túnel raw TCP; `integration/modbus_rtu_smoke.py` verifica desde cliente externo las lecturas/escrituras RTU, la adquisición SCADA de seis puntos, una escritura FC06 iniciada por SCADA y su lectura desde otro cliente, además del evento de auditoría sin valor de proceso. El transporte serie es 8N1 sobre pseudo-terminal, no RS-485 físico. El runtime evalúa umbrales con retardo configurable (0 por defecto; máximo 24 h) y expone lectura/tendencia/reconocimiento de alarmas. La condición debe persistir en muestras con calidad válida y una lectura normal/errónea reinicia el retardo pendiente; la precisión depende del periodo de sondeo. Los inicios de retardo pendientes se persisten en SQLite y se restauran en el runtime al consultar alarmas después de recrearlo; el siguiente sondeo vuelve a validar condición y calidad. La adquisición escribe en una cola SQLite durable, en un volumen Docker exclusivo del nodo, configurada entre 1.000–100.000 muestras y 16–512 MiB de payload JSON (100.000/128 MiB predeterminados; el archivo SQLite requiere espacio extra); el backend recoge lotes de hasta 10.000, persiste con clave idempotente y confirma el cursor tras el commit mediante token efímero. El colector rechaza lotes con muestras/puntos inválidos sin confirmar el cursor; una regresión verifica que el dato permanezca pendiente y que un lote válido posterior sí se persista antes de su ACK (`test_historian_does_not_acknowledge_a_batch_with_invalid_samples`). La cola sobrevive a caída del backend y recreación del contenedor; si alcanza su límite descarta las muestras pendientes más antiguas y expone el contador de pérdidas en el snapshot/UI. El historial durable del backend sigue limitado a 1.000.000 de observaciones por escenario. Alarmas activas y reconocimiento se conservan en SQLite y se limpian solo al observar una lectura válida normal. Un arranque aún sin primer sondeo o un error de calidad conserva el último estado activo marcado como obsoleto; una condición pendiente se descarta si la calidad es mala. La cola durable no evita pérdidas si se llena ni mide mientras SCADA o la fuente están detenidos. El panel/API permiten escribir salidas S7 BOOL/REAL, coils y holding registers autorizados con mapa de E/S, firewall y auditoría; un holding register escalado acciona una válvula proporcional. El histórico se descarga en CSV desde el inspector/API, incluso detenido. La HMI incluye sinóptico del circuito físico limitado a tags leídos desde sus destinos configurados. Faltan expresiones complejas de alarma y cliente OPC UA. |
| RF-14 | Hecho · mecanismo integrado documentado | [`EXTENDING_DEVICES.md`](EXTENDING_DEVICES.md) documenta cómo añadir un tipo de nodo mediante adaptador registrado, esquema/descriptores de propiedades, runtime Docker, módulo de UI, permisos/API, gateway y pruebas. El backend descubre adaptadores empaquetados y `DeviceInput` selecciona su esquema sin cambiar el modelo común. El registry rechaza en importación adaptadores abstractos, esquemas públicos que no sean Pydantic, metadata de catálogo vacía o declaraciones de capacidad mal formadas; `DeviceRegistryContractTests` verifica estos rechazos antes de mutar el registry. `test_documented_device_extension_is_visible_and_creatable_through_api` verifica catálogo, creación por API, rechazo HTTP 422 de campos desconocidos y construcción de runtime/opciones Docker del adaptador temporal; `test_registered_device_config_schema_is_selected_without_changing_device_input` cubre selección de esquema sin alterar el modelo común. El catálogo publica `protocols`/`capabilities` declarados, pero esos metadatos no prueban fidelidad. El contrato satisface el mecanismo documentado del SRS mediante código integrado y empaquetado; no hay instalación dinámica de terceros, hot reload ni sandbox de plugins. |
| RF-15 | Parcial | S7/Snap7, Modbus TCP y tramas Modbus RTU sobre pseudo-terminal 8N1 con túnel raw TCP sin MBAP. Las integraciones TCP y RTU prueban FC01–08 (incluido FC08/00, loopback sin cambios de estado), FC11/12 (contadores/eventos), FC15/16, FC17 (Report Server ID), FC22 Mask Write Register, FC23 Read/Write Multiple Registers y FC43/14 Read Device Identification. Ambas verifican identidad Anvil con clientes PyModbus estándar. La ampliación se ejecutó el 2026-10-26 con el smoke Docker RTU y `modbus_protocol_test.py` local; no emula señal eléctrica RS-485, bus multi-drop ni errores de cable, y tampoco cubre todos los códigos estándar Modbus. |
| RF-16 | Parcial | `integration/modbus_protocol_test.py` usa un cliente PyModbus sin modificar para TCP y comprueba FC01–08 (FC08/00 de loopback), FC11/12, FC15/16, FC17, FC22/23 y FC43/14; excepciones 2/4, cierre y latencia también se verifican en TCP. El 2026-10-26, `modbus_rtu_smoke.py` probó esas mismas funciones RTU en un contenedor de escenario sin puertos publicados, más perfiles de fallo, operaciones de backend y adquisición/escrituras SCADA/HMI; el smoke usó imágenes locales ya existentes, no recién construidas. `external_protocol_probe.py` usa Snap7 externo para consultar CPU info/estado, código de pedido, parámetros de comunicación y protección, además de leer/escribir DB, con perfiles S7-315 y Anvil. El perfil S7-315 devuelve cadenas de plantilla de Snap7, no identifica hardware genuino. No se ha caracterizado equivalencia amplia frente a hardware real ni cliente físico serie; los códigos Modbus probados no implican implementación del conjunto completo. |
| RF-17 | Hecho (alcance literal) | Modbus TCP y RTU permiten configurar unit ID, puerto, retardo fijo y jitter (0–10 000 ms), perfiles determinista/uniforme/normal con semilla, excepción Device Failure o respuesta omitida; TCP cierra la conexión y RTU mantiene el túnel serie disponible. `modbus_protocol_test.py` verifica TCP y `modbus_rtu_smoke.py` en Docker comprueba retardo+jitter con excepción 4, timeout reproducible y recuperación de la siguiente solicitud RTU. S7 admite perfiles de jitter, modo `timeout` y probabilidad/semilla reproducible para suprimir respuestas a lectura/escritura sin impedir el establecimiento de sesión; `s7_fault_smoke.py` en Docker con Snap7 verifica ambos. Fuera del alcance literal quedan la caída persistente de sesión S7 y la temporización de red de tiempo real. |
| RF-18 | Parcial | `backend/devices/protocols.py` registra perfiles comunes de protocolos con transporte, rol cliente/servidor, estado `implemented`/`planned` y referencias de evidencia. `GET /api/scenarios/protocols` expone ese catálogo; el registro de adaptadores rechaza protocolos desconocidos o planificados, por lo que estos no se pueden anunciar como funcionales. S7, Modbus TCP, RTU virtual y los clientes S7/Modbus TCP/RTU virtual aparecen como implementados; OPC UA, DNP3, IEC 60870-5-104, EtherNet/IP, PROFINET e IEC 61850 aparecen explícitamente como planificados. `test_adapter_protocols_must_reference_implemented_profiles`, `test_protocol_registry_rejects_duplicate_and_malformed_entries` y `test_device_catalog_and_virtual_scenario_configs` cubren registro, separación de estado y API. La guía [EXTENDING_DEVICES.md](EXTENDING_DEVICES.md) explica cómo extenderlo. Los perfiles planificados son metadatos de roadmap, no runtimes; esos protocolos aún no tienen configuración ni operaciones. Tampoco hay instalación dinámica ni plugins externos. |
| RF-19 | Parcial | Ciclo nominal S7 configurable por PLC entre 10 y 5000 ms, con retardo/jitter de scan opcional (0–10 000 ms) y perfiles determinista/uniforme/normal reproducibles por semilla; los componentes de proceso reciben el delta monotónico real entre scans. Sin jitter, el scan y el puente de campo usan plazos monotónicos a frecuencia fija y descartan slots vencidos sin ráfagas. El periodo del motor físico también se configura por escenario en `field_runtime.cycle_ms` (10–5000 ms; 100 ms por defecto). Si un ciclo se retrasa, se omiten plazos vencidos y se registra un aviso en vez de ejecutar una ráfaga de scans atrasados. Retardo fijo y jitter acotado de respuesta S7/Modbus TCP configurables entre 0 y 10 000 ms. El jitter permite secuencia determinista (predeterminada), distribución uniforme entre cero y el máximo, o normal centrada en la mitad del máximo con desviación máximo/6 recortada a sus límites; la semilla permite repetir muestras entre runtimes. `test_scan_jitter_configuration_is_bounded_and_seeded`, `test_s7_scan_jitter_configuration_reaches_runtime`, `test_scan_jitter_is_bounded_seeded_and_added_without_catch_up`, `test_jittered_cycle_skips_overdue_slot_and_waits_for_next_deadline` y `test_scan_jitter_uses_elapsed_time_for_component_physics` verifican validación, transferencia, repetibilidad, descarte de slots y delta físico monotónico. La suite PLC completa pasó 246 pruebas y el backend 604; el smoke `integration/control_logic_smoke.py` pasó en Docker/Snap7 con jitter de scan uniforme activo (10 ms, semilla 23). Cada ruta TCP explícita admite retardo fijo por sentido (0–10 000 ms, predeterminado 0), aplicado por bloque reenviado por el proxy; no representa latencia por paquete. El sondeo SCADA es configurable. RTU admite baudios nominales para calcular temporización de trama, sin señal eléctrica temporizada. La planificación del SO, sus pausas y la contención de CPU aún pueden retrasar los ciclos; no se garantiza tiempo real ni se modela jitter del scheduler. |
| RF-20 | Parcial | Balance de volumen por caudal/tiempo; las salidas se limitan al inventario por paso y el rebose se contabiliza como `overflow_liters` acumulado/`overflow_lpm` instantáneo, presión estática en depósitos y rutas simples de gravedad, además de pérdidas locales agregadas K en tuberías según su diámetro (minor_loss_coefficient, contrastado en la prueba test_pipe_minor_loss_coefficient_limits_flow_and_reports_pressure_drop) entre depósito fuente y receptor (incluido retorno sin diferencial de presión), presión compartida de fuentes de bomba/VFD y dos tanques en colectores simples, y un tanque local en cadena simple (test_tank_source_joins_pressure_coupled_mixer_chain_and_conserves_volume), presión nominal de bomba/VFD, pérdidas cuadráticas en serie, reparto paralelo simple y bloques de flujo que dividen/suman caudal conservando masa. El depósito calcula temperatura uniforme con mezcla de entrada, pérdidas térmicas lineales y calentador ideal on/off (`heater.heat` kW → `tank.heat_input`); el mando BOOL llega desde PLC/Modbus y la temperatura se mide en °C. `test_plc_commanded_heater_adds_configured_power_to_tank_temperature` y `field_valve_balance_smoke.py` verifican mando, aporte, lectura y fallo. `test_closed_loop_plc_logic_controls_field_heater_from_temperature_feedback` integra ON/OFF PLC con temperatura física y confirma el corte por histéresis. Sensores constant/sine_wave admiten `noise` y semilla reproducible por sensor, para repetir valores de instrumentación no ligada al proceso. `process_pipe_smoke.py` despliega en Docker una red con distribuidor, dos ramas, colector y depósito, verificando los caudales en vivo. Las restricciones de capacidad después de un colector común limitan el caudal de origen e incluyen la resistencia del colector y su salida; `test_process_splitter_reroutes_capacity_limited_flow_and_mixer_conserves_it` (incluida una bifurcación que se reúne en colector con pérdida) y `test_mixer_compatibility_capacity_includes_collector_and_tail_losses` cubren ramas, asignador y pérdida compartida. El smoke Docker aislado confirmó que una salida común con pérdida nominal de 400 kPa a 40 L/min limita a 20 L/min el caudal de bomba (cabeza 100 kPa), con pérdida real de 100 kPa. `test_nested_splitters_conserve_flow_with_unordered_connections` comprueba dos niveles de distribución, dos colectores, límites de tubería, reasignación de capacidad y conservación de 50 L/min incluso si los enlaces se entregan fuera de orden. `field_noise_seed_smoke.py` compara sensores con igual semilla en generaciones coincidentes de runtimes Docker aislados. El grafo acíclico se propaga en una pasada; en ciclos, la propagación ahora se detiene cuando flujos/entradas consecutivas quedan estables con tolerancia 1e-9 o llega al límite de conexiones + 1 pasadas. `test_runtime_detects_process_cycles_and_uses_compatibility_propagation` comprueba estabilidad del retorno tanque-válvula y `test_unstable_process_cycle_stops_at_pass_limit_without_claiming_convergence` comprueba el límite y los metadatos del snapshot en un ciclo inestable. `GET /field/values` entrega modo, convergencia, iteraciones y límite, y el editor del mapa muestra una advertencia si no converge. Para bombas cuadráticas en rutas simples hacia un colector, el solver conserva la presión de cabecera común y la contrapresión estática del depósito; `test_different_quadratic_pumps_equalize_pressure_at_a_shared_mixer` y `test_shared_quadratic_pump_solver_includes_receiver_static_pressure` lo cubren. También resuelve combinaciones en paralelo de una bomba cuadrática con una bomba de cabeza constante (`test_quadratic_and_constant_head_pumps_share_a_parallel_header`) o con un VFD (`test_quadratic_pump_and_variable_speed_drive_share_a_common_header`), cuando comparten rutas simples hacia el colector y el depósito. Además, `test_quadratic_sources_share_pressure_across_serial_collectors` resuelve una cadena acíclica: tres fuentes cuadráticas entran en dos colectores consecutivos, la pérdida del tramo intermedio reduce la presión de la segunda cabecera y ajusta conjuntamente los caudales. El smoke Docker `field_valve_balance_smoke.py` verifica ambas combinaciones simples con VFD al 70 %, una cadena de dos colectores con contrapresión estática y una cadena de tres colectores con dos tramos intermedios saturados. El solver de colector simple y el de cadenas limitan conjuntamente las fuentes cuando se satura una rama local o la ruta terminal común; registran la cabeza residual en el elemento que impone el límite. Un límite activo en un tramo simple entre colectores se resuelve por bloques con caudal fijado en el límite; `test_saturated_interstage_pipe_decouples_collector_pressures`, `test_two_saturated_interstage_pipes_conserve_flow_across_three_collectors` y el smoke Docker comprueban 40 L/min con 21 kPa de caída observada frente a 10 kPa nominales; el smoke extiende la cadena a dos límites activos simultáneos. El solver nodal integrado cubre ramas paralelas nominales y Darcy, divisor `pressure_balanced`, algunos ciclos y la aspiración de una bomba desde un depósito en una red ramificada. `test_pump_splits_flow_conservatively_across_parallel_pipe_branches`, `test_darcy_weisbach_parallel_branches_balance_at_shared_pressure`, `test_pressure_balanced_splitter_fills_receivers_with_different_static_heads`, `test_nodal_solver_resolves_recirculating_process_without_pump_suction_port` y `test_nodal_network_couples_pump_suction_to_parallel_discharge_branches` comprueban esos alcances. `test_parallel_pump_branch_with_unreachable_tank_head_gets_no_flow` confirma que un ramal hacia un receptor a 490 kPa queda en cero dentro del solver nodal mientras el ramal a menor presión sigue aportando 50 L/min; el smoke Docker `unreachable-receiver` reproduce el mismo balance. RF-20 sigue parcial: faltan cobertura nodal general, NPSH/cavitación, geometría y dinámica distribuida. |
| RF-21 | Parcial | El catálogo incluye bombas, variadores, depósitos, tuberías, válvulas, sensores, distribuidor con `split_ratio_pct` y colector de dos entradas. La tubería define `max_flow_lpm` y puede usar la pérdida nominal anterior o `loss_model: darcy_weisbach`, que calcula la pérdida según diámetro, longitud, rugosidad y caudal actual, con Darcy–Weisbach/Haaland en régimen turbulento, `64/Re` en laminar e interpolación continua entre Reynolds 2300–4000; válvulas on/off y proporcionales también admiten `pressure_drop_kpa` a caudal nominal `flow_rate_lpm`. En serie el caudal se resuelve por bisección sobre la suma de pérdidas: los tramos nominales y válvulas usan `K = ΔP_nominal / caudal_nominal²`, y cada tubería Darcy evalúa su pérdida al caudal candidato. Las bifurcaciones directas distribuyen caudal entre rutas según límites/pérdidas. La caída nominal cuadrática de válvulas se añade a la resistencia de serie junto con la de tuberías y queda verificada por `test_valve_pressure_loss_reduces_source_flow_and_reaches_downstream_pressure`, `test_proportional_valve_pressure_loss_respects_opening_capacity` y el smoke Docker del 2026-10-19; la presión de salida de válvula puede medirse desde el puerto físico `pressure`. La bomba permite seleccionar `constant_head` (predeterminado y compatible con escenarios anteriores) o una curva genérica `quadratic`: `H(Q)=max_head_kpa×max(0,1−(Q/flow_max)²)`. El runtime busca la intersección con la pérdida cuadrática del camino; `test_quadratic_pump_curve_intersects_series_pipe_resistance`, `test_quadratic_pump_series_flow_accounts_for_receiver_static_pressure`, `test_quadratic_pumps_share_a_restrictive_common_mixer_outlet` y el smoke Docker `field_valve_balance_smoke.py` verifican caudal, presión, contrapresión estática y balance. En colectores compartidos se resuelve la presión común de dos bombas de cabeza constante (`test_constant_head_pumps_share_a_pressure_coupled_header`), combinaciones de una bomba `quadratic` con `constant_head` o VFD en rutas simples, y cadenas acíclicas de colectores con bombas de cabeza constante, cuadrática y VFD: `test_quadratic_and_constant_head_pumps_share_a_parallel_header`, `test_quadratic_pump_and_variable_speed_drive_share_a_common_header` y `test_quadratic_sources_share_pressure_across_serial_collectors` cubren esos casos. El smoke Docker prueba una cadena de cuatro bombas y tres colectores con dos tramos intermedios saturados a 40 y 60 L/min; comprueba los caudales conservados y las presiones observadas. La prueba unitaria cubre además una cadena de dos colectores con límites intermedio y terminal activos simultáneamente. La interfaz permite configurar la curva. El VFD conserva modelo lineal de caudal y cuadrático de presión. El objeto `reactor` añade un CSTR ideal isotermo perfectamente mezclado, con caudal conservado y balance dinámico de concentración de una especie con decaimiento de primer orden; `reactor.concentration` se mide con un sensor de proceso `mg/L`. La prueba de runtime comprueba solución exacta por paso, lectura del sensor y conservación de caudal. El smoke Docker verifica integración con bomba, depósito y sensor. La bomba tiene ahora una entrada física suction; test_single_pump_tank_recirculation_balances_suction_and_discharge_pressure y field_darcy_pipe_smoke.py verifican un circuito bomba-depósito simple. El punto de operación resuelve la suma de resistencia de succión y descarga. El solver nodal integrado cubre ramas compatibles con resistencia nominal y Darcy, el caso probado de dos bombas con divisor equilibrado y la aspiración desde un depósito a una red de descarga ramificada. RF-21 sigue parcial: faltan solver general de redes, NPSH/cavitación, geometría detallada (accesorios y cambios de sección; el desnivel estático solo se integra en recorridos compatibles), curvas completas de fabricante y editor de ecuaciones/modelos; este reactor no es un simulador de proceso químico general. |
| RF-22 | Parcial | Los bloques ON/OFF, AND/OR/XOR, SR, TON/TOF/TP, CTU y secuenciador ejecutan decisiones por scan; `integration/control_logic_smoke.py` los prueba por Snap7. El jitter de scan S7 es configurable y sembrado; los componentes locales del PLC reciben el delta monotónico real entre scans, mientras el campo conserva su reloj y ciclo propios. El scheduler usa ciclo monotónico configurable (`field_runtime.cycle_ms`, 10–5000 ms; 100 ms por defecto), pero integra cada tick con un paso lógico fijo de ese periodo, independiente de la espera o jitter de pared; `simulated_time_seconds` expone el tiempo simulado. Una barrera multi-PLC acotada (`synchronization_timeout_ms`, 1–5000 ms; 50 ms por defecto) espera frames nuevos de todos los PLC con enlace a campo, libera el lock para `/exchange` y aplica el lote en una única generación; si vence, conserva el último lote completo. Dada la misma secuencia de frames completos, controles, configuración y semillas de sensores, los pasos físicos son reproducibles; el instante real de llegada de los scans depende del sistema operativo/red. Secuencias antiguas/conflictivas se rechazan con HTTP 409 y duplicados idénticos son idempotentes. `bridge_timeout_ms` marca enlaces stale y permite recuperación. Snapshot expone periodo, ticks, overruns, slots omitidos y duración máxima/última incluyendo espera; el editor anuncia slots omitidos o una barrera multi-PLC incompleta, e indica que la física conserva la última generación completa. El circuito simple de recirculación responde a una salida PLC: test_plc_command_starts_and_stops_closed_pump_recirculation y field_darcy_pipe_smoke.py verifican arranque/parada y caudal; Tests de barrera y HTTP cubren el runtime; `test_multiplc_closed_loop_is_reproducible_across_arrival_order_and_wall_jitter` repite el lazo bomba/válvula/depósito con orden de llegada invertido, relojes de pared distintos y sensores con ruido sembrado, comparando el estado por tick; `field_multiplc_sync_smoke.py` verifica por separado dos PLC y la barrera en Docker. `test_closed_loop_plc_logic_controls_field_heater_from_temperature_feedback` ejecuta el bloque ON/OFF y el motor de proceso con una muestra térmica y confirma que la histéresis apaga el calentador; compone los ciclos en proceso y no sustituye la verificación de red/contenedores. El 2026-10-19 se construyó `anvil/field:rf22-audit-20261019` desde `plc/Dockerfile.field` y el checkout actual. En Docker con `network_mode=none` y sin puertos publicados, `field_multiplc_sync_smoke.py` confirmó que dos PLC controlan bomba y válvula en una generación, que los enlaces pasan a stale al perder frames y se recuperan con nuevos scans sincronizados. `field_cycle_load_smoke.py` midió 3000 sensores constantes/5 s a 500 mCPU: 448 ticks, 49 overruns, 52 slots omitidos y máximo de 27,304 ms para un objetivo de 10 ms. La muestra del 2026-10-16 fue 421 ticks, 41 overruns, 79 slots y 52,846 ms máximos, mostrando variabilidad entre ejecuciones. No se fija umbral dependiente del host. El workflow local configura esa medición sin umbral de rendimiento y aún no tiene resultado remoto. Sigue parcial: falta caracterizar otros hosts y topologías con PLC conectados; no hay tiempo real estricto ni garantía de que los scans representen el mismo instante físico. |
| RF-23 | Hecho (casos enumerados) | Forzado/fallo y válvula bloqueada afectan el balance; sensores analógicos, digitales y alarmas pueden congelar la última lectura y el mapa marca la señal con calidad `fault`; el ejercicio admite programar la inyección/restauración del fallo además del override de lectura. `test_exercise_editor_offers_fault_and_override_for_process_sensors` verifica que la UI ofrezca ambas acciones; `test_faulted_alarm_holds_its_last_state_and_reports_fault_quality` cubre runtime, retención del último estado y calidad; `test_live_alarm_fault_control_is_forwarded_and_audited` verifica el endpoint de operación y su auditoría; la validación del ejercicio permite eventos de fallo para `alarm`. El editor del mapa identifica el fallo de sensor/alarma como lectura congelada. El runtime de campo envía calidad por separado del valor; los endpoints de lectura directa de S7 y Modbus exponen `process_quality: fault` dentro de `communication` y en el punto, conservando `communication.quality` para el estado del puente. `test_bridge_keeps_quality_for_the_latest_field_input_frame`, `test_publish_quality_maps_input_quality_to_protocol_address`, `test_read_exposes_source_process_quality_separately_from_communication` y `test_read_preserves_process_quality_metadata` lo verifican. Las lecturas HMI propagan `process_quality` a la vista y a la evaluación de alarmas; SCADA marca como `fault`/obsoletas sus muestras en vivo y conserva el estado de las alarmas afectadas hasta recuperar calidad válida. `test_hmi_owned_alarm_uses_protocol_reads_persists_ack_and_records_transitions` y `test_api_reads_scada_snapshot_and_audits_alarm_acknowledgement` verifican ambas rutas. SCADA consulta la calidad junto a cada lectura y la persiste con la muestra en la cola durable mediante un volumen privado compartido (escritura del PLC y montaje de solo lectura en SCADA); `test_field_quality_is_attached_to_a_sample_and_survives_durable_buffer` cubre la retención y `test_compose_bundle_shares_field_quality_volume_read_only_with_scada` verifica el volumen de solo lectura del despliegue exportado. Un cliente de protocolo externo sigue leyendo el último valor congelado sin este metadato de Anvil. La UI permite evaluar `fault` en alarmas para objetivos/secuencias de ejercicios, con validación correspondiente. El atasco conserva la posición física: `test_faulted_valve_holds_open_or_closed_position_and_blocks_or_keeps_flow` y `integration/field_valve_balance_smoke.py` verifican atasco abierto/cerrado, bloqueo y recuperación de caudal; el inspector explica cómo preparar el caso cerrado. El depósito admite fuga configurable y demanda inicial (L/min), y ambas tasas pueden cambiar en ejecución mediante controles auditados o programarse como incidentes de ejercicio; fijar `leak_flow_lpm: 0` cierra la fuga. El inspector ofrece la acción, el API valida depósito/caudal finito no negativo y el mapa muestra la tasa dinámica. `test_tank_leak_can_be_injected_and_restored_while_running`, `test_live_tank_demand_control_is_forwarded_and_audited` y `test_timed_field_control_events_inject_and_clear_process_incidents` cubren runtime, API/auditoría y cronología, incluida la activación/restauración programada de una válvula; se rechazan fugas en objetos que no sean depósitos. Nivel, presión estática, presión de descarga, pérdida configurada en tubería y caudales se actualizan y muestran en el mapa. No hay presión distribuida, golpe de ariete ni otros fallos físicos avanzados; esas ampliaciones están fuera de los cuatro casos enumerados por RF-23. |
| RF-24 | Hecho | Los adaptadores compilan dispositivos gestionados a contenedores Docker. |
| RF-25 | Parcial | Redes internas por zona con gateway `isolated` y rutas de protocolo/TCP por origen/destino/puerto crean proxies sin privilegios que enlazan dos zonas; las rutas se pueden bloquear completas. El Docker Gate comprueba que las IP de ambos extremos están asignadas en sus redes declaradas a contenedores Anvil en ejecución, y que sus etiquetas corresponden al escenario, zona e IDs de nodo de la ruta. `docker_proxy/tests/test_policy.py::test_only_an_explicit_route_gateway_may_connect_to_two_owned_zone_networks` rechaza identidad de destino falsificada, direcciones libres dentro de la subred y direcciones fuera de subred; permite el runtime de campo solo para su identidad/IP declarada. El 2026-10-19 `integration/tcp_route_smoke.py` pasó con gateways y despliegue creados a través de un Docker Gate temporal construido desde el checkout; verificó tráfico S7/Modbus/TCP, escrituras HMI, aislamiento directo, origen TCP declarado y latencia. Para las sondas internas el harness usa el daemon local directamente, ya que el Gate deniega `exec` en PLC/SCADA/HMI. El switch identifica el bridge L2 de su zona; se validan capacidad y enlaces de cada nodo. No hay VLAN, STP, aislamiento de puertos ni routing IP general. |
| RF-26 | Parcial | IP estática y hostname DNS configurable o derivado del ID, unicidad por zona y alias en la red Docker interna. `GET /api/scenarios/{id}/services` enumera listeners efectivos derivados de los adaptadores: S7 TCP/102, Modbus TCP en el puerto configurado, túnel RTU raw-TCP, API HTTP interna SCADA/8766 y binding host opcional; etiqueta scope industrial/interno y no anuncia HMI client-only como servidor. El inspector consume ese endpoint y muestra endpoint, protocolo, transporte, alcance, binding de host y el aviso de inventario potencialmente desactualizado en un escenario modificado (`test_runtime_frontend` y `test_frontend`). La validación rechaza bindings publicados duplicados del mismo par IP/puerto antes de guardar (`test_duplicate_external_service_ports_are_rejected_during_scenario_validation`) y Docker mantiene una segunda comprobación; el mismo puerto en dos IP distintas es válido (`test_same_external_port_can_bind_to_distinct_host_ips`). En Docker Engine 29.8.1 se verificó HTTP por `127.0.0.1:18088` y `127.0.0.2:18088` con dos Nginx temporales; ambos respondieron y se retiraron. El inventario describe configuración, no salud; healthcheck y diagnóstico siguen siendo verificaciones separadas. Anvil aún no tiene un descriptor general para cualquier servicio arbitrario ni reglas de red arbitrarias. |
| RF-27 | Parcial | El ciclo de vida cubre deploy/start, stop, restart del escenario completo, pause/resume, delete y start/stop/restart/pause/resume/recreate/destroy por nodo. `destroy` elimina solo el contenedor gestionado de ese nodo, conserva el plan del escenario y deja una intención durable para impedir que el reconciliador lo recree automáticamente; `recreate`/`start` manual o un despliegue completo restablecen el runtime. La operación se audita y rechaza recursos de red que no sean contenedores independientes. `test_destroy_node_keeps_configuration_and_recreate_restores_runtime`, `test_destroy_node_removes_only_the_owned_container_and_preserves_scenario_data`, `test_operator_destroyed_node_is_not_automatically_recreated`, `test_pending_operator_destroy_is_not_auto_recreated_while_recovery_retries`, `test_pending_node_operation_is_cancelled_after_scenario_stop` y `test_inspector_exposes_individual_node_lifecycle_controls` cubren API, Docker, recuperación e interfaz, incluso si la destrucción queda pendiente tras una caída del worker o el operador detiene el escenario antes de reintentar. `integration/node_destroy_smoke.py` pasó en Docker Engine 29.8.1 con un runtime objetivo, un peer del escenario y un contenedor de otro escenario; verificó que solo se elimina el objetivo y limpió los contenedores efímeros. `test_node_lifecycle_acts_only_on_exact_scenario_node` prueba restart/pause/resume/stop/start; `test_node_lifecycle_is_scoped_to_deployed_scenario_and_audited` recorre esas operaciones por API. El restart completo usa lease por escenario, verifica que estén presentes todos los runtimes planeados, reinicia en orden determinista, espera healthcheck, registra auditoría y actualiza el estado observado; `test_scenario_restart_restarts_every_planned_container_and_waits_for_health` y `test_scenario_restart_refuses_to_restart_a_partial_container_set` cubren el contrato. El reconciliador registra intenciones durables `recreate` para nodos ausentes y reconstruye redes Docker Anvil ausentes para escenarios con intención activa (`running`, `partial` o `error` tras una última transición desde un estado activo); los nombres ocupados por recursos externos no se eliminan ni reemplazan. `integration/node_recovery_smoke.py` pasó en Docker Engine 29.8.1, verificando healthcheck, journal, auditoría, preservación del peer ante pérdida parcial, red interna reconstruida y ausencia de puertos publicados. Los escenarios `stopped` permanecen detenidos. Las subredes que colisionan con recursos externos requieren intervención; Docker y SQLite no forman una transacción distribuida. |
| RF-28 | Hecho (alcance literal) | Estado, salud y uso de recursos se reflejan sobre los nodos del canvas. Las razones del healthcheck fallido se muestran en el inspector y dentro de la tarjeta (contenido de texto, lector de pantalla y sin interpolación HTML). `test_runtime_canvas_displays_container_resource_metrics` y `test_node_runtime_health_diagnostics_are_rendered_safely` cubren métricas y diagnóstico. CPU, memoria del cgroup y procesos se consultan cada ~3 s desde Docker; la API devuelve `resource_metrics_sampled_at` UTC más `resource_metrics_status` (`good`, `unavailable`, `not_running`, `missing`, `not_applicable`) y la UI indica antigüedad/calidad, no reemplaza ausencia por cero. El canvas descarta fechas y CPU no finitas. WebSocket serializa las marcas `datetime` como ISO-8601 (`test_snapshot_encodes_docker_metric_timestamps_as_json`). El mapa advierte por nodo si una muestra `good` de hasta 10 s alcanza 90 % de memoria o 80 % de CPU; `resource_alerts.test.mjs` cubre umbrales, datos ausentes, muestras antiguas y marcas futuras. Además, el presupuesto se valida por escenario y se reserva en SQLite para el conjunto de estados `deploying/running/partial/error`, sumando límites Docker de sus planes. La transición y suma se serializan para impedir doble reserva concurrente; stop exitoso libera capacidad. `test_host_resource_budget_rejects_concurrent_scenario_limits_and_releases_on_stop` y `test_concurrent_workers_cannot_double_reserve_sqlite_host_capacity` verifican agregación, liberación y concurrencia. La métrica puede declararse `unavailable` si el daemon no la proporciona; alertas sostenidas, configurables y notificaciones externas no forman parte del requisito literal. |
| RF-29 | Parcial | `integration/docker_network_smoke.py` compara en dos despliegues Docker consecutivos la imagen, configuración, límites, endurecimiento, IP, DNS y redes; modifica valores con clientes Snap7/PyModbus y comprueba tras redeploy los valores iniciales de los canales S7 DB/M/I/Q, los cuatro espacios Modbus y el estado observable de un depósito independiente (volumen, demanda y fuga). El 2026-10-16 pasó contra backend/gateway del checkout, API/SQLite temporal y Docker Engine 29.8.1; usó imágenes de runtime locales `anvil/plc-s7`, `anvil/modbus-tcp`, `anvil/field` y `anvil/scada:demo-20261009-current`. El workflow CI también ejecuta este smoke. Compara exactamente todos los campos de estado observables de cada objeto de campo; no inspecciona estado privado no expuesto por el runtime ni demuestra equivalencia entre hosts o arquitecturas. |
| RF-30 | Hecho · bundle Compose independiente | Descarga ZIP con `docker-compose.yml`, JSON declarativo importable, `.env`, inventario de imágenes y scripts para exportar/verificar sus IDs y reasignar redes. Cada subred, IP estática y puerto host publicado tiene override en `.env`; `readdress.py` preserva offsets, valida IPs/solapamientos y solo escribe tras validar. `test_deployment_bundle_contains_hardened_compose_and_importable_scenario`, `test_compose_bundle_exports_zone_and_device_ip_overrides` y `test_compose_bundle_exports_scada_durable_history_volume` verifican servicios, red interna, hardening, auditoría/retención PLC, auditoría Modbus e historial SCADA con volúmenes Compose por nodo. `integration/standalone_bundle_smoke.py` levanta PLC, Modbus y SCADA en paralelo, confirma healthchecks, red interna, cero puertos host y volúmenes durables; desde SCADA prueba Snap7 DB write/read y Modbus coil/holding-register write/read más discrete/input-register read. `down -v` limpia el proyecto efímero. `integration/deployment_bundle_smoke.py` comprueba que el escenario exportado sobrevive a borrar su escenario fuente. Cumple la exportación y ejecución separada que pide RF-30. Las capas se exportan y transfieren aparte con `export-images.sh`/`check-images.sh`; el bundle no incluye backend ni la SQLite de Anvil, ni elige automáticamente CIDR o política del host, que son responsabilidad de la plataforma/operador. |
| RF-31 | Parcial | Perfiles JSON versionados (`anvil-device-profile`, schema 1) por dispositivo, con configuración Anvil y mapa de direcciones resuelto; se pueden reimportar a un escenario detenido con una nueva identidad/IP/zona. El mapa se recalcula al importar y no se confía en la copia del archivo. El endpoint `.csv` y el botón **Exportar mapa CSV** añaden protocolo/transporte, direccionamiento, tipo y permisos; para Modbus exportan offset base cero, referencia orientativa 0xxxx/1xxxx/3xxxx/4xxxx y códigos de función por espacio y permiso; `test_device_profile_exports_resolved_s7_addresses_and_imports_validated_config` valida el contrato y `test_device_profile_csv_escapes_spreadsheet_formulas_but_keeps_numeric_values` protege celdas de fórmula. `integration/workspace_ui.cjs` descarga el archivo real desde el inspector en Microsoft Edge y compara todas sus direcciones con el JSON exportado. `test_modbus_device_profile_preserves_resolved_addresses_and_access` además verifica que exportar/importar un dispositivo publicado no copia `external_access` ni `external_port`: el nuevo nodo permanece cerrado y requiere opt-in explícito. [`DEVICE_PROFILES.md`](DEVICE_PROFILES.md) documenta las dos exportaciones. El CSV es solo de cotejo; faltan perfiles de fabricante y correspondencia validada con hardware real. |
| RF-32 | Parcial · loopback y bundle Compose protocolariamente verificados; acceso remoto pendiente | `integration/external_protocol_probe.py` pasó con Docker Engine 29.8.1 y clientes Snap7/PyModbus desde Linux del mismo host: COTP y lectura/escritura S7, más lectura/escritura coil Modbus por `127.0.0.1` y puertos efímeros. También pasó con el manager usando una instancia temporal, loopback-only, del código actual de `DockerGate`. `integration/external_bundle_smoke.py` exporta y despliega el bundle Compose con relays, realiza lectura/escritura DB S7 y coil Modbus por loopback, confirma que los destinos no publican puertos y que un peer no autorizado es rechazado. En su repetición con Python estándar de Windows, la sonda alcanzó COTP S7 y leyó/escribió coil Modbus a false/true vía forwarding WSL; no hizo lectura/escritura DB S7 desde Windows. El 2026-10-19 el probe amplió la comprobación: además del host, dos contenedores clientes separados en el bridge Docker alcanzaron y leyeron/escribieron S7 y Modbus por el binding no-loopback `172.17.0.1`. El 2026-10-26 `external_protocol_probe.py` se repitió con Docker Engine 29.8.1, Snap7/PyModbus desde el host y clientes auxiliares no-root en el bridge: COTP, identificación CPU/estado/servicios y lectura/escritura DB S7, además de lectura/escritura coil Modbus, pasaron a través de `172.17.0.1`. En esta repetición se usaron las imágenes locales existentes `anvil/plc-s7:demo-20261009-current`, `anvil/modbus-tcp:demo-20261009-current` y `anvil/protocol-ingress:demo-20261009-current`; los clientes auxiliares no quedaron en `docker ps -a` tras el run. Esto demuestra peer de otro contenedor en el mismo host, no una segunda máquina ni una interfaz LAN; el firewall sigue fuera de esta prueba. El inspector S7/Modbus explica que `127.0.0.1` solo acepta clientes de la misma máquina y que un bind de interfaz para otra máquina requiere firewall; advierte que estos protocolos no autentican al cliente. |
| RF-33 | Hecho (documentación de alcance) | [`DEVICE_FIDELITY.md`](DEVICE_FIDELITY.md) asigna niveles F0–F3 a los 13 adaptadores del registry (F3 queda explícitamente no alcanzado) y describe evidencia, transporte, cobertura protocolaria y desviaciones conocidas por familia. Para S7 documenta perfiles y servicios Snap7 probados; para Modbus enumera FC01–06, FC15/16, FC22, FC23 y FC43/14; también separa el runtime de proceso, HMI/SCADA, proxies, estaciones y nodos representativos. No afirma equivalencia con hardware ni pruebas frente a herramientas de fabricante; esas son limitaciones de RF-16 y no omisiones de la documentación de RF-33. |
| RF-34 | Parcial | Captura PCAP por dispositivo, entre una pareja de dispositivos del mismo segmento (filtrada por la IPv4 del peer) o del bridge Docker interno de un segmento. Sidecar de UID 0, raíz de solo lectura, sin mounts ni puertos, capacidades mínimas `NET_RAW`/`SETUID`/`SETGID`, máximo 40.000 paquetes con snapshot de 128 bytes y exportación de 8 MiB. La política Docker valida ambos endpoints en el mismo escenario/red compartida y limita el comando al filtro exacto del peer; `network_mode=host` solo se admite para el perfil fijo del bridge interno Anvil y el sidecar no admite `exec`. El smoke Docker con dos PLCs usa `remote_input` para generar tráfico, verifica TCP/102 y la IPv4 del peer en el PCAP, y pasó a través de un gateway temporal local con allowlist restringida. `evidence_bundle_ui.cjs` pasó en Microsoft Edge contra API/SQLite efímeras con bootstrap y sesión autenticada de administrador: verifica selección de extremos de la misma zona, exclusión predeterminada de una captura activa y descarga del ZIP real desde el endpoint con HTTP 200, hash de manifiesto y archivo no vacío. La prueba API `test_evidence_bundle_download_is_limited_to_admin_and_scenario_instructor` verifica que admin/instructor obtienen el ZIP y que designer/participant reciben 403; no convierte la prueba del navegador en prueba de las otras sesiones. `integration/packet_capture_smoke.py` se repitió el 2026-10-19 contra Docker Engine 29.8.1 con PLC y sidecar reconstruidos desde los Dockerfiles de este checkout: la captura de pareja exportó 3.234 bytes y la captura del bridge de segmento 3.054 bytes; ambas contienen IP peer y TCP/102 y retiran sus sidecars. Esta repetición usó DockerManager directo, eliminó el escenario/red temporales y dejó los previews en ejecución. El 2026-10-26 `integration/packet_capture_smoke.py` se repitió con Docker Engine 29.8.1, PLC local y una imagen sidecar temporal construida desde `plc/Dockerfile.capture`: pareja y segmento exportaron 3.234 y 3.054 bytes con peer IP/TCP 102, evento auditado, sidecars retiradas y limpieza del escenario temporal; se eliminó la etiqueta de la imagen de prueba. El contenido e integridad del ZIP se comprueban además mediante prueba API/CLI. El run remoto [`35992883214`](https://github.com/marcosfnmr/Anvil/actions/runs/35992883214) pasó, pero corresponde al workflow publicado en `12a51da`; no incluye las pruebas de Docker proxy/runtimes/browser del workflow local modificado. Este último aún no tiene resultado remoto. Requiere Docker Engine Linux que exponga el bridge para capturar segmentos; no captura enlaces físicos externos ni se ha verificado en Docker Desktop/rootless. |
| RF-35 | Parcial | La apertura fallida de un terminal participante/instructor genera `participant.terminal_open_failed` o `engineering.terminal_open_failed` con estación, actor y categoría estable; `test_failed_participant_terminal_open_is_audited_and_releases_station_lease` confirma que no se copia el error Docker sensible. Los fallos de operaciones de ciclo de vida por nodo ahora generan `scenario.node_lifecycle_failed` con node/action/operation ID y una categoría estable, sin copiar el mensaje crudo de Docker; `test_failed_node_lifecycle_is_audited_without_copying_docker_error_detail` comprueba evento y journal reintentable. Auditoría SQLite durable para creación/edición/estado, transiciones observadas por nodo, escrituras S7/Modbus/HMI, controles de campo, denegaciones, capturas, sesiones de terminal de participante/ingeniería con contadores agregados (sin texto de entrada) y transiciones de calidad protocolaria S7/Modbus iniciadas por API, HMI, snapshot SCADA y worker SCADA. Registra primera lectura y cambios good/degraded/failed sin duplicar sondeos ni guardar valores. PLC S7 y Modbus TCP/RTU escriben metadatos de escritura y errores en una cola SQLite por dispositivo, conservada en un volumen Docker independiente: máximo 100.000 eventos/32 MiB y 4 KiB por línea. Cada 2 s el backend pide lotes mediante `exec` de comandos exactos `pending`/`ack`, restringidos por el gateway a ese runtime, volumen y UID 65534; el acuse necesita token efímero. Persiste eventos y cursor en la auditoría del backend antes de acusar el lote; el ID de cola deduplica una repetición tras una caída entre commit y acuse. La cola conserva eventos durante reinicio o indisponibilidad del backend y mantiene en el volumen una identidad aleatoria de generación. Si cambia la generación, el backend registra `protocol.audit_queue_reinitialized`, marca la posible pérdida, reinicia el cursor de esa generación y recoge sus IDs nuevos; una regresión dentro de la misma generación produce `protocol.audit_queue_cursor_regressed` y no vuelve a importar IDs ya confirmados. Al desbordarse descarta los más antiguos e incrementa un contador durable; el backend registra `protocol.audit_queue_overflow` cuando vuelve a recoger. El recolector SCADA persiste por nodo el contador acumulado de muestras perdidas y añade `scada.history_samples_dropped` al detectar incrementos o `scada.history_drop_counter_reset` si disminuye el contador del runtime; estos eventos no incluyen valores de proceso. Los runtimes antiguos sin cola mantienen el fallback a logs Docker en todos los estados que el daemon retenga, con cursor e idempotencia. La parada API y las acciones start/stop/restart/recreate vacían best effort mientras el contenedor existe; no arrancan equipos ni bloquean el ciclo de vida. El fallback legacy fija `json-file`, rotación de 10 MB × 3 ficheros, y puede perder eventos si rota antes de recoger. El mismo worker registra `process.field_state_changed` cuando observa cambios discretos de orden, estado, fallo u override en actuadores y sensores discretos; para VFD/válvulas proporcionales registra consigna cero/no cero y marcha/parada o cerrado/abierto. Incluye las señales PLC/Modbus conectadas al puerto `command` como contexto, no como causalidad probada. `integration/protocol_audit_queue_smoke.py` y `integration/s7_protocol_audit_queue_smoke.py` prueban las colas TCP y S7. `integration/modbus_rtu_smoke.py` valida RTU con cliente serie real, operaciones de Anvil, persistencia en la auditoría backend sin valores, acuse tras el commit y deduplicación al repetir la recogida; también comprueba lectura/escritura HMI y adquisición SCADA de los seis puntos. `integration/protocol_audit_queue_smoke.py` y `integration/s7_protocol_audit_queue_smoke.py` prueban además recreación de los runtimes TCP/S7 conservando sus colas; el smoke Modbus ahora confirma que el ID de generación sobrevive a recrear el contenedor y cambia al reemplazar el volumen. `integration/modbus_protocol_test.py` verifica que escrituras y respuestas de error reales entren a la cola y que lecturas correctas no se auditen. Los tests de gateway limitan `exec` a `pending`/`ack` y rechazan shell, token, UID y rutas inválidas. `integration/process_audit_smoke.py` se ejecutó el 2026-10-09 con imagen de campo recién construida y contenedor `network_mode=none`: comprobó en SQLite la orden/estado de válvula, el contexto de señal y la cadena de auditoría, mientras una lectura analógica sinusoidal cambiaba sin generar eventos. La primera muestra es línea base y las señales analógicas continuas siguen en histórico, no como eventos. El desbordamiento de cola deja un evento de pérdida cuantificado, pero no recupera sus datos; el fallback legacy puede tener huecos silenciosos. Modbus RTU identifica el origen como `rtu-serial`; las lecturas correctas individuales tampoco se auditan. El inspector S7 y Docker logs aún muestran una línea de diagnóstico con bytes, no replicada en auditoría. Los eventos se encadenan con SHA-256; `/audit-events/integrity` detecta cambios y la migración enlaza logs legacy. `ANVIL_AUDIT_RETENTION_DAYS` permite retención optativa (1–3650 días; 0/desarmado conserva todo), preserva eventos desde el inicio de ejercicios activos y mantiene un checkpoint de hash tras retirar el prefijo expirado. Al borrar un escenario se archivan eventos, checkpoint y acceso de propietario/membresías; solo quedan disponibles las rutas de auditoría y el resto del escenario da 404. No impide que quien controle SQLite recalcule la cadena, ni detecta truncado de cola sin ancla externa. No audita cada lectura ni todos los fallos de API. |
| RF-36 | Hecho · vista en vivo | Telemetría de PLC/Modbus/campo en vivo; el editor consulta el snapshot físico cada segundo y el canal WebSocket propaga cambios de estado, healthcheck y métricas al canvas. El HMI actualiza sus valores cada 2 s y señala lecturas obsoletas o fallidas; el SCADA mantiene una ventana interactiva en memoria y una cola SQLite durable de muestras aún no recogidas (hasta 100.000 muestras/512 MiB de payload JSON configurables; el archivo ocupa algo más por metadatos SQLite). El backend recoge lotes idempotentes y, con token efímero, confirma después del commit; caídas/recreaciones quedan cubiertas mientras haya capacidad durable disponible. Al desbordarse, el runtime descarta las muestras pendientes más antiguas y expone el contador de pérdidas. El backend conserva el total acumulado por SCADA, registra incrementos/reinicios en auditoría y devuelve ese estado con el histórico; la interfaz mantiene el aviso aunque el runtime esté detenido. El backend conserva hasta 1.000.000 de observaciones por escenario. `/history/aggregate` resume por intervalos numéricos con calidad buena (media/mínimo/máximo), conteos de calidad y estado BOOL; el inspector escala el eje horizontal por timestamp y deja huecos ante intervalos defectuosos o ausentes, sin conectar ni interpolar lecturas. El histórico se exporta como CSV. La retención y adquisición histórica tienen límites operativos: el buffer es acotado, puede descartar muestras al llenarse y no recoge durante una parada de SCADA/fuente; esas limitaciones corresponden al historial de RF-13/RF-37 y no a la vista en vivo de RF-36. La retención temporal es configurable por SCADA (`history_retention_days`, 0 desactivado; 1–3650 días): el recolector elimina solo muestras expiradas del par escenario/SCADA, incluso en ciclos vacíos y aunque el escenario esté detenido (sin conectar con Docker); no modifica estados/ack de alarmas. El límite global de filas continúa aplicándose. |
| RF-37 | Hecho (v1) | ZIP por `scenario_id` con auditoría, logs recientes, histórico SCADA, paquete Compose independiente (incluye `docker-compose.yml`, topología/configuración declarativa y guía) y PCAP opcional seleccionado, todo incluido en inventario SHA-256/tamaño. Admin/instructor descargan desde panel o API; se puede verificar offline el inventario y comparar un hash del manifiesto custodiado por separado. La descarga directa PCAP y el bundle consumen la captura solo después de producir la respuesta/ZIP; los fallos de fusión/validación, tamaño o construcción conservan la captura detenida. Si Docker no puede retirar sidecars después de confirmar el artefacto, la API lo entrega con `X-Anvil-Capture-Cleanup: pending` y registra el fallo de limpieza. El verificador offline exige formato y versión de manifiesto soportados, rechaza claves JSON duplicadas, rutas inseguras, entradas/manifest ambiguos y verifica tamaño/hash de todos los ficheros inventariados. `test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap`, `test_failed_evidence_bundle_keeps_selected_capture_and_does_not_audit_export`, `test_direct_pcap_export_reports_cleanup_failure_without_losing_capture`, `test_packet_capture_can_be_staged_without_consuming_until_bundle_commit`, `test_packet_capture_is_preserved_when_pcap_validation_fails` y `test_offline_verifier_rejects_duplicate_manifest_keys_and_unsupported_schema` cubren exportación, reintento, limpieza pendiente, preservación y parsing. El verificador acredita consistencia interna, no autenticidad si no se custodia aparte el hash o la clave pública. La firma digital y retención configurable de PCAP son mejoras operativas fuera de la redacción de RF-37; el alcance de segmento/enlace de captura se evalúa en RF-34. |
| RF-38 | Parcial | Se guardan y lanzan ejercicios con cronología de hasta 24 h, escrituras gestionadas, acción `protocol_write` que ejecuta Snap7/PyModbus desde una estación participante habilitada, acciones start/stop/restart, perturbaciones de proceso y corte/restauración programados de gateways de rutas explícitas, que modelan indisponibilidad acotada de un nodo o servicio. La escritura protocolaria solo apunta a salidas S7 BOOL/REAL o coils/holding registers Modbus; la estación y el target deben pertenecer al escenario, y un destino interzona requiere ruta TCP exacta a ese servicio. La auditoría `attack.protocol_write` atribuye origen, destino, punto, protocolo y ruta. Pruebas API/unidad validan origen, estación opt-in, destinos y rutas; `integration/exercise_smoke.py` verifica clientes Snap7/PyModbus desde la estación, cambios y objetivos de auditoría. Los objetivos `audit_event` admiten hasta ocho filtros escalares exactos; pausar/reanudar conserva índice y tiempo. El relay de intercepción está integrado al contenedor de ruta TCP para destinos Modbus: encuadra MBAP, correlaciona FC01/FC02/FC03/FC04/FC23 para sustituir una respuesta y reescribe solicitudes FC05, FC06, FC15, FC16 y FC22 antes de que lleguen al servidor; en FC23 conserva la petición combinada y permite reglas diferenciadas: `phase: read` altera solo el rango de lectura en la respuesta; `phase: write` altera solo registros seleccionados del rango escrito antes de enviar la petición al servidor. Ambas fases pueden coexistir en la misma dirección y se auditan como `response`/`request` sin conservar valores. FC05/FC15 alteran solo coils seleccionadas, aceptan reemplazo 0/1 y preservan el formato FC05 0x0000/0xFF00 y los bits vecinos/padding FC15; FC16 conserva registros no seleccionados. Cada coincidencia genera evidencia durable individual filtrable por rule_id. El control usa un socket Unix con token efímero y el Docker Gate solo permite `tcp_route_control.py` como comando no-root acotado. El 2026-10-09 las pruebas focales de parser, API/scheduler, auditoría, editor y Docker Gate pasaron 155/155 en la revisión FC16; tras FC15 pasaron 167 pruebas y, tras FC05, la suite combinada pasó 170/170; el smoke Docker verificó una escritura FC16 de [43, 44, 45] convertida en [51000, 53000, 45], con dos auditorías y objetivos separados aprobados. `integration/modbus_interception_smoke.py` también pasó con redes Docker internas y cero puertos publicados. El evento API `modbus_interception` programa acciones `set`/`clear`, valida estación opt-in, ruta, destino, Unit ID y registro/función declarados, y audita activación/limpieza; cancelar, completar o fallar intenta limpiar reglas activas. Si Docker reinicia o recrea el gateway mientras el ejercicio sigue activo, el scheduler compara ID/fecha de inicio, vuelve a aplicar solo las reglas activas y audita `security.modbus_interception_recovered`; si la ruta no se puede inspeccionar o rehidratar, el ejercicio falla explícitamente. `test_modbus_interception_exercise_applies_audits_and_cleans_rules_on_cancel` simula el reinicio y verifica rehidratación/deduplicación. El 2026-10-26 `integration/exercise_smoke.py` reinició con Docker real el gateway mientras FC03 estaba alterada; el cliente PyModbus volvió a leer 65000 tras rehidratar, el scheduler no repitió el evento de cronología, la regla se limpió al finalizar y el ejercicio obtuvo score 100. La duración puede expresarse mediante distancia entre eventos set/clear o con `duration_seconds` (1–86.400) en un evento `set`; el scheduler la expira en el reloj activo del ejercicio, la audita como `source: exercise-duration`, la conserva sin avance durante pausas y la procesa antes de rehidratar reglas tras reiniciar el gateway. Se prohíbe añadir un `clear` explícito a una activación con duración. `test_modbus_interception_duration_expires_on_exercise_clock` y la validación API cubren expiración, auditoría, omisión de clear y rechazo de clear conflictivo. Desde 2026-10-26, `network_route` también admite duración 1–86.400; restaura la ruta automáticamente según el reloj activo, incluidos los casos de cancelación o fallo, y rechaza un `restore` explícito redundante. Las pruebas de cronología/validación/cancelación y el smoke Docker `integration/modbus_interception_duration_smoke.py` verifican expiración de la ruta de forma real, con estados `unreachable`/`reachable`. RF-38 sigue parcial. El editor permite definir FC01/FC02/FC03/FC05/FC06/FC15/FC16/FC22/FC23, incluida selección de coil y estado 0/1 para FC05/FC15. `integration/exercise_builder_ui.cjs` pasó el 2026-10-10 en Microsoft Edge con backend/SQLite efímeros y runtimes locales: configuró y guardó la política de peer IP, detectó una escritura Modbus no permitida, definió escrituras S7/Modbus y reescrituras FC03/FC05/FC15/FC16/FC22/FC23, ejecutó el ejercicio y observó los objetivos aprobados; el `finally` limpió el escenario de prueba. El parser/unitarios y `integration/modbus_interception_smoke.py` verifican FC05 y FC15; el smoke confirma reescritura de coil en una ruta Docker interzona, servidor modificado, evidencia durable y cero puertos publicados. El 2026-10-13 se añadió FC01/FC02 para sustituir bits seleccionados de lectura de coils/discrete inputs sin cambiar el servidor; 162 pruebas focales de parser, ejercicios, interfaz y Docker Gate pasaron, y el smoke Docker verificó estados antes/durante/después [1,0,1], evidencia durable, aislamiento interzona y cero puertos publicados. El 2026-10-13 se amplió FC23 con `phase: write`, validación de rango, preservación de registros vecinos y auditoría de petición; las pruebas focales pasaron; el smoke Docker actualizado con reglas `phase: write` pasó el 2026-10-16 y confirmó el valor `0xBEEF` almacenado en el servidor, la lectura/reescritura FC23 separadas, auditoría durable, aislamiento interzona y cero puertos publicados. La indisponibilidad se simula con parada de contenedor o interrupción de gateway: no se genera flooding ni agotamiento de recursos. Siguen pendientes otros incidentes del SRS y funciones distintas de las descritas en el diseño; tampoco hay MITM transparente. |
| RF-39 | Parcial | Si Docker no consigue abrir el terminal, la estación queda registrada con evento seguro de fallo y el lease se libera para permitir reintento (`test_failed_participant_terminal_open_is_audited_and_releases_station_lease`). La estación permanece aislada por defecto. Al habilitarla, se conecta solo a una zona Docker interna, sin puertos publicados ni egress implícito. Un participant con membresía explícita abre desde el inspector una consola WebSocket de una hora, limitada a una sesión por estación/16 por worker y ejecutada como UID 65534. La auditoría registra apertura/cierre y, al cerrar, cuenta marcos de entrada, bytes, saltos de línea y duración; no guarda ni hashea el texto enviado, que puede contener contraseñas o tokens. `test_participant_terminal_is_limited_to_opted_in_station_and_relays_bytes` verifica el agregado y que no se filtra el contenido de la shell. La liberación del exec usa un executor dedicado de hasta 16 workers, independiente del pool asyncio donde pueden quedar bloqueadas las lecturas del terminal; `test_terminal_cleanup_does_not_wait_for_the_default_async_executor` satura el pool por defecto y comprueba que el cierre sigue avanzando. El gateway envía EOF al `exec` al perder el WebSocket o expirar el túnel y libera su seguimiento; para `exec` no interactivos conserva la asociación mientras corren, la libera al observar `Running=false` y expira asociaciones inactivas tras cinco minutos. La aplicación reserva slots en SQLite compartido por workers, renueva cada cinco segundos y expira leases tras 20 segundos; `test_terminal_leases.py` comprueba unicidad entre workers, capacidad, renovación y caducidad. `participant_terminal_smoke.py` verifica limpieza con Docker real y `participant_terminal_ui.cjs` apertura, comando y cierre en navegador. Réplicas con bases separadas aún no coordinan cuotas. |
| RF-40 | Parcial | Se evalúan objetivos S7/Modbus, variables físicas, tendencia numérica de campo, eventos de auditoría, secuencias auditadas y secuencias ordenadas de condiciones de proceso sobre varios objetos. `field_sequence` admite 2–16 condiciones BOOL o numéricas, las muestrea en puntos de ciclo separados, persiste avance/marcas y reinicia al superar `max_gap_seconds`; pause/resume desplaza sus relojes. `field_trend` compara valores extremos en ventana de 2–300 s, exige cobertura y admite subida/bajada/estabilidad con delta. También admite `all`/`any`, score ponderado y duración mínima continua de hasta 24 h. Mientras quedan eventos de cronología, actualiza como máximo cada segundo una puntuación provisional y los estados `met`/`pending`/`not_met`; no fija `passed` hasta evaluar el resultado final. Los objetivos `audit_event` pueden detectar operaciones directas observadas por protocolo (`protocol.s7_operation`, `protocol.modbus_operation`) y filtrar área/DB/offset S7 o función/espacio/dirección Modbus; el scheduler recoge las colas durables antes de evaluar ejercicios cortos. El objetivo `protocol_write_policy` compara escrituras nativas S7/Modbus TCP con una allowlist de IPv4 exactas por ejercicio y emite `security.protocol_write_policy_violation`; el test de unidad y `integration/exercise_smoke.py` verifican origen permitido/no permitido, idempotencia y detección real para ambos protocolos. La IP es el peer visto por el servidor (puede ser un gateway), no una identidad autenticada ni una regla que bloquee el tráfico. Se puede combinar con `point_value`/`field_value` para verificar el efecto físico modelado. El test `test_audit_event_can_detect_a_specific_native_s7_or_modbus_write` cubre filtros positivos y negativos. El 2026-10-09 `integration/exercise_smoke.py` conectó el punto S7 del PLC a una válvula de campo independiente, la coil Modbus a una bomba y ambos equipos mediante proceso al tanque; la estación escribió por Snap7/PyModbus, los objetivos confirmaron válvula abierta, bomba activa, caudal entrante y aumento del volumen del tanque, las trazas nativas fueron detectadas y el run obtuvo score 100. Es evidencia de integración software/Docker, no de equivalencia física ni autorización basada en identidad del cliente. Los objetivos `field_value` ahora pueden mantener `fault=true` durante un intervalo; `field_sequence` también observa activación y recuperación del fallo. Los objetivos de proceso aceptan las propiedades térmicas y de rebose del tanque, la concentración del reactor, las magnitudes de presión y caudal de tuberías, distribuidores y colectores, y los valores físicos expuestos por los actuadores. `field_value`, `field_trend` y `field_sequence` comparten una allowlist por tipo de objeto y el esquema API declara las propiedades numéricas; `field_trend` muestrea solo números. El editor de ejercicios presenta las propiedades del mismo catálogo para tanques, tuberías, distribuidores, colectores, reactores y actuadores; `test_exercise_editor_process_property_catalog_matches_backend` evita divergencias entre UI y API. Las regresiones `test_forbidden_field_condition_remains_failed_after_value_recovers`, `test_forbidden_point_condition_remains_failed_after_output_recovers` y `test_forbidden_trend_remains_failed_after_window_moves_past_it` verifican que condiciones `not_met` transitorias en telemetría de campo, puntos S7 y tendencias queden registradas aunque luego se recuperen o salgan de la ventana. `integration/workspace_ui.cjs` incluye el guardado browser de objetivos de valor y tendencia sobre una tubería; su ejecución requiere Node/Playwright. Siguen pendientes aplicación preventiva de ACL dentro del protocolo, atribución autenticada, MITM transparente/tráfico arbitrario y mayor fidelidad de ejercicios. |
| RF-41 | Hecho (requisito literal) | `PlatformRole` define admin, instructor, designer y participant; el middleware autentica sesiones y aplica permisos por rol de plataforma y membresía del escenario. Bootstrap de un solo uso, contraseñas PBKDF2, sesiones opacas revocables/expirables, cookie HttpOnly/SameSite, protección CSRF por Origin y administración de cuentas están implementados. `test_bootstrap_login_logout_and_password_storage` cubre autenticación/sesión; `test_scenario_ownership_membership_and_role_policy` comprueba diseñador, participante y aislamiento por membresía; `test_evidence_bundle_download_is_limited_to_admin_and_scenario_instructor` verifica autorización efectiva de admin/instructor frente a designer/participant; `test_each_scenario_http_route_is_reachable_by_an_explicit_non_admin_role` y `test_role_route_policy_defaults_to_deny_for_unlisted_scenario_operations` cubren política de rutas. No forman parte del RF literal y siguen pendientes MFA/SSO, recuperación de autoservicio, coordinación de límites entre réplicas con bases distintas, ancla externa y revisión de seguridad independiente. |
| RF-42 | Hecho · aislamiento por usuario | Los escenarios nuevos tienen propietario y membresías con rol; el middleware autoriza por identidad/rol y oculta escenarios ajenos como 404, mientras el listado filtra por propietario/membresía. Pruebas API cubren operaciones y exportación CSV denegadas a usuarios ajenos; `docker_zone_isolation_smoke.py` verifica bloqueo TCP entre redes que representan zonas y escenarios distintos. Los escenarios legacy sin propietario quedan visibles solo a admin. El SRS permite aislar por usuario u organización, por lo que organizaciones/tenants y cuotas no son necesarias para cumplir este requisito y siguen fuera del alcance actual. |
| RF-43 | Parcial | La biblioteca mezcla cinco plantillas empaquetadas con plantillas compartidas en SQLite. Admin/instructor publican; publicador/admin editan metadatos o sustituyen el snapshot del escenario. Cada cambio conserva una revisión inmutable; restaurar crea una revisión nueva y las escrituras condicionales por revisión esperada rechazan ediciones obsoletas con 409. Los presets también admiten edición versionada/restauración por publicador/admin; su configuración se revalida con el esquema real y los conflictos devuelven 409. Migraciones aditivas/idempotentes crean la revisión base para plantillas y presets existentes. Todos los usuarios autenticados consultan historial e instancian plantillas/aplican presets. Los presets Modbus incluyen coils, discrete inputs, holding e input registers; `test_shared_component_presets_are_schema_validated_and_role_protected` verifica que una entrada discreta de solo lectura se pueda publicar. No se carga código de usuario. Siguen pendientes migración automática entre futuras versiones de esquema, presets S7 remotos con referencias contextuales y moderación multi-organización. |

## Requisitos no funcionales y de plataforma

| Req. | Estado | Implementación actual / brecha |
|---|---|---|
| RNF-01 | Parcial | Pruebas con clientes Snap7/PyModbus estándar sin modificar. `integration/external_protocol_probe.py` pasa en Docker y desde el proceso host por loopback: Snap7 completa COTP y consulta información/estado de CPU, order code, parámetros de comunicación y protección; comprueba perfiles de identidad `s7-315-2-pn-dp` y `anvil-s7-simulator`, y lectura/escritura DB, M y Q más lectura I cuando esos espacios están configurados. PyModbus lee/escribe coil. La prueba no implica acceso desde otra máquina. `integration/s7_smoke.py` también prueba DB/M/I/Q. `integration/modbus_protocol_test.py` cubre TCP FC01–06, FC15/16, FC22/23, límites, excepciones 2/4, desconexión y retardo+jitter reproducible; `integration/modbus_rtu_smoke.py` cubre FC01–06, FC15/16, FC22/23 sobre túnel RTU virtual, más HMI/SCADA, auditoría y ausencia de puertos publicados. RTU no usa interfaz serie física ni bus RS-485. El 2026-10-26 se amplió el probe externo para declarar los espacios M/I/Q y validarlos con Snap7 desde loopback. Falta contrastar con equipos de terceros y hardware físico, y probar la interoperabilidad desde otra máquina; no se afirma equivalencia con un PLC Siemens real. |
| RNF-02 | Parcial | Ciclo nominal S7 programado con plazos monotónicos a frecuencia fija; el scan PLC y el puente de campo omiten slots vencidos en vez de acumular deriva o producir una ráfaga de recuperación. Retardo de respuesta y jitter determinista o estadístico con semilla configurable en S7 y Modbus TCP; las muestras son reproducibles y acotadas. Las rutas TCP declaradas pueden añadir latencia fija por sentido entre 0 y 10 000 ms; el proxy la aplica por bloque de bytes reenviado, aproximación de flujo TCP que se suma al retardo/jitter del servidor y no es una simulación por paquete. El scheduler del SO aún puede desviarse o pausar los procesos; no hay garantías de tiempo real, sincronización entre PLC y campo ni latencia configurable para tráfico que no atraviesa una ruta declarada. |
| RNF-03 | Parcial | El benchmark desplegó en un host hasta 30 nodos mixtos (15 S7 + 15 Modbus TCP) con presupuesto de 15 CPU-quota y límites por contenedor intactos. El techo agregado se ajustó de 12 a 15 CPU-quota porque los límites Docker son máximos de uso, no reservas; 30 nodos suman esos 15 máximos. El host expone 12 CPU, así que escenarios con carga simultánea pueden competir y retrasar scans. CPU/memoria/número de nodos se validan antes de crear la red. La cuota es por escenario, no agregada entre escenarios. No hay evidencia de cientos de dispositivos, múltiples hosts ni carga de cliente concurrente. |
| RNF-04 | Parcial · límite de orquestación configurable | Al desplegar, el estado muestra el tiempo transcurrido y, al terminar, `deployment_duration_seconds`; no estima porcentaje ni tiempo restante. `ANVIL_DEPLOY_TIMEOUT_SECONDS` define el presupuesto total de la fase Docker (300 s por defecto, número finito positivo): un deadline monotónico comienza antes de resolver/fijar las imágenes y se comparte con la creación de redes/contenedores y los healthchecks; el pinning comprueba el tiempo entre llamadas Docker. Al agotarse, el despliegue entra en rollback. `test_deployment_timeout_setting_requires_a_positive_finite_number`, `test_deploy_caps_healthcheck_wait_to_remaining_budget`, `test_deployment_deadline_returns_remaining_time_and_reports_configured_limit` y `test_deployment_deadline_rolls_back_started_containers_and_networks`, `test_image_pinning_checks_the_shared_deadline_between_docker_calls` y `test_deploy_shares_one_deadline_between_image_pinning_and_runtime_creation` cubren validación, límite de healthcheck, limpieza y propagación del deadline desde el pinning; `deployment_timer.test.mjs` cubre el contador. Los Compose principal, preview y demo exponen la variable. Históricamente, dos muestras mixtas de 30 nodos tardaron 11,416 y 11,451 s. RNF-04 sigue parcial: un timeout de una llamada Docker ya iniciada y el rollback pueden prolongar la respuesta por encima del presupuesto; falta caracterizar otros hosts, carga concurrente y estimaciones visibles. |
| RNF-05 | Parcial · smoke de navegador integrado en CI, pendiente de ejecución remota | `map_performance_ui.cjs` crea 100 nodos mixtos (S7, Modbus, HMI, SCADA y gateways) y 99 enlaces, mide cinco renders independientes con límite de 5 s por render, cronometra selección/inspector, zoom y paneo con el mismo límite, y falla ante errores de navegador/red. El 2026-10-08 pasó contra una API efímera con SQLite temporal y sin tocar previews: Chromium 140.0.7339.16 midió mediana de 912 ms y máximo/p95 de 1.266 s; no hubo errores JS, de consola ni solicitudes fallidas. El 2026-10-26 volvió a pasar contra una API temporal con SQLite efímera en Microsoft Edge 156.0.4314.42: mediana de render 2.570 s, p95/máximo 2.828 s; selección 162 ms, zoom 153 ms y paneo 405 ms, sin errores JS, de consola ni solicitudes fallidas. El 2026-10-26 se amplió el smoke para arrastrar el nodo central y comprobar, antes de soltar el puntero, que cambian su posición y las rutas SVG de sus dos enlaces Ethernet vecinos; en tres renders sobre API/SQLite efímeras midió mediana 2.855 s, p95/máximo 3.169 s y arrastre 324 ms, bajo el límite de 5 s y sin errores. La ejecución aislada descubrió y corrigió un falso negativo en la comprobación de selección, que buscaba el texto visible cuando el nombre se presenta como valor de input. En una medición anterior del mismo día, Edge/Chromium 154.0.4258.62 registró mediana de 1.113 s y máximo/p95 de 1.354 s. El 2026-10-19 `workspace_ui.cjs` pasó localmente en Microsoft Edge contra una API con SQLite temporal: recorrió vistas, alta/edición/guardado, diagnóstico y rechazo 422 de despliegue, actividad, HMI, estación participante, navegación por teclado y controles responsive; no usó previews y su DB temporal se retiró. Ese recorrido detectó el fallo del contador descrito en RNF-04. `workspace_ui_smoke.py` levanta esa API con SQLite efímera y el workflow CI ejecuta el recorrido usando Chromium y Axe-core 4.14.0; el mismo wrapper pasó localmente en Edge sin infracciones WCAG 2 A/AA en las vistas comprobadas. El 2026-10-27 `workspace_ui.cjs` añade una segunda auditoría Axe después de inyectar el sinóptico HMI con valores y enlaces de proceso, para incluir ese estado en la cobertura; `workspace_ui_smoke.py` pasó dentro de `mcr.microsoft.com/playwright:v1.55.0-noble` con Axe-core 4.14.0, incluida la vista con sinóptico y viewport móvil, sin infracciones WCAG 2 A/AA. La API y SQLite fueron efímeras; el resultado corresponde al checkout local, no a CI de GitHub ni a un preview. `.github/workflows/ci.yml` también ejecuta `map_performance_ui.cjs` con Chromium y credenciales efímeras; el workflow local modificado aún no se ha ejecutado en GitHub y no aporta resultado remoto. Son mediciones de un host, no garantías para otros navegadores o topologías mayores; faltan caracterización cruzada y pruebas con cientos de nodos. |
| RNF-06 | Hecho · smoke de incorporación verificado | `template_onboarding_ui.cjs` crea desde la interfaz la plantilla inicial «Fábrica · Campo independiente, S7 y Modbus», comprueba sus 3 dispositivos, 5 objetos de campo, enlaces y reglas de PLC, la despliega sin editar código y observa el sensor llevar el tanque al 50 %, tras lo que el PLC detiene la bomba y cierra la válvula. Alcance probado: esta plantilla y el flujo de un usuario con permiso de operación; no acredita todos los escenarios posibles ni la autoría libre de lógica. |
| RNF-07 | Parcial | Los errores de esquema y el preflight muestran ubicaciones/avisos accionables. La API de interfaz conserva en cada error de validación su ruta de campo, incluidos índices de listas (`devices[0].config.rack`), y traduce tipos comunes de Pydantic (rango, valor obligatorio, tipos y campos extra) a indicaciones accionables en español; `test_deploy_revalidates_stored_topology_before_touching_docker` y `test_diagnostics_returns_actionable_errors_for_invalid_stored_topology` verifican que `rack < 0` se devuelve como “El valor debe ser mayor o igual que 0.” en preflight y despliegue. El smoke `workspace_ui.cjs` pasó en Edge con dos errores 422 inducidos y verificó las rutas en el aviso y actividad del escenario; `integration/api_error_test.mjs` comprueba formato de FastAPI, la respuesta estructurada real del preflight de despliegue y fallback de mensaje; `workspace_ui.cjs` simula esa respuesta estructurada y verifica aviso y actividad. El endpoint formatea también errores del modelo persistido con rutas como `devices[0].rack` antes de invocar Docker (`test_deploy_revalidates_stored_topology_before_touching_docker`). `_docker_error_message` ofrece pasos para imagen ausente o referencia inválida, autenticación/permisos/etiqueta de registry, variante o ejecutable incompatible con la arquitectura, falta de espacio, puerto ocupado, subred solapada, daemon inaccesible, permisos, redes/endpoints ausentes o en conflicto, nombre de contenedor ocupado y montajes bind/volumen inválidos; `test_common_docker_deployment_errors_include_actionable_guidance` comprueba estas categorías y conserva el detalle original. Los conflictos de nombre instruyen a comprobar propiedad/etiquetas y conservar recursos externos; solo recomienda reconciliar recursos Anvil del mismo escenario. Las pruebas de healthcheck verifican salida y pasos de recuperación tanto con detalle como cuando Docker no devuelve salida. Los errores de despliegue llegan al aviso y actividad del editor. Faltan clasificar más fallos específicos de arranque y validar categorías adicionales con errores reales del daemon. |
| RNF-08 | Parcial | Los puertos no se publican por defecto y las redes de escenario se crean `internal` con gateway `isolated`. `integration/docker_network_smoke.py` comprueba salida a `1.1.1.1:443` y conexión a un listener del host desde la estación participante; `integration/docker_zone_isolation_smoke.py` comprueba TCP dentro de la misma zona y bloqueo de conexión directa entre dos zonas y entre dos escenarios. El Docker Gate valida que las IP origen y destino de una ruta autorizada pertenecen a los contenedores Anvil en ejecución identificados por labels del mismo escenario, zona y nodo; las pruebas de política rechazan IDs falsos e IPs libres aunque estén dentro de la subred. El 2026-10-19 `integration/tcp_route_smoke.py` pasó a través del Gate temporal para despliegue: rutas S7/Modbus/TCP y campo, escrituras HMI, conexiones directas entre zonas bloqueadas, listener genérico restringido al HMI y latencia medida de 40 ms por sentido. El harness ejecutó sondas desde los contenedores con un cliente Docker local porque el Gate rechaza `exec` arbitrario en dispositivos. El gateway Docker limita `exec` a estaciones attacker/engineering con etiqueta opt-in y lo rechaza en dispositivos, proxies TCP y capturadores. La evidencia es de Docker Engine 29.8.1 en este host; no sustituye una revisión del host/daemon ni prueba todos los caminos de salida configurables por el operador. |
| RNF-09 | Parcial · brecha crítica reducida | Los contenedores de escenario usan UID no root, FS raíz de solo lectura, `cap_drop=ALL`, `no-new-privileges`, cuotas y límites de red. El gateway Docker aplica además techos de memoria y CPU por tipo de dispositivo, alineados con los perfiles de `DockerManager` (64–128 MiB y 0,25–0,5 CPU según runtime; captura: 64 MiB y 0,25 CPU), incluso si un caller autorizado pide valores superiores. `docker_proxy/tests/test_policy.py` verifica excesos para perfiles S7 y HMI y mantiene los perfiles de Modbus, SCADA, ruta TCP, salida y captura. Usa allowlist, limita inspección/etiquetado de imágenes a referencias permitidas, restringe `exec` a estaciones attacker/engineering solo con `anvil.terminal_access_enabled=true`, deniega por defecto endpoints Docker de alto riesgo, filtra listados de contenedores/redes y filtra `/volumes` a los volúmenes de retención PLC, historial SCADA, auditoría de protocolo y calidad de campo cuyo nombre y etiquetas Anvil coinciden. `docker_proxy/tests/test_policy.py` pasó 40 pruebas en la revalidación local del 2026-10-26; cubre filtros de recursos y rechazo HTTP de `Transfer-Encoding`, longitudes ambiguas, `Content-Length` inválidos y longitudes enormes con respuesta 413 antes de reenviar al daemon. Los tres Compose endurecen también el backend: raíz de solo lectura, `cap_drop=ALL`, `no-new-privileges`, límite de 256 PIDs y `/tmp` tmpfs. El 2026-10-09 el smoke `integration/backend_security_smoke.py` pasó contra Docker Engine 29.8.1 con imagen recién construida: health 200, /data efímero, SQLite modo 0600, Uvicorn con UID 65534 y `CapEff=0`, sin socket Docker real. El bootstrap usa capabilities temporales CHOWN/FOWNER/SETGID/SETUID solo para preparar el volumen SQLite dedicado y luego las descarta. La suite backend completa pasó 539/539 en la verificación local del 2026-10-16. Los tres perfiles Compose ejecutan por defecto el gateway como UID 65534 y GID 1001, sin capabilities, y permiten seleccionar socket/UID:GID mediante `ANVIL_DOCKER_SOCKET` y `ANVIL_DOCKER_API_USER`; el backend usa UID/GID 65534, configurable con `ANVIL_BACKEND_UID` y `ANVIL_BACKEND_GID`. El 2026-10-09 se inició un contenedor gateway temporal con UID 65534:GID 1001, `cap_drop=ALL`, FS de solo lectura y `no-new-privileges`; quedó healthy, respondió `_ping`/`version` y denegó `/info` (403) usando el socket real. Los smokes eliminaron sus contenedores; no se reiniciaron los previews. `integration/rootless_preflight.py` comprueba helpers, rangos subordinate y el socket/daemon explícito; `test_rootless_preflight.py` cubre la detección sin mutación. El runtime rootless no está verificado aquí: el 2026-10-26 `integration/rootless_preflight.py` confirmó que faltan `newuidmap` y `newgidmap`, el socket esperado `/run/user/1000/docker.sock` no existe y el daemon por defecto es rootful. El usuario sí tiene rangos `subuid`/`subgid` de 65.536 IDs. `dockerd-rootless-setuptool.sh --force check` informó que faltan los helpers; el chequeo normal aborta al detectar el daemon rootful accesible. No se instaló `uidmap` ni se alteró el daemon. La verificación local del gateway no sustituye una revisión externa/independiente de seguridad del host. |
| RNF-10 | Parcial · salida aislada e ingreso loopback verificados; remoto pendiente | La salida también se bloquea por defecto. La allowlist optativa por estación de ingeniería/participante admite FQDN y puerto TCP exactos mediante proxy CONNECT dedicado; deniega IPs, dominios locales y DNS no global. El editor permite gestionar las reglas. `egress_proxy_smoke.py` y `egress_scenario_smoke.py` pasaron en Docker Engine 29.8.1 a través del gateway Docker. El proxy no inspecciona TLS. Para ingreso, `external_protocol_probe.py` pasó lecturas/escrituras S7 y Modbus desde el mismo host a loopback mediante el manager directo y una instancia temporal del código actual de `DockerGate`; el 2026-10-19 se repitió con imágenes recién construidas desde el checkout y pasó COTP/DB S7 más coil Modbus. La repetición adicional con binding no-loopback en `172.17.0.1` pasó desde el host y desde peers en contenedores bridge independientes; no prueba una LAN/segunda máquina. `test_modbus_device_profile_preserves_resolved_addresses_and_access` verifica que importar un perfil no hereda publicación previa y exige opt-in nuevo. `external_bundle_smoke.py` levantó el bundle Compose, comprobó lectura/escritura protocolaria, ausencia de publicación directa y rechazo de peer no autorizado. El gateway Compose del preview no se reinició. Windows/WSL tras el ajuste, otra máquina y LAN siguen sin verificar. |
| RNF-11 | Parcial | Contraseñas PBKDF2, token de sesión almacenado como hash, bootstrap secreto por entorno, revocación, restablecimiento administrativo con revocación de sesiones, gestión básica de cuentas, rate limit compartido por workers de una instancia SQLite, serialización del cambio de roles/estado de cuentas para impedir degradaciones concurrentes del último administrador activo, y registro SHA-256 de cambios de cuenta sin secretos (`test_concurrent_admin_demotions_preserve_one_active_admin`). Las cookies se marcan `Secure` bajo HTTPS o mediante `ANVIL_COOKIE_SECURE=true`; ambos Compose pasan el ajuste para TLS terminado en proxy y `test_secure_cookie_requires_https_or_explicit_proxy_termination_setting` verifica que una cabecera reenviada sin confiar no active el atributo. `Cache-Control: no-store` se aplica a todas las respuestas HTTP `/api/`, incluidos errores auth y ZIP de evidencia; `test_bootstrap_login_logout_and_password_storage` y `test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap` lo verifican. Al iniciar el backend, los archivos SQLite existentes y sus sidecars se restringen a modo `0600`; `umask 077` protege archivos creados después por ese proceso. `test_db_security.py` comprueba el orden de endurecimiento antes de crear la base, los modos de archivos/sidecars, la máscara de nuevos archivos y la exclusión de SQLite en memoria. El 2026-10-08 la imagen backend construida desde este checkout arrancó en Docker con `/data` efímero, red `none` y API Docker simulada limitada a ping/versión: `/api/health` devolvió 200 y `/data/anvil.db` quedó en modo `0600`. Es protección de permisos local, no cifrado, y su aplicación es best-effort según el filesystem. SQLite sigue sin cifrado de aplicación; faltan vault, MFA, recuperación de autoservicio, limitación coordinada entre réplicas, retención formal y ancla externa/auditoría inmutable. |
| RNF-12 | Hecho | Backend, PLC, Modbus y proceso se empaquetan en contenedores Linux; sin hardware OT. |
| RNF-13 | Parcial | El backend, adaptadores de dispositivos y registries de UI son módulos internos con contratos documentados. El registro valida herencia e implementación concreta del adaptador, esquema Pydantic para tipos visibles y metadata/capacidades; `DeviceRegistryContractTests` verifica el rechazo temprano sin modificar el registry. El motor de proceso corre como `field-runtime` independiente, configurable por imagen (`ANVIL_FIELD_IMAGE`); el contrato HTTP interno declara versión 2 en `/capabilities`; configuraciones sin versión se tratan como versión actual y una versión 1 explícita se rechaza. El adaptador impone un healthcheck Docker que consulta el endpoint y cuya condición debe superar el gestor. `backend.tests.test_devices` y `plc.tests.test_field_runtime` verifican el esquema, compatibilidad legacy, versión y endpoint HTTP; `integration/process_pipe_smoke.py` y `integration/field_route_smoke.py` verifican cálculo e intercambio PLC↔campo en Docker. La sonda requiere Python en la imagen y no es una API pública estable ni un registro de motores: no hay migración de configuración, instalación dinámica/sandbox o separación completa del esquema de la implementación. Las zonas son modelos de topología/red, no un módulo de proceso sustituible. |
| RNF-14 | Parcial · pins locales/base y generación de SBOM implementada | En el primer despliegue, Anvil resuelve la imagen configurada, guarda en el plan el ID Docker `sha256:…` y crea una etiqueta local `anvil-pinned/<hash-repo>:<id>` sin mover ni borrar tags existentes. Las recreaciones usan el ID fijado; el gateway comprueba que la etiqueta apunta a ese ID y que la referencia configurada pertenece a la allowlist. Un bundle exportado después del despliegue usa la etiqueta fijada y su `export-images.sh` registra IDs exactos. Los siete Dockerfiles propios fijan su imagen base por digest OCI multi-plataforma y existe un test de regresión. El workflow genera SPDX 2.3 con inventario Debian/Python observado en cada imagen y un manifiesto con commit, ID, base y hashes de entradas; antes de archivarlo, `container_sbom.py --verify` exige las ocho imágenes, enlaza cada SBOM con el ID/base, comprueba relaciones SPDX, conteos, hashes de SBOM y entradas del checkout. El 2026-10-19 se construyeron las ocho imágenes actuales con el tag local aislado `codex-sbom-20261019`; la generación inventarió sus paquetes Debian/Python y el verificador aceptó los nueve JSON sin reemplazar tags existentes. Las pruebas negativas de hash de SBOM y de código fuente también pasan localmente. Falta observar el artefacto en una ejecución de CI. Manager, API y política tienen unitarios; un smoke por el gateway Docker real inspeccionó el tag, creó el pin y desplegó/eliminó un contenedor auxiliar con el ID verificado. Faltan attestation firmada, SBOM más amplio (archivos/código fuente), reproducibilidad bit a bit entre hosts; actualizar una imagen requiere guardar de nuevo el escenario detenido para resolver el tag actual. |
| RNF-15 | Hecho (alcance literal) | El estado y eventos detectan/reportan contenedores `exited`, `dead`, `unhealthy` y `missing`, incluidos detalles de healthcheck. El operador puede reiniciar o recuperar un único nodo bajo lease/journal sin reemplazar sus pares; el reconciliador también repara automáticamente un contenedor o red ausente usando el plan persistido y deja auditoría. El 2026-10-26 `integration/node_recovery_smoke.py` pasó con Docker Engine 29.8.1: verificó estado parcial tras perder un PLC, reinicio individual preservando los IDs de ambos contenedores, replay idempotente de operaciones interrumpidas, recreación automática del PLC perdido preservando el peer, pérdida completa de contenedores/red y reconstrucción del escenario, journal/auditoría y cero puertos publicados. Las cinco pruebas focales de API, lifecycle, healthcheck fallido, inspector y lease de reconciliación pasaron (5/5). Esto satisface detección, reporte y recuperación no destructiva exigidos; un healthcheck persistentemente fallido o daño dentro de la aplicación/datos del dispositivo puede requerir intervención y no se promete reparar.
| RNF-16 | Hecho (atomicidad best-effort) | El deploy valida antes de tocar Docker, usa una reserva/lease por escenario, conserva intención durable y ejecuta rollback por identidad/labels exactas; fallos de limpieza quedan observables y reintentables por reconciliación. La transición del presupuesto/estado revierte ante excepciones antes del commit (`test_unexpected_audit_failure_rolls_back_reservation_and_destroy_tombstone`). `test_failed_deploy_reports_container_and_network_rollback_failures`, `test_failed_deploy_preserves_other_scenarios_during_response_loss_cleanup`, `test_expired_or_legacy_deploying_record_is_cleaned_and_reconciled`, `test_failed_deployment_cleanup_keeps_state_retryable` y `test_budget_rejected_deploy_can_be_cleaned_and_retried` cubren rollback, aislamiento, lease expirado y nuevo intento. El 2026-10-26, cinco pruebas focales pasaron y `integration/deployment_recovery_smoke.py` pasó en Docker Engine 29.8.1: al simular caída del backend tras crear el runtime y antes de registrar el estado final, startup/scheduler recuperó el lease, retiró el contenedor y la red exactos y dejó el escenario `stopped`. Requiere imágenes S7 disponibles; en esta VM el tag predeterminado `anvil/plc-s7:ci` no estaba presente, por lo que la ejecución se repitió con `ANVIL_PLC_IMAGE=anvil/plc-s7:demo-20261009-current` y `ANVIL_VIRTUAL_IMAGE` igual. Docker y SQLite no comparten transacción: un fallo del daemon puede dejar recursos temporalmente pendientes, que quedan identificados para reintento; no se promete atomicidad instantánea frente a daemon inaccesible.
| RT-01 | Hecho | El runtime de dispositivos usa Docker. |
| RT-02 | Parcial | S7 usa Snap7 y Modbus usa PyModbus fijado (`pymodbus==3.11.4`) para despacho, codificación y servidor, con capas Anvil acotadas a configuración de mapa, latencia/fallos y auditoría sin valores. La sonda PyModbus estándar verifica TCP y RTU: FC01–08, FC11/12, FC15/16, FC17, FC22/23 y FC43/14. Esto aporta evidencia de uso de librerías maduras, pero no demuestra fidelidad completa del protocolo: faltan pruebas de otros códigos/variantes, comparación sistemática con equipos y algunos transportes físicos. |
| RT-03 | Hecho (JSON versionado + migración explícita) | JSON legible y validado; API y bundle Compose exportan versión 2. La importación ejecuta la transición v1→v2 (añade `network_connections: []` si falta), trata JSON legacy sin sobre como v1, y rechaza versiones desconocidas (incluido `true`) y campos no reconocidos para evitar pérdida silenciosa. Una versión futura requerirá su paso de migración antes de aceptarse. |
| RT-04 | Hecho | No exige hardware industrial. |
| IF-01 | Parcial | La aplicación web ofrece editor, inspectores, mapa, operación y telemetría. Las guías de [interfaz](INTERFACE.md), [PLC](plc-s7.md), [HMI](hmi.md) y [SCADA](SCADA.md) describen qué vistas pertenecen a cada runtime. La consola HMI y el panel SCADA actualizan sus tarjetas por identidad estable sin vaciar la pantalla; preservan el foco y la consigna que se edita, y mantienen la última lectura ante errores. El mapa de campo elige los lados cercanos para cada enlace y vuelve a dibujar sus curvas al mover los objetos; el editor reduce cabecera y controles en pantallas de poca altura. `test_frontend.py` cubre esas regresiones. El preview local `http://localhost:8010/` sirve esta versión y `/api/ready` responde `ready`; la autenticación del endpoint de escenarios impidió comprobar datos con una sesión de participante. Sigue sin haber evaluación de usabilidad con todos los perfiles/navegadores del SRS ni medición de accesibilidad completa. |
| IF-02 | Parcial | La API REST está documentada en [API HTTP y WebSocket](api.md) y expone CRUD, despliegue y ciclo de vida de escenarios, además de WebSocket de eventos. `backend/routes/scenarios.py` implementa estas rutas y `backend/tests/test_api.py` cubre sus contratos; la automatización no cubre todas las acciones del panel y no existe compatibilidad de API declarada por versiones. |
| IF-03 | Parcial | Los endpoints industriales dependen del runtime: S7 sobre TCP/102 y Modbus TCP sobre el puerto configurado, con RTU emulado sobre pseudo-terminal/túnel. [PLC S7](plc-s7.md), [Modbus](MODBUS.md) y [fidelidad](DEVICE_FIDELITY.md) indican funciones probadas por clientes Snap7/PyModbus y los límites; no se afirma indistinguibilidad frente a hardware. |
| IF-04 | Parcial | El backend orquesta redes, contenedores, volúmenes, healthchecks y ciclo de vida a través de Docker; el [diseño](DESIGN.md) y [seguridad de contenedores](CONTAINER_SECURITY.md) describen la frontera del Docker Gate. Los smokes de integración prueban operaciones concretas, no una transacción atómica entre Docker y SQLite ni todos los entornos Docker. |
| IF-05 | Hecho (artefactos requeridos) | La interfaz permite exportar/importar topología declarativa JSON, descargar un paquete Docker Compose autocontenido en configuración (sin capas de imagen), CSV de mapa de E/S, JSONL de auditoría y PCAP. El ZIP de evidencias integra ahora Compose y su configuración con logs, histórico SCADA, auditoría y PCAP opcional seleccionado; el manifiesto contiene inventario SHA-256/tamaño. `test_deployment_bundle_contains_hardened_compose_and_importable_scenario` y `test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap` verifican los paquetes. Los límites de captura se describen en RF-34 y el contenido/retención de registros en RF-35; no se incluyen capas de imágenes en el ZIP. |
| DT-01 | Parcial | El modelo de escenario guarda nodos, zonas, redes, objetos de campo, conexiones de señal/proceso y rutas. `ScenarioPayload` y validadores de `backend/models/scenario.py` / `backend/models/field.py` definen y comprueban el grafo; [escenarios](scenarios.md) explica su ciclo de vida. El intercambio usa schema 2 y tiene una migración adyacente 1→2; faltan transiciones de versiones futuras aún no definidas. |
| DT-02 | Parcial | Los modelos por dispositivo guardan direccionamiento, protocolo, mapa de memoria, permisos, lógica y perfil; la validación y traducción a runtimes se distribuye entre modelos, adaptadores y gestor Docker. [PLC S7](plc-s7.md) y [Modbus](MODBUS.md) documentan campos, rangos y permisos. Los componentes PLC heredados no ofrecen el mismo direccionamiento explícito que `io_channel`. |
| DT-03 | Parcial | Los objetos y relaciones del proceso se declaran en `backend/models/field.py` y el motor de campo calcula la evolución del modelo soportado. [Modelo de proceso](process-model.md), [mapa](PROCESS_MAP.md) y [motor](PROCESS_ENGINE.md) explican variables, parámetros, unidades y simplificaciones; no es un lenguaje general de ecuaciones ni un solver físico universal. |
| DT-04 | Parcial | El catálogo de nodos y componentes se define en registries del backend/frontend; plantillas y presets tienen modelos versionados compartidos. [Biblioteca](COMPONENT_LIBRARY.md), [perfiles](DEVICE_PROFILES.md) y [extensión de dispositivos](EXTENDING_DEVICES.md) documentan su uso. No hay plugin público ejecutable ni carga de código arbitrario; siguen pendientes migraciones automáticas entre schemas y referencias portables para entradas S7 remotas. |
| DT-05 | Parcial | Modelos de usuario/sesión/membresía y auditoría de plataforma, bootstrap seguro, roles de plataforma y escenarios, rutas protegidas, UI admin de cuentas y consulta/verificación de cambios de cuenta. Sin MFA/SSO, ancla externa ni revisión independiente. Ver [acceso de plataforma](PLATFORM_ACCESS.md). |
| DT-06 | Parcial | Eventos con actor autenticado se persisten, paginan y exportan en JSONL con cadena SHA-256 verificable. La retención SQLite es optativa por días y protege las ventanas de ejercicios activos. Falta almacenamiento duradero común y ancla externa contra manipulación/truncado. |

## Supuestos y dependencias del SRS

| Req. | Estado | Evidencia y límite |
|---|---|---|
| SU-01 | Parcial | El despliegue local usa Docker y valida límites configurables por escenario antes de crear sus redes. No se ha validado una instalación limpia en otro host ni existe un coordinador multi-host; disponibilidad de CPU/RAM/almacenamiento y conectividad Docker siguen siendo dependencias del operador. |
| SU-02 | Parcial | Los puertos de protocolo no se publican por defecto, las redes internas bloquean salida y las exposiciones explícitas requieren configuración. El operador aún puede publicar puertos o configurar rutas externas; no existe una barrera técnica que convierta cualquier configuración en un laboratorio aislado. |
| SU-03 | Procedimiento requerido | Es una condición de uso, no una propiedad verificable del software. La plataforma no puede comprobar que el operador tenga autorización para una actividad de ciberseguridad. |

## Prioridad MoSCoW del SRS

El SRS agrupa los requisitos representativos por prioridad, pero la mayoría de los
requisitos de la especificación siguen parcialmente implementados. Esta tabla
conserva la prioridad fuente y evita interpretar la presencia de una función como
aceptación del requisito completo.

| Prioridad fuente | Requisitos | Situación en este checkout |
|---|---|---|
| Must | RF-01..06, RF-08..13, RF-15..17, RF-20..22, RF-24..29, RF-34..36, RNF-01, RNF-03, RNF-08..10 | Hay cobertura implementada para diseño, procesos, protocolos, Docker, redes y observabilidad; siguen parciales varias capacidades y límites descritos en las filas individuales. |
| Should | RF-07, RF-14, RF-18..19, RF-30..33, RF-38..40, RNF-02, RNF-13, RNF-15 | Plantillas, el mecanismo interno documentado de extensión (RF-14), temporización, ejercicios y recuperación de nodos cumplen el alcance literal con límites documentados; protocolos avanzados, control de tiempo real y recuperación de fallos persistentes siguen pendientes. Una API pública para plugins de terceros no está exigida por RF-14 ni se implementa. |
| Could | RF-41..43, plantillas avanzadas, orquestación distribuida | Autenticación, roles, aislamiento por usuario y biblioteca compartida versionada tienen implementación local, con brechas descritas en las filas RF-41..43. El aislamiento por usuario satisface la alternativa explícita de RF-42; el aislamiento por organización, SSO/MFA y multi-host son ampliaciones fuera del mínimo escrito en ese requisito. |
| Won't (esta versión) | Protocolos avanzados completos (IEC 61850, Profinet), simulación de señal eléctrica, alta disponibilidad | Se mantienen fuera de alcance según el SRS. |

## Aceptación del SRS

| Criterio | Estado |
|---|---|
| CA-01 | Parcial. [`process_map_ui.cjs`](../integration/process_map_ui.cjs) cubre escenario de bomba, creación API/UI, dispositivos, 13 objetos y enlaces en mapa, guardado de posiciones, despliegue, telemetría de bomba/válvula/PLC remoto y ventana móvil; `scada_control_smoke.py` despliega en Docker una topología combinada de HMI, SCADA, S7, Modbus y campo, escribe/lee puntos, comprueba auditoría/permisos y verifica el efecto de las consignas en dos válvulas y el caudal. El 2026-10-19 pasó con imágenes construidas desde este checkout (Docker Engine 29.8.1); el smoke detuvo y borró el escenario temporal por API. Se incorporó al workflow local de CI, aún no publicado ni ejecutado en GitHub. `process_manifold_ui.cjs` verifica alta/inspector de distribuidor y colector; `process_pipe_smoke.py` verifica en Docker el balance del proceso. La extensión de `integration/modbus_rtu_smoke.py` despliega también RTU, SCADA, HMI y runtime de campo: una coil y un holding register que escribe SCADA controlan bomba/válvula proporcional, modifican caudal y volumen del tanque, y la adquisición observa las seis variables. Faltan topologías físicas complejas y solver general. |
| CA-02 | Hecho (alcance literal) | [`modbus_protocol_test.py`](../integration/modbus_protocol_test.py) usa un cliente PyModbus estándar en un proceso separado del servidor real Modbus TCP y lee/escribe coils y registros. [`external_protocol_probe.py`](../integration/external_protocol_probe.py) despliega runtimes S7/Modbus construidos desde el checkout y usa Snap7/PyModbus desde el host para COTP, lectura/escritura DB S7 y coil Modbus por loopback; pasó el 2026-10-26 en Docker Engine 29.8.1. Los smokes también cubren FC01–06/15/16/22/23 y FC43/14. Esto satisface las interacciones solicitadas; no afirma compatibilidad con hardware físico Siemens/RS-485, alcance desde otra máquina ni indistinguibilidad de un equipo real (límites de RF-16/RNF-01/RF-32). |
| CA-03 | Parcial. [`process_loop_smoke.py`](../integration/process_loop_smoke.py), [`control_logic_smoke.py`](../integration/control_logic_smoke.py), [`hmi_control_smoke.py`](../integration/hmi_control_smoke.py), [`scada_smoke.py`](../integration/scada_smoke.py) y [`scada_control_smoke.py`](../integration/scada_control_smoke.py) cubren lazo físico, lógica S7, mando proporcional y control HMI/SCADA. El 2026-10-08 ambos `scada_smoke.py` y `hmi_control_smoke.py` pasaron en Docker con runtimes construidos desde este checkout y midieron retardos de alarma de 1,5 s; el smoke HMI usó API aislada, SQLite temporal y borró su escenario al finalizar. [`test_hmi_alarm_delay.py`](../backend/tests/test_hmi_alarm_delay.py) y `test_scada.py` cubren retardo HMI/SCADA y reinicio ante mala calidad. El 2026-10-19 `scada_control_smoke.py` volvió a pasar con cuatro imágenes Docker reconstruidas desde este checkout y SQLite temporal: escribió y leyó S7 BOOL/REAL y Modbus coil/holding, comprobó que el REAL S7 y el UINT16 Modbus mueven dos válvulas y que el caudal supera 30 L/min, y verificó rechazos de permisos y auditoría de cuatro escrituras. El escenario de prueba se detuvo y eliminó al finalizar. El 2026-10-23 `integration/modbus_rtu_smoke.py` verificó además un lazo RTU: una escritura coil y una consigna holding register desde SCADA activaron bomba y válvula proporcional; el campo reportó 77,77 % de apertura, más de 30 L/min y volumen creciente, y la nueva lectura SCADA vio la coil activa. Se verificó auditoría de las dos escrituras sin valores de proceso. Siguen faltando programa IEC completo y expresiones complejas. |
| CA-04 | Parcial. [`packet_capture_smoke.py`](../integration/packet_capture_smoke.py) solicita una captura de enlace entre dos PLCs, genera tráfico Snap7 por `remote_input`, comprueba la IP del peer y TCP/102 en el PCAP exportado dentro del ZIP de evidencias. Pasó contra Docker Engine Linux y un gateway temporal construido desde el checkout. El 2026-10-09 [`evidence_bundle_ui.cjs`](../integration/evidence_bundle_ui.cjs) pasó en Microsoft Edge contra API/SQLite efímeras con bootstrap y sesión autenticada de admin: confirma selección de extremos y alcance por zona, exclusión predeterminada de captura, y descarga del ZIP real (HTTP 200, hash de manifiesto y archivo no vacío) usando el rol de la sesión cargada por la UI. La prueba API `test_evidence_bundle_download_is_limited_to_admin_and_scenario_instructor` cubre además los permisos reales: admin e instructor descargan el ZIP, mientras designer y participant reciben HTTP 403. `test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap` valida contenido/manifest del ZIP con captura, mientras `test_evidence_bundle_cli` valida integridad offline y rechazo de alteración. El run de Actions [`35992883214`](https://github.com/marcosfnmr/Anvil/actions/runs/35992883214) pasó para el commit publicado, pero el workflow en ese commit no incluía el smoke browser ni el gateway Docker; el workflow ampliado actual es local y no publicado. Falta verificar Docker Desktop/rootless, además de los smokes Linux Engine y la ejecución remota del workflow actual. |
| CA-05 | Hecho para despliegues repetidos en el mismo host/daemon. [`docker_network_smoke.py`](../integration/docker_network_smoke.py) compara dos despliegues reales consecutivos: configuración e ID de imagen de contenedores, recursos, IP/DNS y redes; modifica y redespliega S7 DB/M/I/Q, coil/discrete input/holding/input register Modbus y un depósito, y compara el estado completo de todos los objetos de campo configurados con sus valores iniciales. Pasó el 2026-10-26 en Docker Engine 29.8.1 con la API y las imágenes S7, Modbus, campo y SCADA construidas desde este checkout, usando SQLite temporal; la red usa una subred libre del daemon. No afirma reproducibilidad entre hosts/arquitecturas, ni valida rutas del host ajenas a Docker. |
| CA-06 | Parcial: Docker smokes verificaron conectividad dentro de zona, bloqueo directo entre zonas y entre escenarios, operaciones S7/Modbus por rutas SCADA/HMI, enlace PLC→PLC, PLC↔campo y un flujo TCP genérico permitido solo desde el nodo declarado; otro nodo de su misma zona no puede reutilizarlo. El 2026-10-19 `tcp_route_smoke.py` pasó con el despliegue y creación de gateways detrás de un Gate temporal construido desde el checkout; las sondas de protocolo/exec usaron el daemon local bajo control del harness. El 2026-10-26 `docker_zone_isolation_smoke.py` pasó con la imagen de campo construida desde este checkout: misma zona TCP alcanzable, zona distinta y escenario distinto bloqueados. En esa misma revisión, `docker_network_smoke.py` (imágenes S7/Modbus/campo/SCADA reconstruidas desde el checkout) confirmó bloqueo de egress a `1.1.1.1:443` y a un listener del host, red interna, puertos host no publicados, DNS y acceso de protocolo dentro de zona. Evidencia representativa en un host/daemon, no auditoría exhaustiva de todas las configuraciones de salida o del host. |
| CA-07 | Hecho (alcance literal) | Los perfiles JSON `anvil-device-profile` exportan configuración validada y mapa de direcciones S7/Modbus resuelto; la descarga CSV permite cotejar el mapa en hoja de cálculo. `test_device_profile_exports_resolved_s7_addresses_and_imports_validated_config`, `test_device_profile_csv_escapes_spreadsheet_formulas_but_keeps_numeric_values` y `test_modbus_device_profile_preserves_resolved_addresses_and_access` verifican exportación/importación, mapa y escape de fórmulas. El 2026-10-26 `integration/workspace_ui_smoke.py` pasó en Microsoft Edge con API/SQLite efímeras; exportó el CSV desde el inspector y cotejó todas las direcciones contra el perfil JSON real del PLC creado por la UI. `external_protocol_probe.py` pasó ese día con un cliente Snap7 externo leyendo/escribiendo DB y un PyModbus externo leyendo/escribiendo coils contra runtimes construidos desde este checkout. Esto demuestra exportación útil para comparar mapas y modo sustituto por protocolo estándar; no genera proyecto TIA Portal ni valida correspondencia o equivalencia contra PLC físico, fabricante, otra máquina/LAN o firewall. La importación recalcula el mapa y requiere habilitar la publicación de red explícitamente. |

## Índice de evidencias locales

Las rutas siguientes apuntan a evidencia que existe en este checkout. Los tests
unitarios demuestran contratos y validación; solo los scripts de integración que
despliegan contenedores demuestran esos flujos en Docker. La existencia de un
script no implica que se haya ejecutado en cada revisión: el resultado observado
y el entorno de imágenes deben registrarse aparte.

| Requisitos | Evidencia automatizada principal | Alcance que sí demuestra |
|---|---|---|
| RF-01..07, RF-26, RF-29..30; RT-03; DT-01..04 | [`test_api.py`](../backend/tests/test_api.py), [`test_field_objects.py`](../backend/tests/test_field_objects.py), [`test_compose_export.py`](../backend/tests/test_compose_export.py), [`test_docker_manager.py`](../backend/tests/test_docker_manager.py), [`test_frontend.py`](../backend/tests/test_frontend.py), [`process_map_ui.cjs`](../integration/process_map_ui.cjs), [`process_manifold_ui.cjs`](../integration/process_manifold_ui.cjs), [`docker_network_smoke.py`](../integration/docker_network_smoke.py), [`field_route_smoke.py`](../integration/field_route_smoke.py), [`deployment_bundle_smoke.py`](../integration/deployment_bundle_smoke.py) | CRUD, import/export/clone, revisiones, migración de escenarios v1→v2, configuración de zonas/campo/layout, validación/despliegue DNS, ruta PLC↔campo con bloqueo directo y estado fresco comprobado para cada binding; los smokes UI verifican enlaces Ethernet frente a proceso/señal/control/I/O/S7/HMI y alta/inspector de bloques de proceso; pruebas de bundle cubren variables, reasignación atómica, offsets de IP, colisiones y convivencia Docker del original y el bundle. No demuestra ejecución en un segundo host, elección automática de CIDR ni futuras transiciones de esquema aún no definidas. |
| RF-08..10, RF-14..19; RNF-01..02; RT-02; IF-03 | [`test_devices.py`](../backend/tests/test_devices.py), [`test_field_objects.py`](../backend/tests/test_field_objects.py), [`test_control_logic.py`](../plc/tests/test_control_logic.py), [`test_timing.py`](../plc/tests/test_timing.py), [`test_modbus.py`](../backend/tests/test_modbus.py), [`test_modbus_api.py`](../backend/tests/test_modbus_api.py), [`test_modbus_server.py`](../plc/tests/test_modbus_server.py), [`control_logic_smoke.py`](../integration/control_logic_smoke.py), [`engineering_station_smoke.py`](../integration/engineering_station_smoke.py), [`modbus_protocol_test.py`](../integration/modbus_protocol_test.py), [`modbus_rtu_smoke.py`](../integration/modbus_rtu_smoke.py), [`s7_smoke.py`](../integration/s7_smoke.py), [`tcp_route_smoke.py`](../integration/tcp_route_smoke.py), [`test_protocol_capture.py`](../plc/tests/test_protocol_capture.py), [`test_policy.py`](../docker_proxy/tests/test_policy.py) | Validación de los cuatro espacios y permisos; cliente PyModbus estándar verifica FC01–06/FC15/16/22/23 y FC43/14 de identificación en TCP y RTU, además de límites, excepciones, latencia y desconexión TCP. El smoke de rutas verifica S7/Modbus TCP a través de proxies interzona, aislamiento directo y retardo ida/vuelta con latencia por sentido configurada. La estación de ingeniería se prueba en Docker aislada por defecto, con lectura S7 desde su zona cuando se habilita y shell UID 65534. El smoke S7 prueba lógica ON/OFF, AND/NC, memorias SR/RS con prioridades SET/RESET y TON real. La integración mide 40 respuestas reales de jitter uniforme y normal con semilla; los unitarios cubren límites, repetibilidad, cadencia nominal sin deriva acumulada y descarte de ciclos vencidos. No demuestra jitter del scheduler, latencia por paquete ni indistinguibilidad frente a hardware, bus RS-485 eléctrico ni un switch/router funcional. |
| RF-11, RF-20..23; CA-03 | [`test_field_objects.py`](../backend/tests/test_field_objects.py), [`test_frontend.py`](../backend/tests/test_frontend.py), [`test_control_logic.py`](../plc/tests/test_control_logic.py), [`test_field_runtime.py`](../plc/tests/test_field_runtime.py), [`field_valve_balance_smoke.py`](../integration/field_valve_balance_smoke.py), [`process_loop_smoke.py`](../integration/process_loop_smoke.py), [`process_pipe_smoke.py`](../integration/process_pipe_smoke.py), [`process_manifold_ui.cjs`](../integration/process_manifold_ui.cjs), [`field_smoke.py`](../integration/field_smoke.py), [`field_multiplc_sync_smoke.py`](../integration/field_multiplc_sync_smoke.py), [`field_cycle_load_smoke.py`](../integration/field_cycle_load_smoke.py), [`template_onboarding_ui.cjs`](../integration/template_onboarding_ui.cjs) | Enlaces de proceso y ciclo determinista, nivel/presión hidrostática, presión nominal, pérdidas cuadráticas en serie, bifurcación directa, bloque distribuidor de porcentaje configurable y colector de suma, control ON/OFF, escalas, fallos, fuga y demanda. Semillas opcionales para sensores con ruido se validan en modelo y UI; `test_seeded_sensor_noise_repeats_and_uses_independent_sensor_streams` comprueba secuencias reproducibles y flujos independientes. El 2026-10-08 `process_pipe_smoke.py` se ejecutó en un stack temporal con gateway Docker y runtime de campo construido desde el checkout; verificó pérdida en serie/reducción del caudal y recorrido bomba→distribuidor→dos ramas→colector→depósito con reparto 15/35 L/min y suma de 50 L/min. En la verificación posterior volvió a pasar con ramas limitadas a 10/20 L/min, probando la reducción de la fuente a 30 L/min y conservación del caudal al colector y depósito. Una prueba de runtime nueva verifica además dos niveles de distribuidores y colectores con conexiones fuera de orden, flujo de 50 L/min conservado y reasignación por capacidad. La revisión actual añade regresiones unitarias y un smoke Docker aislado de caudal de válvula cerrada/proporcional, conservación en rama paralela, atasco/restauración y límite de capacidad/presión común después del colector; el contenedor usa network_mode=none, no publica puertos y no modifica los previews. `process_manifold_ui.cjs` confirmó en Edge la configuración visual, sin persistir el borrador. Las conexiones acíclicas se propagan por orden de dependencia; los ciclos iteran con tolerancia 1e-9 hasta estabilizarse o marcarse no convergidos al superar conexiones + 1 pasadas (`test_runtime_detects_process_cycles_and_uses_compatibility_propagation`, `test_unstable_process_cycle_stops_at_pass_limit_without_claiming_convergence`). Esta propagación no resuelve presiones de lazo. No demuestra solver general de presión ni dinámica transitoria. |
| RF-24..30, RF-32, RNF-08..10, RNF-15..16; RT-01; IF-04; CA-05..06 | [`test_docker_manager.py`](../backend/tests/test_docker_manager.py), [`test_api.py`](../backend/tests/test_api.py), [`test_runtime_status.py`](../backend/tests/test_runtime_status.py), [`test_reconciliation.py`](../backend/tests/test_reconciliation.py), [`test_scenario_leases.py`](../backend/tests/test_scenario_leases.py), [`docker_proxy/tests/test_policy.py`](../docker_proxy/tests/test_policy.py), [`node_recovery_smoke.py`](../integration/node_recovery_smoke.py), [`deployment_recovery_smoke.py`](../integration/deployment_recovery_smoke.py), [`docker_network_smoke.py`](../integration/docker_network_smoke.py), [`docker_zone_isolation_smoke.py`](../integration/docker_zone_isolation_smoke.py), [`docker_security_protocol_smoke.py`](../integration/docker_security_protocol_smoke.py), [`field_route_smoke.py`](../integration/field_route_smoke.py), [`backend_security_smoke.py`](../integration/backend_security_smoke.py) | Políticas de orquestación, estado `missing` comparado con el plan persistido, evento WebSocket de nodo ausente, leases de lifecycle entre workers, recuperación de un deploy cuyo lease expiró y limpieza de recursos Docker por ID/labels exactas. `deployment_recovery_smoke.py` comprueba en Docker que una caída de despliegue limpio deja el escenario `stopped`; `node_recovery_smoke.py` elimina un PLC, ambos PLC y la red Docker del escenario, y verifica recuperación por scheduler, journal/auditoría, preservación del peer en pérdida parcial, red interna, healthchecks y puertos host cerrados. Otros smokes verifican E/S por gateway y bloqueo directo de egress, entre zonas y entre escenarios. `backend_security_smoke.py` verifica raíz de solo lectura, caída de capabilities, no-new-privileges, límite de procesos, tmpfs y arranque con SQLite efímera sin montar el socket real. No prueba router L3/ACL generales, transacción atómica entre Docker y SQLite, disponibilidad frente a rutas externas al daemon ni aislamiento total del host; el smoke solo evita las subredes que informa Docker. |
| RF-12..13, RF-35..36; IF-01..02, IF-05; DT-06; CA-04 | [`test_runtime_frontend.py`](../backend/tests/test_runtime_frontend.py), [`test_virtual_operations_api.py`](../backend/tests/test_virtual_operations_api.py), [`test_scada.py`](../backend/tests/test_scada.py), [`test_logs_api.py`](../backend/tests/test_logs_api.py), [`test_protocol_trace_collector.py`](../backend/tests/test_protocol_trace_collector.py), [`test_process_trace_collector.py`](../backend/tests/test_process_trace_collector.py), [`test_api.py`](../backend/tests/test_api.py), [`test_auth.py`](../backend/tests/test_auth.py), [`scada_trend_test.mjs`](../integration/scada_trend_test.mjs), [`scada_history_buffer_smoke.py`](../integration/scada_history_buffer_smoke.py), [`workspace_ui.cjs`](../integration/workspace_ui.cjs), [`evidence_bundle_ui.cjs`](../integration/evidence_bundle_ui.cjs), [`process_audit_smoke.py`](../integration/process_audit_smoke.py), [`hmi-synoptic.js`](../backend/static/hmi-synoptic.js), [`hmi_control_smoke.py`](../integration/hmi_control_smoke.py), [`scada_control_smoke.py`](../integration/scada_control_smoke.py), [`packet_capture_smoke.py`](../integration/packet_capture_smoke.py) | Rutas/permisos API, adquisición SCADA, reconocimiento HMI persistente, alarmas e historial; `scada_trend_test.mjs` cubre calidad/timestamps/huecos; `test_scada.py` verifica commit antes de ack e idempotencia, y el smoke Docker real confirma persistencia en volumen tras recrear el runtime y borrado tras ack. Cadena SHA-256, detección de cambios y retención auditora están cubiertas. El smoke Docker de proceso verifica transición real en runtime aislado, conexión de señal contextual y exclusión de muestras analógicas continuas de la auditoría. PCAP por pareja de dispositivos y por bridge de segmento se verifica en Linux Engine; Docker Desktop/rootless aún no se caracterizan. El smoke de navegador cubre captura/descarga, HMI, sinóptico, filtros y adaptación móvil; no valida con HMI comercial. |
| RF-37 | [`test_api.py`](../backend/tests/test_api.py), [`test_evidence_bundle_cli.py`](../backend/tests/test_evidence_bundle_cli.py), [`test_evidence_signing.py`](../backend/tests/test_evidence_signing.py), [`verify_evidence_bundle.py`](../integration/verify_evidence_bundle.py), [`workspace_ui.cjs`](../integration/workspace_ui.cjs), [`evidence_export.py`](../backend/services/evidence_export.py), [`runtime.js`](../backend/static/runtime.js) | ZIP versionado con manifiesto, auditoría JSONL, logs, histórico SCADA, paquete Compose/configuración y PCAP opcional por dispositivo/bridge de zona; incluir la captura la consume. Se verifica offline con Python estándar el inventario SHA-256/tamaño y opcionalmente un hash del manifiesto guardado por separado; pruebas cubren alteración y mismatch de hash. La firma Ed25519 opcional del manifiesto se genera offline con `integration/sign_evidence_bundle.py`; el verificador requiere una clave pública confiable separada y detecta ZIP/manifiesto alterados. La clave privada se cifra y no se instala en runtime. La gestión institucional de claves, revocación/rotación y retención configurable de PCAP siguen pendientes. |
| RF-39 | [`test_auth.py`](../backend/tests/test_auth.py) (`test_participant_terminal_is_limited_to_opted_in_station_and_relays_bytes`, `test_terminal_cleanup_does_not_wait_for_the_default_async_executor`), [`test_terminal_leases.py`](../backend/tests/test_terminal_leases.py), [`test_docker_manager.py`](../backend/tests/test_docker_manager.py), [`test_policy.py`](../docker_proxy/tests/test_policy.py), [`docker_network_smoke.py`](../integration/docker_network_smoke.py), [`participant_terminal_smoke.py`](../integration/participant_terminal_smoke.py), [`participant_terminal_ui.cjs`](../integration/participant_terminal_ui.cjs) | Acceso opt-in a una zona interna, lectura Snap7, ausencia de puertos publicados, terminal WebSocket por rol y UID no-root a través del gateway Docker real. La coordinación SQLite reserva una sesión por estación y hasta 16 por worker, con renovación y expiración; el gateway libera el `exec` al cortar el socket. Réplicas con bases separadas no comparten cuota. |
| RF-38..40 | [`test_exercises.py`](../backend/tests/test_exercises.py), [`test_protocol_attack.py`](../backend/tests/test_protocol_attack.py), [`exercise_smoke.py`](../integration/exercise_smoke.py), [`modbus_interception_duration_smoke.py`](../integration/modbus_interception_duration_smoke.py), [`exercise_builder_ui.cjs`](../integration/exercise_builder_ui.cjs), [`modbus_interception_smoke.py`](../integration/modbus_interception_smoke.py) | Cronología, acciones, objetivos de protocolo/campo/auditoría, escrituras protocolarias Snap7 y PyModbus desde estación participante a través de rutas, filtros exactos por detalle en objetivos y `fail_fast`, secuencias auditadas ordenadas, interrupción/restauración, reglas all/any, score ponderado, score provisional y parada inmediata por umbral, tendencia o secuencia prohibidos en `point_value`/`field_value`/`field_trend`/`field_sequence`, además de persistencia/migración. `test_fail_fast_point_threshold_terminates_before_due_same_tick_event` verifica que el motor comprueba el proceso antes de ejecutar una acción de cronología vencida; `test_fail_fast_stops_later_due_event_after_an_earlier_event_causes_violation` verifica que una primera acción que activa una condición prohibida impide ejecutar la siguiente acción vencida del mismo tick. Ambos casos dejan los objetivos restantes `not_evaluated`. `test_negative_point_objective_fails_when_protocol_quality_is_not_good` verifica que una lectura de calidad `stale` no permita aprobar falsamente un objetivo que exige ausencia de condición. El test de navegador `exercise_builder_ui.cjs` crea desde la interfaz escrituras gestionadas S7 y protocolarias Modbus, selecciona estación/coil/ruta, configura reescrituras Modbus FC03, FC05, FC15, FC16, FC22 y FC23 con sus eventos `clear`, y verifica objetivos de auditoría; el 2026-10-09 pasó en Microsoft Edge para FC03/FC16 y, tras ampliarse, volvió a pasar el 2026-10-10 incluyendo selección de coil/estado y reescrituras FC05/FC15, además de guardado, ejecución, limpieza y objetivos aprobados. La intercepción inline Modbus tiene además parser/control unitario y smoke Docker separado: verifica respuesta de lectura alterada, valor original intacto, aislamiento directo, cero puertos publicados y evento durable asociado al ejercicio/regla; `exercise_smoke.py` verifica set/clear del scheduler, lectura FC03 antes/durante/después, escritura FC06 solicitada como 42 y almacenada como 52000, además de FC15 sobre coils y FC16 con tres registros: sustitución de dos direcciones, conservación de la tercera y dos auditorías/objetivos separados. El run completo obtuvo score 100 desde la estación participante. La prueba de navegador verifica configuración y ejecución FC05/FC15/FC22/FC23, pero no acredita MITM transparente: siguen sin soportarse captura universal, ARP/DNS, tráfico sin ruta explícita ni otras funciones fuera del diseño. |
| RF-41..43, RNF-11, DT-05 | [`test_auth.py`](../backend/tests/test_auth.py), [`test_db_security.py`](../backend/tests/test_db_security.py), [`test_frontend.py`](../backend/tests/test_frontend.py), [`component_preset_revisions_ui.cjs`](../integration/component_preset_revisions_ui.cjs), [`COMPONENT_LIBRARY.md`](COMPONENT_LIBRARY.md) | Bootstrap, sesiones, rate limit persistido/atómico por origen, CSRF, RBAC, aislamiento por escenario, atribución de auditoría, modos restrictivos del archivo SQLite y sidecars, permisos de archivos posteriores, exclusión de SQLite en memoria, permisos de plantillas/presets, control de revisión obsoleta, restauración, migraciones legacy idempotentes y flujo browser real de edición, conflicto y restauración de presets. El smoke browser se ejecuta localmente contra SQLite efímera, no forma parte de CI y no cubre todas las acciones de plantilla. No cubre SSO/MFA, revisión de seguridad externa, migración a futuros esquemas ni multi-tenancy. |
| RNF-03..05 | [`capacity_benchmark.py`](../integration/capacity_benchmark.py), [`map_performance_ui.cjs`](../integration/map_performance_ui.cjs), [`informe RNF-04`](benchmarks/RNF04-2026-10-07.md) | Docker midió 20 PLC S7, 20 nodos mixtos, 22 mixtos y 30 mixtos en 8,026–11,451 s. El smoke del editor crea 100 nodos mixtos y 99 enlaces. La última ejecución local en Edge 156 midió tres renders con mediana 2.855 s y p95/máximo 3.169 s; selección 140 ms, zoom 73 ms, paneo 368 ms y arrastre 324 ms. Antes de soltar el nodo central, el smoke confirma que cambian sus coordenadas y las dos rutas SVG Ethernet vecinas. Todas las interacciones y renders respetan el límite de 5 s; no hubo errores de navegador/red. Ejecuciones previas midieron 2.570 s/2.828 s en Edge 156, 1.113 s/1.354 s en Edge 154 y 912 ms/1.266 s en Chromium 140. `test_default_cpu_budget_accepts_thirty_mixed_s7_modbus_nodes` fija el presupuesto predeterminado; `test_budget_rejected_deploy_can_be_cleaned_and_retried` valida recuperación API al exceder un límite explícitamente reducido. El workflow CI está modificado localmente para ejecutar este smoke, pero no hay resultado remoto de ese cambio. No hay benchmark de cientos de dispositivos, carga concurrente/múltiples hosts ni caracterización del editor en varios hosts/navegadores.
| RNF-06 | [`template_onboarding_ui.cjs`](../integration/template_onboarding_ui.cjs) | Desde la UI, un usuario crea sin código la plantilla inicial, la despliega, comprueba por S7 la lectura del sensor de proceso y observa que la lógica del PLC detiene la bomba y cierra la válvula en el umbral de histéresis. No demuestra facilidad de uso de todas las plantillas ni autoría arbitraria de programas. |

La prueba [`test_srs_traceability.py`](../backend/tests/test_srs_traceability.py)
expande los rangos compactos de las tablas, comprueba que los 84 identificadores
del SRS v1.0 tengan una fila con estado, valida el total declarado y comprueba
que los enlaces locales de evidencia apunten a ficheros versionados existentes.
Así se comprueba la integridad de la matriz; no evalúa el grado de implementación.

## Orden de integración propuesto

1. **Seguridad de laboratorio:** redes `internal` con gateway `isolated`, aislamiento Docker por escenario/zona, endurecimiento por contenedor y gateway de API Docker con allowlist se verifican en Docker Engine 29.8.1 local. Engine 28+ es requisito para retirar la dirección gateway del bridge. Compose admite socket rootless, pero falta validar smokes con ese daemon; el chequeo rootless actual requiere `uidmap`. La salida optativa por allowlist de FQDN/puerto está implementada y tiene smoke de despliegue completo; quedan revisión externa y cuotas globales entre escenarios.
2. **Redes y topología:** además de los enlaces Ethernet lógicos declarativos, se pueden configurar rutas TCP de origen/destino/puerto entre zonas, bloquear cada ruta completa y consultar el endpoint local del proxy. Una futura ampliación podría añadir routing IP genérico si los escenarios lo requieren; el SRS actual pide rutas/aislamiento configurables entre segmentos y no define ACL intra-zona.
3. **Proceso físico:** modelo determinista tanque/tubería/bomba/válvula/sensor, enlaces físicos separados de señales PLC y perturbaciones que evolucionen el estado.
4. **Control y operación:** programa PLC básico o bloques funcionales, HMI operable y SCADA con sondeo, alarmas y tendencias persistidas. Las consignas S7 REAL y Modbus UINT16 escalado accionan una válvula proporcional y el caudal del proceso; HMI y SCADA admiten retardo configurable de umbrales y la HMI configura alarmas BOOL propias. Faltan expresiones complejas y garantizar muestreo sin pérdidas.
5. **Observabilidad:** auditoría JSONL con cadena SHA-256 y retención optativa por días, además de PCAP por segmento, ya están disponibles; añadir anclaje externo, almacenamiento duradero común y replay de ejecución.
6. **Cyber range:** ejercicios reproducibles, eventos programados, condiciones de éxito y estaciones de participante confinadas.
7. **Producto multiusuario:** autenticación/roles, aislamiento por propietario/membresía y bibliotecas compartidas están implementados en el checkout local. Plantillas de escenario y presets admiten edición/versiones inmutables; quedan organizaciones, cuotas, migración futura de esquemas y más controles de cuenta.
8. **Fidelidad y escala:** RTU y protocolos futuros, profiles de sustitución, benchmarks y recuperación individual.

El orden es una propuesta de ingeniería: primero se reduce el riesgo de aislamiento
antes de introducir componentes de ataque y exposición de red. Las fases se aceptan
con una prueba automatizada y documentación del límite de fidelidad de cada emulador.

## Estado de publicación

Primeros incrementos de integración realizados: las redes Docker de escenarios son
internas para bloquear salida a redes externas por defecto; la prueba de integración
comprueba que S7/Modbus siguen alcanzándose desde el mismo escenario y que la salida
TCP pública falla. El formato de exportación/importación
JSON ahora incluye `format: "anvil-scenario"` y `schema_version: 2`, también en
`scenario.json` de los bundles Compose. La importación migra sobres v1 y JSON
legacy sin envoltorio a v2; si el cliente declara una versión futura no soportada,
recibe HTTP 422 en vez de importar datos con semántica desconocida.

La verificación posterior de ejercicios pasó la suite completa (241 backend,
60 PLC y 10 docker_proxy), compilación Python, sintaxis JS, configuración Compose
y `git diff --check`. `integration/exercise_smoke.py` desplegó S7/campo en Docker,
inyectó y retiró una avería de bomba y exigió 2 s continuos de señal S7; el ejercicio
obtuvo puntuación 100. La suite comprueba también 3 s de coil Modbus y el reinicio
del conteo al perder la condición. La prueba SCADA valida descarga CSV y neutraliza
fórmulas de hoja de cálculo.

#### Estado del checkout, GitHub y previews — comprobación 2026-10-09

El checkout local está en `main`, HEAD `12a51da5a7368e1a71623924bf3940355cb89ec0`;
`git ls-remote origin refs/heads/main` devolvió el mismo SHA. Esto solo confirma
que la rama remota apunta a ese commit: el checkout tiene 300 archivos modificados
o sin seguimiento que no están publicados. No se hizo commit ni push.

La revisión de la API de GitHub devolvió el run `35992883214`, asociado a ese SHA,
con resultado `success` (2026-09-24). Sin embargo, el workflow CI de GitHub tiene
60 líneas frente a las 260 del workflow local: el remoto compila, ejecuta las
suites PLC/backend, construye las imágenes PLC/backend y ejecuta el smoke S7. No
ejecuta la suite `docker_proxy`, el smoke de navegador, las comprobaciones Compose
rootless ni los smokes Docker adicionales que aparecen en el workflow local. Por
tanto, ese run verde no valida las ampliaciones locales. Los checks locales se
describen en [VALIDATION_LOCAL.md](VALIDATION_LOCAL.md); no deben presentarse como
checks de GitHub hasta que el workflow local se publique y corra allí.

Durante esta comprobación, las páginas raíz de los previews 8003, 8005, 8008,
8009 y 8010 respondieron HTTP 200; `/api/ready` informó base de datos y Docker
correctos en 8003, 8005, 8008 y 8010. El puerto 8009 sirve la documentación
estática y respondió 404 a `/api/ready`, como corresponde. Estas comprobaciones
solo constatan disponibilidad HTTP; no prueban que cada preview tenga el código
actual del checkout ni que sus escenarios funcionen de extremo a extremo.

### Estado local de operación, SCADA y HMI

La HMI tiene vista de operador separada del inspector, refresco de señales,
escrituras permitidas por mapa de E/S/rol/ruta, alarmas propias numéricas y BOOL,
sinóptico del proceso y transiciones persistidas. SCADA adquiere por S7/Modbus,
permite operaciones autorizadas, mantiene alarmas durables y exporta el historian
CSV. Las rutas explícitas SCADA/HMI→PLC pueden cruzar zonas mediante proxies
dedicados; no existe routing IP genérico. Los smokes de HMI, SCADA, lazo de proceso
y rutas Docker están listados en la tabla de aceptación y de evidencias superior.
El historian recupera su buffer acotado; muestras ya rotadas durante una
interrupción prolongada del backend no pueden recuperarse. No se afirma soporte
OPC UA, HMI/SCADA comerciales ni expresiones complejas de alarma o retención
configurable de temporizadores pendientes.

Las últimas ejecuciones de las suites locales registran 325 pruebas backend,
71 PLC y 22 del proxy Docker (2026-10-08); se ejecutaron por componentes en
esta continuación y no en una sola orden conjunta. `docker_network_smoke.py` pasó en Docker real
con comparación de topología y estado inicial de protocolo tras redeploy. No se debe usar el conteo menor de notas
históricas como estado actual. El estado de GitHub y los previews se describe solo
con la evidencia de la fecha de revisión en la cabecera; un smoke local no prueba
que esos servicios estén actualizados.

### Exportación del histórico SCADA (checkout local)

`GET /api/scenarios/{scenario}/scada/{node}/history/export.csv` descarga las
observaciones SQLite en orden temporal, incluso si el escenario está detenido o
Docker no está disponible. Cada fila contiene timestamp, dispositivo/dirección,
nombre, tipo, unidad, valor y calidad; el límite máximo coincide con la retención
de un millón de puntos. El inspector SCADA expone la descarga. Prueba de API
verifica cabeceras, contenido y neutralización de etiquetas que podrían ejecutarse
como fórmulas en hojas de cálculo. Continúa local, sin publicar ni tocar previews.

### Escritura de consignas S7 REAL (checkout local)

Los canales `io_channel` de salida S7 admiten `BOOL` o `REAL`, con alineación DB
calculada por el adaptador. HMI y SCADA muestran un campo numérico solo si el mapa
marca el canal `read_write`; la API rechaza valores no finitos o fuera del rango
IEEE-754 de 32 bits y ejecuta la escritura mediante un cliente Snap7 en el contenedor
PLC. Auditoría conserva valor, dirección y origen. La capa de campo añade una válvula
proporcional cuya consigna REAL 0–100 % acciona el área de proceso por medio del
puente PLC-campo; límites, retardo y fallo se validan. Un holding register Modbus
se convierte explícitamente a REAL (0–1000 → 0–100 %) antes de accionar otra válvula.
`integration/scada_control_smoke.py` comprueba escrituras reales HMI/SCADA S7 y
Modbus, lectura de retorno, auditoría, cambio de apertura proporcional y caudal
hacia un depósito. Pruebas unitarias cubren
validación de escenario, respuesta proporcional, retardo, fallo y efecto sobre el
nivel. Esto sigue siendo un modelo lineal de caudal, no una representación de una
curva de válvula industrial. Los previews 8003/8005 no se reinician y los cambios
siguen solo en el checkout local.

### Lógica PLC configurable (checkout local)

Se añadió a RF-09 un bloque ON/OFF con histéresis que se resuelve a offsets S7,
evalúa una entrada REAL y conduce una salida BOOL en cada ciclo de scan. Se
validan direcciones/tipos, salida única por regla y umbrales numéricos finitos.
Las salidas controladas pasan a solo lectura en el mapa/API para que HMI y consola
no simulen escrituras que el programa sobrescribiría. El inspector permite crear
y configurar el bloque; `docs/PLC_LOGIC.md` explica la semántica y el límite.
Verificación Docker real: `integration/control_logic_smoke.py` leyó con Snap7
sensor y orden de bomba y confirmó que el programa activó la salida. Esto mejora
RF-09/22 y CA-03, pero no equivale a Ladder/ST ni a un runtime IEC 61131-3; tampoco
es lógica de seguridad funcional. El smoke se ejecutó contra la imagen local
`anvil/plc-s7:logic-srs`.

### Bloques combinacionales BOOL (checkout local)

Se añadieron bloques AND/OR/XOR de 2–8 entradas BOOL y una salida BOOL, editables
desde el inspector. El esquema limita las entradas a señales BOOL de entrada y
valida que dos entradas sean distintas; las salidas no pueden compartirse con
otro bloque ON/OFF, booleano o TON. Las salidas controladas son de solo lectura
en consola/HMI/SCADA. Las pruebas unitarias recorren la tabla de verdad de los
tres operadores y validan la configuración. `integration/control_logic_smoke.py`
usa Snap7 dentro del contenedor para comprobar las cuatro combinaciones del AND.
Esto amplía RF-09/RF-22, pero no implementa Ladder/ST ni lógica secuencial
general: solo SR, CTU y el secuenciador one-hot acotado descrito arriba.
La política de calidad para entradas remotas S7 está cubierta por la continuación
descrita en RF-09. El diagnóstico general de calidad de otras entradas y la
ejecución en tiempo real siguen pendientes.

### Prioridad IEC de memorias SR/RS (checkout local, 2026-10-19)

RF-09 ahora permite elegir la prioridad para el caso en que SET y RESET estén
activos en el mismo ciclo: SR da prioridad a SET y RS da prioridad a RESET.
Escenarios anteriores que no tienen el campo `priority` conservan la semántica
RESET prioritaria, sin añadir ese valor a la configuración generada; así se evita
cambiar innecesariamente la huella de la configuración usada por la retentividad.
El inspector permite escoger la variante, y el modelo valida `set`/`reset`.
Pasaron 20 pruebas de lógica PLC, 44 de adaptador y 73 de interfaz; la integración
`integration/control_logic_smoke.py` pasó con una imagen PLC recién construida y
verificó ambas prioridades mediante escrituras y lecturas Snap7. El cambio mejora
la semántica de este bloque acotado y no añade Ladder/ST ni un runtime IEC 61131-3.

### Bloques IEC R_TRIG / F_TRIG (checkout local, 2026-10-19)

El inspector PLC configura detectores de flanco ascendente y descendente con
entrada BOOL, salida BOOL y selección `r_trig`/`f_trig`. El runtime emite un
pulso durante un solo scan, incorpora la salida a los puntos de solo lectura de
programa y guarda el estado previo en la retentividad. La validación rechaza
entradas/salidas no mapeadas y salidas duplicadas; los escenarios legacy sin
bloques de flanco conservan su huella de retención previa. Pasaron 21 pruebas
PLC, 45 de adaptador y 73 de interfaz; `integration/control_logic_smoke.py`
verificó ambos flancos y el fin del pulso mediante Snap7 en un contenedor S7
construido desde el checkout. Sigue siendo un set de bloques acotado, no Ladder,
ST ni un runtime IEC 61131-3 completo.

### Rungs BOOL de hasta ocho contactos (checkout local, 2026-10-19)

Los bloques AND/OR/XOR aceptan ahora dos contactos base y hasta seis contactos
adicionales, cada uno NO o NC. El adaptador resuelve todos los canales BOOL S7;
el runtime evalúa AND/OR o paridad XOR en cada scan, mantiene la salida bajo
control exclusivo del bloque y la desenergiza si una entrada remota se vuelve
insegura. La configuración valida nombres/direcciones únicas y el límite de ocho
contactos. Los escenarios viejos sin contactos adicionales mantienen su huella
de retención y su semántica. La verificación cubre las 16 combinaciones de un
rung de cuatro contactos para los tres operadores, el mapeo/solo lectura de la
salida y un smoke Docker/Snap7 de un interlock de tres entradas. Amplía la lógica
de contactos, pero no equivale a editor Ladder ni a runtime IEC 61131-3.

### Ramas paralelas de contactos (checkout local, 2026-10-19)

Los rungs BOOL admiten hasta siete ramas paralelas; cada rama contiene de uno a
ocho contactos en serie y cada contacto puede configurarse como NO o NC. La
serie principal y las ramas se combinan mediante OR, por lo que el esquema
requiere AND en la serie principal cuando hay ramas. El modelo valida que cada
contacto refiera a una entrada BOOL asignada y que no haya nombres/direcciones
duplicados dentro de una rama; el adaptador resuelve los offsets S7 y mantiene
la salida como punto controlado y de solo lectura. Si una entrada de cualquier
ruta queda insegura bajo `force_off`, el rung desenergiza la salida. Escenarios
sin ramas mantienen su evaluación y huella de retención anteriores. Las pruebas
unitarias verifican la expresión `(A AND B) OR (C AND NOT D)`, el bloqueo seguro,
la validación/adaptación y la compatibilidad legacy; `integration/control_logic_smoke.py`
verifica la lectura y escritura del resultado vía Snap7 en Docker. Esta extensión
sigue siendo un editor de bloques BOOL acotado, no un editor Ladder ni un runtime
IEC 61131-3 completo. La tabla de verdad del runtime cubre ahora 64 combinaciones
de la serie y dos ramas paralelas, incluidos contactos NC; el smoke Snap7 anterior
verifica una rama en el PLC Docker. Suites completas verificadas en este avance:
backend 602 pruebas, PLC 241 pruebas, interfaz 73 y trazabilidad 3. La imagen PLC
temporal de prueba se retiró; no se actualizaron previews ni el workflow publicado.

### Verificación adicional de confinamiento (checkout local)

El orquestador ahora impone UID no root, FS raíz de solo lectura, eliminación de
capabilities, `no-new-privileges`, límites de procesos/CPU/memoria y ausencia de
privilegios, mounts y red host en contenedores de escenarios. El smoke
`integration/docker_security_protocol_smoke.py` inspecciona esos ajustes efectivos
en Docker y prueba lecturas/escrituras S7 y Modbus más control del runtime de campo.
La suite backend pasó con 96 pruebas. Esto reduce el riesgo dentro de cada runtime,
en aquella verificación el backend aún accedía directamente al socket Docker con
autoridad equivalente a root. En la actualización local posterior, Compose retira
ese montaje del backend y lo sustituye por `docker-api`, un gateway
con allowlist de rutas, imágenes, recursos etiquetados, redes internas y política
de contenedor. El gateway sigue montando el socket y conserva autoridad potencial
de administrador; por tanto RNF-09 sigue parcial, no queda resuelto. La API tampoco
tiene autenticación/roles. `docker_proxy/tests/test_policy.py` cubre denegaciones y
un smoke de protocolo ejecutado por `DOCKER_HOST` a través del gateway comprueba el
flujo normal con Docker real.

Los previews 8003 y 8005 respondían `/api/health` correctamente antes de ejecutar
esta verificación. El smoke crea y elimina recursos propios etiquetados con UUID;
no despliega ni reinicia previews.

### Ciclo de vida por nodo (checkout local)

El inspector permite iniciar, detener y reiniciar el contenedor del dispositivo
seleccionado mientras el escenario está desplegado. La API busca el contenedor por
las etiquetas exactas del escenario y Node ID, rechaza nodos ausentes/ambiguos y
registra la acción en auditoría. Se cubre con pruebas de manager y API. No hay pausa,
ni edición de la topología durante la ejecución.

### Incidentes físicos programados en ejercicios (checkout local)

La cronología admite `field_control` para activar/desactivar fallo de actuador,
aplicar/retirar override de sensor y cambiar demanda de tanque. La validación
comprueba el tipo de objeto, el rango del sensor y valores no nulos requeridos; las
acciones se registran como `operator.field_control` con el ID del ejercicio. Las
pruebas unitarias cubren fallo, recuperación, auditoría y rechazo de controles
incompatibles. `integration/exercise_smoke.py` comprobó el estado efectivo en el
contenedor de campo entre la avería y su recuperación programadas. El evento no
admite scripts arbitrarios ni inyección de tráfico de red, que siguen pendientes.

### Objetivos temporales de puntos PLC (checkout local)

`point_value` admite `duration_seconds`, como ya hacía `field_value`: S7/Modbus se
releen por el adaptador nativo en cada ciclo del scheduler y el progreso persistido
se reinicia si la comparación deja de cumplirse. Pruebas unitarias cubren una salida
S7 interrumpida y restablecida y una coil Modbus sostenida; el smoke Docker S7+campo
comprueba una salida verdadera durante 2 s antes de puntuar. La resolución temporal
depende del ciclo de 250 ms, de los tiempos de protocolo y de la carga; no es un
muestreador de alta velocidad ni una función de captura de tendencias arbitrarias.

### Alcanzabilidad estática y sonda activa de rutas (checkout local)

Los diagnósticos ahora revisan los destinos HMI/SCADA entre zonas según el
protocolo S7/Modbus, los `remote_input` S7 y las señales PLC↔campo. Identifican
rutas específicas ausentes/deshabilitadas y explican que una ruta TCP genérica
no configura el cliente HMI/SCADA. Los escenarios siguen guardándose para no
romper topologías locales existentes; el preflight muestra el aviso con la acción
correctiva antes del despliegue. Pruebas API cubren rutas S7 bloqueadas, TCP
genérica mal aplicada, señal de campo interzona bloqueada, nodos Docker no
saludables/ausentes y el resultado de una sonda activa. En un escenario desplegado,
el endpoint ejecuta el probe como UID 65534 en el contenedor origen, hacia el
listener privado ya declarado: S7 completa COTP y setup de comunicación, Modbus
recibe una respuesta a una lectura de holding register sin escribir y TCP genérico
establece conexión. Para el bridge de campo usa un GET a una ruta inexistente
esperando HTTP 404, sin invocar `/snapshot`, `/exchange` ni `/control`; comprueba
el servidor sin avanzar el proceso ni mandar señales. Las sondas de campo se hacen
desde nodos con bindings cuyo bridge es directo dentro de su zona o usa el gateway
habilitado. `integration/tcp_route_smoke.py` verifica las cinco rutas S7/Modbus/TCP
con SCADA/HMI reales; `integration/field_route_smoke.py` verifica la ruta HTTP de
campo desde el PLC y el bloqueo de caminos directos. Esto comprueba listeners y
protocolos de transporte modelados. Cada binding PLC↔campo sí compara su dirección
con el objeto/puerto configurado y la frescura del último intercambio; todavía no
valida el valor de proceso contra un rango de ingeniería ni cubre comunicaciones
no modeladas. Si Docker no está disponible, el diagnóstico estático sigue
respondiendo.

### Temporizador TON (checkout local)

El catálogo de bloques S7 añade temporizadores TON configurables desde el inspector
o el JSON del escenario. La entrada BOOL debe permanecer activa por el preset
(10 ms–1 h); si cae, el conteo se reinicia y la salida se apaga. Validación de tipos,
direcciones, preset y exclusividad de salida está cubierta en backend y runtime; el
mapa marca la salida como solo lectura. `integration/control_logic_smoke.py` se
ejecutó contra `anvil/plc-s7:ton-srs-local` en Docker con cliente Snap7 y comprobó
que no termina antes del preset, termina después y se resetea al bajar la entrada.
El smoke conjunto también verifica una compuerta AND BOOL desde Snap7.
El estado no es retentivo por defecto; el tiempo observado depende del scan y del scheduler;
esto no equivale a un temporizador de hardware ni a un runtime IEC 61131-3.

### Contador CTU (checkout local)

El editor S7 configura un CTU BOOL con flanco ascendente, RESET prioritario,
preset entero entre 1 y 65535 y salida DONE de solo lectura. El runtime cuenta
una sola vez mientras el pulso permanece alto, satura en el preset y borra el
estado con RESET (incluso coincidente con un flanco). Los unitarios cubren
conteo, flanco, saturación, salida, reset y preset inválido; el smoke Docker con
Snap7 pasó en `anvil/plc-s7:ctu-local-20261008`. El preview 8008 usa el runtime
`anvil/plc-s7:retention-local-20261008`. El valor acumulado no está expuesto como
punto S7/HMI; se pierde al recrear el PLC por defecto y se conserva con
`retain_logic_state`.

### Secuenciador BOOL (checkout local)

El inspector permite configurar entre 2 y 16 salidas BOOL en orden, más entradas
de avance y RESET distintas. El runtime activa solo la salida del paso actual,
avanza por flanco, se mantiene en el último paso y RESET vuelve al primero con
prioridad. Las salidas son exclusivas de solo lectura para clientes; la prueba
unitaria verifica estados one-hot, flancos, final de secuencia y reset, y el
smoke Docker/Snap7 pasó contra `anvil/plc-s7:sequence-local-20261008`. El preview
8008 conserva sus datos y sirve el editor con el runtime
`anvil/plc-s7:retention-local-20261008`; las referencias S7 anteriores se
mantienen permitidas en el gateway para no romper escenarios guardados. El estado
de paso se pierde al recrear el PLC por defecto y se conserva con
`retain_logic_state`. No hay temporizador, bucle, transición condicional ni
editor Ladder/ST.

### Direccionamiento S7 explícito por canal (checkout local)

Los canales `io_channel` mantienen asignación automática si byte y bit están
vacíos. El inspector ahora permite fijar el byte y, para BOOL, el bit; los REAL
requieren byte par y no admiten bit. La validación reserva las direcciones en el
área DB/M/I/Q correspondiente, detecta solapes con E/S explícita o automática,
y comprueba el tamaño configurado. Pruebas de adaptador y API cubren M4.3, QD6,
continuación automática a M5.0, colisiones con componentes heredados y otros
canales, REAL desalineado, bit sin byte y fuera de memoria. La suite backend
completa pasó 347 pruebas. Componentes heredados y bloques de lógica conservan offsets automáticos;
no se añade direccionamiento simbólico TIA.

### Bootstrap y auditoría de cuentas

El alta inicial crea la cuenta administradora y el evento `account.bootstrap_completed`
en una misma transacción. Si falla la persistencia SQL de la auditoría, la ruta
revierte la cuenta y responde HTTP 503; el HTTP 409 queda reservado para conflictos
de unicidad/concurrencia. La regresión `test_bootstrap_rolls_back_user_when_audit_storage_fails`
verifica que no quede cuenta ni evento parcial. El 2026-10-08 pasaron las 377
pruebas de backend, incluida la trazabilidad de los 84 identificadores del SRS;
`git diff --check` también pasó. La imagen backend reconstruida para el preview
8008 incluye esta corrección y respondió healthy/ready; su volumen SQLite se
conservó. No se ha publicado en GitHub.

### Retardo de alarmas SCADA tras recrear el runtime

RF-13: los inicios de condición pendiente se guardan por escenario/SCADA/tag en
`scenario_scada_alarm_pending`. Antes de leer snapshot o alarmas, la API restaura
esos tiempos en el contenedor; el runtime vuelve a evaluar la condición en el
siguiente sondeo. Una muestra normal o de mala calidad borra el pendiente; un
estado `unknown` durante el arranque lo conserva hasta la primera muestra. Las
alarmas activas conservan su estado/acknowledgement por la tabla existente. La
tabla nueva se crea al arrancar y se limpia al borrar el escenario. `test_scada`
cubre reinicio, restauración, activación tras vencer el retardo, conservación
durante el arranque `unknown`, reinicio del pendiente por normal/mala calidad,
invocación API y limpieza; pasaron backend
377/377 y PLC 101/101 el 2026-10-08. Esto persiste el temporizador de alarma, no
las muestras que hayan rotado fuera del buffer SCADA durante una interrupción.
El 2026-10-08 se reconstruyó `anvil/scada:demo-20261008-alarm-delay1` y el
backend del preview aislado `http://localhost:8008`; el arranque creó la tabla
nueva en el volumen existente `anvil-demo_demo-data`. `/api/ready` confirmó DB y
Docker disponibles; 8003 y 8005 siguieron respondiendo HTTP 200 y no se
recrearon. No había contenedores SCADA desplegados en 8008 al verificar, así que
los próximos escenarios usarán la imagen nueva. El cambio no se ha publicado en
GitHub.

### Validación segura de bundles de evidencia

RF-37: el verificador offline rechaza nombres de entrada absolutos, con `..`,
separadores Windows o entradas de directorio; requiere inventario único y
canónico con bytes enteros no negativos y SHA-256 hexadecimal. También limita
el bundle a 10.000 archivos y 1 GiB descomprimido para acotar el trabajo con ZIPs
no confiables. El generador API impone el mismo límite durante la escritura y
responde HTTP 413 sin retener el ZIP parcial; `test_evidence_bundle_budget_is_enforced_and_api_returns_payload_too_large`
verifica el presupuesto y la respuesta. Si se eligió PCAP, ese sidecar ya se
consume antes de calcular el bundle. La prueba `test_offline_verifier_rejects_path_traversal_and_noncanonical_windows_paths`
cubre variantes de traversal y `test_offline_verifier_rejects_directories_and_invalid_inventory_sizes`
cubre directorios e inventarios inválidos. La API expone el hash del manifiesto en
`X-Anvil-Manifest-SHA256` y la interfaz lo muestra para guardarlo aparte; las
pruebas API/UI cubren ambos. Es una protección del verificador; el header recibido
junto al ZIP no autentica procedencia: hace falta conservar el hash por canal de
confianza o añadir firma digital. Pendiente validar tamaños grandes legítimos del histórico antes de fijar un límite operativo más bajo. El
2026-10-08 pasaron 380/380 pruebas backend, incluidas las de exportación API,
verificación CLI y trazabilidad SRS. El backend/UI se desplegó en el preview
aislado `http://localhost:8008`; `/api/ready` y el código de exportación confirman
la versión nueva, y el volumen SQLite se conservó. Los previews 8003/8005
respondieron HTTP 200 y no se recrearon. El CLI offline endurecido permanece en
el checkout local, y ningún cambio se ha publicado a GitHub.

### Revalidación de aislamiento RF-42 (2026-10-08)

Se corrigió la clasificación de RF-42: el texto fuente permite aislar por
usuario **o** por organización; propiedad de escenario, membresías y filtros
por usuario cubren la primera alternativa. Pasaron cinco regresiones de
propiedad/RBAC, exportación de histórico y default-deny de rutas. Además,
`docker_zone_isolation_smoke.py`, ejecutado con Docker Engine local desde un
contenedor efímero, imprimió `PASS: same-zone TCP reachable; cross-zone and
cross-scenario TCP blocked`. No quedaron contenedores/redes etiquetados como
`anvil.integration=zone-isolation`. La suite no crea organizaciones, pero esa
capacidad no es requerida por RF-42. No se modificó ni desplegó código.

Revalidación adicional: `test_unowned_scenario_is_hidden_on_every_registered_http_route`
recorre más de 50 combinaciones de método/ruta registradas bajo
`/api/scenarios/{scenario_id}` con una cuenta ajena y exige 404 en todas;
también verifica que el listado omita el escenario y que el WebSocket cierre
con 4403. Pasaron esa prueba, las regresiones de propiedad/RBAC y el test de
trazabilidad SRS (4 pruebas seleccionadas, 2026-10-08). La comprobación se hizo
en un contenedor efímero con dependencias de desarrollo, sin cambiar ni
reiniciar previews.

### RF-40 · calidad de objetivos temporizados (2026-10-08)

El evaluador de objetivos `point_value` ya no acredita entradas remotas S7 con
comunicación `waiting`, `stale` o desconocida; tampoco acumula duración durante
esas muestras. Se añadieron regresiones para dato obsoleto, ausencia del campo
`quality` y reinicio del periodo, conservando la lectura anterior para puntos sin
metadatos de comunicación. Pasaron las 17 pruebas de `test_exercises.py` y la
prueba de integridad de la matriz SRS (18 en total). Se desplegó solo el backend
en 8008 como `anvil/backend:srs-rf40-quality-20261008`; `/api/ready` indicó DB y
Docker `ok`, el contenedor cargó la nueva regla y conservó `anvil-demo_demo-data`.
Los previews 8003/8005 no se recrearon y ambos siguieron respondiendo HTTP 200.
El cambio continúa solo en el checkout local; no se publicó a GitHub.

### RF-15/16 · Modbus TCP FC22 y FC23 (2026-10-08)

Se amplió `integration/modbus_protocol_test.py` para verificar FC22 Mask Write
Register y FC23 Read/Write Multiple Registers con `ModbusTcpClient` estándar,
incluida la lectura posterior de los valores modificados. La integración pasó
contra el servidor Python del checkout montado en solo lectura y las dependencias
PyModbus fijadas de `anvil/modbus-tcp:dev`; los casos anteriores de lectura,
escritura, jitter, excepción Device Failure y desconexión también pasaron.
Después, `modbus_rtu_smoke.py` pasó en Docker Engine 29.8.1 con una imagen Modbus
construida desde este checkout y cliente serie en contenedor separado: verificó
FC22/23 por túnel RTU, además de lecturas/escrituras gestionadas, HMI y SCADA. El
smoke limpió su escenario, contenedores y redes temporales. Esto no valida la
señal eléctrica RS-485 ni hardware físico. No se actualizó ningún preview porque
el código del servidor no cambió; las pruebas y documentación permanecen locales,
sin commit/push.

### Revisión global del checkout (2026-10-08)

Se ejecutaron las suites completas usando el checkout montado en solo lectura en
contenedores efímeros: backend 382/382, PLC 101/101 y gateway Docker 26/26. El
backend terminó con código 0, al igual que PLC y gateway; las dependencias de test
se instalaron solo dentro de esos contenedores. Además pasaron el smoke de
protocolo Modbus TCP ampliado y el smoke Docker RTU con FC22/23 descritos arriba.
No se modificaron ni reiniciaron los previews para esta revisión; los resultados
son del checkout local y no de CI ni de GitHub.

### RNF-09 · alcance de terminal Docker por rol (2026-10-08)

El gateway ahora permite Docker `exec` únicamente para contenedores con rol
`attacker` o `engineering` y etiqueta `anvil.terminal_access_enabled=true`, que
el adaptador calcula desde el opt-in de configuración. La misma comprobación se
aplica al crear, iniciar e inspeccionar la sesión; PLC, Modbus, SCADA, HMI,
gateways y capturadores quedan denegados. Pasaron las 27 pruebas del gateway, las
34 de `test_devices.py`, la regresión de trazabilidad y `participant_terminal_smoke.py`
en Docker Engine 29.8.1: consola abierta con UID 65534, auditoría de ciclo de vida y cierre
del exec tras desconexión abrupta. El smoke limpió el escenario temporal. Se
corrigió su harness para traducir `DOCKER_SOCKET` Unix URL a la ruta del gateway
y comprobar `exec_inspect` a través del propio gateway.

Sin escenarios ni ejercicios activos, se desplegaron solo backend y gateway en
8008 como `anvil/backend:srs-exec-scope-20261008` y
`anvil/docker-api-gate:srs-exec-scope-20261008`; se conservó
`anvil-demo_demo-data`. `/api/ready` reportó base de datos y Docker `ok`; 8003 y
8005 no se recrearon y ambos siguen sanos. El cambio sigue local, sin commit ni
push. RNF-09 aún requiere validar el daemon rootless y revisión independiente.

### RF-23 · fallo de sensor congelado (2026-10-08)

Los sensores analógicos y entradas digitales de campo pueden congelar su última
lectura mediante el control de fallo; el PLC conserva el último valor recibido y
el mapa distingue el enlace como `fault`. La restauración reanuda la medición
derivada del proceso. El inspector permite inyectarlo y restaurarlo mientras
corre el escenario; `FieldControl` permite programarlo como evento de ejercicio.
Pasaron 389 pruebas backend y 108 PLC; `field_sensor_fault_smoke.py` verifica el
ciclo completo en un contenedor Docker temporal. La simulación representa un
sensor atascado; no modela deriva, ruido de avería ni diagnóstico eléctrico del
instrumento.

### RF-23 · fuga dinámica en depósito (2026-10-09)

`leak_flow_lpm` se puede cambiar en un tanque en ejecución desde el inspector o
el endpoint de control de campo; el nuevo caudal se integra en el balance de
volumen y `0` lo restaura. El control queda auditado. Los eventos `field_control`
de ejercicios admiten el mismo campo, validan que el destino sea un tanque y
pueden activar y cerrar la fuga en instantes programados. Pasaron pruebas de
runtime para la reducción de volumen y restauración, API/auditoría y ejercicios
programados, además del smoke `field_valve_balance_smoke.py` con imagen construida
desde el checkout en un contenedor `network_mode=none` sin puertos publicados; no
se modificó ningún preview. El modelo conserva una tasa fija
configurada mientras dura la perturbación, sin propagación hidráulica distribuida.

### RF-23 · válvula atascada en posición física (2026-10-16)

El fallo de válvula congela su posición actual: si está cerrada, un mando de
apertura no genera caudal; si está abierta, sigue dejando pasar caudal pese a
un mando de cierre. Al restaurar el actuador, vuelve a seguir las órdenes del
PLC. El inspector explica cómo preparar un atasco cerrado y diferencia esta
simulación de una obstrucción interna. `test_faulted_valve_holds_open_or_closed_position_and_blocks_or_keeps_flow`
comprueba ambos estados, el caudal y el volumen del depósito; el smoke Docker
`field_valve_balance_smoke.py` comprueba el bloqueo y recuperación de una rama
de proceso en un contenedor aislado sin puertos publicados.

### RF-40 · secuencias de eventos de auditoría (2026-10-08)

Los objetivos `audit_sequence` requieren entre 2 y 16 tipos de evento observados
en ese orden desde el inicio del run; otros eventos pueden intercalarse. Un
intervalo máximo opcional (1 ms–24 h) reinicia la búsqueda cuando se excede. El
editor guiado configura un tipo por línea y el resultado expone secuencia
esperada y prefijo encontrado. Pasaron las 391 pruebas backend y
`integration/exercise_smoke.py` con Docker/Snap7: una ruta S7 cruzada se
interrumpió y restauró, la secuencia auditada se cumplió y el score terminó en
100. Solo se evalúan eventos de auditoría persistidos; existe parada intermedia
optativa para ciertos eventos prohibidos, pero no objetivos continuos de fallo
basados en variables de proceso o tendencias. Un evento de auditoría puede
evaluar la coincidencia de la intercepción Modbus acotada de RF-38; esto no
equivale a un objetivo de proceso sobre el valor manipulado ni a un MITM
transparente.

### RF-40 · criterios de ausencia de eventos auditados (2026-10-08)

El objetivo `audit_event` admite `expectation: "absent"` para penalizar una
acción prohibida ocurrida desde el inicio del run; por defecto se evalúa al
terminar la cronología. Las definiciones previas conservan `occurred` por
defecto. El editor guiado expone ambas condiciones y el resultado conserva el
valor observado. `fail_fast: true` permite detener el run al detectarlo durante
la ejecución. Los objetivos temporales de valores de proceso y tendencias se muestrean durante la cronología; el score provisional se actualiza como máximo cada segundo y deja `passed` sin fijar hasta el cierre. `point_value`, `field_value`, `field_trend` y `field_sequence` aceptan `expectation: "not_met"`; con `fail_fast` finalizan el run como fallido al detectar la condición prohibida; antes de ejecutar cada acción de cronología vencida en el tick, el motor toma una muestra y detiene el run para impedir que acciones posteriores oculten la condición o sigan ejecutándose. Los demás objetivos quedan `not_evaluated`. La detección tiene cadencia nominal de 250 ms, no tiempo real garantizado. El score segmentado por tiempo no está especificado por SRS v1 y se considera una mejora futura, no una brecha de conformidad.

Un objetivo `point_value` con `expectation: "not_met"` solo aprueba si la
condición no se cumple en una lectura de calidad `good`. Una respuesta `stale`,
`bad` o sin calidad válida no demuestra que la condición haya estado ausente y
el objetivo falla al cerrar el ejercicio; `test_negative_point_objective_fails_when_protocol_quality_is_not_good`
verifica que el valor observado no convierta una lectura obsoleta en éxito.

`fail_fast: true` en un objetivo `audit_event` ausente detiene el run al primer
tick del scheduler que detecta el evento, registra `exercise.failed` con su tipo
y objetivo, asigna score 0 y marca los demás objetivos `not_evaluated`. Solo se
permite con `expectation: "absent"`. El intervalo nominal del scheduler es 250
ms; no es una garantía de tiempo real. Esto cubre parada intermedia por eventos
de auditoría, no comparaciones intermedias de variables o tendencias.

La revisión del 2026-10-08 pasó 395/395 pruebas backend y
`integration/exercise_smoke.py` con Docker Engine: la prueba falló el run al
detectar `scenario.node_stop`, dejó sin aplicar el reinicio programado y
conservó el resultado normal del ejercicio anterior (score 100). `git diff
--check` y compilación Python también pasaron.

### RF-27/RF-38 · pausa de ejercicios con el escenario (2026-10-08)

Pausar un escenario suspende su run de ejercicio, conserva el índice de eventos
y acumula el tiempo detenido; reanudar desplaza los cronómetros de objetivos
continuos activos para que la pausa no se compute como tiempo de proceso, sin
alterar `started_at` ni el filtro de auditoría. La interfaz identifica el estado
pausado y permite cancelar el run. Pasaron 397 pruebas backend. El
`integration/exercise_smoke.py` con Docker verificó que los eventos no avanzan
durante la pausa y se aplican al reanudar con el tiempo restante, junto con los
ciclos previos de control de proceso, rutas, auditoría y fail-fast. La migración
añade columnas con valores por defecto y se probó sobre una base anterior.
Se desplegó en 8008 como `anvil/backend:srs-rf43-exercise-pause-20261008`.
`/api/ready` devolvió `ready` con DB y Docker OK; el runtime sirvió la UI nueva.
Los previews 8003 y 8005 respondieron HTTP 200 y no se recrearon. El volumen de
datos `anvil-demo_demo-data` se conservó y el smoke no dejó contenedores de
escenario.

### RF-30 · bundle Compose portable (2026-10-08)

El bundle de despliegue incluye variables `.env` para subredes, IP estáticas y
puertos host publicados, además de `network-addresses.json` y `readdress.py`.
El operador puede elegir un CIDR libre por zona conservando los offsets de los
nodos; el script valida direcciones utilizables y solapamientos antes de
escribir `.env` de forma atómica. `test_compose_export.py` cubre valores por
defecto, offset de varias zonas y rechazo sin modificación ante errores. El
smoke Docker `deployment_bundle_smoke.py` arrancó el bundle en una segunda
subred mientras el escenario fuente seguía desplegado, confirmó sus IP/redes y
comprobó que el bundle persistió después de detener y borrar el escenario
fuente. Pasó también la suite backend completa (403 pruebas) y el build de
documentación. Esto no transfiere las capas de imagen automáticamente ni
escoge subredes por el operador: las imágenes se exportan/cargan por separado y
se debe revisar el CIDR, los puertos y la política de host. No se hicieron
commit ni push.

### RF-30 · volúmenes durables para bundle standalone (2026-10-19)

La primera verificación local del bundle Compose encontró que un PLC exportado
salía al iniciar: con raíz de solo lectura y UID 65534, la cola protocolaria no
podía crear `/var/lib/anvil/protocol-audit/events.sqlite3`. El despliegue
administrado ya montaba un volumen, pero el exportador no lo incluía. Ahora cada
PLC S7, Modbus TCP y gateway que inspecciona Modbus en el bundle recibe su propio
volumen nombrado por proyecto para la cola de auditoría. Si el PLC habilita
retención de lógica, también conserva `/var/lib/anvil/retention`; SCADA recibe
`durable_history_path` y un volumen propio en `/var/lib/anvil/scada-history`.
Todos los volúmenes llevan etiquetas de bundle/escenario/nodo/propósito.
`docker compose down` conserva los datos y la guía generada indica `down -v`
para retirarlos explícitamente.

`integration/standalone_bundle_smoke.py` genera el bundle sin iniciar Anvil y
levanta PLC S7, Modbus y SCADA en una subred libre. El 2026-10-19 pasó con las
imágenes locales `anvil/plc-s7:demo-20261009-current`,
`anvil/modbus-tcp:demo-20261009-current` y
`anvil/scada:demo-20261009-current`: los tres healthchecks quedaron `healthy`,
PLC/Modbus montaron colas de auditoría, PLC montó retención, SCADA montó el
historial durable, las redes fueron internas, no se publicaron puertos y `down
-v` retiró recursos efímeros. El primer intento antes de la corrección falló con
`sqlite3.OperationalError: unable to open database file`; otro intento detectó
una expectativa de auditoría errónea para SCADA, ya corregida en el smoke. La
suite focal pasó 45/45 y la compilación estática quedó limpia. El smoke se añadió
al workflow CI tras construir las imágenes. Esto no exporta la base del backend
ni garantiza compatibilidad con cualquier versión externa de Docker Compose.

En la continuación del 2026-10-19, el mismo smoke pasó con las imágenes locales
`anvil/plc-s7:codex-ca01-20261019`, `anvil/modbus-tcp:codex-ca01-20261019` y
`anvil/scada:codex-ca01-20261019`. Desde el contenedor SCADA, Snap7 cambió y
leyó el bit de salida del PLC; PyModbus escribió y leyó una coil y un holding
register (valor 1234), y leyó discrete input e input register. Los tres
servicios quedaron sanos en la red interna, sin puertos host; el smoke ejecutó
`down -v` y retiró su proyecto temporal. `test_srs_traceability.py` pasó 3/3 y
`git diff --check` quedó limpio. La entrada de protocolo verifica un camino de
cliente y un punto de cada espacio, no todos los tipos de puntos, políticas de
ACL ni compatibilidad con dispositivos físicos.

### RF-27/RNF-15/16 · lease y recuperación de despliegues (2026-10-08)

Deploy, stop, delete, pause, resume, control de nodo y eventos de ejercicio se
serializan con un lease por escenario en SQLite, exclusivo entre workers, con
TTL de 45 s y renovación cada 10 s. Los eventos de ejercicio se reintentan en
el siguiente tick si otra operación posee el lease. En startup y cada 10 s, el
reconciliador omite operaciones con lease activo y reclama las vencidas para
retirar únicamente contenedores/redes que tengan `anvil.managed=true` y el ID
exacto del escenario. Si Docker no puede limpiar, el estado queda `deploying` y
se reintenta; los volúmenes de retención se conservan. El borrado consume el lease
en la misma transacción que elimina el escenario. Pasaron 411 pruebas backend,
incluidas exclusión API de deploy/stop/delete, renovación/expiración, protección
de operaciones activas, limpieza retryable y preservación de recursos sin etiqueta gestionada. El nuevo
`integration/deployment_recovery_smoke.py` pasó con Docker Engine 29.8.1 y PLC
construido desde el checkout: simuló la caída entre creación Docker y guardado
del estado, y comprobó que el contenedor/red se retiraron y el escenario quedó
`stopped`. El 2026-10-08 se desplegó el backend
`anvil/backend:srs-rf27-recovery-20261008` en 8008; el único escenario existente
estaba detenido, se respaldó SQLite en
`/tmp/anvil-demo-pre-rf27-recovery-20261008.db`, la migración creó la tabla de
leases y `/api/ready` confirmó DB/Docker OK. 8003/8005 no se recrearon. No hay
journal por recurso ni recuperación automática de nodos
ausentes en escenarios ya `running`; no se probaron caídas reales del proceso
ni multi-worker bajo carga.

Revisión de ciclo de vida (2026-10-08): además de deploy/stop/delete, pause,
resume y el control de nodo usan leases exclusivos; el borrado consume el lease
en la transacción que elimina el escenario. La adquisición rechaza escenarios
que ya no existen incluso en SQLite sin enforcement de FK. Eventos del motor
de ejercicios comparten el lease y quedan diferidos al próximo tick ante una
operación concurrente. Las pruebas API/ejercicio cubren el conflicto y el
diferimiento; `test_scenario_leases.py` cubre el rechazo de leases huérfanos.
En la suite completa posterior pasaron 412 pruebas backend; `exercise_smoke.py`
verificó con Docker real el control S7/proceso, la interrupción/restauración de
ruta, auditoría, pause/resume y fail-fast. También pasó
`deployment_recovery_smoke.py`. El preview 8008 quedó en
`anvil/backend:srs-rf27-lifecycle-lease-20261008`; antes se guardó
`/tmp/anvil-demo-pre-lifecycle-lease-20261008.db`. La comparación SQLite no
mostró cambios de recuento por tabla. Gateway y volumen no se recrearon; 8003 y
8005 permanecieron en HTTP 200. No se hizo commit ni push.

### RNF-15/16 · journal durable de operaciones por nodo (2026-10-08)

Cada acción de ciclo de vida de nodo escribe su intención en
`scenario_node_operations` antes de llamar a Docker y registra el resultado al
terminar. El reconciliador procesa entradas `pending` en startup y cada 10 s bajo
el lease SQLite del escenario; stop/pause/resume/start convergen al estado
solicitado. Para `restart`, el journal guarda ID de contenedor, RestartCount y
StartedAt previos, para que una caída antes del efecto reintente y una caída
después del efecto no reinicie el PLC por segunda vez. Los eventos de ejercicio
usan una clave idempotente `exercise:{exercise_id}:{event_id}`. Instructor/admin
pueden consultar estado, número de intentos y último error en
`GET /api/scenarios/{id}/node-operations`. La migración añade el checkpoint a
tablas journal existentes sin eliminar filas.

La suite backend pasó 420/420 pruebas, incluidas migración aditiva, autorización,
reintento, deduplicación de timeline y las dos ventanas de reinicio. El
test `test_pending_node_operation_is_durable_and_retried_to_completion` también
verifica que recuperar un PLC no marque como `running` un escenario cuyo plan
conserva otro nodo ausente. El
`integration/node_recovery_smoke.py` pasó con Docker Engine 29.8.1 y dos PLC S7
simulados: ejecutó el restart pendiente, no repitió uno que Docker ya había
completado, verificó journal `completed`, ausencia de puertos host y conservación
del otro nodo, y limpió el escenario de prueba. CI ahora ejecuta ese smoke.
Persistencia SQLite y Docker siguen sin formar una transacción distribuida; una
acción que permanezca en error queda inspeccionable/reintentable y el sistema
todavía no reconstruye por sí solo nodos ausentes que no tengan una operación
pendiente. Se guardó el respaldo
`/tmp/anvil-demo-pre-node-journal-20261008.db` y se comparó con la copia posterior:
ninguna tabla preexistente cambió su número de filas; se creó la tabla nueva con
cero entradas y la columna `precondition_json`. El backend de preview 8008 usa
`anvil/backend:srs-rnf15-node-recovery-20261008`; `/api/ready` devolvió DB/Docker
`ok` y OpenAPI incluye el endpoint. Los previews 8003, 8005 y la documentación
8009 respondieron HTTP 200; el gateway de 8008 no se recreó. No se hizo commit ni
push.

### RNF-15 · cambios de salud y métricas por WebSocket (2026-10-08)

El stream de runtime incluye en su firma de cambio `health_status`, salida del
healthcheck, error del runtime y estado/hora de la muestra de recursos. Si
cambia cualquiera de esos datos mientras el estado Docker permanece `running`,
emite un evento `status` inmediatamente; los clientes no esperan al heartbeat
periódico. `backend.tests.test_event_hub` verifica cambio de salud y cambio de
calidad de métricas. Pasaron 424 pruebas backend y el build estricto de MkDocs.
Actualización posterior del mismo día: el reconciliador periódico reconstruye
automáticamente un contenedor ausente si el escenario queda `partial` y aún hay
otro runtime activo. `node_recovery_smoke.py` verifica ese recorrido real; siguen
siendo explícitas la recuperación de un escenario completamente ausente y la de
redes de zona.


### RNF-15 · recuperación automática de un nodo parcial (2026-10-08)

`integration/node_recovery_smoke.py` se amplió para iniciar la app con el
scheduler real de 10 s, borrar espontáneamente un PLC de un escenario temporal
de dos PLC y esperar hasta 35 s a la reconciliación. En Docker Engine 29.8.1 pasó:
el nuevo contenedor quedó sano, el escenario volvió a `running`, el journal
registró `recreate` completado con origen `runtime-reconciler`, se persistió la
auditoría y el segundo PLC conservó su ID de contenedor. No hubo puertos del host
publicados. También se corrigió la serialización de resultados del journal: los
status de Docker contienen timestamps `datetime`, que ahora se convierten con
`jsonable_encoder` antes de persistir JSON. La regresión se cubre en
`test_reconciliation.py`.

En la validación actual, la suite backend pasó 429 pruebas, el build estricto de
MkDocs pasó y `git diff --check` quedó limpio. `node_recovery_smoke.py` probó
pérdida parcial y total: se recuperaron ambos PLC desde el plan persistido, con
healthcheck, journal y auditoría; en esa ejecución la red aún se conservaba.
No hubo commit ni push.

### RF-27/RNF-15/16 · reconstrucción segura de redes perdidas (2026-10-08)

El reconciliador vuelve a crear redes Docker internas que faltan a partir del
plan runtime guardado, únicamente para un escenario con intención activa y
reclamado bajo lease. La red nueva usa subnet/zona derivadas de los nodos
persistidos, opciones `internal` y gateway `isolated`, y etiquetas exactas del
escenario. Si el nombre requerido pertenece a otro escenario/usuario, se
preserva y la operación informa el error. Cuando el estado quedó `error`, se
consulta la última transición auditada para distinguir una caída desde
`running`/`partial` de un despliegue fallido (`deploying → error`); este último
no se relanza. Las zonas restauradas se registran en auditoría antes de que el
scheduler programe los nodos ausentes.

`test_docker_manager.py` verifica redes internas por zona y preservación de una
colisión ajena; `test_reconciliation.py` cubre pérdida total tras una transición
activa y confirma que un error de deploy no se relanza. Pasaron 69 pruebas
focales. `integration/node_recovery_smoke.py` pasó con Docker Engine 29.8.1:
eliminó un PLC, después ambos PLC y finalmente la red del escenario. El
scheduler recuperó la red, ambos PLC y el estado `running`, conservó el peer
durante la pérdida parcial, completó journal/auditoría y no publicó puertos del
host. No se hizo commit ni push. Docker y SQLite siguen sin una transacción
conjunta; una subred ocupada por un recurso ajeno necesita intervención. En la
misma revisión pasó la suite backend completa (437 pruebas), la compilación
estricta MkDocs y `git diff --check`.

### RF-40 · tendencias numéricas del proceso (2026-10-08)

Se añadió `field_trend` como objetivo para propiedades físicas numéricas: el
motor retiene muestras nominales cada segundo, acotadas a 302 por objetivo, y
compara los extremos de una ventana de 2–300 s para una tendencia ascendente,
descendente o estable con delta configurable. Exige cobertura temporal, limita
los huecos de muestreo a 2,5 s y no interpola lecturas. El progreso se guarda en
`objective_tracking_json`; pause/resume desplaza las marcas temporales para
excluir la pausa. El editor guiado expone objetivo, propiedad, dirección, ventana
y delta. Las pruebas `test_exercises.py` cubren modelo/rangos, muestreo,
persistencia, las tres direcciones y cobertura; `test_frontend.py` verifica el
editor. Pasaron 29 pruebas de ejercicios y 49 de frontend (440 en el backend
completo). RF-40 sigue parcial: estas tendencias
son del modelo físico de Anvil, no telemetría externa en tiempo real. Aún faltan
secuencias temporales de condiciones de proceso, efectos de proceso derivados
de una lectura interceptada, MITM transparente y tráfico arbitrario; la
intercepción de respuestas Modbus FC03/FC04 por ruta explícita se describe en
RF-38.

### RF-40 · secuencias temporales de condiciones de proceso (2026-10-08)

Se añadió `field_sequence`: de 2 a 16 pasos seleccionan objeto, propiedad,
operador y valor BOOL o numérico; el motor evalúa un solo paso por muestra y exige
que el siguiente se observe en una muestra posterior. Un `max_gap_seconds`
opcional reinicia el avance al vencer. Los matches, valores observados y hora
se persisten junto al run; pause/resume desplaza las marcas. El editor guiado
permite elegir y quitar pasos, y configurarlos sobre varios objetos de campo.
`test_exercises.py` cubre orden, timeout, persistencia y pausa; `test_frontend.py`
verifica los controles. Pasan 31 pruebas de ejercicios y 49 de frontend; la
suite backend completa pasa 442 pruebas. Esta evaluación consulta el runtime de
campo de Anvil; no representa lógica PLC ni telemetría física en tiempo real.
Las condiciones temporales de fallo permanecen pendientes. La evaluación por
auditoría puede puntuar una coincidencia de intercepción Modbus FC03/FC04, pero
no sigue el efecto de esa lectura alterada sobre el proceso; MITM transparente
y tráfico arbitrario también permanecen pendientes.

### RNF-02/RF-19 · retardo configurable en rutas TCP (2026-10-08)

Las rutas S7, Modbus TCP y TCP genéricas aceptan `latency_ms` entre 0 y 10.000
(por defecto 0). El inspector permite editarlo y
`GET /api/scenarios/{id}/network-routes` devuelve el valor. El proxy demora cada
bloque TCP antes de reenviarlo en ambas direcciones; no es latencia por paquete,
no tiene precisión de tiempo real y se suma al retardo/jitter del servidor.
`test_api.py` cubre límites/tipos, persistencia, API y configuración del
contenedor; `test_frontend.py` verifica el control; `test_policy.py` rechaza
etiquetas de gateway inválidas. `integration/tcp_route_smoke.py` pasó en Docker
Engine 29.8.1 con imágenes temporales construidas desde este checkout: mantuvo
lecturas/escrituras S7/Modbus y aislamiento de zonas, y midió al menos 60 ms de
ida y vuelta con 40 ms configurados por sentido. CI ejecutará el mismo smoke con
las imágenes que ya construye; aún no hay resultado de GitHub para este cambio.
No se modificaron los contenedores de preview. La compilación estricta de MkDocs
también pasó.
### RF-32 · ingreso protocolario por loopback (2026-10-08)

Se corrigió el listener del relay para enlazar su interfaz del bridge Docker,
manteniendo por separado la IP privada de zona usada para salud y destino. La
publicación sigue siendo opt-in y el binding predeterminado es loopback; los
puertos directos en nodos PLC/Modbus se rechazan. `external_protocol_probe.py`
pasó en Docker Engine 29.8.1 con COTP y lectura/escritura Snap7, además de
lectura/escritura de coil PyModbus, desde el mismo host por `127.0.0.1` y puertos
efímeros. Al ejecutarlo detrás de una instancia temporal del código actual de
`DockerGate`, la primera reproducción reveló que la regla del relay comparaba
el ID de imagen fijado con la lista de tags autorizados. Se ajustó a validar la
referencia declarada por etiqueta, que ya está respaldada por la validación del
pin inmutable; se añadió regresión unitaria para esa combinación. Después,
manager, DockerGate y protocolo pasaron extremo a extremo. La instancia temporal
escuchó solo en `127.0.0.1`; el gateway Docker del preview no se reemplazó ni
reinició. El probe previo al arreglo fallaba desde Windows/WSL. En la repetición
del 2026-10-08, `external_bundle_smoke.py` verificó con Python estándar de
Windows el handshake COTP de S7 y lectura/escritura Modbus TCP de una coil en
ambos estados mediante el forwarding loopback de WSL. Esta prueba no realizó
lectura/escritura de DB S7 desde Windows; esas operaciones se verificaron desde
Linux con Snap7. Tampoco se probaron otra máquina, interfaz LAN o firewall
remoto. En la continuación se implementó el exportador Compose del
relay y un bridge uplink propio de proyecto (el bridge especial `bridge` no
aceptó aliases Compose). `external_bundle_smoke.py` pasó en Docker Engine con
lectura/escritura protocolaria S7 y Modbus, loopback, destinos privados y rechazo
de un peer no autorizado. El workflow CI incluye ese smoke, pero aún no hay una
ejecución publicada del workflow. RF-32 queda parcial por el alcance local y el
acceso remoto aún no verificado.

### RF-38 · objetivos de auditoría filtrables (2026-10-08)

Los objetivos de tipo `audit_event` aceptan hasta ocho condiciones escalares
exactas sobre una allowlist de detalles (`node_id`, `address`, `source`,
`route_id`, `object_id`, etc.). Las condiciones se aplican tanto a presencia
como a ausencia y parada inmediata; eventos del mismo tipo sobre otro punto no
se confunden con el objetivo. El editor guiado valida JSON y la API valida de
nuevo la estructura. `test_exercises.py` pasó 33 pruebas, incluidos el filtro
de coincidencia/no coincidencia y `fail_fast` filtrado; `test_event_hub.py` y
`test_srs_traceability.py` completaron 39 pruebas en conjunto. El smoke de
navegador `exercise_builder_ui.cjs` pasó en Edge sobre backend y SQLite
temporales: generó la escritura, guardó un objetivo auditado por dispositivo y
dirección y mostró el ejercicio superado. Esta evaluación utiliza auditoría
semántica de Anvil. La lectura Modbus FC03/FC04 puede manipularse mediante la
intercepción inline acotada documentada en RF-38; captura/interceptación
transparente, otras funciones y reescritura de solicitudes siguen pendientes.

La misma ejecución de navegador descubrió que el snapshot WebSocket podía incluir
`datetime` de métricas Docker no serializable. Se corrigió la codificación del
payload y se añadió `test_snapshot_encodes_docker_metric_timestamps_as_json`.
La verificación conjunta de ejercicios, eventos, trazabilidad y frontend pasó
89 pruebas.
El backend temporal, su SQLite y el contenedor del smoke se limpiaron; no se
modificaron los previews 8003, 8005, 8008 ni 8009. No se hizo commit ni push.

### RF-40 · contexto de escrituras API rechazadas (2026-10-09)

Los eventos `api.request_rejected` de escrituras HMI, SCADA y consolas S7/Modbus
incluyen, si la petición llegó a la validación de permisos, el cliente, su
`source_node_id`, el `target_node_id` y la dirección. Las consolas registran el
dispositivo como origen y destino. El valor enviado nunca se añade al rechazo.
Así un objetivo `audit_event` puede comprobar que se denegó un punto concreto y
`fail_fast` puede terminar un ejercicio por una coincidencia filtrada. La prueba
dirigida
`test_firewall_blocks_hmi_and_direct_console_reads_and_writes_when_port_is_not_allowed`
pasó y verifica HMI/S7; `test_firewall_rejection_audits_modbus_console_target_and_address`
verifica además la consola Modbus. Ambas comprueban el destino/dirección,
respuesta 403 y ausencia del valor en el evento. Esta evidencia es de
autorización/firewall en la API de Anvil; no prueba
identidad ni bloqueo de un cliente conectado directamente al servidor S7 o
Modbus. No incluye aún detección de escrituras protocolarias como “no
autorizadas” según una identidad de cliente: la auditoría del protocolo conserva
origen de red y operación, no una identidad autenticada.

### RF-40 · objetivos sobre fallos del proceso (2026-10-09)

`field_value` permite observar `fault` como BOOL y exigir que permanezca
activado durante `duration_seconds`; al liberar la perturbación antes del
umbral, el scheduler reinicia la duración. `field_sequence` acepta `fault` para
comprobar activación y recuperación en muestras distintas. El editor muestra
la propiedad como «Fallo activo» en válvulas, bombas, motores, variadores y
sensores analógicos/digitales. Esta propiedad refleja el fallo inyectado al
runtime, no una detección autónoma del PLC ni un diagnóstico de hardware.
`test_timed_fault_objective_requires_continuous_fault_and_sequences_fault_states`
comprueba validación, reinicio del temporizador, duración sostenida y secuencia;
pasaron 38 pruebas de ejercicios y 50 de frontend. El 2026-10-09
`integration/exercise_smoke.py` pasó con Docker real: inyectó y liberó un fallo
de bomba y el objetivo de secuencia observó `[true, false]` mientras el resto
del circuito PLC/Modbus/campo completó con score 100. El muestreo sigue siendo
software nominal y puede demorarse por carga del host; no equivale a seguridad
funcional ni a una señal de diagnóstico de un PLC físico.


### RF-40 · detección de pares fuera de allowlist (2026-10-09)

Se añadió el objetivo `protocol_write_policy` al editor y al esquema de ejercicios.
Vigila un PLC S7 o servidor Modbus TCP, compara la IP peer observada en trazas
nativas de escritura contra una lista exacta por ejercicio y genera el evento
durable `security.protocol_write_policy_violation`, sin registrar el valor
escrito. El ciclo del ejercicio procesa trazas nuevas de forma idempotente y
realiza una recogida final antes de puntuar. `test_protocol_write_policy_detects_only_non_allowlisted_writes_and_is_idempotent`,
la validación de IP duplicadas/malformadas y destino de protocolo, y
`integration/exercise_smoke.py` prueban el detector; el smoke usa clientes
Snap7/PyModbus reales en contenedores y espera detecciones S7 y Modbus. La IP es
solo una observación de red; en rutas interzona puede ser la del gateway. Esta
función detecta para evaluación, no rechaza la petición ni autentica al cliente.
No se hicieron commit, push ni despliegues de producto.

### RNF-10 · límite de sesiones del relay de ingreso (2026-10-09)

El relay protocolario de acceso externo ahora limita el servicio a 64 sesiones
simultáneas mediante semáforo acotado. Cuando se alcanza el límite, cierra la
conexión entrante sin crear un hilo; el `finally` libera el cupo al terminar
cualquier sesión. `plc/tests/test_ingress_proxy.py` cubre rechazo al llenar el
pool, liberación posterior y el valor configurado. Esto reduce el riesgo de
consumo ilimitado de hilos en una publicación optativa. El relay no registra
cada bloque de datos; Docker rota sus logs con el límite fijo de 10 MB × 3 en
el manager y en los bundles Compose exportados. Docker Gate rechaza otra
política de logs para ese rol. Pruebas de manager, gateway y exportación Compose
comprueban la configuración. Estas cuotas acotan hilos y logs, pero no
proporcionan defensa volumétrica ni sustituyen al firewall del host. El acceso
remoto desde otra máquina sigue sin validarse.

### RNF-03/04 · preflight de benchmark de gran escala (2026-10-09)

`integration/capacity_benchmark.py` ahora exige, para más de 30 nodos, opt-in
explícito y tres identidades del entorno aislado: versión de Docker, SHA-256 del
nombre del daemon e identidad exacta `instance_id` de `/api/health`. Si no puede
consultar Docker/API o no coinciden las identidades, aborta antes de enumerar
subredes o crear escenarios. El backend expone el campo opcional
`ANVIL_INSTANCE_ID`; sin configurar permanece el contrato previo
`{"status":"ok"}`. Las pruebas cubren rechazo por falta de opt-in/identidad,
daemon inaccesible y versión no coincidente. Pasaron las 512 pruebas de
`backend/tests` y el build estricto de MkDocs. Esto hace verificable el límite
de seguridad del benchmark, pero **no** mide capacidad superior a 30 nodos: el
daemon disponible comparte previews/servicios y no se lanzó carga grande.
RNF-03/RNF-04 siguen parciales hasta realizar esa medición en infraestructura
aislada y caracterizar carga de clientes/proceso.

### RF-27 / RF-41 · autorización del reinicio completo (2026-10-09)

La revisión de todas las rutas HTTP de escenario encontró que
`POST /api/scenarios/{scenario_id}/restart` no estaba incluido en la política
explícita de operaciones del middleware. Se añadió al grupo de ciclo de vida:
instructor y admin pueden reiniciar; designer y participant se deniegan por
defecto. Las pruebas de política comprueban los cuatro roles y la prueba de
inventario OpenAPI confirma que todas las rutas del escenario tienen al menos
un rol no-admin autorizado. Después del cambio pasaron 524 pruebas backend,
161 de runtime PLC, 35 del Docker Gate y la prueba `test_srs_traceability`.
El smoke RF-27 Docker/API había pasado previamente con contenedor PLC real,
cambio de `StartedAt`, evento durable de auditoría y limpieza del escenario.
El build estricto de MkDocs pasó tras instalar las dependencias en
`/tmp/anvil-docs-deps`, evitando escrituras en `.venv` sobre el sistema de
archivos compartido; no hubo errores ni avisos de enlaces rotos.

### RF-38 · intercepción de escritura de coils FC05/FC15 (2026-10-09/10)

La intercepción del relay admite FC15 para modificar coils seleccionadas en
peticiones de escritura múltiple. El modelo valida espacio `coil` y reemplazo
0/1; el parser comprueba cantidad, byte count, framing y eco, conserva coils
vecinas y padding, y el Docker Gate solo acepta reglas válidas. El editor muestra
coil y estado booleano; el colector valida y persiste metadatos sin valores. Las
pruebas focales (132 parser/API/scheduler/auditoría/frontend y 35 del Docker
Gate) pasaron. `integration/modbus_interception_smoke.py`, con la imagen
`anvil/plc-s7:rf38-fc15-local` construida desde este checkout, pasó en Docker
Engine real: coil apagada solicitada, coil encendida observada en el servidor,
auditoría durable, aislamiento interzona y cero puertos publicados. La prueba de
navegador `exercise_builder_ui.cjs` pasó el 2026-10-10 en Edge, configurando y
concluyendo un ejercicio con FC05/FC15 y objetivos aprobados; el smoke Docker
verifica FC05 end-to-end. FC23 se incorporó en el avance posterior del 2026-10-09; MITM S7 y otras
técnicas del SRS siguen fuera de esta implementación, por lo que RF-38 permanece
parcial.

### RF-38 · reescritura Modbus FC22 Mask Write Register (2026-10-09)

El relay de rutas permite ahora que una regla FC22 fuerce un UINT16: reescribe
AND mask a `0x0000` y OR mask al valor elegido, conserva Transaction ID, Unit ID
y dirección, y solo registra una coincidencia si la respuesta echo devuelve la
misma dirección y máscaras. El modelo de ejercicios, runtime, colector de
metadatos, Docker Gate y editor incluyen FC22. MITM transparente sigue
fuera del alcance; FC23 se cubre en el avance siguiente.

Pasaron 174 pruebas de parser, API/scheduler, auditoría, frontend, Docker Gate y
trazabilidad SRS. `integration/modbus_interception_smoke.py` pasó en Docker real:
forzó el registro a 42330 (`0xA55A`), verificó el eco `0000a55a`, la lectura
posterior, auditoría durable, aislamiento directo entre zonas y cero puertos
publicados. `integration/exercise_builder_ui.cjs` pasó en Edge con backend y
SQLite efímeros: configuró, guardó y ejecutó un ejercicio con la regla FC22,
verificó objetivos aprobados y eliminó el escenario temporal.

### RF-38 · intercepción de FC23 Read/Write Multiple Registers (2026-10-09)

La regla FC23 apunta a un holding register existente. El parser valida ambas
secciones de la petición (read start/quantity y write start/quantity), byte count,
longitud, límites de cantidad y rangos de 16 bits. Conserva el request completo,
por lo que el servidor recibe y almacena sus valores de escritura. El correlator
retiene el rango de lectura por Transaction ID, comprueba Unit ID y función en la
respuesta, sustituye solo los registros del rango leído que coinciden con reglas
y registra metadatos de dirección `response` sin valores. La UI explica que el
segmento de escritura pasa intacto.

Verificación: 26 pruebas de parser/correlator, 150 pruebas de API/scheduler,
auditoría, editor y Docker Gate, más `test_srs_traceability`, todas pasaron.
El smoke Docker `integration/modbus_interception_smoke.py` verificó petición y
respuesta FC23 reales, escritura `0x5678` preservada en el servidor y respuesta
leída sustituida por `0xC0DE`, evidencia durable, aislamiento interzona y cero
puertos publicados. El test de navegador `integration/exercise_builder_ui.cjs`
configuró y guardó una regla FC23, ejecutó la cronología, observó objetivos
aprobados y limpió el escenario efímero. RF-38 sigue parcial por otros incidentes
no implementados y porque no existe MITM transparente.

### RF-38 · lectura de coils y discrete inputs FC01/FC02 (2026-10-13)

El modelo de ejercicio, la validación contra puntos declarados, el editor, el
parser MBAP y el Docker Gate aceptan FC01/FC02 con reemplazo booleano. La
petición se reenvía sin cambios; la respuesta modifica solo el bit indicado,
conservando bits vecinos y padding. El smoke Docker confirmó [1,0,1] antes,
durante y después para una coil y una discrete input; comprobó las dos
evidencias durables, el estado original del servidor, el bloqueo interzona y
la ausencia de puertos publicados. Pasaron 162 pruebas focales. No hay
intercepción S7 ni redirección transparente de tráfico arbitrario; RF-38
permanece parcial.

### CA-05 / RF-29 · repetibilidad del estado de campo (2026-10-16)

`integration/docker_network_smoke.py` incluye un depósito independiente:
lee su estado inicial por API, aplica demanda y confirma que el volumen cambia;
después de detener y redesplegar, comprueba que volumen, demanda y fuga vuelven
a los valores iniciales. La comparación de Docker conserva la configuración
estable y excluye el token de acuse de auditoría, que se genera de nuevo en
cada contenedor. El smoke reintenta durante un máximo de 20 segundos únicamente
los `409` de lease causados por reconciliación concurrente.

En la revisión del 2026-10-26, el smoke pasó en Docker Engine 29.8.1 con API
temporal en `127.0.0.1:18006`, SQLite nueva y las imágenes S7, Modbus, campo y
SCADA construidas desde este checkout. Además de la comparación previa, captura
y compara exactamente todos los objetos y campos de estado del runtime de
campo entre los dos despliegues. Comprobó DNS, aislamiento, lecturas/escrituras
S7 y Modbus, y restauración de las imágenes de proceso. La API, SQLite,
escenario y contenedores se retiraron; los previews existentes no se tocaron.
Esto demuestra repetibilidad en el mismo daemon con las imágenes identificadas,
pero no equivalencia entre hosts o arquitecturas ni rutas externas al daemon.

En la revisión del 2026-10-19, el smoke dejó de fijar `172.30.242.0/24`:
elige una subred `/24` libre dentro de `172.16.0.0/12` tras comparar con las
subredes que ya conoce el daemon Docker. La selección evitó las 16 subredes
presentes en este daemon. El ciclo completo volvió a pasar en `127.0.0.1:18004`
con backend, gateway, S7, Modbus, runtime de campo y SCADA construidos desde el
checkout y un volumen SQLite efímero. Validó DNS, aislamiento, lecturas/escrituras
S7 y Modbus, y restauración de proceso e imagen de despliegue después de
redesplegar. El Compose, volumen, escenario e imágenes temporales se retiraron;
los previews 8003, 8005 y 8008–8012 siguieron respondiendo HTTP 200.


### RF-38 · verificación Docker de FC23 `phase: write` (2026-10-16)

`integration/modbus_interception_smoke.py` pasó con `anvil/plc-s7:rf38-fc23-write-20261016`, construida desde este checkout, en Docker Engine 29.8.1. Un cliente Modbus TCP sin modificar observó la reescritura de respuesta FC23 de lectura mientras el registro escrito permanecía intacto (`0x5678`); una segunda regla `phase: write` cambió la petición antes del servidor y confirmó `0xBEEF` en la lectura posterior. El smoke también volvió a pasar FC01/02/03/05/06/15/16/22, verificó evidencia durable, bloqueo directo interzona y ausencia de puertos publicados. Los contenedores/redes temporales se retiraron.

### RF-38 · indisponibilidad programada de una ruta (2026-10-19)

`integration/exercise_smoke.py` pasó con Docker Engine 29.8.1 y las imágenes
S7, Modbus, campo y SCADA construidas desde este checkout. El ejercicio programó
la interrupción de una ruta S7 interzona y comprobó mediante sonda protocolaria
`unreachable` durante el corte y `reachable` después de la restauración; también
validó la secuencia durable de eventos y terminó con score 100. El smoke ejecuta
un escenario propio con DockerManager directo y SQLite temporal, no a través del
gateway del servicio, y elimina sus contenedores/red al finalizar. Las imágenes
temporales se retiraron. Esto verifica indisponibilidad acotada del servicio,
no flooding, agotamiento de recursos ni un ataque MITM.

### RF-38 · revalidación de intercepción Modbus (2026-10-26)

`integration/modbus_interception_smoke.py` pasó en Docker Engine 29.8.1 con
`anvil/plc-s7:srs-rf38-recheck-20261026`, construida desde el Dockerfile del
checkout. Un cliente TCP/Modbus estándar confirmó lectura de respuesta
reescrita (FC03), escrituras sustituidas en el servidor (FC05/06/15/16/22 y
FC23), sustitución temporal de bits FC01/02 y restauración al retirar reglas.
El relay dejó evidencia durable con `rule_id`/ejercicio/evento, el acceso
directo entre zonas quedó bloqueado y no se publicaron puertos del host. Los
contenedores, redes y volumen creados por el smoke se limpiaron. Esto vuelve a
verificar el proxy acotado en el árbol actual; no demuestra MITM transparente,
interceptación S7 ni tráfico arbitrario.

### RF-20 · criterio de estabilidad para retornos de proceso (2026-10-16)

La propagación de grafos cíclicos compara flujos y entradas consecutivas con
tolerancia absoluta/relativa `1e-9`; se detiene al estabilizarse o tras
`número de conexiones + 1` pasadas. Los ciclos acotados que no se estabilizan
quedan marcados como no convergidos en el snapshot/API y la interfaz muestra
una advertencia que identifica el último estado como no convergido.
`test_runtime_detects_process_cycles_and_uses_compatibility_propagation` pasó
para el retorno tanque→válvula→tanque y
`test_unstable_process_cycle_stops_at_pass_limit_without_claiming_convergence`
para un caso inestable. La suite completa volvió a pasar en el checkout el
2026-10-16: backend 539/539, PLC 201/201 y Docker Gate 37/37; la prueba de trazabilidad pasó 2/2.

La propagación iterativa no debe inventar presión motriz. En una ruta simple de
salida de depósito que termina en un receptor, el runtime limita el caudal por la
diferencia de presión hidrostática menos las pérdidas del recorrido; si la ruta
retorna al mismo depósito al mismo nivel, el caudal es cero. Lo verifican
`test_runtime_detects_process_cycles_and_uses_compatibility_propagation` y
`test_gravity_tank_path_requires_head_difference_to_fill_receiver`, que también
contrasta el caudal con una pérdida nominal independiente. El smoke Docker
`integration/field_parallel_darcy_smoke.py` verifica en el runtime aislado el
caudal gravitatorio entre dos depósitos y caudal cero en el retorno al mismo
depósito. No se ha añadido resolución de presión para ciclos de red generales.

`field_valve_balance_smoke.py` también pasó en Docker Engine 29.8.1 con
recirculación estable, diagnóstico snapshot `iterative/converged`, balance de válvula cerrada/proporcional/paralela, atasco de una rama cerrada y recuperación, e
inyección/restauración de fuga. Para evitar depender de una descarga, la imagen
temporal usó `anvil/field:demo-20261009-current` como base y copió encima el
`field_server.py` actual; se ejecutó sin red ni puertos publicados. Esto valida
el runtime actualizado en contenedor, pero no vuelve a validar la resolución
de la imagen base fijada del Dockerfile. El contenedor temporal se eliminó; la imagen local `anvil/field:rf23-valve-fault` se conservó para repetir la prueba. Los servicios de preview no se modificaron.

### RF-22 · ciclo de proceso y sincronización acotada multi-PLC (actualizado 2026-10-19)

El bridge envía `output_scan_sequence`, `bridge_request_sequence` y un UUID de
sesión por proceso. El runtime v2 avanza con un periodo configurable por
escenario (`field_runtime.cycle_ms`, 10–5000 ms; 100 ms por defecto). Cada tick
de producción espera hasta `field_runtime.synchronization_timeout_ms` (1–5000 ms;
50 ms por defecto) a un scan nuevo de cada dispositivo con enlaces de campo. La
espera libera el lock para que los bridges completen `/exchange`. Si vence el
plazo, la física avanza con el último conjunto PLC completo y conserva los frames
parciales sin aplicar ninguno; al estar todos listos, aplica el grupo junto, en
orden estable, y confirma `acknowledged_output_scan_sequence` con
`acknowledged_generation`. Un tiempo de espera largo puede causar slots de ciclo
omitidos. Frames obsoletos, request repetida, valores contradictorios en el mismo
scan y sesiones retiradas reciben HTTP 409; duplicados idénticos son idempotentes.
Un UUID nuevo reinicia contadores y retira hasta las últimas 32 sesiones. La
calidad de enlace usa `field_runtime.bridge_timeout_ms` (100–60000 ms; 2 s por
defecto); al perder un PLC se mantiene el último conjunto completo, pasa a stale
y recupera good al volver el intercambio.

`test_bounded_barrier_holds_partial_generation_and_then_applies_all_plcs`,
`test_http_exchange_can_complete_a_barrier_without_waiting_for_process_lock`,
`test_barrier_drops_buffered_scans_that_exceed_the_link_timeout` y
`test_synchronization_timeout_is_validated` cubren el comportamiento de la barrera.
`test_process_cycle_snapshot_counts_overruns_and_work_duration` comprueba el
recuento de slots omitidos y la duración observada con reloj controlado. Al corte
local del 2026-10-19 pasaron backend + Docker Gate 587/587 (234 subtests) y PLC
213/213 (98 subtests). La imagen `anvil/field:rf22-audit-20261019` se construyó
desde `plc/Dockerfile.field` y el checkout actual. `integration/field_multiplc_sync_smoke.py`
pasó en Docker Engine 29.8.1: una bomba y una válvula controladas por PLC distintos
se confirmaron en una misma generación y llenaron el depósito; luego la pérdida de
frames mantuvo la calidad stale y nuevos scans sincronizados recuperaron enlaces
good. Se ejecutó con `cycle_ms=40`, barrera de 20 ms y timeout de enlace 250 ms,
dentro de un contenedor `network_mode=none` sin puertos publicados. El workflow CI
local ejecuta este smoke.

`integration/field_cycle_load_smoke.py` midió 3000 sensores constantes durante
5 s en un contenedor con límite 500 mCPU: 448 ticks, 49 overruns, 52 slots
omitidos y máximo de 27,304 ms para el objetivo de 10 ms. La observación anterior
del 2026-10-16 fue 421 ticks, 41 overruns, 79 slots y 52,846 ms máximos. El
workflow local configura la medición sin umbral dependiente del hardware; aún no
se publicó ni ejecutó remotamente. Ambas observaciones son de un host, no una
capacidad garantizada; faltan medidas cruzadas y escenarios con PLC conectados.

Actualización 2026-10-23: cada tick ejecutado integra la física con un paso
lógico fijo de `cycle_ms`, aunque la espera de la barrera o el trabajo del host
consuman más tiempo de pared. Sensores periódicos y retardos de actuadores usan
ese mismo reloj lógico; el snapshot expone `process_cycle.simulated_time_seconds`.
`test_process_physics_uses_fixed_logical_time_despite_wall_clock_jitter` compara
tanques y sensores periódicos bajo duraciones de pared distintas y confirma el
mismo estado por tick. Si un slot vence, se omite y no se simula tiempo extra.
RF-22 sigue parcial: la barrera no demuestra que los scans reales representen el
mismo instante físico, ni ofrece tiempo real estricto; la secuencia/tick de
frames que logra entrar depende de la planificación del SO y de la red. Dada la
misma secuencia de frames completos, controles y configuración, la integración
física ahora es reproducible por pasos.

### RF-20/21 · límite compartido después de un colector (2026-10-16)

La capacidad de la salida común de un `flow_mixer` ahora limita el caudal de
una misma bomba/variador antes de que se distribuya por ramas paralelas que
convergen en ese colector. Esto mantiene iguales el caudal total de origen, la
suma de entradas del colector, el caudal de la tubería común y la entrada del
depósito. `test_process_splitter_reroutes_capacity_limited_flow_and_mixer_conserves_it`
verifica una topología distribuidor→dos ramas→colector→tubería limitada, además
de la bifurcación directa. La integración Docker
`field_valve_balance_smoke.py` verifica el mismo escenario con una restricción
compartida de pérdida nominal 400 kPa a 40 L/min, que deja 20 L/min ante una
bomba de 50 L/min y 100 kPa de cabeza. El smoke Docker pasó
el 2026-10-16 con `anvil/field:rf20-merge-capacity`, construido desde el
`Dockerfile.field` actual y ejecutado sin red ni puertos publicados. En la ampliación del 2026-10-16, el smoke también añade dos bombas
independientes de 50 L/min que confluyen en el colector: cada una entrega
10 L/min, el colector y la salida común transportan 20 L/min, y el depósito
recibe esos mismos 20 L/min. El reparto usa la menor cabeza declarada y es
proporcional al caudal disponible; no resuelve la presión de equilibrio ni
sustituye un solver nodal. Esta ampliación pasó el 2026-10-16 con la imagen
`anvil/field:rf20-multi-source-capacity`, construida desde el checkout y
ejecutada en Docker sin red ni puertos publicados.

### RF-20/21 · presión común para bombas cuadráticas en paralelo (2026-10-19)

Se añadió un punto de operación compartido acotado para varias bombas con curva
cuadrática que convergen en un colector por rutas simples de tubería, válvula o
reactor, y una única ruta simple posterior hacia un depósito. El solver busca la
presión del colector que satisface simultáneamente las curvas de rama y la
pérdida cuadrática común más la presión hidrostática del depósito receptor.
`test_different_quadratic_pumps_equalize_pressure_at_a_shared_mixer` y
`test_shared_quadratic_pump_solver_includes_receiver_static_pressure` usan bombas con cabezas, capacidades y pérdidas distintas; verifica sus caudales
individuales, presión común en el colector, contrapresión de un tanque lleno al
50 % y conservación hasta el depósito. `field_valve_balance_smoke.py` pasó en
Docker aislado, sin red ni puertos publicados, con esta misma configuración.
El cálculo en serie resta la presión estática del depósito antes de resolver
la curva o limitar el caudal por presión. Las pruebas
`test_quadratic_pump_series_flow_accounts_for_receiver_static_pressure` y
`test_constant_head_pump_and_vfd_respect_receiver_static_pressure`, junto con el
smoke Docker, comprueban puntos de operación con un tanque al 50 %. Las topologías
con VFD, ramificadas, cíclicas, múltiples salidas o solo bombas de cabeza
constante mantienen el asignador anterior. No sustituye un solver nodal general.

### RF-20/21 · bombas de cabeza constante y cuadrática en paralelo (2026-10-19)

El solver de presión común admite ahora dos o más bombas en ramas simples hacia
el mismo colector y un único depósito, siempre que al menos una use curva
cuadrática; las demás pueden usar `constant_head`. Para cada rama calcula el
caudal compatible con la presión del colector, la resistencia de tubería y el
límite nominal; busca el equilibrio con pérdida común y presión estática del
receptor. `test_quadratic_and_constant_head_pumps_share_a_parallel_header`
comprueba los flujos individuales, presión de ambas ramas/colector y
conservación hasta el depósito. `field_valve_balance_smoke.py` pasó el
2026-10-19 en `anvil/field:rf20-mixed-pumps-20261019`, runtime Docker aislado
sin red ni puertos publicados, con esa topología. La prueba verifica el
resultado del snapshot frente a la intersección calculada. No abarca VFD en el
colector mixto, una rama que se sature con una presión incompatible, varias
salidas ni redes ramificadas/cíclicas; estas siguen usando el asignador
compatible o requieren un solver nodal general.

### RF-20/21 · contrapresión estática en ramas paralelas (2026-10-19)

El dimensionamiento de ramas desde una bomba/VFD resta la presión estática del
tanque terminal antes de calcular capacidad por resistencia cuadrática. Si la
presión del receptor supera la cabeza disponible, esa rama recibe caudal cero;
las demás conservan el caudal que admite el modelo.
`test_parallel_pump_branch_with_unreachable_tank_head_gets_no_flow` y
`field_valve_balance_smoke.py` verifican ramas directas con dos tanques a
niveles distintos, incluida una rama bloqueada por 490 kPa de contrapresión
frente a una fuente de 100 kPa. Además,
`test_quadratic_pump_splitter_reroutes_away_from_unreachable_receiver` prueba
una bomba cuadrática conectada a un distribuidor: todo el caudal se redirige a
la rama alcanzable y la rama con contrapresión queda a cero. El reparto viable
usa capacidades proporcionales; esto no resuelve presiones nodales ni
transitorios.

### RF-21 · curva cuadrática configurable de bomba (2026-10-16)

El modo opcional `quadratic` usa `max_head_kpa` como cabeza de cierre y
`flow_max` como caudal de cabeza cero, y busca la intersección con las pérdidas
cuadráticas de la red configurada. El modo `constant_head` sigue siendo el valor
predeterminado para conservar el comportamiento de escenarios existentes. La
configuración se valida en `PumpField`, se edita desde el inspector y se aplica
en el runtime tanto a un camino en serie como a la limitación compartida tras
un colector de varias bombas. Los unit tests comprueban la intersección de una
bomba y tubería en serie, conservación y bombas cuadráticas con una salida
común; el smoke Docker verifica caudal, presión y caudal recibido por depósito.
Esto no introduce curvas de fabricante, selección de velocidad, eficiencia,
NPSH ni un solver nodal general.

### RNF-07 · creación segura de contenedores y montajes (2026-10-19)

Se ampliaron los diagnósticos para nombres de contenedor ya ocupados y montajes
bind/volumen inválidos. El mensaje conserva el detalle del daemon, explica qué
comprobar y exige revisar etiquetas/propietario antes de actuar; recomienda
conservar recursos externos y reconciliar solo recursos Anvil del mismo
escenario. `test_common_docker_deployment_errors_include_actionable_guidance`
ejercita respuestas sintéticas para esos casos. No se indujeron conflictos reales
ni se eliminaron recursos Docker.

### RNF-07 · diagnóstico de errores frecuentes de Docker (2026-10-16)

`_docker_error_message` ahora explica cómo investigar errores de autenticación
del registry, etiqueta inexistente, arquitectura sin imagen compatible y falta
de espacio, preservando el detalle original de Docker. La guía de espacio pide
comprobar almacenamiento y revisar recursos antes de eliminar nada. Pasaron el
conjunto completo `backend.tests.test_docker_manager` (64/64), la prueba de
trazabilidad SRS (1/1) y `git diff --check`. No se indujeron fallos reales de
registry, arquitectura o disco; esas rutas se validan con excepciones sintéticas.


### RF-21 · reactor CSTR ideal (2026-10-16)

Se añadió `reactor` con volumen efectivo, concentración inicial y de alimentación
(mg/L) y constante de reacción de primer orden (1/min). El runtime resuelve
exactamente el paso de concentración para un CSTR ideal, isotermo y de una sola
especie, conserva el caudal a través del reactor y permite conectar su
concentración a un sensor analógico de proceso. El editor permite configurar
sus parámetros y el sinóptico HMI reconoce su tipo sin atribuirle lecturas
propias que no hayan llegado por PLC/Modbus. Los tests comprueban los límites
del modelo, las conexiones y la ecuación; el smoke Docker valida la cadena
bomba → reactor → depósito y el sensor. RF-21 sigue parcial: no hay geometría,
transferencia térmica, balances multiespecie, cinética general, solver nodal
hidráulico ni editor de ecuaciones.


### RF-20 · temperatura concentrada del depósito (2026-10-16)

Se incorporó temperatura al modelo de depósito: configuración de temperatura
inicial, alimentación y ambiente, además de un coeficiente de pérdida térmica
de primer orden. El runtime integra exactamente por paso la mezcla de entrada
y el intercambio lineal con el ambiente; un depósito vacío toma la temperatura
de alimentación cuando empieza a llenarse. La magnitud se expone como puerto
físico `temperature` en °C y se lee mediante un sensor analógico `process`,
conectable después a PLC S7 o Modbus. No se simulan gradientes, conducción,
cambios de fase ni transferencia distribuida. Los tests cubren validación de unidades y
parámetros, la ecuación con reloj controlado, la lectura del sensor y el smoke
Docker integrado en la topología RF-21. RF-20 sigue parcial por solver de red
general, geometría, transitorios y modelos térmicos distribuidos.

### RF-20 · calentador on/off y respuesta térmica del depósito (2026-10-16)

Se añadió el actuador de campo `heater`, con potencia `max_power_kw`, retardo
opcional y mando BOOL. Su puerto de proceso `heat` (kW) se conecta a
`tank.heat_input` y también puede leerse como REAL de salida hacia PLC/Modbus;
la temperatura °C se observa desde `tank.temperature` con un sensor de proceso.
El runtime aplica el aporte de potencia mientras el calentador
está activo y sin fallo, usando calor específico de agua y mezcla perfecta; no
acumula energía con el depósito vacío. La regresión
`test_plc_commanded_heater_adds_configured_power_to_tank_temperature` verifica
una orden recibida del PLC, la subida de temperatura, su lectura y el corte por
fallo. `field_valve_balance_smoke.py` integra esta ruta en Docker. Se trata de
un calentador ideal; eficiencia, inercia, protecciones y gradientes térmicos
siguen fuera del modelo.


### RF-20/22 · histéresis PLC sobre temperatura del proceso (2026-10-16)

La regresión `plc.tests.test_server_cycle.ServerCycleTests.test_closed_loop_plc_logic_controls_field_heater_from_temperature_feedback` compone el ciclo S7 (`run_simulation` y `ControlLogic` ON/OFF), los enlaces de señal y `FieldEngine` con un reloj compartido. Con una temperatura baja, el PLC energiza el calentador; la potencia eleva la temperatura del depósito y el bloque lo desenergiza al superar la consigna más histéresis. El sensor devuelve la temperatura calculada al scan siguiente. La prueba de reloj determinista pasó junto con las seis pruebas preexistentes de `test_server_cycle.py` dentro de `anvil/plc-s7:rf38-fc23-write-local`, montando el checkout en solo lectura y usando red Docker aislada. La prueba compone los dos runtimes en proceso para controlar el orden temporal; no demuestra por sí sola la comunicación HTTP entre contenedores. Ese transporte y el despliegue PLC→campo cuentan con verificaciones separadas.

### RF-39 · liberar sesiones de terminal bajo carga (2026-10-19)

La limpieza de la sesión Docker ya no espera espacio en el executor asyncio
predeterminado, que comparte workers con lecturas/escrituras bloqueantes del
terminal. La ruta de cierre usa un executor dedicado con hasta 16 workers, el
mismo máximo de leases de terminal por worker. La regresión
`test_terminal_cleanup_does_not_wait_for_the_default_async_executor` ocupa el
pool común y verifica que se libera el `exec`; la prueba WebSocket existente
comprueba el cierre y la auditoría agregada. Pasaron `backend/tests/test_auth.py`
(29 pruebas) y toda la suite backend (581 pruebas, 216 subtests; cuatro avisos de
deprecación Starlette). Esto mejora la liberación local bajo saturación; no
coordina cuotas entre réplicas con bases de datos distintas.

### RF-35 · detectar reinicio o regresión de cola de auditoría (2026-10-19)

Cada SQLite de auditoría protocolaria conserva un ID de generación aleatorio en
su volumen y lo devuelve junto al cursor. El backend persiste generación y último
cursor observado. Si cambia la generación, registra `protocol.audit_queue_reinitialized`,
señala que pudo haber eventos pendientes perdidos y recoge los IDs de la nueva
cola desde cero; si el cursor retrocede sin cambiar la generación, registra
`protocol.audit_queue_cursor_regressed` y evita reimportar IDs que ya confirmó.
`test_queue_generation_change_is_audited_and_starts_a_fresh_id_namespace`,
`test_legacy_backend_cursor_below_first_generation_is_reset_and_audited`,
`test_same_generation_cursor_regression_is_reported_once_without_replaying_ids`,
las pruebas de persistencia/recreación de `ProtocolAuditQueue` y la migración
aditiva del cursor verifican estos caminos. El 2026-10-19 el smoke Docker
`integration/protocol_audit_queue_smoke.py` pasó en Docker Engine 29.8.1 con una
imagen Modbus construida desde este checkout: escribió coil y holding register
por PyModbus, recreó el contenedor conservando la cola, ejecutó el colector real
contra SQLite temporal y comprobó la auditoría y el acuse durable. Después
sustituyó el volumen, produjo dos nuevos eventos cuyos IDs empezaban de nuevo en
1 y verificó que el colector guardaba ambos junto con un único evento de
reinicialización. El 2026-10-19 se amplió la misma verificación a S7 con Snap7:
una escritura DB sobrevivió la recreación, se recogió y confirmó en backend, y
tras sustituir el volumen un nuevo ID bajo se guardó junto a un único evento de
reinicialización. El workflow CI ejecuta ambos smokes con sus imágenes S7 y
Modbus. Pasaron localmente 168 tests relacionados de backend/PLC y 21 subtests.
El evento permite detectar reemplazo o retroceso observado, pero no recupera
datos de un volumen perdido ni detecta a un atacante que altere conjuntamente la
cola y su identidad; sigue faltando un ancla externa.

### 2026-10-19 · Autorización de extremos de rutas entre zonas

El Docker Gate ahora exige que las IP de origen y destino de cada gateway de
ruta estén asignadas a contenedores Anvil activos cuyos labels coinciden con
los IDs de escenario, zona y nodo declarados en la ruta. La prueba de política
mantiene una ruta Modbus con cola durable de auditoría habilitada y rechaza
nodo falsificado e IPs libres dentro de ambas subredes. `tcp_route_smoke.py`
pasó con el Gate temporal construido desde este checkout: probes S7, Modbus,
HTTP de campo y TCP genérico; lecturas/escrituras HMI; acceso directo entre
zonas rechazado; el TCP genérico solo acepta el HMI declarado y acusa 40 ms de
latencia en cada sentido. El despliegue/creación pasó por Gate; el harness usó
un daemon Docker local para las sondas `exec`, que la política del Gate deniega
en dispositivos. `docker_proxy/tests` pasa 37/37 y la trazabilidad 3/3. Los
smokes usan imágenes temporales construidas desde el checkout y limpian el
escenario; no se tocaron los previews. VLAN, STP y routing L3 general siguen
fuera de alcance.

### RF-35/36 · contabilizar pérdidas del histórico SCADA (2026-10-19)

El backend guarda por escenario/SCADA el contador bruto del runtime, el total
acumulado entre reinicios y cuántas regresiones del contador observó. Un aumento
emite `scada.history_samples_dropped` con el delta y el total; una regresión
emite `scada.history_drop_counter_reset` sin atribuir una causa no observada.
`collect_scada_history_once` actualiza ese estado desde la cola durable, y las
lecturas snapshot también lo reconcilian. El endpoint de historial devuelve el
contador persistido aunque el SCADA no esté ejecutándose, y el panel muestra el
aviso en la vista histórica además del modo en vivo. Al borrar el escenario se
elimina el estado auxiliar; los eventos quedan en la auditoría archivada.
`test_scada_history_drop_counter_persists_totals_and_audits_increments_and_resets`,
`test_historian_acknowledges_durable_buffer_only_after_sqlite_persist`,
`test_stopped_scada_history_endpoint_keeps_drop_counter_visible` y
`test_crud_does_not_expose_offsets` cubren incrementos, idempotencia tras fallo
de acuse, reinicio, consulta sin runtime y limpieza al borrar. Pasaron las 21
pruebas de `test_scada.py`, el test CRUD API, el test frontend SCADA, las 3
pruebas de trazabilidad y `git diff --check`. Esta mejora conserva evidencia y
la hace visible; no recupera los valores descartados ni adquiere durante la
parada del SCADA o del dispositivo fuente.

### RF-36 · aplicar retención histórica con el escenario detenido (2026-10-19)

El recolector aplica `history_retention_days` también a escenarios detenidos:
borra solo las muestras vencidas del SCADA configurado, conserva las de otros
SCADA y no crea un cliente Docker cuando solo hay limpiezas pendientes.
`test_historian_enforces_retention_for_stopped_scenario_without_docker` lo
verifica sin runtime. Pasaron `test_scada.py` (22 pruebas) y las 3 pruebas de
trazabilidad, además de `py_compile` y `git diff --check`. El límite temporal
solo se aplica cuando está configurado y el recolector ejecuta un ciclo; no
recupera muestras descartadas ni añade adquisición durante una parada.

### RF-15/16 · identidad Modbus FC43/14 (2026-10-19)

El runtime configura en PyModbus una identidad estática que devuelve fabricante
Anvil, código `ANVIL-MODBUS`, revisión `1.0` y el nombre del simulador por
Read Device Identification (MEI 14). La respuesta se sirve por TCP y por las
tramas RTU existentes; declara el simulador y no intenta hacerse pasar por un
fabricante de PLC. `integration/modbus_protocol_test.py` confirmó la respuesta
con un cliente TCP PyModbus en el proceso servidor separado, y
`integration/modbus_rtu_smoke.py` la consultó desde un contenedor cliente
separado sobre el túnel raw RTU. El smoke RTU además pasó lecturas/escrituras,
HMI, SCADA y auditoría sin publicar puertos del host. Pasaron los 14 unitarios
de `test_srs_traceability.py` y `test_modbus_server.py`, `py_compile` y
`git diff --check`. RF-15 sigue parcial: este avance añade identificación y no
amplía otros códigos Modbus, servicios S7 ni fidelidad eléctrica RS-485.

### RF-17 · perfiles de comportamiento en Modbus RTU (2026-10-19)

Retardo fijo, jitter determinista/uniforme/normal con semilla y fallos
probabilísticos se aplican ahora por solicitud en RTU además de TCP. La
excepción `device_failure` devuelve código 4. El modo `disconnect` omite la
respuesta RTU y provoca timeout de esa transacción, sin cerrar el pseudo-puerto
serie ni su túnel raw; se comprobó una respuesta válida posterior por la misma
conexión. Backend y runtime aceptan la misma configuración, y el inspector
conserva los perfiles al cambiar transporte y etiqueta la acción como timeout
en RTU. `test_modbus.py`, `test_modbus_schema.py`, `test_modbus_server.py` y
`test_modbus_behavior_fault_controls_are_exposed` verifican modelos y UI.
`integration/modbus_rtu_smoke.py` desplegó en Docker una excepción retrasada
(74 ms observados con 30 ms fijos y hasta 15 ms de jitter) y la secuencia
reproducible timeout/recuperación, además de su cobertura TCP/RTU, HMI, SCADA y
auditoría. Pasaron 34 pruebas unitarias focales, el smoke Docker RTU,
`py_compile` y `git diff --check`. Esto modela retardos a nivel de respuesta,
no tiempos eléctricos de caracteres, colisiones o un bus RS-485 real.

### RF-16 · perfiles S7 para consultas de identidad (2026-10-19)

El inspector, el modelo de escenario y el runtime permiten elegir
`s7-315-2-pn-dp` o `anvil-s7-simulator`. El primero mantiene por compatibilidad
los SZL que publica Snap7 3.2.0, incluidos `CPU 315-2 PN/DP`, el código de
pedido de plantilla y `Original Siemens Equipment`; esos datos no son un
serial ni una identidad física verificada. El perfil Anvil devuelve el nombre
`Anvil S7 Simulator`, código `ANVIL-S7-SIM`, versión 1.0.0, copyright
`Anvil sim; not Siemens` y un serial sintético estable y distinto derivado del
`node_id`. La integración `external_protocol_probe.py` consultó ambos perfiles
con Snap7, verificó `get_cpu_info`, `get_cpu_state`, `get_order_code`,
`get_cp_info`, `get_protection` y DB read/write desde loopback a través del
ingress. En ambos, el PLC informó estado RUN y PDU máximo 480; las respuestas
fueron coherentes con el perfil seleccionado. Pasaron 8 pruebas focales de
modelo, serial SZL y UI, `py_compile`, `git diff --check` y las dos ejecuciones
Docker del probe. La compatibilidad con herramienta Siemens real, otros
servicios S7, firmware y comportamiento físico sigue sin verificar; el perfil
Snap7 continúa identificable por sus cadenas de plantilla.

### RF-37 · firma Ed25519 offline de bundles de evidencia (2026-10-19)

Se añadió `integration/sign_evidence_bundle.py`: `keygen` crea una clave Ed25519
PKCS#8 cifrada por frase de paso y una clave pública PEM sin sobrescribir
archivos; en POSIX crea la privada con permisos 0600. `sign` verifica primero
el inventario del ZIP y escribe un sidecar JSON Ed25519 sobre el SHA-256 del
manifiesto, solicitando la frase de paso de manera interactiva. `verify` vuelve
a comprobar inventario y firma contra una clave pública confiable recibida por
separado; no acepta como confianza la clave que pudiera incluir un sidecar. La
firma es externa al ZIP y no cambia el endpoint de exportación ni instala claves
en Anvil. `test_evidence_signing` pasó 6/6: firma y verificación,
clave equivocada, discrepancia de manifiesto, manipulación de un archivo ZIP,
clave cifrada, protección contra sobrescritura y JSON duplicado/malformado.
`test_evidence_bundle_cli` (5), `test_srs_traceability` (3), `py_compile` y
`git diff --check` pasaron. La dependencia `cryptography` está acotada a
`integration/requirements.lock`, fuera de las imágenes runtime. RF-37
sigue parcial: no hay vault, rotación/revocación, firma automática del endpoint
ni política de custodia institucional; la confianza y distribución de la clave
pública son responsabilidad externa.


### RF-20/21 · bomba cuadrática y VFD en colector compartido (2026-10-19)

El solver de cabecera común admite ahora una ruta de bomba con curva cuadrática
y otra con variador de velocidad, si ambas confluyen en el mismo colector y
continúan por una ruta simple hasta el depósito. El punto de operación considera
la cabeza cuadrática de la bomba, la cabeza disponible del VFD (presión nominal
por velocidad al cuadrado), resistencias de rama distintas, pérdida de salida y
presión estática del receptor.

`test_quadratic_pump_and_variable_speed_drive_share_a_common_header` verifica
el balance mediante solución independiente de referencia.
`integration/field_valve_balance_smoke.py` incluye el mismo caso al 70 % de
velocidad y valida caudales, igualdad de presión en colector y ramas, caída de
presión de salida, contrapresión del depósito y suma de caudal en la entrada.
El 2026-10-19 pasó en `anvil/field:local-rf20-vfd-mixed-head`, construida
desde `plc/Dockerfile.field`; el smoke ejecuta su contenedor con red
deshabilitada y sin puertos publicados y lo elimina al terminar.

La cobertura no convierte el runtime en un solver nodal general. La combinación
solo se aplica a una topología común reconocida y simple; lazos, varias uniones
encadenadas y redes arbitrarias siguen usando propagación/asignación compatible
y no calculan un campo global de presiones ni transitorios. RF-20 y RF-21
permanecen parciales.


### RF-20/21 · presión acoplada entre colectores en serie (2026-10-19)

El runtime detecta cadenas acíclicas de colectores unidos por una ruta simple de
componentes en serie y calcula conjuntamente los puntos de operación de sus
fuentes. Cada etapa admite el caudal que llega de la etapa anterior y una o más
rutas locales de bomba/VFD, con curvas de cabeza constante o cuadráticas, y un
camino simple desde la última cabecera hasta un tanque receptor. La caída
del tramo intermedio se calcula con el caudal acumulado, por lo que modifica la
presión disponible para las fuentes de las etapas siguientes. Si una rama local alcanza su límite de caudal, mantiene el balance de presión
común y contabiliza la cabeza excedente como pérdida adicional en el elemento
limitante. Si se alcanza la capacidad del camino común final al receptor, el
solver limita conjuntamente las fuentes y contabiliza la cabeza residual en el
elemento limitante de esa ruta.

`test_quadratic_sources_share_pressure_across_serial_collectors` compara tres
caudales de bomba, ambas presiones de colector y la caída intermedia con una
solución independiente por bisección. La misma prueba limita una rama a
24 L/min y verifica que su extremo queda a la presión común mientras la pérdida
observada incluye la cabeza residual del elemento limitante. También limita la
salida común a 50 L/min y comprueba los caudales de las tres bombas, la presión
de ambos colectores y la caída observada en la salida. La nueva prueba
`test_saturated_interstage_pipe_decouples_collector_pressures` fija el tramo
intermedio en 40 L/min y verifica de forma independiente las dos presiones de
colector, los tres caudales, la suma de flujo y la caída real de 21 kPa frente a
10 kPa nominales; también activa simultáneamente el límite terminal de 45 L/min.
La regresión sitúa el nivel del tanque receptor a media altura (9,80665 kPa) y
comprueba que la presión estática se descuenta antes de calcular la pérdida
terminal residual; ambos límites y la conservación de caudal permanecen activos.
`test_two_saturated_interstage_pipes_conserve_flow_across_three_collectors`
invierte el orden de los enlaces y compara el snapshot completo. En una
segunda variante reduce la capacidad aguas abajo a 40 L/min frente a 60 L/min
aguas arriba: el caudal queda en 40 L/min en ambos tramos, la capacidad mayor
no se impone como restricción activa y se comprueban presión y conservación a
través de la cabecera intermedia. Otra variante cambia la bomba cuadrática de
la etapa intermedia por una bomba de cabeza constante con el mismo punto de
operación de 20 L/min; conserva presiones, límites y caudales de toda la cadena.
Una variante adicional sustituye esa bomba por un VFD al 100 % y comprueba el
mismo punto de operación y balance.
El smoke
amplía la topología a cuatro bombas, tres colectores y dos tramos
intermedios simultáneamente limitados a 40 y 60 L/min, comprobando sus caídas
residuales de 11 y 10 kPa y sensores con lecturas de 50 y 30 kPa aguas abajo. La regresión
`test_quadratic_and_constant_head_pumps_share_a_parallel_header` cubre el mismo
contrato mixto en un colector simple. La prueba
`test_constant_head_pumps_share_a_pressure_coupled_header` comprueba además un
colector alimentado por dos bombas de cabeza constante: 25 L/min por rama,
50 L/min total y 10 kPa de presión común, incluido el exceso de cabeza de la
rama limitada. También inyecta y restaura un fallo de bomba; la otra fuente
recalcula el caudal equilibrado y el tanque recibe exactamente el caudal
reportado por el colector. `field_valve_balance_smoke.py` ejecutó la cadena de colectores
en `anvil/field:local-rf20-interstage-active`, construida desde el
Dockerfile actual; pasó aislada con `network_mode=none`, sin puertos publicados.

RF-20/21 siguen parciales. No es un solver nodal general: las redes con lazos,
distribuidores dentro de la cadena y colectores con varias salidas quedan fuera
del solver de presión acoplada. Las pruebas descritas verifican restricciones
activas en rutas simples entre colectores; tampoco se modelan geometría,
transitorios o curvas de fabricante.

### RF-20/21 · fuentes de tanque en un colector compartido (2026-10-19)

`test_parallel_tank_sources_share_header_pressure_and_conserve_flow` combina
dos depósitos con alturas estáticas distintas y salidas conectadas por tuberías
simples a un colector, una restricción común y un depósito receptor. Calcula el
punto de presión compartido por bisección independiente a partir de la cabeza
hidrostática, la resistencia cuadrática de cada rama y la pérdida común. La
prueba comprueba el caudal de salida de cada depósito, la presión común, la suma
en el colector y la entrada al receptor. Tras un minuto verifica que los dos
depósitos de origen pierden su caudal integrado y que el receptor recibe la
suma. Este caso acotado no cubre varios depósitos que aporten como fuentes a
distintas cabeceras de una cadena, flujo inverso ni válvulas de retención.

### RF-20/21 · depósito como fuente local en una cadena de colectores (2026-10-19)

`test_tank_source_joins_pressure_coupled_mixer_chain_and_conserves_volume`
comprueba dos bombas que alimentan la primera cabecera y un depósito que aporta
por una rama a la segunda. Un cálculo independiente por bisección comprueba las
presiones de ambas cabeceras, los caudales de las bombas y del depósito, la suma
que llega al receptor y el cambio de volumen tras un minuto. El runtime incorpora
la altura estática y el límite `outlet_flow_lpm` del depósito a la cadena; conserva
el cálculo hidrostático del nivel del depósito, en vez de reescribirlo como una
presión de bomba. Al agotar el depósito, el test comprueba que se detiene su
caudal y que las bombas recalculan el flujo considerando la contrapresión que
acumuló el receptor. El alcance sigue limitado a cadenas acíclicas con ramas simples;
no se cubren flujos inversos, válvulas de retención ni una red nodal general.
`integration/field_tank_chain_smoke.py` reconstruye la imagen del runtime y consulta
`/capabilities` y `/snapshot` por HTTP desde dentro del contenedor. El smoke pasó
con `network_mode=none`, sin publicar puertos, y comprueba las relaciones de
caudal entre las dos bombas, el depósito fuente, ambas cabeceras y el receptor.
Se ejecuta con `python integration/field_tank_chain_smoke.py` y el paquete
`docker==7.2.0` instalado.

### RF-20/21 · resistencia Darcy por caudal actual (2026-10-26)

`loss_model: darcy_weisbach` ahora evalúa la pérdida en cada caudal candidato,
con densidad/viscosidad del agua constantes, `64/Re` en régimen laminar, Haaland
en turbulento y una interpolación continua entre Reynolds 2300–4000. Las pérdidas
se combinan con elementos cuadráticos nominales y se invierten mediante
bisección dentro de la capacidad disponible; el cambio cubre recorridos simples,
ramas y rutas de presión acopladas por colectores. El modelo nominal conserva su
comportamiento previo y sigue siendo el predeterminado. No se incluyen
accesorios, cambios de sección, elevación geométrica, transitorios ni curvas de
fabricante.

`test_darcy_friction_factor_tracks_flow_through_laminar_and_turbulent_ranges`
compara puntos laminares/turbulentos y continuidad de las transiciones contra un
cálculo independiente. `test_darcy_weisbach_pipe_geometry_limits_flow_and_reports_pressure_loss`
y `test_darcy_weisbach_series_resistance_and_capacity_limit` verifican caudal,
pérdida y tuberías en serie con referencia independiente. Pasaron las 255 pruebas
PLC antes del test de transición; el 2026-10-26 el smoke Docker
`integration/field_darcy_pipe_smoke.py` pasó con dos tubos en serie, `network_mode=none`,
sin puertos publicados: 74,260 L/min, 20 kPa y presión de salida cero. Se repitió
la suite PLC completa tras añadir el test de transición; resultado registrado en
`VALIDATION_LOCAL.md`.

### RF-20/21 · presión compartida en ramas Darcy (2026-10-26)

Las salidas paralelas de una bomba o VFD que recorran rutas simples con pérdida
hacia depósitos calculan ahora sus caudales a una presión común de rama. Antes,
el runtime repartía el caudal total proporcionalmente a la capacidad máxima de
cada rama; esa aproximación no conservaba una caída de presión común cuando las
pérdidas eran Darcy–Weisbach. La regresión
`test_darcy_weisbach_parallel_branches_balance_at_shared_pressure` combina dos
diámetros/longitudes Darcy distintos y verifica que ambas ramas tengan flujo y
la misma presión total cuando los depósitos parten de la misma cota. El smoke
Docker `integration/field_parallel_darcy_smoke.py` construye una imagen desde
este checkout, ejecuta el runtime con `network_mode=none` y comprueba conservación
del caudal y el balance presión de rama + presión estática del depósito mientras
los tanques ya acumulan volúmenes distintos; el workflow local de CI lo ejecuta
contra la imagen `anvil/field:ci`. También pasan las regresiones previas de
reparto nominal y de depósito con contrapresión que no se puede vencer. El
soporte se limita a rutas simples hacia depósitos; no implica un solver nodal
general ni resuelve todavía las bifurcaciones con topologías más complejas.


### RF-20 · inventario de depósito y rebose (2026-10-23)

El balance del tanque ya no descarta volumen cuando la entrada supera la
capacidad. El snapshot conserva el volumen derramado acumulado (`overflow_liters`)
y la tasa media del último paso (`overflow_lpm`), mostrados también en la vista
de campo. Las salidas de proceso, fuga y demanda quedan limitadas por el
inventario disponible durante el paso lógico para evitar que una sola integración
extraiga más volumen del existente. Las tasas efectivas de fuga y demanda quedan
reflejadas en el estado del tanque.

`test_tank_overflow_is_accounted_and_conserves_volume` comprueba el balance
`volumen final + rebose acumulado = volumen inicial + entrada acumulada`;
`test_tank_outflow_and_configured_sinks_cannot_exceed_available_volume` comprueba
que la extracción y los consumos configurados no exceden el inventario de un
paso. Esta aproximación consume la reserva de fuga/demanda antes de resolver la
red del tick; no distribuye dinámicamente caudal entrante y saliente dentro del
mismo paso y no modela salpicaduras, evaporación ni retorno del rebose.

### RF-13/RF-35 · no confirmar lotes de histórico SCADA inválidos (2026-10-26)

El colector SCADA ya confirma el cursor después de persistir el lote en SQLite,
pero el persistidor tolerante podía omitir una muestra o punto malformado y aun
así permitir el ACK, descartándolo del buffer runtime. El colector durable ahora
valida estrictamente el lote completo antes de insertarlo; si detecta entradas
inválidas, no confirma el cursor, registra la transición de lectura fallida sin
valores de proceso y reintenta en el siguiente ciclo. La cola mantiene su límite
de capacidad y bytes y reporta descartes si se llena. `test_historian_does_not_acknowledge_a_batch_with_invalid_samples` verifica rechazo,
ausencia de ACK y recuperación al recibir un lote válido. `test_scada.py` pasó
23/23 antes del refuerzo final del caso corrupto. La regresión ahora repite el
rechazo y comprueba que solo haya una transición `protocol.read_failed`, seguida
de `protocol.read_good`, sin valores en la auditoría. `test_scada.py` pasó 23/23
y la matriz SRS 3/3. Esta protección evita el descarte silencioso, pero una entrada corrupta
puede permanecer pendiente hasta que se corrija o la cola acotada la retire por
presión de capacidad; no existe aún una cola de cuarentena/intervención manual.

### RF-13/RF-35 · pérdidas acumuladas de SCADA ante reinicio del contador (2026-10-26)

`test_history_drop_accounting_survives_runtime_store_recreation` usa la cola
SQLite real para verificar que un contenedor recreado con el mismo volumen
conserva el contador; si se reconstruye la base runtime y el contador vuelve a
cero, el backend conserva el total previamente observado, audita el reset y
suma los nuevos descartes solo una vez. El total refleja descartes reportados
por la cola, no muestras que pudieran perderse al borrar externamente todo el
volumen; Anvil no puede inferir esa cantidad tras perder el único registro que
la conocía.

### RNF-16 · rollback total de reserva ante fallo de auditoría (2026-10-26)

La reserva agregada de host cambia el escenario a `deploying` y cancela
intenciones de destrucción de nodo dentro de la misma transacción que el
presupuesto y la auditoría. Ahora cualquier excepción antes del commit revierte
explícitamente toda la operación. `test_unexpected_audit_failure_rolls_back_reservation_and_destroy_tombstone`
inyecta un fallo al escribir auditoría, reutiliza y confirma la misma sesión, y
comprueba que el escenario siga `stopped` y la intención `destroy` siga
`completed`. La prueba está en `test_host_resource_budget.py`; esta protección
cubre SQLite local, pero no resuelve la falta de transacción distribuida entre
SQLite y Docker durante el despliegue posterior.

### RF-11/20/21 · pérdida cuadrática configurable en colectores (2026-10-26)

`flow_mixer` admite `pressure_drop_kpa` a `reference_flow_lpm` (por defecto
100 L/min), con pérdida proporcional al cuadrado del caudal combinado. El valor
predeterminado cero conserva la configuración de escenarios existentes. En el
solver de fuentes compartidas, la presión requerida a la entrada del colector
se acopla al caudal total antes de calcular el caudal de las fuentes; las
cadenas de colectores usan la misma relación en cada nodo. El snapshot publica
la presión de salida y `pressure_drop_kpa`, y el inspector permite ajustar ambos
parámetros. Una fuente individual con un camino simple a través del colector
ahora también resuelve el equilibrio del camino en serie. `test_flow_mixer_loss_is_optional_bounded_and_legacy_compatible`,
`test_mixer_pressure_loss_reduces_shared_source_flow_and_is_observable`,
`test_mixer_compatibility_capacity_includes_collector_and_tail_losses`,
`test_single_pump_pressure_balance_includes_mixer_loss`,
`test_process_splitter_reroutes_capacity_limited_flow_and_mixer_conserves_it` y
`test_quadratic_sources_share_pressure_across_serial_collectors` cubren
validación, conservación, el límite compartido, una bomba distribuida en ramas
que convergen al colector y cadenas de colectores. El
cambio no convierte los caminos de propagación de compatibilidad en un solver nodal:
las topologías cubiertas por los solvers acoplados incorporan la resistencia
en el equilibrio; el asignador de compatibilidad ahora incorpora la pérdida al
limitar la capacidad de salida, pero no calcula un campo de presión nodal para
bifurcaciones generales, múltiples rutas y ciclos. La suite unitaria completa del backend (658) y la suite del runtime PLC (83)
pasaron; `node --check backend/static/field-editor.js` y `mkdocs build --strict`
también. `integration/field_mixer_loss_smoke.py` construyó una imagen de campo
fresca y la ejecutó en un contenedor aislado (`network_mode=none`, sin puertos
publicados); obtuvo 93.25020 L/min para dos fuentes en paralelo y 72.54745 L/min para una
fuente en serie; las caídas de colector fueron 69.56479 y 42.10506 kPa,
respectivamente, coherentes con el balance independiente de las resistencias
nominales. El smoke incluye también dos colectores en serie con pérdidas
activas: conserva 50 L/min hasta el depósito y verifica que la presión de la
tubería intermedia coincide con la presión de entrada del segundo colector,
incluida su pérdida cuadrática. La prueba unitaria
`test_quadratic_sources_share_pressure_across_serial_collectors` comprueba la
misma continuidad para la rama local del segundo colector. El script limpia
contenedor e imagen temporales al finalizar.


### RF-20/21 · cabeza estática por desnivel de tubería (2026-10-26)

`pipe.elevation_change_m` permite configurar la diferencia de altura de un tramo:
positivo si asciende, negativo si desciende, con cero por defecto para conservar
escenarios existentes. El solver suma la cabeza estática `ρ·g·Δz` a las pérdidas
de fricción al calcular el punto de operación de recorridos soportados; un tramo
ascendente reduce el caudal disponible y uno descendente puede aportar presión.
El snapshot del tubo informa el ΔP neto y la presión de salida.
`test_pipe_elevation_adds_or_recovers_static_head_in_pump_balance` compara subida
y bajada nominales y subida combinada con fricción Darcy frente a cálculos
analíticos independientes; las pruebas de modelos/UI validan rango, compatibilidad
por defecto, persistencia en exportación/clonado y configuración del inspector. El smoke
Docker `integration/field_darcy_pipe_smoke.py` pasó con una imagen recién
construida desde este checkout: mantuvo el caso Darcy existente en 74,260 L/min
y verificó la subida de 5 m en 79,887 L/min, `network_mode=none` y sin puertos
publicados. CI ejecuta el mismo smoke sobre su imagen de campo. No se modelan flujo inverso, cavitación ni geometría individual de accesorios; tampoco hay equilibrio nodal para topologías fuera de los solvers de presión ya soportados.

### RF-20/21 · pérdidas locales equivalentes en tuberías (2026-10-27)

`pipe.minor_loss_coefficient` permite configurar la suma equivalente de pérdidas
locales K del tramo, con valor cero por defecto. El runtime convierte K a una
resistencia cuadrática usando la velocidad calculada con el diámetro interior;
se suma a la pérdida nominal o Darcy tanto en el punto de operación como en el
ΔP observado. El inspector de tubería expone K y el diámetro, y el catálogo
explica su significado. `test_pipe_minor_loss_coefficient_limits_flow_and_reports_pressure_drop`
contrasta ambos modelos con la ecuación de energía y una referencia Darcy
independiente; las pruebas de modelo y API verifican rango, valor por defecto y
persistencia al exportar/clonar. `integration/field_darcy_pipe_smoke.py` pasó
con imagen recién construida, validando 52,734 L/min y 100 kPa para K=1000 en
un contenedor `network_mode=none` sin puertos publicados. Esto modela un K
agregado sobre el diámetro del tramo, no accesorios individuales ni su
geometría. RF-20/21 siguen parciales: solo se resuelve un circuito cerrado
simple con una bomba y un depósito; falta un solver nodal general para lazos y
ramificaciones. Tampoco hay flujo inverso, cavitación, transitorios ni
caracterización contra hardware.

### RF-20/21 · circuito cerrado simple con aspiración de bomba (2026-10-27)

La bomba incorpora una entrada física de succión en L/min. El runtime reconoce
el circuito dirigido depósito→recorrido de succión→bomba→recorrido de
descarga→depósito y resuelve por bisección el equilibrio entre la curva de
bomba, la diferencia de presión de los depósitos y la resistencia total de
ambos recorridos. Limita el caudal por la capacidad de la bomba, depósito,
tuberías y válvulas, propaga la presión a través de la succión y la descarga y
verifica la conservación en el inventario del depósito. La cobertura unitaria
test_single_pump_tank_recirculation_balances_suction_and_discharge_pressure
contrasta el punto de operación y la presión de retorno con ecuaciones
independientes; la validación del modelo confirma el puerto y el smoke Docker
field_darcy_pipe_smoke.py repite el circuito con la imagen recién construida,
aislada y sin puertos publicados. El solver solo admite recorridos simples con
un depósito y una bomba; no calcula NPSH/cavitación, redes con colectores o
distribuidores, varios depósitos ni lazos generales.

### RF-22 · mando PLC de circuito cerrado simple — 2026-10-27

Además del equilibrio hidráulico preconfigurado, una salida PLC vinculada a
`pump.command` puede iniciar y detener la bomba del circuito con succión. La
prueba `test_plc_command_starts_and_stops_closed_pump_recirculation` aplica
frames del bridge y comprueba que el flujo de retorno aparece y desaparece con
la orden. La quinta comprobación de `integration/field_darcy_pipe_smoke.py`
repite el recorrido mediante HTTP `/exchange` en Docker aislado: arranca a
98,773 L/min y vuelve a cero al retirar la orden, con caudal de tanque
conservado. `integration/field_smoke.py` integra además el circuito al escenario
desplegado: un cliente Snap7 cambia una entrada REAL del PLC; la regla ON/OFF
ejecutada por scan cambia DB1.DBX0.1 y el puente aplica esa salida a la bomba.
Snap7 lee el feedback BOOL y el caudal REAL del proceso. Nivel alto detiene el
circuito y nivel bajo lo arranca. El 2026-10-27 pasó completo en una instancia
backend temporal del checkout, con SQLite efímera e imágenes de protocolo
locales: Snap7 observó 98,77 L/min al arrancar y cero al parar; también pasó su
recorrido previo de Modbus, fallos, permisos y recuperación. El preview `8003`
no sirve como verificación de esta revisión: la
imagen `anvil-phase7-preview` devolvió 422 al crear objetos de proceso que el
checkout sí acepta; no llegó a crear el escenario. El smoke físico sigue limitado
a un depósito, una bomba y recorridos simples.

### RF-20/21 · reparto equilibrado a dos depósitos (2026-10-27)

`flow_splitter.split_mode` permite conservar el reparto porcentual anterior
(`ratio`, predeterminado) o elegir `pressure_balanced`. En la topología
soportada —ramales simples resistivos de una bomba que convergen en un colector,
seguidos de un distribuidor con dos rutas simples a depósitos— el runtime
resuelve conjuntamente la presión común y el caudal de cada receptor, incluida
su presión estática actual y los límites de caudal. El inspector ofrece ambos
modos. `test_pressure_balanced_splitter_fills_receivers_with_different_static_heads`
comprueba dos alturas, presiones terminales y conservación con cabeza constante
y curva cuadrática. La ampliación también admite dos fuentes compatibles que
alimentan las entradas del colector por separado:
`test_multiple_sources_feed_pressure_balanced_splitter_receivers` combina una
bomba cuadrática y otra de cabeza constante. El smoke
`integration/field_parallel_recombined_smoke.py` incluye el mismo caso en un
contenedor Docker `network_mode=none`, sin puertos publicados: el ramal limitado
transporta 30 L/min, el segundo 21,120 L/min y se conservan 51,120 L/min desde
la bomba con 138,241 kPa en el distribuidor. Con bomba cuadrática, las rutas
transportan 30 y 17,011 L/min, con 47,011 L/min totales y 106,905 kPa en el
distribuidor. No cubre rutas de
salida ramificadas, colectores adicionales, ciclos, flujo inverso ni solver
nodal general; RF-20/21 siguen parciales.

### RF-20/21 · ramales Darcy que se reúnen en un colector (2026-10-27)

El runtime añade un punto de operación acotado para una bomba de cabeza
constante o un VFD con varias ramas resistivas independientes que convergen
en el mismo colector y continúan por una ruta simple hacia un depósito. Una
búsqueda por bisección iguala la presión de salida de las ramas, considera la
pérdida del colector y de la ruta final, y conserva el caudal en la bomba, el
colector, la tubería común y el depósito. La prueba
`test_parallel_recombined_branches_balance_pressure_at_the_collector` usa dos
tuberías Darcy con geometrías diferentes y una restricción de salida; valida
caudales, presión común, pérdida del colector y conservación.
`test_quadratic_pump_parallel_recombined_branches_share_pressure` valida además
el acoplamiento de la curva de bomba cuadrática con el punto de presión común;
la primera prueba limita una rama a 5 L/min y verifica reparto restante y
presión común con la cabeza residual. La suite completa
del runtime de campo pasó 91 pruebas después del cambio.
`integration/field_parallel_recombined_smoke.py` pasó el 2026-10-27 contra una
imagen de campo construida desde el checkout, en contenedores `network_mode=none`
y sin puertos publicados. El caso de cabeza constante midió 5,584/43,067 L/min
en los ramales, caída común de 0,589 kPa y 48,651 L/min conservados hasta el
depósito. El caso de bomba cuadrática con la primera rama limitada a 5 L/min
midió 5/38,745 L/min, caída común de 0,489 kPa y 43,745 L/min conservados. Así,
la curva cuadrática y la rama saturada también tienen cobertura de integración
en Docker. Es un caso de red ramificada acíclica, no un solver nodal general:
quedan fuera varias cabeceras, ramales no reunidos, lazos y flujo inverso.

### RF-20/21 · varias fuentes y divisor de presión equilibrada (2026-10-27)

El caso acotado admite ahora dos fuentes independientes (bombas, VFD o
depósitos) en las dos entradas de un colector, seguido inmediatamente por un
`flow_splitter` con `split_mode: "pressure_balanced"` y dos rutas simples hasta
depósitos. El solver encuentra una presión común para las salidas del divisor,
incluye la curva cuadrática de una bomba y conserva el caudal total entre las
fuentes y ambos receptores. `test_multiple_sources_feed_pressure_balanced_splitter_receivers`
verifica la topología con una bomba cuadrática, una de cabeza constante y una
rama limitada a 30 L/min. El quinto caso de
`integration/field_parallel_recombined_smoke.py` pasó en Docker con red
deshabilitada y sin puertos publicados: 38,557 + 13,797 L/min de las bombas,
30 + 22,354 L/min a los depósitos y presión común de 148,976 kPa. La prueba de
runtime pasó dentro de la suite de 93 pruebas. Este soporte cubre esa topología
concreta; no implementa un solver nodal general ni extiende las redes a ramas
adicionales, ciclos o flujo inverso.

### RF-38 · persistir auditoría antes de liberar tráfico alterado (2026-10-27)

La verificación completa encontró que el relay enviaba una respuesta Modbus
reescrita antes de confirmar su evento en SQLite. El orden se invirtió: primero
se guarda el metadato sin valores y luego se reenvían los bytes. Si SQLite falla,
el relay cierra el flujo en vez de entregar una modificación sin evidencia.
`test_client_sees_rewritten_value_while_upstream_keeps_original` y
`test_rewrite_fails_closed_if_audit_event_cannot_be_persisted` cubren orden y
fallo cerrado. El test Docker `integration/modbus_interception_smoke.py` pasó
con una imagen PLC recién construida desde este checkout: verificó FC01/02/03,
FC05/06/15/16/22/23, evidencia durable, estado del servidor, aislamiento
interzona y cero puertos publicados.

### RF-20/21 · aspiración acoplada a ramas de descarga (2026-10-27)

El solver nodal ya incluye una tubería entre el depósito fuente y el puerto de
aspiración de la bomba cuando esta alimenta ramas paralelas. La presión de
aspiración, la cabeza de bomba, el caudal de entrada al depósito fuente y la suma
de caudales en ambos receptores provienen de una misma solución. El runtime
`test_nodal_network_couples_pump_suction_to_parallel_discharge_branches` y el
modo `suction-parallel` de `integration/field_parallel_recombined_smoke.py`
verifican el balance. El smoke Docker usa red deshabilitada y no publica puertos.
No calcula NPSH ni cavitación; otras topologías de aspiración, múltiples
succiones y límites unilaterales generales quedan pendientes.

### RF-20/21 · validar restricciones unilaterales de caudal (2026-10-27)

El solver nodal ahora activa un límite superior o inferior según el sentido del
residuo de presión y comprueba su complementariedad al converger; no acepta como
solución un flujo fuera de capacidad ni una restricción activa que empuje de
vuelta al intervalo. `test_active_flow_bounds_follow_the_pressure_residual_direction`
comprueba una bomba saturada, una tubería que sigue por debajo de su capacidad y
un límite mínimo frente a presión inversa. La suite PLC pasó 278 pruebas y el
smoke Docker `field_parallel_recombined_smoke.py` incluye además un ramal Darcy
limitado a 5 L/min. No cubre todavía una formulación general con muchas
restricciones activas acopladas ni transitorios hidráulicos.

### RF-20/21 · ciclo hidráulico con pérdidas Darcy (2026-10-27)

La regresión de recirculación construye un ciclo bomba→tubería Darcy→depósito→
tubería Darcy→aspiración de bomba. `test_nodal_solver_resolves_recirculating_process_without_pump_suction_port`
verifica el caudal de aspiración, los balances de entrada/salida del depósito y
la pérdida de cada tramo frente a una referencia Darcy independiente. El modo
`darcy-recirculation` de `integration/field_parallel_recombined_smoke.py` repite
el balance dentro de un contenedor aislado (`network_mode=none`, sin puertos
publicados). Esto cubre un ciclo con una bomba, un depósito y dos tramos; no es
un solver general para redes con muchos ciclos, fuentes o restricciones activas.

### RF-20/21 · límites superiores simultáneos en ramas paralelas (2026-10-27)

La regresión del solver acopla una bomba a tres tuberías Darcy con máximos de
5, 7 y 11 L/min. Comprueba que los tres límites se activan a la vez, que la
bomba entrega 23 L/min y que la presión común sostiene los residuos de presión
que mantienen activas las restricciones. `test_multiple_parallel_flow_limits_activate_together`
verifica el solver y `multiple-active-bounds` en
`integration/field_parallel_recombined_smoke.py` confirma el reparto en el
runtime real: 5/7/11 L/min, 23 L/min totales. El smoke de nueve topologías pasó
con Docker aislado (`network_mode=none`, sin puertos publicados). Esto cubre tres
máximos simultáneos en una estrella con pérdidas Darcy; no demuestra
combinaciones generales de límites superiores e inferiores en grafos arbitrarios
ni redes transitorias.

### RF-20/21 · varias bombas limitadas por la salida de un depósito (2026-10-27)

Cuando dos bombas aspiran del mismo puerto `tank.outlet`, el solver nodal
representa el límite `outlet_flow_lpm` como una restricción compartida y ajusta
los puntos de operación de ambas ramas. `test_shared_tank_outlet_limit_couples_multiple_pump_suctions`
y el modo `shared-tank-pump-suction` de
`integration/field_parallel_recombined_smoke.py` verifican dos bombas con
cabezas diferentes. El test comprueba la aplicación conjunta del límite de
90 L/min, reduce el caudal a 50 L/min al agotar el inventario durante un paso y
confirma caudal cero en el paso siguiente. El caso Docker verifica el punto de
operación de 100 L/min con reparto 45/55 L/min. El smoke completo pasó diez
topologías en contenedores aislados (`network_mode=none`, sin puertos publicados).
Esta ampliación cubre varios consumidores de un mismo puerto de salida; no
convierte las redes hidráulicas en un solver general.
