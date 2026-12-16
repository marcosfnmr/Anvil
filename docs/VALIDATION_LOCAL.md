# Validación local de Anvil — 1 de octubre de 2026

## Continuación hidráulica RF-20/21 — 2026-10-27

Se verificó el coeficiente agregado K en una bifurcación Darcy-Weisbach: el
ramal de 30 mm con K=20 y el ramal de 70 mm equilibran presión con caudales
distintos. La prueba unitaria compara las pérdidas de cada rama con una
referencia independiente. `integration/field_parallel_recombined_smoke.py`
pasó sus 11 topologías dentro de Docker con `network_mode=none` y sin puertos
publicados. Pasaron también las 96 pruebas de `plc/tests/test_field_runtime.py`.
El caso Darcy+K conecta también un sensor de proceso a la salida de cada rama y
comprueba que su valor coincide con la presión del estado hidráulico resuelto.
La imagen de esta repetición se construyó desde `plc/Dockerfile.field` con el
tag local `anvil/field:pressure-taps-darcy-20261027-local2`; no se publicó ni se
actualizó ningún servicio de demo. Esta comprobación cubre coeficiente
equivalente agregado, no accesorios individuales ni un solver nodal general.

La prueba `plc.tests.test_server_cycle.ServerCycleTests.test_darcy_pipe_pressure_sensor_drives_closed_loop_plc_control`
verifica también el lazo presión de tubería Darcy → sensor de proceso → binding
REAL S7 → lógica ON/OFF con histéresis → bomba. Pasó junto con las pruebas de
runtime de PLC; compone los dos runtimes en proceso y usa reloj determinista,
por lo que no representa una prueba Docker del transporte para esa topología.
La ampliación Docker de `integration/scada_control_smoke.py` pasó también el
2026-10-27 con imágenes actuales del checkout (`anvil/plc-s7`, `anvil/modbus-tcp`,
`anvil/scada` y `anvil/field`, todas con tag local único). El circuito Darcy+K
estaba en un runtime de campo separado del PLC S7: un cliente Snap7 en la red
interna observó presión inferior a 0,1 kPa y superior a 0,2 kPa, junto a
feedback de bomba activa y parada; la API confirmó calidad `good` del binding.
El smoke SCADA completo validó además las escrituras/lecturas S7 y Modbus, la
respuesta de válvulas y auditoría. La API usó TestClient con SQLite en memoria y
el `finally` detuvo/eliminó el escenario temporal; los previews no se tocaron.
Los cuatro tags de imagen temporal se retiraron tras la prueba.

## Duración automática de acciones de ejercicios — 2026-10-26

Los eventos `modbus_interception` aceptan `duration_seconds` de 1 a 86.400 en
una acción `set`. El scheduler limpia la regla al vencer el reloj activo del
ejercicio, deja correr el ejercicio hasta esa expiración, no consume tiempo en
pausa y limpia antes de rehidratar reglas después de reinicios del gateway. La
auditoría identifica la limpieza como `exercise-duration`; no se permite añadir
un `clear` cronológico a la misma activación temporizada. El editor permite
configurar la duración o seguir usando el evento `clear` explícito.

Las interrupciones `network_route` también admiten `duration_seconds` de 1 a
86.400 y se restauran con el reloj activo del ejercicio. Cancelar o fallar un
ejercicio restaura cualquier interrupción temporizada que siga activa. No se
admite un evento `restore` adicional para esa activación; hay pruebas de
vencimiento, restauración al cancelar y validación del conflicto.

La suite backend pasó **632 pruebas y 230 subtests**, con cuatro advertencias
de deprecación Starlette. Después de añadir la regresión de pausa, las pruebas
focales de duración/scheduler, editor y trazabilidad SRS pasaron. También pasó
`mkdocs build --strict`, `py_compile` y `git diff --check`.

`integration/modbus_interception_duration_smoke.py` pasó con Docker real y la
imagen gateway construida desde `plc/Dockerfile`. Una estación participante
leyó `123`, observó `65000` mientras la regla estaba activa, conservó el valor
alterado después de reiniciar y rehidratar el gateway, y volvió a leer `123`
cuando vencieron los cuatro segundos. El ejercicio terminó y registró la
limpieza automática. Esta prueba dedicada evita depender de la ruta S7 del smoke
mixto. En la misma ejecución, la ruta quedó `unreachable` durante el corte
temporizado y volvió a `reachable` al expirar (`route_outage_restored: true`).
El comando y prerrequisitos están en `EXERCISES.md`; las imágenes
temporales solo añadieron la etiqueta `anvil/plc-s7:rf38-duration-smoke-20261026`,
sin retaggear ni reemplazar imágenes existentes. Los previews activos
permanecieron levantados.

Al incorporar la expiración de rutas, la suite backend completa pasó **633
pruebas y 230 subtests**, con cuatro advertencias de deprecación Starlette.
También pasaron las suites focales de ejercicios **53 pruebas + 10 subtests** y
de interfaz **79 pruebas**, `py_compile`, `git diff --check` y `mkdocs build
--strict`.

## Revalidación del checkout y matriz SRS — 2026-10-26

Se repitieron las suites completas desde el checkout local, rama
`codex/anvil-functional-mvp`, HEAD `69e3a55`: backend **617/617**, runtime PLC
**252/252**, gateway Docker **39/39** y trazabilidad SRS **3/3**. `git diff
--check` terminó sin errores. La reconstrucción de la documentación con
`tools/build_docs.py` terminó correctamente e incluyó 79 referencias locales
de código/ejemplos. Las suites emitieron advertencias deprecadas de Starlette,
ResourceWarning de SQLite y logs esperados de escenarios de error inyectado; no
causaron fallos.

La aceptación CA-02 se repitió contra el código local: `modbus_protocol_test.py`
pasó con el servidor Modbus TCP actual y un cliente PyModbus estándar en un
proceso separado; `external_protocol_probe.py` pasó con runtimes S7/Modbus
construidos desde el checkout y clientes Snap7/PyModbus desde el host, sobre
loopback. Se comprobaron lectura/escritura DB S7 y coil Modbus. El probe detectó
que faltaba la imagen del relay de ingreso, por lo que se construyó también con
etiqueta temporal. El harness limpió escenario y contenedores; las tres
etiquetas de imagen temporales se eliminaron. Ningún preview se actualizó.

El checkout contenía 166 rutas modificadas o sin seguimiento según
`git status --short`; todas se preservaron. No se hicieron commit, push ni
despliegue. La prueba de integración Modbus RTU del 2026-10-23, documentada más
abajo, cubrió además la adquisición SCADA y el lazo coil/registro → bomba,
válvula proporcional y tanque. Esta revalidación local no demuestra que GitHub,
los previews o una VM ejecuten este árbol.

En la misma continuación, `integration/modbus_interception_smoke.py` pasó con
Docker Engine 29.8.1 y una imagen PLC recién construida desde `plc/Dockerfile`.
Verificó la intercepción Modbus TCP acotada para FC01/02/03/05/06/15/16/22/23,
auditoría durable, aislamiento directo entre zonas y cero puertos publicados.
El harness retiró sus contenedores, redes y volumen; la etiqueta de imagen
temporal creada para la prueba también se eliminó. No se actualizaron servicios
de demo ni imágenes preexistentes.

## Regresión RBAC y suites completas — 2026-10-09

La ruta de solo lectura `GET /api/scenarios/{scenario_id}/services` lista los
servicios declarados por adaptadores para el inspector de escenario. Se añadió
a la allowlist de lectura autenticada; la autorización de propiedad/membresía
del escenario sigue aplicándose por el middleware. Solo admin, instructor y
designer pueden obtener este inventario; participant no ve los puertos
publicados del host. Las operaciones de escritura conservan sus permisos
específicos. La primera ejecución de la suite
backend encontró que el endpoint no era alcanzable por ningún rol no admin. Tras
el ajuste, pasó `test_each_scenario_http_route_is_reachable_by_an_explicit_non_admin_role`
y se repitieron las suites completas: PLC, **121 tests**; backend, **461**;
Docker proxy, **29**. Las tres suites finalizaron correctamente. La suite
backend imprime advertencias deprecadas de Starlette y ResourceWarning de
conexiones SQLite de tests; no causaron fallos.

La documentación se reconstruyó con MkDocs Material 9.7.7 en un entorno
virtual temporal bajo `/tmp` porque la instalación dentro del checkout montado
desde Windows se quedaba en espera de E/S. `tools/build_docs.py` finalizó y el
preview local sirvió portada, capítulo PLC y mantenimiento con HTTP 200. El
preview ya existente en `localhost:8009` no se reinició.

## Preparación de Compose para socket Docker rootless — 2026-10-09

Se ajustó `docker-compose.demo.yml` para permitir escoger el socket Docker y el
UID:GID del gateway mediante `ANVIL_DOCKER_SOCKET` y
`ANVIL_DOCKER_API_USER`, igual que los Compose de desarrollo/preview. La prueba
`test_compose_rootless.py` comprueba las tres configuraciones y que el gateway
mantenga raíz de solo lectura, `cap_drop=ALL` y `no-new-privileges`. `docker
compose config` confirmó que el perfil demo está bien formado tanto con valores
predeterminados como con un socket/UID sustitutos. No se aplicó la configuración
al preview 8008, que sigue corriendo con su proyecto y daemon actuales. El host
continúa sin `newuidmap`/`newgidmap`; el runtime sobre daemon rootless no está
validado todavía.

## Permisos de descarga de evidencias — 2026-10-09

`backend.tests.test_auth.AuthenticationTests.test_evidence_bundle_download_is_limited_to_admin_and_scenario_instructor`
crea un escenario y membresías en SQLite temporal y solicita el endpoint real de
ZIP con cada sesión: admin e instructor reciben `200`, con ZIP y hash del
manifiesto; designer propietario y participant miembro reciben `403`. La prueba
usa el manager simulado para logs y no despliega contenedores ni genera una
captura PCAP. Junto al smoke browser de admin y las pruebas de contenido e
integridad, esto cubre permisos HTTP, descarga y empaquetado por capas; la matriz
de roles todavía no se ejecuta desde navegador ni CI.

## Alcance del último CI publicado — 2026-10-09

GitHub Actions registra un run exitoso para el commit publicado
[`12a51da`](https://github.com/marcosfnmr/Anvil/actions/runs/35992883214). La
API pública de Actions muestra que ese run ejecutó el workflow de ese commit:
compilación, suites PLC/backend, build de PLC/backend y smoke S7. No incluyó los
pasos de `docker_proxy`, Compose rootless, runtimes adicionales ni el navegador
que aparecen en el workflow modificado del checkout actual. Ese archivo y los
300 cambios locales aún no están en GitHub; por eso el resultado remoto no
valida el CI ampliado ni este estado de trabajo. La suite backend local actual
(463 pruebas) sí pasó, junto a PLC (121) y Docker proxy (29) en la revisión
local anterior.

## Escrituras S7 y Modbus desde estación participante — 2026-10-09

RF-38: `protocol_write` ejecuta clientes nativos desde el contenedor
`attacker-station` opt-in. `integration/exercise_smoke.py` creó una estación en
zona L2, PLC S7 y servidor Modbus en L1, con rutas TCP separadas a TCP/102 y
TCP/502. Docker Engine confirmó que ambos gateways eran alcanzables. La
cronología envió una escritura BOOL con Snap7 a `DB1.DBX0.0` y una escritura con
PyModbus a `coil:0`; el smoke leyó ambos valores de vuelta desde los servidores
y exigió eventos de auditoría filtrados por origen, destino, protocolo y ruta.
También pasaron interrupción/restauración de ruta, pausa/reanudación y fail-fast;
el ejercicio principal obtuvo score 100. El smoke retiró su escenario temporal,
no publicó puertos del host y no modificó previews. Las imágenes S7, SCADA y
campo existentes se usaron localmente; la imagen Modbus de la prueba se
construyó como `anvil/modbus-tcp:rf38-dual-protocol-local`.

Pasaron `37` pruebas focales de `test_protocol_attack` y `test_exercises`, además
de `py_compile` para el smoke. Las pruebas unitarias/API validan despacho
Snap7/PyModbus, estación opt-in, origen, destino y ruta; el smoke demuestra el
flujo real dentro de Docker. Esto prueba escrituras iniciadas por el participante,
no MITM: no intercepta ni altera paquetes de otro cliente. GitHub Actions no se
ejecutó para este cambio local.

La prueba `integration/exercise_builder_ui.cjs` pasó en Edge contra Uvicorn en
`127.0.0.1:18006`, una SQLite temporal privada y Docker Engine. Desde el editor
añadió una acción S7 gestionada, cambió un segundo evento a `protocol_write`,
seleccionó la estación opt-in, la coil `coil:0` y la ruta `participant-modbus`,
añadió objetivos de auditoría con filtros y ejecutó el ejercicio. La definición
se guardó con HTTP 201 y ambos objetivos de auditoría se superaron. El primer
intento encontró que cambiar el tipo conservaba `node_id` del evento anterior;
la API lo rechazó por campo extra. El editor ahora sustituye los campos del
evento al cambiar de tipo, y la repetición browser pasó. El escenario de la
prueba eliminó su propio despliegue; se detuvo Uvicorn y no se modificaron los
previews. Esta cobertura comprueba la configuración/flujo de UI; el smoke Docker
anterior comprueba la petición PyModbus nativa y su lectura de retorno.

## Repetición browser de descarga de evidencias — 2026-10-09

Se repitió `integration/evidence_bundle_ui.cjs` contra el checkout actual, con
Microsoft Edge mediante Playwright. Se construyó una imagen temporal del Docker
API gateway desde `docker_proxy/`; Uvicorn usó una SQLite en un directorio
temporal privado y se conectó al gateway por un puerto de loopback temporal. El
smoke inició sesión por bootstrap, creó un escenario con nodos en dos zonas y
verificó en navegador el filtro de pares de la misma zona, la no selección
implícita de captura activa y la descarga del ZIP real (HTTP 200, tipo ZIP,
nombre esperado, archivo no vacío y SHA-256 de manifiesto). El smoke eliminó el
escenario; el proceso terminó correctamente y retiró gateway, imagen, base
temporal y archivo de credenciales. No se desplegaron dispositivos ni se
reiniciaron previews. Esta ejecución valida Chromium-compatible UI mediante
Edge en el host Windows/WSL; no sustituye el paso Playwright Chromium de Ubuntu
en el workflow local, que aún no tiene resultado de Actions.

## Reconciliación automática de nodos ausentes — 2026-10-08

Cuando un escenario activo queda `partial` porque desapareció un contenedor,
el reconciliador periódico añade una operación durable `recreate` al journal.
En el ciclo siguiente se ejecuta bajo el lease del escenario usando el plan
runtime persistido; los fallos quedan reintentables. También se recuperan todos
los contenedores ausentes si la configuración sigue indicando un escenario activo.
No se reconstruyen redes Docker de zona perdidas; la operación queda visible y
reintentable hasta restaurar la red o redeplegar. Los escenarios guardados como
`stopped` no se inician automáticamente. Las pruebas
`backend.tests.test_reconciliation` cubren scheduling parcial y total, replay,
protección por lease y que un nodo activo no se recrea. `integration/node_recovery_smoke.py`
pasó en Docker Engine 29.8.1: eliminó primero uno de dos PLC y después ambos;
comprobó recuperación por scheduler, healthcheck, journal completado, auditoría,
preservación del peer durante la pérdida parcial y ausencia de puertos publicados.
También se corrigió la
serialización JSON del resultado del journal para convertir timestamps `datetime`;
el smoke había revelado que `json.dumps` fallaba después de ejecutar la operación.

Preview: `http://localhost:8003/`. Imagen backend: `anvil/backend:audited`.
PLCs S7: `anvil/plc-s7:s7-links`. Modbus: `anvil/modbus-tcp:ui-review`.

## Comprobaciones

- Backend: 63 pruebas unitarias.
- Runtime de dispositivos: 24 pruebas unitarias, en Python 3.11 con las
  dependencias S7 y Modbus de las imágenes locales.
- Interfaz en Brave: teclado, creación, guardado y reapertura, importación,
  HMI, orden/caudal de bomba S7, escritura Modbus, fallo parcial y móvil.
- Mapa: componentes y relaciones E/S/S7/HMI, posiciones guardadas, visibilidad,
  configuración, válvula y caudal reales, valores remotos y navegación con
  ratón, teclado y zoom sin modificar las posiciones de los dispositivos.
- S7 entre contenedores: valores BOOL/REAL, IP del receptor en las operaciones,
  rechazo de escrituras remotas, emisor detenido, conservación del último dato
  y recuperación automática.
- Docker: IPs configuradas, red del escenario, puertos del host sin publicar,
  estación de participante aislada por defecto y, al habilitarla, conectividad
  Snap7 desde la estación a su zona interna; clientes S7/Modbus reales. Modbus comprobó
  lectura/escritura de coils y holding registers y lectura de input registers.
- Arranque en Brave: listado y creación de escenarios, guardado/reapertura,
  ausencia de errores JavaScript, fallo de catálogo tolerado y módulos versionados.
- Auditoría automática de accesibilidad en escritorio y móvil. Esta comprobación
  automática no equivale a una certificación de accesibilidad.

## Correcciones durante la revisión

- El lienzo tenía un nombre accesible sobre un elemento sin rol adecuado. Se
  añadió el rol `region` y se publicó con una nueva versión de los módulos.
- Los selectores de dos pruebas de navegador coincidían también con las tarjetas
  del mapa. Se limitaron a `select[data-component-type]`.
- Una prueba del canal de eventos dependía de dormir 35 ms. Ahora espera al
  segundo sondeo mediante un evento y comprueba que existe un único watcher.
- La prueba de navegación permite seleccionar explícitamente el escenario de
  auditoría mediante `ANVIL_SCENARIO_ID`.

Los escenarios de prueba se crean y eliminan de forma independiente. La
configuración, disposición y estado inicial de los tres escenarios del usuario
se comparan antes y después de la revisión. No se realizan commits ni push.

## Comandos de pruebas

Desde la raíz del repositorio, con Docker y dependencias instaladas:

Los smokes que hablan con un backend con autenticación usan
`integration/platform_smoke.py`, que inicia sesión automáticamente. Exporta las
credenciales de un administrador desde el entorno; si la base de datos aún no
tiene cuentas, proporciona también el token inicial configurado en el backend.
La lectura interactiva evita guardar la contraseña en el repositorio o en el
historial del shell:

```bash
export ANVIL_TEST_EMAIL=admin@example.test
read -r -s -p 'Contraseña de Anvil: ' ANVIL_TEST_PASSWORD; echo
export ANVIL_TEST_PASSWORD
# Solo si la base aún no se ha inicializado:
read -r -s -p 'Token de bootstrap: ' ANVIL_BOOTSTRAP_TOKEN; echo
export ANVIL_BOOTSTRAP_TOKEN
```

Omite únicamente la lectura y exportación de `ANVIL_BOOTSTRAP_TOKEN` si el
backend ya tiene usuarios. Sigue proporcionando `ANVIL_TEST_EMAIL` y
`ANVIL_TEST_PASSWORD` mediante el gestor de secretos de tu entorno.

```bash
ANVIL_CLEANUP_ORPHANS=false .venv/bin/python -m unittest discover -s backend/tests
.venv/bin/python -m unittest discover -s plc/tests
.venv/bin/python integration/s7_links_smoke.py --base-url http://127.0.0.1:8003
.venv/bin/python integration/docker_network_smoke.py --base-url http://127.0.0.1:8003
```

Para la suite PLC, instala `plc/requirements.lock` y
`plc/requirements.modbus.lock`. Las pruebas de navegador están en
`integration/ui_smoke.cjs`, `workspace_ui.cjs`, `evidence_bundle_ui.cjs`, `process_map_ui.cjs`,
`map_navigation_ui.cjs` y `startup_ui.cjs`; configura `ANVIL_BASE_URL` y
`ANVIL_PLAYWRIGHT_PATH`. No ejecutes pruebas sobre subredes ocupadas.
`process_map_ui.cjs` también crea desde el mapa un enlace Ethernet lógico,
verifica en la demo que se distingue de E/S, S7 y HMI, y en la plantilla de
fábrica que permanece separado de los enlaces de proceso, señal, control y HMI
después de guardar y reabrir el escenario. Antes de desplegar la demo confirma que el
endpoint de diagnósticos identifica actuadores sin señal de mando. El smoke no
despliega contenedores de dispositivos; los despliegues y rutas del runtime se
verifican en pruebas de integración separadas.
`evidence_bundle_ui.cjs` crea y elimina un escenario de prueba, verifica el
control por rol, que la captura no se incluya por defecto y que el navegador
inicie la descarga del ZIP. La estructura y los datos del ZIP se prueban en
`backend/tests/test_api.py` y `integration/packet_capture_smoke.py`.

## Flechas de todos los bloques de control PLC — 2026-10-26

El mapa ahora representa cada entrada de lógica conectada con cada salida para
reglas ON/OFF, temporizadores, BOOL con contactos adicionales/ramas paralelas,
detectores de flanco, memorias, contadores y secuencias. La prueba
`test_process_map_renders_links_for_every_plc_logic_block` verifica la inclusión
del catálogo en el módulo del mapa y el cache-buster actualizado. El módulo
puro `plc-control-links.mjs` separa la derivación de conexiones y sus dos
pruebas Node verifican todos los tipos de bloque, deduplicación de contactos,
salidas múltiples de secuencia y configuraciones vacías. CI ejecuta
`node --test backend/tests/plc-control-links.test.mjs`.

## Diagnóstico de realimentación PLC incompleta — 2026-10-26

El preflight de RF-04 detecta cuando un sensor independiente está conectado a
un canal de entrada `io_channel` S7, pero la señal no aparece como entrada de
ningún bloque configurado del PLC. El aviso nombra el sensor y el canal. Las
pruebas API `test_topology_diagnostics_warns_when_sensor_input_is_not_used_by_plc_logic` y
`test_topology_diagnostics_warns_when_logic_output_is_not_wired_to_field_actuator`
verifican que el aviso correspondiente desaparece al completar el enlace o
añadir la regla de control, y que el diagnóstico sigue siendo válido. La salida
gobernada por lógica recibe un aviso análogo si no se conecta a un actuador;
`test_topology_diagnostics_warns_when_logic_output_is_not_wired_to_field_actuator`
prueba el aviso y su resolución al guardar el enlace. La UI de
despliegue incluye estos avisos en su confirmación previa, verificada por
`test_deploy_runs_preflight_and_confirms_warnings`. Tras el cambio,
la suite backend completa pasó **636 pruebas y 230 subtests** (cuatro avisos de
deprecación de Starlette); las 81 pruebas de `test_api.py`, las 80 de frontend,
las tres de trazabilidad, MkDocs estricto, `py_compile` y `git diff --check`
también pasaron.

## Preflight de caminos hidráulicos — 2026-10-08

- El endpoint de diagnósticos detecta objetos de proceso conectados por separado
  que no pertenecen a un camino dirigido continuo desde bomba/variador/tanque
  fuente hasta un tanque receptor o una válvula terminal.
- Las aristas de medición de sensores se excluyen del grafo hidráulico. El aviso
  `field_process_path_incomplete` es consultivo: no invalida ni impide guardar
  un escenario con esquema correcto.
- Tres pruebas API focalizadas cubren una topología completa, fragmentos
  desconectados y distribuidores/colectores completos. La suite backend completa
  pasó: 353 pruebas en 26,5 s. Emitió avisos ya conocidos de Starlette sobre el
  nombre de estado HTTP 422 y un ResourceWarning durante teardown, pero terminó
  con código 0 y todas las pruebas OK.
- `integration/process_map_ui.cjs` ahora comprueba la advertencia para la demo
  conectada y para una copia fragmentada temporal. El navegador no se ejecutó en
  los previews de producto: se ejecutó contra un backend efímero en 8004 con
  SQLite temporal, autenticación desactivada y limpieza Docker de huérfanos
  desactivada. El smoke pasó y eliminó sus escenarios temporales.
- Guía explicativa servida aparte en `http://localhost:8007/GUIA_REVISION_ANVIL.html`.
  Es contenido estático de `docs/`, enlazado solo a loopback y aislado de los
  servicios 8003/8005; no despliega el producto ni altera esos previews.

`integration/exercise_builder_ui.cjs` crea y despliega un PLC temporal,
configura desde el navegador una escritura de salida y un objetivo, ejecuta el
ejercicio y elimina el escenario al terminar. Usa la subred `172.30.246.0/24`,
por lo que comprueba antes que no esté ocupada. Requiere un backend de prueba
aislado con autenticación desactivada, las imágenes PLC disponibles y Playwright
configurado con las dos variables anteriores.

`integration/template_onboarding_ui.cjs` verifica la incorporación sin código:
inicia sesión, crea desde el catálogo «Fábrica · Campo independiente, S7 y
Modbus», confirma los dispositivos, objetos, enlaces y reglas de la plantilla,
la despliega y comprueba mediante la API que el nivel derivado del proceso llega
al 50 % (consigna 45 % más histéresis de 5 %) y que el PLC detiene la bomba y
cierra la válvula de entrada; además compara por API/Snap7 la entrada REAL del PLC
con el nivel del tanque. Requiere
un backend de prueba aislado con autenticación habilitada, imágenes de runtime y
`ANVIL_TEST_EMAIL`, `ANVIL_TEST_PASSWORD`; en una base nueva también
`ANVIL_BOOTSTRAP_TOKEN`. Configura además `ANVIL_BASE_URL`,
`ANVIL_PLAYWRIGHT_PATH` y, si hace falta, `ANVIL_BROWSER_EXECUTABLE`. El smoke
detiene y elimina el escenario temporal al finalizar.

`integration/component_preset_revisions_ui.cjs` recorre en navegador la
biblioteca compartida: edita un preset desde el formulario, detecta una
actualización concurrente como conflicto 409, consulta el historial y restaura
la revisión inicial como una nueva. Requiere un backend aislado con autenticación
habilitada y cuenta admin; una base nueva también necesita
`ANVIL_BOOTSTRAP_TOKEN`. Configura `ANVIL_BASE_URL`, `ANVIL_TEST_EMAIL`,
`ANVIL_TEST_PASSWORD`, `ANVIL_PLAYWRIGHT_PATH` y `ANVIL_BROWSER_CHANNEL=msedge`
o `ANVIL_BROWSER_EXECUTABLE`. Publica y elimina su propio preset al finalizar;
no lo ejecutes contra una biblioteca compartida de producción.

## Elementos de campo — 2026-10-06

- 81 pruebas de backend y 31 de runtimes, incluidas siete del motor de campo.
- `integration/field_smoke.py`: crear la planta sin PLCs, conectar posteriormente,
  S7 y Modbus TCP con clientes reales en Docker, medidas y feedback, retardo,
  atasco/restauración, override, permisos de entradas, ausencia de puertos del
  host y pérdida/recuperación del PLC y del motor de campo. Verificación local
  adicional: fuga de depósito de 6 L/min reduce el volumen en vivo y queda
  incluida en la misma prueba Docker. La prueba cambia la demanda a 12 L/min en
  ejecución y verifica que el runtime refleja 18 L/min de salida total con la
  fuga activa. El depósito calcula presión hidrostática y el smoke sigue esa
  medida hasta un canal REAL S7 y un input register Modbus escalado.
- `integration/field_ui.cjs` en Brave: objetos independientes antes del PLC,
  canales creados al conectar, siete líneas, posiciones y conexiones al reabrir,
  orden/estado/fallo reales, vista móvil y ausencia de errores JS.
- Botón de ejemplo revisado en Brave: válvula, sensor y bomba independientes,
  PLC S7, Modbus y HMI; guardado real desde la interfaz.
- Imágenes locales: `anvil/backend:field-live`, `anvil/plc-s7:field-v1`,
  `anvil/modbus-tcp:field-v1` y `anvil/field:v1`.
- Se mantienen los tres escenarios previos. La copia automática desde modelos
  antiguos y la hidráulica de un proceso completo siguen pendientes. Las líneas
  de señales representan E/S simuladas; el transporte interno es HTTP.

Construcción y arranque con Docker CLI: [FIELD_OBJECTS.md](FIELD_OBJECTS.md).

### Recirculación gobernada por un PLC S7 — 2026-10-27

`integration/field_smoke.py` ahora añade un tanque, bomba y recorridos simples
de aspiración/descarga al escenario. Un cliente Snap7 real escribe y retira la
orden en `DB1.DBX0.1`, y lee del DB el estado BOOL y el caudal REAL de la bomba.
La bomba alcanzó 98,77 L/min y al parar volvió a cero; el resto del smoke también
pasó: lectura/escritura Modbus TCP, medidas, fallos/restauración, permisos de
entrada y recuperación tras detener/reiniciar PLC y runtime de campo.

Se ejecutó contra una instancia temporal del backend actual en `127.0.0.1:8013`,
con SQLite temporal, runtime de campo construido desde este checkout y sin tocar
los previews activos. El runtime usó la imagen local `python:3.11-slim` disponible
en Docker, porque resolver el digest fijado en `Dockerfile.field` tardó más de un
minuto; por tanto la prueba valida el código actual, pero no vuelve a certificar
la cadena de suministro de la imagen base fijada. El smoke eliminó su escenario.
El preview existente en `8003` es anterior y rechazó los objetos `tank`/`pipe`
con HTTP 422; no se actualizó.

## Reproducibilidad y pausa de escenarios — 2026-10-07

- `integration/docker_network_smoke.py` pasó contra una instancia temporal de la
  API en `127.0.0.1:8004`, con base SQLite nueva en `/tmp` e imágenes Docker locales.
- La prueba pausó/reanudó el escenario y un nodo, resolvió alias DNS, verificó que
  la red interna bloquea egress y usó clientes S7/Modbus reales.
- Detuvo y volvió a desplegar la misma topología y comparó imagen/digest local,
  variables, hostname, puertos, usuario, límites, capacidades, política de
  seguridad, IPs, alias DNS y configuración de redes. La comparación pasó.
- Esta evidencia es de un único host/daemon. No compara estado interno exhaustivo
  ni demuestra variabilidad de rendimiento de 20–30 nodos o fluidez con 100 nodos.

Comando para repetirlo cuando exista una API temporal en 8004 y estén configuradas
las imágenes locales:

```bash
PYTHONPATH=backend .venv/bin/python integration/docker_network_smoke.py --base-url http://127.0.0.1:8004
```

### Repetición con runtimes construidos desde el checkout — 2026-10-08

`integration/docker_network_smoke.py` volvió a pasar contra una API efímera del
checkout en `127.0.0.1:18006`, con SQLite independiente, autenticación
desactivada y acceso directo al Docker Engine local. S7 y Modbus se construyeron
desde `plc/` con las etiquetas `anvil/plc-s7:ca05-current-20261008` y
`anvil/modbus-tcp:ca05-current-20261008` (IDs `sha256:aafa9025…` y
`sha256:05147673…`). La prueba verificó aislamiento de egress y de un listener
del host, DNS, ausencia de publicación de puertos, clientes Snap7/PyModbus,
pausa/reanudación del escenario/nodo y comparación de las opciones Docker entre
dos despliegues. Modificó salidas S7 y coil/holding register, después comprobó
que DB/M/I/Q y los cuatro espacios Modbus regresaran a sus valores iniciales.

El escenario se detuvo y eliminó; el proceso API se cerró y el puerto 18006
quedó libre. No se usaron los previews. Es una ejecución en Docker Engine
29.8.1 de este host; no prueba estado completo de proceso, otros hosts ni
aislamiento frente a todas las configuraciones posibles.

### Comparación del estado completo de campo — 2026-10-26

Se actualizó el smoke para guardar, ordenar y comparar los objetos completos
devueltos por `GET /field/values` antes de modificar el tanque y tras el
redespliegue. Pasó de nuevo en Docker Engine 29.8.1 con una API temporal en
`127.0.0.1:18006`, SQLite nueva y las imágenes S7, Modbus, campo y SCADA
construidas desde este checkout. El smoke verificó además aislamiento de egress
y del host, DNS, ausencia de puertos publicados, clientes Snap7/PyModbus y
restauración de DB/M/I/Q, cuatro espacios Modbus y todos los estados de objetos
de campo. La API, SQLite y escenario temporales se retiraron; no se tocaron los
previews. La equivalencia comprobada se limita a dos ejecuciones consecutivas
en este Docker Engine y con las mismas imágenes.

### CA-06 · aislamiento de segmentos Docker — 2026-10-26

`integration/docker_zone_isolation_smoke.py` pasó dos veces en el Docker Engine
29.8.1 local; la segunda ejecución usó `anvil/field:srs-ca06-20261026`, imagen
construida desde este checkout. Una sonda TCP en la misma red interna alcanzó
el servicio; sondas desde otra zona y desde otra red de escenario quedaron
bloqueadas. El smoke eliminó sus tres redes y contenedores efímeros. Se retiró
la etiqueta de imagen temporal. La comprobación complementa la prueba
`docker_network_smoke.py` de arriba, que verificó bloqueo de egress a Internet
y a un listener del host y ausencia de puertos publicados. Ambas son pruebas
del daemon local; no sustituyen la auditoría del host, firewall o daemon.

### RF-17 · temporización y fallos de protocolo — 2026-10-26

`integration/modbus_protocol_test.py` pasó con cliente PyModbus independiente:
FC01–06/15/16/22/23 y FC43/14, retardo fijo de 150 ms más jitter, perfiles
uniforme/normal reproducibles, excepción Device Failure, cierre de conexión y
probabilidad de fallo sembrada. `integration/s7_fault_smoke.py` pasó con una
imagen PLC construida desde este checkout y cliente Snap7: el servidor mantuvo
la sesión COTP pero omitió respuestas de lectura/escritura según timeout fijo y
probabilístico reproducible. El smoke S7 usa una cola de auditoría SQLite en
memoria porque prueba fallos de protocolo dentro de contenedores de solo lectura;
los despliegues normales montan la cola durable administrada por DockerManager.
Los contenedores temporales se retiraron. No se probó caída persistente de sesión
S7 ni temporización de red en tiempo real.

### RF-23 · perturbaciones del proceso — 2026-10-26

Se reconstruyó `anvil/field:srs-rf23-20261026` desde `plc/Dockerfile.field`.
`integration/field_sensor_fault_smoke.py` pasó: la demanda del tanque redujo
la lectura de nivel, el sensor congeló su última muestra con calidad `fault` y
la lectura volvió a seguir el proceso al restaurarlo. La primera ejecución
detectó que el smoke comparaba la muestra congelada con una lectura previa al
fallo; el runtime podía completar un ciclo entre ambas. Se corrigió para
comparar dos lecturas hechas durante el fallo y la repetición pasó.
`integration/field_valve_balance_smoke.py` también pasó con la misma imagen:
atasco/restauración de válvula y fuga de tanque de 60 L/min con retirada de la
fuga. Los dos contenedores de prueba se eliminaron y se retiró la etiqueta de
imagen temporal. `plc/tests/test_field_runtime.py -k
faulted_valve_holds_open_or_closed_position_and_blocks_or_keeps_flow` pasó
(1 test). Una selección de las pruebas de modelos/API no se pudo recoger en
este entorno porque el import `test_api` no está en la ruta al invocar pytest
con rutas de archivo; esa selección requiere ejecutarse desde `backend/tests`
o fijar `PYTHONPATH=backend/tests`. Estas perturbaciones no constituyen un
solver hidráulico general ni un modelo de fallos de hardware.

### RF-22 · reproducibilidad de lazo cerrado multi-PLC — 2026-10-26

`plc/tests/test_field_runtime.py::test_multiplc_closed_loop_is_reproducible_across_arrival_order_and_wall_jitter`
pasó. Repite seis ticks lógicos de una bomba y una válvula proporcional
controladas por PLC separados, conectadas a un depósito, invierte el orden de
llegada de sus frames y cambia el tiempo de pared entre ejecuciones. En cada tick
confirma una generación común, y compara exactamente bomba, apertura, volumen,
sensores con ruido sembrado, tiempo simulado y generación; el volumen se compara
con tolerancia numérica. La prueba corre ambas instancias de `FieldEngine` en
proceso, no prueba latencia de red ni sincronización temporal de PLC físicos; la
integración Docker `field_multiplc_sync_smoke.py` sigue aportando la verificación
separada del transporte HTTP y la barrera desplegada.

## Rutas TCP entre zonas — 2026-10-07 y 2026-10-08

- `integration/tcp_route_smoke.py` pasó con Docker local: SCADA adquirió S7 y
  Modbus con calidad `good`; SCADA y HMI leyeron/escribieron salidas S7 y coils
  Modbus a través de proxies independientes. Las conexiones directas desde SCADA
  y HMI a ambas zonas remotas fallaron. Cada gateway solo se conectó a sus dos redes
  y no publicó puertos del host.
- El 2026-10-08 se amplió el mismo smoke con cinco probes iniciados desde los
  contenedores origen: setup S7 y lectura Modbus en los flujos de SCADA y HMI, más
  conexión TCP genérica. Los cinco respondieron; los probes no escriben valores de
  proceso. También se añadió el probe al endpoint de diagnósticos para rutas activas;
  tras desplegar, la interfaz consulta ese endpoint y muestra fallos de ruta en la
  actividad del escenario y en una notificación.
- La prueba usa un UUID y subredes temporales; retiró sus contenedores y redes
  al terminar. No cambió los previews 8003/8005.
- La prueba `integration/s7_peer_route_smoke.py` pasó con dos PLC en zonas
  distintas: BOOL/REAL llegan por un gateway S7 de flujo único, el acceso
  directo está bloqueado, el último dato se conserva al detener el emisor y la
  lectura se recupera al reiniciarlo. Verificó redes y ausencia de puertos host.
- `integration/field_route_smoke.py` pasó con el PLC en L1 y el runtime de campo
  en L0: gateway HTTP/8765, orden/feedback BOOL y lectura REAL operaron; el
  acceso directo PLC→campo falló y no se publicaron puertos del host. El
  2026-10-08 el endpoint de diagnósticos añadió una sonda originada en el PLC:
  GET a una ruta inexistente con respuesta 404, sin intercambio de señales ni
  avance del balance físico; el smoke verificó `field-http: reachable`.
- La variante `--route-state blocked` pasó sin crear gateway: las señales
  permanecieron `waiting`, el acceso directo siguió bloqueado y no hubo puertos
  publicados.
- Suites locales: backend 174/174, gateway Docker 9/9 y runtime PLC 48/48.
  Compose valida (`docker compose config --quiet`); `compileall` y
  `git diff --check` también pasaron.
- No se ha demostrado routing L3, múltiples zonas de campo/runtime en un
  escenario ni ACL generales.

Para repetir la prueba de lecturas, escrituras y aislamiento con las imágenes
locales existentes:

```bash
ANVIL_VIRTUAL_IMAGE=anvil/plc-s7:s7-peer-route-test \
ANVIL_PLC_IMAGE=anvil/plc-s7:s7-peer-route-test \
ANVIL_SCADA_IMAGE=anvil/scada:hmi-alarm-srs \
ANVIL_HMI_IMAGE=anvil/scada:hmi-alarm-srs \
ANVIL_MODBUS_IMAGE=anvil/modbus-tcp:dev \
PYTHONPATH=backend .venv/bin/python integration/tcp_route_smoke.py
```

Para el enlace S7 PLC→PLC entre zonas, construye una imagen PLC de prueba y
ejecuta el smoke aislado. Sustituye `anvil/runtime-audit:local` por una imagen
PLC local que tenga las dependencias S7 si no está disponible:

```bash
docker build --build-arg PLC_BASE_IMAGE=anvil/runtime-audit:local \
  -t anvil/plc-s7:s7-peer-route-test ./plc
ANVIL_PLC_IMAGE=anvil/plc-s7:s7-peer-route-test \
ANVIL_VIRTUAL_IMAGE=anvil/plc-s7:s7-peer-route-test \
PYTHONPATH=backend .venv/bin/python integration/s7_peer_route_smoke.py
```

Para probar una señal PLC↔campo entre zonas con el Docker local y una API
temporal aislada (PLC `anvil/plc-s7:s7-peer-route-test`, campo `anvil/field:v1`):

```bash
PYTHONPATH=backend .venv/bin/python integration/field_route_smoke.py \
  --base-url http://127.0.0.1:8014
```

## Duración visible del despliegue — 2026-10-07

El endpoint `POST /api/scenarios/{id}/deploy` incluye
`deployment_duration_seconds`, medido desde el inicio de la orquestación Docker
hasta que los contenedores superan healthchecks. La interfaz muestra ese tiempo
al completar. Pruebas focalizadas tras el cambio: API 25/25, Docker manager 19/19
y frontend 23/23 en la revisión inicial; `compileall`, Compose y `git diff --check`
pasaron. El benchmark PLC indicado a continuación mide 20 nodos en un perfil
local concreto; no caracteriza topologías mixtas ni otros hosts.

El benchmark [`capacity_benchmark.py`](../integration/capacity_benchmark.py) se
ejecutó tres veces con 20 PLC S7 por escenario, cada uno con una válvula BOOL,
un sensor REAL y el healthcheck TCP/102 de la imagen, contra un backend temporal
con SQLite separada. Resultados: 8,555 s, 8,669 s y 8,607 s; mediana 8,607 s.
Véase el [informe del host y límites](benchmarks/RNF04-2026-10-07.md).

## Presupuesto de duración de orquestación — 2026-10-26

Se añade `ANVIL_DEPLOY_TIMEOUT_SECONDS=300` como presupuesto predeterminado por
despliegue en los Compose principal, preview y demo. El gestor comprueba el
tiempo restante entre operaciones Docker, limita cada espera de healthcheck a
ese tiempo y, al agotarse el presupuesto, usa el rollback existente para retirar
recursos del intento. La duración informada sigue siendo la duración observada,
no el timeout configurado. El alcance no es un deadline estricto de respuesta:
una petición Docker ya iniciada y las operaciones de rollback pueden tardar más.

Regresiones añadidas: `test_deployment_deadline_returns_remaining_time_and_reports_configured_limit` y
`test_deployment_deadline_rolls_back_started_containers_and_networks`, además
de `test_deployment_timeout_setting_requires_a_positive_finite_number` y
`test_deploy_caps_healthcheck_wait_to_remaining_budget`. La suite completa
backend posterior pasó 648 pruebas en 51,595 s. En una ejecución inmediatamente
anterior, una prueba de liberación del terminal participante excedió su espera
de 15 s; repetida aislada pasó en 0,808 s y no volvió a fallar en la suite
completa posterior. Esta fluctuación queda registrada como tal, no como un fallo
resuelto por el cambio de timeout.

## Capacidad mixta de despliegue — 2026-10-08

`integration/capacity_benchmark.py` confirmó 22 nodos mixtos (11 S7 y 11
Modbus TCP) en 9,253 s de API y 10,406 s observados por el cliente, bajo el
objetivo orientativo de 300 s. El daemon local tenía 12 CPU y 8 146 598 144 bytes
visibles; la API usó SQLite aislada y los previews 8003/8005 no se modificaron.
El primer intento de 30 nodos fue rechazado porque el techo era 12 CPU-quota;
después se ajustó el techo predeterminado a 15 CPU-quota y se completó una
muestra de 30 (15 S7 + 15 Modbus) en 11,416 s de API y 14,731 s cliente. La cuota
no es una reserva, los límites individuales permanecen en 0,5 CPU por runtime y
el host tenía 12 CPU. No se midió carga concurrente y la cuota no coordina
escenarios paralelos. Todos los escenarios de benchmark se limpiaron. Véase el
[informe RNF-04](benchmarks/RNF04-2026-10-07.md). Una muestra no acredita
variabilidad ni capacidad en otros hosts. La suite backend pasó ahora 354
pruebas, incluida la prueba del presupuesto predeterminado para el plan mixto de
30 nodos.

## Terminal de estación participante — 2026-10-08

`integration/participant_terminal_smoke.py` crea una base SQLite y un escenario
efímeros, asigna una cuenta participant, despliega una estación con acceso opt-in,
simula la caída abrupta del worker cortando el socket del `exec` y verifica mediante
Docker Engine que el proceso termina y que el gateway libera el seguimiento. Después
ejecuta `id -u` por WebSocket y verifica UID 65534 y auditoría de apertura/cierre.
Levanta la política de `docker_proxy/proxy.py` en un puerto loopback efímero, pasa
las llamadas de Docker manager por ese gateway y retira el escenario/red al terminar.
Solo usa imágenes locales; el ejemplo requiere `anvil/scada:hmi-alarm-srs` y acceso
al Docker socket local:

```bash
docker run --rm --network host \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$PWD/backend:/app:ro" -v "$PWD:/workspace:ro" \
  -e PYTHONPATH=/app -e ANVIL_CLEANUP_ORPHANS=false \
  anvil/backend:checkout-test-20261008 sh -lc \
  'pip install --quiet -r /app/requirements-dev.lock && python /workspace/integration/participant_terminal_smoke.py'
```

La prueba unitaria de ruta es `test_participant_terminal_is_limited_to_opted_in_station_and_relays_bytes`;
`test_participant_terminal_exec_is_non_root_and_only_targets_attacker_role` y
`test_exec_is_limited_to_owned_containers_and_non_root_user` y
`test_exec_tunnel_sends_terminal_eof_and_keeps_result_inspectable` comprueban
exec del Docker manager y política del gateway. El smoke integra API, WebSocket, gateway real
y Docker Engine. `participant_terminal_ui.cjs` automatiza con Playwright el login de
un participant, el acceso al inspector, apertura de terminal, ejecución de `id -u`
y salida de la shell. Requiere un backend temporal con auth habilitada, token de
bootstrap, Docker local y una imagen SCADA configurada; establece `ANVIL_BASE_URL`,
`ANVIL_BOOTSTRAP_TOKEN` y `ANVIL_PLAYWRIGHT_PATH` antes de ejecutarlo. La consola
comparte el escenario Compose, pero el smoke de navegador no lanza el stack Compose.


## Diagnóstico de cada enlace de campo — 2026-10-08

En un escenario desplegado, `/api/scenarios/{id}/diagnostics` comprueba cada
binding del bridge PLC↔campo: dirección PLC, ID del sensor/actuador, puerto de
señal y edad del último intercambio correcto (máximo 2 s). El bridge publica esa
calidad en `/tmp/anvil-field-links.json`; la sonda inspecciona el archivo dentro
del contenedor de origen como UID 65534. No llama a `/snapshot`, `/exchange` ni
`/control`, así que no avanza ni modifica el proceso. El resultado incluye un
estado por dirección y participa en el indicador de transacciones de protocolo.

`integration/field_route_smoke.py` ahora espera la ruta HTTP y todos los bindings
y valida sus estados antes de verificar el recorrido de mando, realimentación y
medición. Esta evidencia cubre los bindings configurados, pero no valida que cada
valor esté dentro de un rango de ingeniería específico.


## Recuperación de un nodo sin ocultar fallos del escenario — 2026-10-08

La API y el WebSocket comparan los contenedores vistos por Docker con el plan de
runtime persistido. Si falta un nodo de un escenario activo, lo incluyen como
`missing` y el escenario aparece como `partial` si otros nodos siguen activos o
`error` si no queda ninguno. Los escenarios detenidos no se marcan como fallo.
La reconciliación al iniciar el backend aplica la misma comparación, y la
reconstrucción individual sigue usando solo redes gestionadas ya existentes.

Verificación con Docker Engine local e imagen PLC de prueba:

```bash
ANVIL_PLC_IMAGE=anvil/plc-s7:s7-peer-route-test \
ANVIL_VIRTUAL_IMAGE=anvil/plc-s7:s7-peer-route-test \
PYTHONPATH=backend .venv/bin/python integration/node_recovery_smoke.py
```

El smoke desplegó dos PLC sin puertos del host, reinició uno, eliminó su
contenedor para simular una caída, confirmó `partial`/`missing` por la API y lo
reconstruyó mediante el endpoint de ciclo de vida. El otro PLC conservó su mismo
ID de contenedor en ambos pasos y la reconstrucción generó un evento de auditoría.
Los recursos efímeros del escenario y la base SQLite de prueba se limpiaron.
La recuperación es explícita/manual; no hay reinicio automático ni garantía de
reconciliación transaccional si el daemon Docker falla durante una operación.


Pruebas tras integrar el contraste del plan persistido: `unittest discover -s
backend/tests` pasó 276/276 y `unittest discover -s docker_proxy/tests` pasó 12/12.
También pasaron `compileall` y `git diff --check`.

El inspector reconoce explícitamente el estado `missing`: ofrece reconstruir el
nodo y desactiva inicio/reinicio/pausa/resume sobre un contenedor inexistente; el
mapa marca el indicador en estado de error y no muestra métricas ficticias. La
suite frontend completa (37 pruebas) valida el contrato del inspector y los estilos;
`node --check` valida la sintaxis de `inspector.js` y `canvas.js`.

La prueba `test_startup_reconciliation_persists_partial_and_missing_runtime_nodes`
comprueba que el reinicio del backend actualiza el escenario y audita los estados
`missing`/`running` observados, mientras que escenarios sin contenedores quedan en
`error`. Las transiciones ya persistidas no se vuelven a emitir si no cambian.

## Auditoría de lecturas protocolarias — 2026-10-08

Las rutas de lectura S7 y Modbus, las lecturas por HMI y los snapshots de SCADA
registran la primera observación y los cambios de calidad `good`, `degraded` o
`failed` por origen, destino y protocolo. El estado se guarda en SQLite para
coalescer el sondeo periódico; no se almacenan los valores leídos. Un fallo
Docker/protocolario genera `protocol.read_failed`, y la siguiente lectura buena
genera `protocol.read_good`.

Verificación: `.venv/bin/python -m unittest backend.tests.test_modbus_api
backend.tests.test_api -q` pasó 45 pruebas. La prueba Modbus repite una lectura
correcta, simula caída y recuperación, verifica tres transiciones y confirma que
ningún valor de proceso aparece en los detalles auditados.

Revalidación posterior: `ANVIL_CLEANUP_ORPHANS=false .venv/bin/python -m
unittest discover -s backend/tests -q` pasó 278/278; proxy 12/12; frontend
(`test_frontend`, `test_runtime_frontend` y `test_srs_traceability`) 39/39.
`compileall` y `git diff --check` también pasaron.

La auditoría del sondeo en background se verifica con
`test_historian_audits_protocol_quality_transitions_without_poll_duplicates`:
el worker SCADA recorre lecturas buenas, calidad degradada, caída de adquisición
y recuperación, sin guardar los valores en los eventos ni duplicar una calidad
sin cambios.

## Integridad de la auditoría — 2026-10-08

Cada evento incluye `previous_hash` y `event_hash` SHA-256, calculados sobre el
contenido canónico del evento y el hash anterior del escenario. El endpoint
`GET /api/scenarios/{id}/audit-events/integrity` valida la cadena sin repararla;
el JSONL también incluye ambos hashes. El arranque migra logs legacy sin hashes
una sola vez y no reescribe una cadena parcialmente formada. Si detecta esa
condición, la verificación reporta el primer evento inválido y una nueva escritura
se rechaza para no continuar sobre una cadena rota.

`test_audit_integrity_endpoint_detects_event_content_tampering` cambia un evento
en SQLite y verifica que la API detecta el ID alterado. La migración aditiva se
prueba con dos eventos legacy y se ejecuta dos veces. Es detección de cambios,
no inmutabilidad: un administrador con acceso a la base podría recalcular hashes;
sin ancla externa tampoco se detecta el truncado del final del log. Al borrar un
escenario, la auditoría se conserva en un archivo lógico con snapshot de acceso.

Revalidación posterior a esta mejora: backend 279/279, proxy 12/12 y frontend/
trazabilidad 39/39; `compileall` y `git diff --check` pasaron.

## Retención optativa de auditoría — 2026-10-08

Compose pasa `ANVIL_AUDIT_RETENTION_DAYS` al backend. El valor omitido o `0`
deshabilita la purga; el rango aceptado es 1–3650 días. El worker corre al iniciar
y una vez al día. Solo borra el prefijo expirado contiguo y conserva su último
hash en `scenario_audit_checkpoints`, de modo que el verificador comprueba el
segmento retenido desde ese ancla. Una purga produce `audit.retention_applied`.
El worker limita el corte para preservar cualquier evento desde el inicio de un
ejercicio `running`, dado que sus objetivos consultan el log desde `started_at`.

`test_audit_retention_keeps_running_exercise_evidence_and_chain_anchor` verifica
el borrado de un evento expirado, la conservación de la evidencia de un ejercicio
activo, la idempotencia del siguiente ciclo y la validez de la cadena retenida.
Al borrar el escenario se conserva el archivo de auditoría, checkpoint y el
snapshot de propietario/membresías; lectura/integridad siguen disponibles con
los mismos permisos, exportación JSONL conserva el bloqueo para participant, y
el resto de rutas del escenario da 404. No existe archivo externo automático ni
retención configurable desde la interfaz.

Verificación tras esta ampliación: backend 280/280, proxy 12/12 y frontend/
trazabilidad 39/39; `compileall` y `git diff --check` pasaron.

El manifiesto de `evidence-bundle.zip` contiene `audit_integrity` y un inventario
SHA-256/tamaño por archivo (excepto `manifest.json`). La prueba
`test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap` valida el ZIP
generado y después modifica el PCAP para comprobar que
`verify_evidence_bundle` detecta la alteración. Esto comprueba consistencia con
el manifiesto, no autentica el manifiesto sin un hash/firma externo confiable.
Después de descargar el ZIP, se puede hacer la misma comprobación sin dependencias
del backend ni servidor activo:

```bash
python3 integration/verify_evidence_bundle.py /ruta/al/anvil-evidence.zip
```

Devuelve JSON y código 0 si los archivos cuadran; cualquier archivo corrupto,
omitido o inválido devuelve un código distinto de 0.
El resultado incluye `manifest_sha256`. Para contrastarlo con un valor que hayas
guardado fuera del ZIP, añade `--expected-manifest-sha256 <hash>`. Esto permite
detectar la sustitución del manifiesto si el hash de referencia se transportó
por un canal confiable separado.

## Temporización de protocolo — 2026-10-08

PLC S7 y Modbus TCP aceptan `response_jitter_ms` de 0 a 10 000 ms, sumado al
retardo fijo configurado. La secuencia pseudoaleatoria está fijada por runtime
para repetir el mismo perfil al reiniciar con la misma configuración. El
transporte Modbus RTU rechaza retardo/jitter de respuesta TCP. Las suites de
backend (281/281) y runtimes PLC (66/66) pasaron; las pruebas dedicadas validan
rango, transferencia al contenedor y aplicación por solicitud en el handler
Modbus y callback S7.

### Variación reproducible del scan PLC — checkout local

El runtime S7 admite `scan_jitter_ms` (0–10 000 ms), sumado al ciclo nominal
configurado. `scan_jitter_distribution` acepta secuencia determinista (por
defecto), uniforme o normal truncada, y `scan_jitter_seed` hace repetible la
secuencia entre reinicios. El inspector permite configurar los tres campos. El
modelo físico recibe el tiempo monotónico transcurrido entre scans; los bloques
lógicos también usan reloj monotónico. Si el proceso se retrasa, el scheduler
descarta slots vencidos y no genera scans de recuperación en ráfaga. Con jitter
0, los escenarios existentes conservan la planificación fija y los valores
predeterminados. Esto simula variación del periodo solicitado, pero no garantiza
tiempo real ni modela el jitter que el sistema operativo añade por contención.

Las pruebas de `plc/tests/test_timing.py` cubren límite, repetibilidad y ausencia
de catch-up; `test_server_cycle.py` comprueba que la integración física recibe
el delta temporal real. `test_config_schema.py`, `backend/tests/test_devices.py`
y `test_frontend.py` cubren validación, traslado al contenedor y controles del
inspector. Pasaron las 10 pruebas del scheduler, 8 de integración del ciclo PLC, las 16 de configuración PLC, las 47 del adaptador backend y las 74 de interfaz; las suites completas pasaron con 604 backend y 246 PLC. `integration/control_logic_smoke.py` pasó con una imagen PLC recién construida y jitter uniforme de scan habilitado (10 ms, semilla 23), además de la comprobación Snap7 de bloques. Se compiló la documentación desde el checkout; `git diff --check` quedó limpio.

## Interoperabilidad Modbus TCP — 2026-10-08

`integration/modbus_protocol_test.py` pasó con cliente PyModbus estándar contra
el servidor real. Comprueba lecturas FC01–04, escrituras simples FC05/06,
escrituras múltiples FC15/16 con lectura posterior, direcciones límite,
Illegal Data Address (2), Device Failure (4), retardo fijo y desconexión
inducida. En la última ejecución, retardo fijo 150 ms más jitter máximo 50 ms
midieron 155 ms en la primera respuesta.
Esto amplía las pruebas TCP; no demuestra igualdad de comportamiento con todos
los fabricantes.

### Jitter estadístico reproducible

La configuración añade `response_jitter_distribution` (`deterministic`,
`uniform` o `normal`) y `response_jitter_seed` en S7 y Modbus TCP. Uniforme
muestrea de cero al máximo; normal usa media máximo/2 y desviación máximo/6,
recortando el resultado al rango. El modo determinista y semilla 0 preservan la
conducta de escenarios anteriores. RTU rechaza perfiles TCP no predeterminados.

`integration/modbus_protocol_test.py` se ejecutó contra el servidor Modbus TCP
local y un cliente PyModbus estándar: 40 lecturas por distribución, semilla
2026, jitter máximo 60 ms y retardo fijo 20 ms. Uniforme midió media 35,3 ms y
rango observado 0,8–60,9 ms; normal midió media 30,8 ms y rango 1,5–54,2 ms
(mediciones de jitter tras restar el retardo fijo; el scheduler añade variación
de observación). Pruebas unitarias backend/runtime verifican esquema, límites,
semilla repetible, muestra normal centrada, transferencia de configuración,
aplicación al servidor/callback y controles del inspector. Suites completas:
350 backend y 89 PLC, ambas pasaron.

## Fallo controlado de ruta en ejercicios — 2026-10-08

`network_route` programa `interrupt` o `restore` para un `route_id` habilitado
del escenario. El runtime actúa exclusivamente sobre el gateway dedicado y
registra `scenario.network_route_interrupted` / `scenario.network_route_restored`.
`test_timeline_can_interrupt_and_restore_only_declared_network_routes` recorre
la cronología y comprueba el orden de acciones y auditoría;
`test_timeline_rejects_undeclared_network_route` valida el límite de alcance.
El smoke `integration/exercise_smoke.py` pasó con Docker real: el cliente de
prueba situado en la zona SCADA recibió S7 `reachable` antes del evento,
`unreachable` durante la interrupción y `reachable` tras restaurar la ruta. El
ejercicio completó objetivos de señal, proceso y auditoría con score 100. Se
construyeron etiquetas locales `anvil/plc-s7:route-exercise-local` y
`anvil/scada:route-exercise-local`; al terminar, una inspección no encontró
contenedores ni redes Anvil gestionados recientes. CI ejecuta el mismo smoke con
sus imágenes `:ci`.

## Modbus RTU FC15/FC16 — 2026-10-08

El primer smoke RTU falló antes de abrir el túnel: Docker mostró el contenedor
como `unhealthy` y sus logs indicaron `ModuleNotFoundError: No module named
'timing'`. `Dockerfile.modbus` omitía el módulo importado por `modbus_server.py`;
se añadió a la imagen y se reconstruyó con una etiqueta local aislada.
`integration/modbus_rtu_smoke.py` pasó después: un cliente PyModbus serie en un
contenedor separado verificó FC01–04, FC05/06 y FC15/16; la API, la HMI y SCADA
leyeron/escribieron el mismo mapa de seis puntos. Confirmó también cero puertos
publicados en el host. El smoke elimina su escenario al finalizar.

## Rangos de diagnóstico Modbus y configuración desde UI — 2026-10-08

Los registros holding/input admiten límites explícitos opcionales en el espacio
raw UINT16; coils y discrete inputs no muestran límites numéricos. Las lecturas
fuera del rango declarado conservan la calidad de protocolo y se marcan como
`out_of_range`; las escrituras fuera del rango se rechazan. Los rangos no aplican
conversión de escala.

`range_diagnostics_ui.cjs` pasó en Edge contra una instancia Docker temporal
construida desde este checkout. Configuró y guardó límites para una entrada REAL
S7 y un holding register UINT16 Modbus y comprobó los valores leídos de vuelta
por la API, sin errores JavaScript. El flujo detectó y permitió corregir dos
fallos del inspector: se descartaban las opciones de los campos desplegables de
dispositivo y al abrir un escenario existente no se actualizaba el selector de
dispositivos. Pasaron además 81 pruebas dirigidas: Modbus (8), API Modbus (4),
operaciones HMI (18), SCADA (12) y frontend (39), incluyendo regresiones de los
campos desplegables y límites por tipo. `node --check` y `git diff --check`
pasaron. Los previews 8003 y 8005 respondieron HTTP 200 antes/después; no se
reiniciaron ni se atribuye esta verificación a dichos previews. Se retiraron el
contenedor, volumen e imagen temporales de 8004.

## Variador de frecuencia como objeto de campo — 2026-10-08

Se añadió `variable_speed_drive`: entrada REAL de velocidad 0–100 %, velocidad
real, salida de caudal, retardo y fallo, con caudal proporcional a la velocidad
nominal configurada. La señal puede enlazarse a salida REAL S7 o a un holding
register Modbus con escala UINT16 explícita, y el puerto físico `flow` conecta a
tuberías o depósitos. El modelo rechaza consignas y velocidades iniciales fuera
de límites. No emula el circuito eléctrico, frecuencia física, curva par/velocidad,
inercia ni protecciones de un variador comercial.

Pasaron `test_field_objects.py` (incluye validación de rango, enlace S7 REAL y
puerto a depósito), `test_frontend.py` (40 pruebas, catálogo/inspector y conexión
de consigna) y `plc/tests/test_field_runtime.py` (17 pruebas; consigna, caudal,
balance del tanque, retardo y fallo/recuperación). `test_srs_traceability.py`,
`node --check backend/static/field-editor.js` y `git diff --check` también pasaron.
`integration/vfd_smoke.py` comprueba adicionalmente el VFD desplegado con S7
REAL, tubería, depósito y fallo/recuperación.

## Variador de frecuencia — 2026-10-08

- `integration/vfd_smoke.py` pasó con PLC S7, HMI y runtime de campo en
  contenedores Docker aislados. Una escritura REAL de 50 % por API produjo
  40 L/min en el variador, la tubería limitó el caudal a 30 L/min y el depósito
  recibió flujo. El fallo redujo el flujo del VFD a cero y al reset volvió a
  40 L/min. El escenario temporal se detuvo al terminar.
- Construye imágenes locales desde el checkout para repetirlo:

```bash
docker build -t anvil/plc-s7:vfd-local -f plc/Dockerfile plc
docker build -t anvil/field:vfd-local -f plc/Dockerfile.field plc
docker build -t anvil/scada:vfd-local -f plc/Dockerfile.scada plc
```

En un entorno Python con los extras de desarrollo backend instalados y acceso
al Docker daemon:

```bash
PYTHONPATH=backend:plc \
ANVIL_PLC_IMAGE=anvil/plc-s7:vfd-local \
ANVIL_FIELD_IMAGE=anvil/field:vfd-local \
ANVIL_HMI_IMAGE=anvil/scada:vfd-local \
python integration/vfd_smoke.py
```

Este caso cubre el modelo lineal del VFD, no curvas eléctricas/mecánicas ni
características de un variador físico.

## Estación de ingeniería — 2026-10-08

- `integration/engineering_station_smoke.py` pasó con Docker Engine real. Verificó
  una estación aislada (`NetworkMode=none`) y otra conectada por opt-in solo a
  su zona interna, lectura S7 al PLC desde Snap7 dentro de la estación, terminal
  como UID 65534 y ausencia de puertos publicados en el host. El escenario,
  sus contenedores y la red se eliminaron al acabar.
- `test_devices.py` (26), `test_field_objects.py` (41),
  `test_runtime_frontend.py` (1), `test_auth.py` (17) y
  `test_docker_manager.py` (39) pasaron; `docker compose config --quiet` pasó.
- La imagen se configura con `ANVIL_ENGINEERING_IMAGE`; en Docker Compose se
  agrega automáticamente a la allowlist. Si se omite, usa la imagen de
  participante/HMI. Para repetir el smoke, construye S7 y un runtime con Snap7:

```bash
docker build -t anvil/plc-s7:engineering-local -f plc/Dockerfile plc
docker build -t anvil/scada:engineering-local -f plc/Dockerfile.scada plc
```

Desde la raíz del checkout, con las dependencias de desarrollo backend
instaladas y acceso al Docker daemon:

```bash
PYTHONPATH=backend:plc \
ANVIL_PLC_IMAGE=anvil/plc-s7:engineering-local \
ANVIL_ENGINEERING_IMAGE=anvil/scada:engineering-local \
python integration/engineering_station_smoke.py
```

La estación no incluye TIA Portal ni herramientas propietarias de Siemens.

## Switch Ethernet — 2026-10-08

`integration/ethernet_switch_smoke.py` pasó con Docker Engine real: desplegó un
HMI y una estación cliente en el bridge de zona y comprobó un intercambio TCP
entre contenedores. El switch aparece como recurso de red; no crea un contenedor.
El smoke limpia el escenario que crea. Requiere imágenes locales con Python:

```bash
PYTHONPATH=backend \
ANVIL_HMI_IMAGE=anvil/scada:vfd-local \
ANVIL_PARTICIPANT_IMAGE=anvil/scada:vfd-local \
.venv/bin/python integration/ethernet_switch_smoke.py
```

El modelo representa una LAN compartida. No implementa VLAN, STP, filtrado por
puerto ni routing IP.

## Revalidación al desplegar — 2026-10-08

El endpoint de despliegue vuelve a validar el escenario persistido después de
adquirir el lease y antes de fijar imágenes o invocar Docker. Un registro con
una IP fuera de su subred devuelve HTTP 422 con errores accionables y conserva
el escenario detenido. Las advertencias de topología siguen siendo consultivas;
la UI presenta la confirmación antes de continuar.

Pruebas dirigidas:

```bash
PYTHONPATH=backend .venv/bin/python -m unittest \
  backend.tests.test_api.ScenarioApiTests.test_deploy_revalidates_stored_topology_before_touching_docker \
  backend.tests.test_api.ScenarioApiTests.test_deploy_status_and_stop_lifecycle \
  backend.tests.test_api.ScenarioApiTests.test_topology_diagnostics_reports_actionable_incomplete_setup_warnings -v
```

Resultado: 3 pruebas pasaron; se verificó también que el error no llama a
Docker y no cambia el estado `stopped`.

## Conflicto de puertos publicados — 2026-10-08

La validación del esquema ahora rechaza dos servicios de un mismo escenario
que solicitan el mismo puerto publicado en el host, antes de persistirlo. La
comprobación Docker anterior permanece para conflictos encontrados al crear
recursos. Pasaron las pruebas API de duplicado y valores IP inválidos, más la
prueba del gestor Docker que garantiza el rechazo previo a crear la red.

## Inventario de servicios OT — 2026-10-08

`GET /api/scenarios/{scenario_id}/services` devuelve los listeners que declaran
los adaptadores S7 y Modbus, sus puertos efectivos, identidad de red y binding
host opcional. La prueba API cubre S7/102, Modbus TCP en puerto 1502, túnel RTU
raw-TCP en 1503, el endpoint interno SCADA/8766 y la publicación S7 por
loopback. No comprueba salud del runtime; esa sigue siendo la función de
estado/healthcheck y de las sondas protocolarias.

El inspector consume el inventario al abrir un escenario y después de guardarlo.
Si la definición tiene cambios sin guardar, la vista identifica el inventario
como perteneciente al último guardado; no presenta el puerto anterior como si
fuera el de la configuración nueva. `test_runtime_frontend.py` comprueba la
conexión del inspector y el cliente API, y Node 24 completó `--check` para los
módulos `app.js`, `api.js` e `inspector.js`. También pasaron las suites
`backend.tests.test_runtime_frontend` y `backend.tests.test_frontend` junto con
la prueba API focal de inventario (52 pruebas en total).

El 2026-10-08 el preview 8008 se actualizó solo en el servicio backend con la
imagen `anvil/backend:srs-rf26-service-inventory-ui-20261008`. Antes se guardó
una copia SQLite consistente en
`/tmp/anvil-demo-pre-rf26-service-inventory-ui-20261008.db` (modo 0600). La base
tenía un escenario detenido, cero leases y una cuenta; tras el reinicio
conservó los tres. `/api/ready` indicó DB/Docker `ok` y el backend quedó
healthy. Se verificaron OpenAPI y el módulo del inspector. El gateway y el
volumen persistente no se recrearon. Los previews 8003, 8005, 8009 y 8010
respondieron HTTP 200. La documentación compiló con `tools/build_docs.py`.

## Rutas de campos en errores de validación — 2026-10-09

El cliente HTTP del navegador ya no descarta `loc` en errores estructurados de
FastAPI. El mensaje identifica el campo y el índice de lista, por ejemplo
`devices[0].config.rack: Field required`, y conserva varios errores separados
por `·`. El smoke `integration/workspace_ui.cjs` incluye un caso con dos errores
simultáneos; el mismo contrato pasó en Node 24 al inyectar una respuesta 422.
También pasaron `backend.tests.test_frontend` y
`backend.tests.test_runtime_frontend` (51 pruebas). La sintaxis de `api.js` y
del smoke se comprobó con `node --check`. `workspace_ui.cjs` pasó completo en
Microsoft Edge contra una API efímera con SQLite temporal: envió una respuesta
422 simulada al despliegue y verificó ambas rutas en el toast y en el registro
de actividad, además de las comprobaciones habituales de workspace. No se
iniciaron contenedores OT; al cerrar el servidor se retiró la base efímera.
RNF-07 sigue parcial por las demás categorías de fallos aún no probadas con
operadores.

El preview 8008 se actualizó solo en backend a
`anvil/backend:srs-rnf07-validation-path-20261008`. La copia previa está en
`/tmp/anvil-demo-pre-rnf07-validation-path-20261008.db` (modo 0600); el único
escenario estaba detenido, sin leases, y había una cuenta. Después se confirmó
backend healthy, `/api/ready` con DB/Docker `ok`, el módulo `api.js` servido con
la ruta de error y la conservación de escenario/cuenta. El gateway y volumen
persistente no se recrearon; los previews 8003, 8005, 8009 y 8010 respondieron
HTTP 200.

## Confinamiento del backend y diagnóstico rootless — 2026-10-09

Se construyó `anvil/backend:rnf09-local-20261009` desde el Dockerfile y el
checkout actuales. `integration/backend_security_smoke.py` pasó sobre Docker
Engine 29.8.1: el contenedor de prueba arrancó en red `none`, con raíz de solo
lectura, `cap_drop=ALL`, `no-new-privileges`, límite de 256 PIDs, `/tmp` sin
ejecución, `/data` efímero y sin montar el socket Docker real. `/api/health`
devolvió 200 y la base SQLite quedó en modo `0600`. El smoke retiró el
contenedor; la imagen local queda etiquetada para inspección. No se reiniciaron
servicios Anvil.

El daemon activo reporta Docker 29.8.1 y opciones `seccomp`/`cgroupns`, sin
`rootless`. `dockerd-rootless-setuptool.sh check` se detuvo porque el daemon
rootful de `/var/run/docker.sock` está activo y accesible. El diagnóstico
`dockerd-rootless-setuptool.sh --force check` informó que faltan `newuidmap` y
`newgidmap` (paquete `uidmap`); sí hay rangos para el usuario en `/etc/subuid` y
`/etc/subgid`, pero no existe socket Docker en `/run/user/1000/docker.sock`.
No se instaló software ni se cambió, detuvo o reconfiguró el daemon compartido.
Por ello, la configuración Compose que acepta un socket rootless sigue sin una
prueba de runtime en este host.

### Backend no-root tras preparar el volumen — 2026-10-09

La revisión posterior añadió un bootstrap mínimo para que los tres perfiles
Compose puedan dejar Uvicorn con UID/GID 65534 aunque el volumen SQLite ya tenga
propietario distinto. El contenedor de arranque recibe CHOWN/FOWNER/SETGID/SETUID
solo para preparar el directorio dedicado `/data`, la base y sus sidecars;
después elimina grupos suplementarios y ejecuta Uvicorn con `CapEff=0`.
Se construyó la imagen usando el contexto real `backend/` y
`integration/backend_security_smoke.py` pasó en Docker Engine 29.8.1: raíz de
solo lectura, health 200, SQLite propiedad de 65534:65534 en modo 0600, proceso
UID 65534 y ninguna capability efectiva. También pasó la suite backend completa
(491 pruebas), tres pruebas focales de entrypoint/Compose y la validación de los
tres Compose. El smoke usó `/data` efímero y una API Docker simulada; no accedió
al daemon real ni reinició previews. El UID/GID de servicio se puede ajustar
mediante `ANVIL_BACKEND_UID`/`ANVIL_BACKEND_GID`; el directorio montado debe
estar dedicado a SQLite.

## Descarga de paquete de evidencias desde la UI — 2026-10-09

`integration/evidence_bundle_ui.cjs` pasó en Microsoft Edge contra una API local
con SQLite efímera y autenticación habilitada. El smoke creó la cuenta inicial
de admin con un token de prueba temporal, inició sesión y la UI cargó el rol
autenticado antes de habilitar PCAP/exportación. El escenario detenido verificó
que el origen pueda elegirse entre los dispositivos, que el destino se limite a
un peer de la misma zona, que una captura activa no se seleccione por defecto y
que el botón descargue el ZIP real generado por el endpoint. La respuesta fue
HTTP 200, incluyó la cabecera SHA-256 del manifiesto y produjo un archivo no
vacío con nombre esperado. Esto acredita el camino permitido de admin, no las
denegaciones RBAC para otros roles. Las peticiones de creación y borrado enviaron
el `Origin` esperado por la protección CSRF. El test backend
`test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap` comprueba el
contenido/manifiesto con captura, y las cinco pruebas de
`backend.tests.test_evidence_bundle_cli` validan integridad offline, hash externo
y rechazo de manipulación/rutas inseguras. También pasó la prueba de cobertura
de identificadores del SRS. La comprobación final de SQLite encontró cero
escenarios y cero leases; la cuenta temporal, API y base se retiraron. No se
modificaron los previews. El primer intento detectó y corrigió dos problemas del
smoke: las mutaciones omitían `Origin`, y el clic PCAP podía adelantarse a la
carga del rol autenticado.

## Reescritura Modbus FC16 en ejercicios — 2026-10-09

El relay de las rutas Modbus TCP admite FC16: dentro de una petición múltiple
reescribe solo los registros declarados por reglas activas, conserva los demás
valores y valida el eco de cantidad/dirección del servidor. La cola de auditoría
emite una entrada por cada regla coincidente, sin guardar valores ni tramas.

Pasaron 155 pruebas focales de parser, API/scheduler, colector de auditoría,
contrato del editor y política Docker:

```bash
PYTHONPATH=plc:backend:docker_proxy .venv/bin/python -m unittest \
  plc.tests.test_modbus_interceptor backend.tests.test_exercises \
  backend.tests.test_protocol_trace_collector backend.tests.test_frontend \
  docker_proxy.tests.test_policy -q
```

`integration/exercise_builder_ui.cjs` pasó en Edge contra Uvicorn en
`127.0.0.1:18006` con una SQLite temporal. Desde el editor eligió FC16, guardó
la regla con su evento `clear`, ejecutó el ejercicio y comprobó los objetivos.

El smoke Docker de extremo a extremo también pasó con score 100. La estación
participante envió una petición FC16 de tres registros: Anvil sustituyó dos
valores, mantuvo intacto el tercero y el servidor devolvió los tres valores
esperados. Dos objetivos auditados, uno por cada regla coincidente, pasaron.
También pasaron FC03/FC06, el proceso de bomba/tanque, las detecciones por IP,
las rutas y la recuperación del ejercicio. El smoke retiró su escenario y sus
contenedores/redes; no publicó puertos del host ni tocó los previews.

Para repetir el smoke con imágenes construidas desde este checkout:

```bash
docker build -t anvil/plc-s7:rf38-fc16-local ./plc
docker build -t anvil/modbus-tcp:rf38-fc16-local -f plc/Dockerfile.modbus ./plc
docker build -t anvil/scada:rf38-fc16-local -f plc/Dockerfile.scada ./plc
docker build -t anvil/field:rf38-fc16-local -f plc/Dockerfile.field ./plc

ANVIL_PLC_IMAGE=anvil/plc-s7:rf38-fc16-local \
ANVIL_MODBUS_IMAGE=anvil/modbus-tcp:rf38-fc16-local \
ANVIL_SCADA_IMAGE=anvil/scada:rf38-fc16-local \
ANVIL_FIELD_IMAGE=anvil/field:rf38-fc16-local \
PYTHONPATH=backend:plc .venv/bin/python integration/exercise_smoke.py
```

Este avance amplía las funciones de escritura interceptables; no implementa
MITM transparente ni reescribe FC22 o FC23. FC15 y FC05 se añadieron después;
el apartado siguiente recoge la validación Docker de ambas funciones y el test
de navegador que configura FC05/FC15.

## RF-12 · refresco HMI sin reconstrucción de tarjetas (2026-10-09)

Se extrajo el reconciliador DOM a `backend/static/hmi-live-view.js` y se
añadió un caso al smoke `integration/workspace_ui.cjs`. En Edge sobre una API
efímera con SQLite temporal, el caso retuvo referencias DOM de grid/tarjeta/input
y sinóptico durante la actualización, aplicó valores nuevos, conservó el foco y
una consigna local sin enviar, y comprobó que la lectura posterior actualiza el
control tras limpiar el borrador. El smoke completo de workspace pasó; no desplegó
contenedores OT. `backend.tests.test_frontend` pasó 55 pruebas y Node `--check`
pasó para el módulo, `app.js` y el smoke browser.

## Suite backend completa después del cambio HMI (2026-10-09)

`.venv/bin/python -m unittest discover -s backend/tests` pasó **516 pruebas**
en 77,7 s, incluyendo trazabilidad SRS, frontend, runtime, API, seguridad y
recuperación. Los mensajes de `capacity_benchmark.py`, las fallas de auditoría
inyectadas y las advertencias de SQLite/deprecación forman parte de casos de
prueba; la suite terminó con código 0 y `OK`. No despliega contenedores OT ni
valida el estado de runtimes de previews.

## Ajustes de HMI, mapa e interfaz (2026-10-09)

La consola HMI conserva la última lectura correcta si se solicita actualizar
con el escenario detenido o con cambios pendientes. El mapa observa también el
tamaño de los nodos conectados para recalcular el anclaje de las flechas cuando
una tarjeta cambia de dimensiones. El editor reduce las barras de cabecera y los
controles de zonas en ventanas de poca altura y en móvil. La marca de Anvil usa
un SVG de yunque compartido con el favicon.

`backend.tests.test_frontend` pasó 55 pruebas. Después, las suites de API,
objetos de campo, exportación Compose y frontend pasaron juntas: 179 pruebas.
Se cubrieron HMI, enlaces, marca y migración del esquema de escenario.
`git diff --check` terminó limpio. El preview `localhost:8010` sirve la
imagen `anvil/backend:schema-v2-ux-20261009`; `/api/ready` devuelve `ready` con
base de datos y Docker disponibles. La sustitución preservó el volumen
`anvil-rnf-preview-data` y no tocó los demás previews.

## RF-27 · reinicio coordinado del escenario (2026-10-09)

`POST /api/scenarios/{scenario_id}/restart` reinicia los contenedores runtime
planeados con el orden estable por `node_id`. Usa el lease de ciclo de vida,
rechaza escenarios detenidos y conjuntos de contenedores incompletos, espera el
healthcheck después de cada reinicio y audita éxito o fallo. Si falla a mitad,
el backend consulta Docker y guarda el estado observado para que operador y
reconciliador trabajen desde la condición real. La interfaz ofrece **Reiniciar**
con una confirmación que avisa de la pérdida posible del estado volátil. Los
volúmenes de retención configurados no se eliminan por esta operación.

Pasaron 193 pruebas focales de API, gestor Docker y frontend, incluyendo el
reinicio exitoso, inventario parcial, healthcheck fallido, actualización a
estado `partial`, auditoría y controles visibles en UI. El smoke ejecuta el
recorrido contra Docker Engine real desde una API `TestClient`, con SQLite
temporal y autenticación desactivada solo para ese proceso. No modifica el
preview ni necesita sus credenciales. Construye primero la imagen PLC y ejecuta:

```bash
docker build -f plc/Dockerfile -t anvil/plc-s7:ci plc
PYTHONPATH=backend:integration .venv/bin/python integration/scenario_restart_smoke.py --local
```

El smoke crea un escenario temporal con un PLC, comprueba que `StartedAt`
cambió y que existe el evento de auditoría; después detiene y elimina el
escenario de prueba. La ejecución aislada pasó el 2026-10-09 con Docker Engine
29.8.1 y la imagen local `anvil/plc-s7:demo-20261009-current`. Sin `--local`, el
smoke usa `--base-url` (por defecto `http://127.0.0.1:8004`) y requiere las
credenciales `ANVIL_TEST_EMAIL` y `ANVIL_TEST_PASSWORD` si ese backend exige
autenticación.

### Autorización del reinicio

La revisión completa del backend detectó que `POST /restart` no estaba en la
lista explícita de operaciones permitidas del middleware de roles, aunque la
ruta ya comprobaba su contrato de ciclo de vida. Ahora se permite a
`instructor` y `admin`; `designer` y `participant` reciben denegación por
defecto. `test_role_route_policy_defaults_to_deny_for_unlisted_scenario_operations`
y `test_each_scenario_http_route_is_reachable_by_an_explicit_non_admin_role`
lo verifican. Tras la corrección pasaron las 524 pruebas backend, 161 pruebas
PLC y 35 pruebas del Docker Gate; la prueba de cobertura de identificadores SRS
también pasó. La autorización se aplica al reinicio del escenario completo; las
operaciones por nodo conservan la política de ciclo de vida existente.

## RF-38 · intercepción Modbus FC05/FC15 en escrituras de coils (2026-10-09/10)

El evento de ejercicio `modbus_interception` admite FC05 y FC15 sobre coils
existentes: el valor de sustitución es estrictamente 0/1. FC05 conserva el
formato de protocolo 0x0000/0xFF00; FC15 modifica
solo los bits seleccionados en la petición, preserva bits vecinos y padding, y
valida el eco del rango. La evidencia durable registra función, dirección,
ejercicio y regla, nunca los valores transmitidos. El editor permite elegir una
coil y estado activo/inactivo. FC23 se añadió en el avance siguiente; otras funciones siguen fuera del
alcance de la intercepción.

La revisión FC15 anterior pasó 132 pruebas focales de parser, API/scheduler,
colector y frontend, y 35 de Docker Gate. Tras añadir FC05, la suite combinada
de parser, API/scheduler, colector, frontend y Docker Gate pasó 170 pruebas.
El smoke Docker de tres contenedores confirmó que una
estación envía una coil apagada, la ruta interzona la modifica a encendida y el
servidor conserva el estado; también verificó evidencia durable, bloqueo del
camino directo y cero puertos publicados. Para repetirlo:

```bash
docker build -f plc/Dockerfile -t anvil/plc-s7:rf38-fc15-local plc
ANVIL_RF38_IMAGE=anvil/plc-s7:rf38-fc15-local \
  .venv/bin/python integration/modbus_interception_smoke.py
```

El humo elimina sus contenedores, redes y volumen temporales. FC05 también
pasó en el mismo smoke Docker: una solicitud de coil desactivada se reescribió
como activada, el servidor devolvió el eco correcto y mantuvo el estado; se
verificaron la evidencia durable, la ruta interzona y cero puertos publicados.
La imagen se construyó desde el checkout usando la base local que ya contenía
las dependencias:

```bash
docker build -f plc/Dockerfile --build-arg PLC_BASE_IMAGE=anvil/plc-s7:rf38-fc15-local \
  -t anvil/plc-s7:rf38-fc05-local plc
```

El smoke se repite con:

```bash
ANVIL_RF38_IMAGE=anvil/plc-s7:rf38-fc05-local \
  PYTHONPATH=plc:backend .venv/bin/python integration/modbus_interception_smoke.py
```

La prueba de navegador `integration/exercise_builder_ui.cjs` pasó el 2026-10-10
en Microsoft Edge:
configuró coils FC05/FC15 y sus estados booleanos, ejecutó el flujo con acciones
S7/Modbus y reescrituras FC03/FC15/FC16, y confirmó objetivos aprobados y limpieza.

## Intercepción de ejercicios Modbus FC22 — 2026-10-09

Las reglas `modbus_interception` aceptan FC22 para holding registers: el relay
cambia AND mask a `0x0000` y OR mask al UINT16 configurado, conserva Unit ID,
Transaction ID y dirección, y verifica que el eco del servidor coincida con la
petición modificada. La validación del modelo, editor, Docker Gate y auditoría
incluye esta función. El editor de ejercicios fue actualizado para seleccionar
FC22.

La suite focal de parser, ejercicios, trazas, frontend, Docker Gate y trazabilidad
SRS pasó 174 pruebas. La integración Docker `integration/modbus_interception_smoke.py`, con
`anvil/plc-s7:rf38-fc22-local`, también pasó: FC22 fijó el holding register en
42330 (`0xA55A`), comprobó el eco `0000a55a`, la lectura posterior, la evidencia
durable, el bloqueo directo entre zonas y cero puertos publicados. FC23 quedó implementado en el avance siguiente, documentado abajo. `integration/exercise_builder_ui.cjs` pasó en Edge contra backend y SQLite
temporales: guardó y ejecutó el ejercicio con la regla FC22 y confirmó objetivos
aprobados. Su `finally` eliminó el escenario y sus contenedores.

El 2026-10-09 se publicó además la actualización visual del yunque en el preview
reservado `http://localhost:8010/`. La imagen `anvil/backend:ui-hmi-map-compact-ux-20261011`
se derivó de la imagen ya desplegada y solo reemplaza `favicon.svg` y la referencia
de versión en `index.html`; así se conservó la base de código y el volumen
`anvil-rnf-preview-data`. `/api/ready` respondió `ready` y el HTML servido referencia
`anvil-forge-mark-20261011`. El reconciliador HMI, el anclaje adaptativo de flechas
y el CSS compacto ya estaban presentes en la imagen anterior de ese preview.

## RF-38 · intercepción de respuesta FC23 (2026-10-09)

FC23 ya puede configurarse en eventos `modbus_interception` y en el editor. El
modelo asocia el objetivo a un holding register existente. El parser valida
read start/quantity, write start/quantity, byte count, longitud y ambos límites
16-bit; el request completo pasa al servidor sin modificar. El correlator asocia
la respuesta por transaction/unit/function y solo modifica el registro del rango
leído que coincide con una regla. La parte de escritura continúa produciendo su
efecto normal en el datastore.

La suite focal de parser, ejercicios, trazas de auditoría, frontend y Docker Gate
pasó 150 pruebas; `test_srs_traceability` y las comprobaciones de sintaxis Python
/ JavaScript también pasaron. La suite focal pasó 150 pruebas, el parser PLC pasó 26 y `test_srs_traceability`
pasó su comprobación. `exercise_builder_ui.cjs` pasó en Edge: seleccionó FC23,
guardó y ejecutó la cronología hasta aprobar sus objetivos, y eliminó el escenario
temporal. El smoke Docker también pasó; para FC23 el cliente vio 49374 (`0xC0DE`)
y una lectura FC03 posterior confirmó que el servidor había almacenado 22136
(`0x5678`). Se comprobó auditoría durable, bloqueo directo interzona y cero
puertos publicados.

Después de las pruebas, RF-38 FC22/FC23 quedó publicado en el preview reservado
`http://localhost:8010/` con `anvil/backend:rf38-fc23-preview-20261009`,
`anvil/docker-api-gate:rf38-fc23-preview-20261009` y el runtime
`anvil/plc-s7:rf38-fc23-local`. El Docker Gate acepta ese runtime en su allowlist.
El backend y el Gate están healthy, `/api/ready` devuelve `ready` y el backend
sigue montando el volumen preexistente `anvil-rnf-preview-data` en `/data`. No se
recrearon los demás previews ni se desplegó un escenario de prueba persistente.


La compilación estricta de MkDocs no quedó verificada en este avance: la instalación
aislada en `/tmp` agotó el tiempo de espera al conectar a `pypi.org` (`ReadTimeoutError`,
15 s). No se instalaron dependencias dentro del checkout ni se generó un sitio a
partir de documentación sin validar.

## RF-38 · lectura de bits FC01/FC02 (2026-10-13)

Las reglas de intercepción admiten ahora FC01 para coils y FC02 para discrete
inputs existentes. El valor de sustitución es estrictamente 0 o 1. El relay
valida cantidad (1–2000), rango, byte count y longitud, correlaciona la
respuesta por Transaction ID/Unit ID/función y cambia solo los bits elegidos
en el payload LSB-first. Conserva los demás bits, incluido el padding. La UI
ofrece ambas funciones y un control booleano. El Docker Gate valida el comando
fijo y el colector puede asociar cada coincidencia a la regla/ejercicio.

Pasaron 162 pruebas focales de parser, ejercicios/API, frontend y Docker Gate.
El smoke real, ejecutado con `ANVIL_RF38_IMAGE=anvil/plc-s7:rf38-fc01-fc02-local`,
terminó con `result=passed`: FC01 y FC02 se observaron [1,0,1] antes, durante y
después de activar/retirar las reglas. El servidor conservó ambos valores; hubo
evidencia durable para las dos respuestas, bloqueo directo entre zonas y cero
puertos publicados. Los contenedores, redes y volumen efímeros de la prueba se
eliminaron en `finally`. El primer intento detectó una aserción antigua que
presuponía una sola evidencia en la cola; el segundo detectó una lectura del
registro anterior a la escritura en el cliente de prueba. Ambos fallos del
smoke quedaron corregidos y la tercera ejecución pasó completa.


## RF-38 · escritura combinada FC23 — 2026-10-13

FC23 permite ahora elegir si la regla sustituye el rango de lectura en la
respuesta (`phase: read`, predeterminado) o un punto del rango de escritura en
la petición (`phase: write`). Solo se alteran los registros configurados; las
lecturas, otros registros escritos y los límites de la ADU se conservan. Ambas
fases pueden seleccionar la misma dirección y producen evidencia de auditoría
`response` o `request` sin almacenar el valor. El editor ofrece el selector de
fase, y el Docker Gate limita `phase` a FC23.

Pasaron las suites focales: parser Modbus (30), gateway TCP (4), ejercicios API
(40), frontend (59) y Docker Gate (35), 168 pruebas en total. También pasaron
`py_compile`, las comprobaciones de sintaxis JavaScript y `git diff --check`.

El smoke Docker se ejecutó con una imagen PLC construida desde `plc/`, heredando
la imagen local `anvil/plc-s7:rf38-fc23-local` para evitar descargar una base
externa. Verificó FC23 `phase: write`: la estación envió `0x5678`, el gateway
lo sustituyó por `0xBEEF`, el servidor almacenó `0xBEEF`, y la cola durable
registró la petición con su regla/evento y sin valores. También pasaron las
regresiones FC01/FC02, FC05/FC15/FC16/FC22/FC23 lectura, aislamiento directo
interzona y cero puertos publicados. El preview en 8010 no se modificó.

El test browser `integration/exercise_builder_ui.cjs` ahora selecciona también
`phase: write` para FC23; queda pendiente ejecutar esa ampliación con Edge.

### Señales entre zonas Purdue · smoke Docker (2026-10-23)

Pasaron ambos modos de `integration/field_route_smoke.py` contra una API
autenticada temporal en `127.0.0.1:8014`: la ruta permitida confirmó HTTP,
tres enlaces frescos y el recorrido de la orden/retorno; la bloqueada confirmó
que no se crea gateway y que las tres calidades quedan `waiting`. En ambos
casos, el acceso directo entre zonas falló como se esperaba y no hubo puertos
de contenedor publicados.

La prueba detectó que Docker Gate no admitía los probes de ruta ni el reporte
de calidad del PLC. Se añadieron scripts de lectura fijos a la lista de exec
permitidos; el gate valida destinos privados y rechaza scripts alterados o
direcciones públicas. Pasaron las 39 pruebas del proxy. Se retiraron el stack
efímero y los contenedores de escenario; los previews permanentes no se
modificaron.

### RF-22 · tiempo lógico del motor de proceso (2026-10-23)

La física de cada tick ejecutado usa `cycle_ms` como delta lógico fijo; la
espera de la barrera y la carga del host solo afectan los tiempos de pared y
las métricas de retraso. Los slots vencidos se omiten sin avanzar un delta
adicional. El reloj lógico también controla sensores periódicos y retardo de
actuadores, y se expone en `process_cycle.simulated_time_seconds`.

Pasaron los 74 tests de `plc.tests.test_field_runtime`, incluidos
`test_process_physics_uses_fixed_logical_time_despite_wall_clock_jitter` y
`test_actuator_response_delay_uses_logical_time_not_wall_clock`, y los
248 tests de `plc/tests`. El smoke `field_multiplc_sync_smoke.py` pasó en Docker
con dos PLC, bomba y válvula, timeout stale/recuperación, `network_mode=none`,
sin puertos publicados, y confirmó que el tiempo lógico equivale a ticks por
periodo. La imagen temporal usó la base Python ya cacheada porque Docker Hub no
respondía; se borró al finalizar. MkDocs estricto pasó. No se reiniciaron
previews.

### RF-12 · revalidación de la consola HMI (2026-10-23)

Pasaron las 74 pruebas de `backend.tests.test_frontend` y las 19 de
`backend.tests.test_virtual_operations_api`, incluidas las comprobaciones de
reconciliación del DOM, preservación del sinóptico y controles bloqueados con
lecturas obsoletas, además de permisos y rutas de lectura/escritura HMI.
`integration/workspace_ui_smoke.py` pasó completo en Microsoft Edge con una API
local y SQLite efímera: selección de HMI, vistas del workspace, teclado,
formularios, navegación y controles adaptables. El harness terminó y limpió su
servidor/base temporal. No se ejecutó Axe-core, no se desplegó un escenario
Docker y no se modificaron previews.

### RF-20/21 · resistencia de tuberías por geometría y balance del tanque (2026-10-23)

`PipeField` conserva `loss_model: nominal` por defecto y añade `darcy_weisbach`
con diámetro, longitud y rugosidad. En esta versión inicial, el factor Haaland
calculado al caudal máximo se usaba como resistencia cuadrática. La prueba
independiente validaba el punto de operación y las regresiones cubrían tuberías
en serie y capacidad limitante. La revisión del 2026-10-26 cambió ese cálculo;
véase la sección RF-20/21 más abajo.
La misma suite halló y corrigió que una bomba reportase más caudal del que un
tubo limitado transportaba.

El motor ahora cuenta el rebose acumulado y la tasa del paso, limita extracción,
fuga y demanda al inventario disponible. Los tests nuevos verifican balance
volumétrico ante rebose y tanque casi vacío. Este límite consume fuga/demanda
antes de resolver el flujo de red del tick; los intercambios dentro de un mismo
paso no se distribuyen continuamente.

Pasaron backend 607/607 y PLC 252/252. `workspace_ui_smoke.py` pasó en Edge y
verificó configuración/persistencia de tubería en SQLite temporal.
`integration/field_darcy_pipe_smoke.py` pasó en Docker con dos tuberías en serie,
`network_mode=none`, filesystem de solo lectura y ningún puerto publicado:
76,071 L/min, 20 kPa de pérdida total y presión de salida 0 kPa. La prueba
trazabilidad pasó 3/3, MkDocs estricto compiló y `git diff --check` quedó limpio.
Se retiraron imágenes y contenedores temporales; no se modificaron previews.


### RF-40 · objetivos sobre telemetría del proceso (2026-10-23)

Los objetivos de ejercicio `field_value`, `field_trend` y `field_sequence`
pueden evaluar temperatura/rebose del tanque, concentración del reactor,
caudal y presión/pérdida en tuberías, distribuidores y colectores, además de
valores físicos de actuadores. Se alinearon los literales del esquema público y
una allowlist compartida por tipo de objeto, y se verificó la evaluación frente
a los campos de snapshot. Antes, temperatura figuraba en la allowlist pero el
modelo API la rechazaba; otros objetos de proceso no tenían propiedades
evaluables aunque sus snapshots las expusieran.

`backend.tests.test_exercises.ExerciseApiTests.test_process_telemetry_is_available_to_exercise_objectives`
crea un ejercicio con los tres tipos de objetivo, valida compatibilidad para
tanques, reactor, tubería, distribuidor y colector, y comprueba lecturas de
temperatura y concentración en el snapshot; una comprobación frontend confirma que el editor ofrece esas propiedades.
La suite backend completa pasó 610/610, incluyendo la prueba de que el catálogo
de propiedades del editor coincide con la allowlist del backend. `integration/workspace_ui.cjs`
se amplió con un recorrido que crea objetivos de valor y tendencia sobre la
presión de una tubería; el navegador no se ejecutó en este entorno porque no
están instalados Node ni Playwright. La trazabilidad pasó 3/3 y MkDocs estricto
compiló. Estos objetivos comparan el snapshot existente y no añaden persistencia histórica del contador
de rebose, que sigue reiniciándose al recrear el runtime.

Seguimiento RF-40 (2026-10-23): se corrigió la evaluación de objetivos
`expectation: "not_met"`. Antes, una condición prohibida observada mientras la
cronología seguía activa podía desaparecer antes del cierre y aprobarse en la
evaluación final. El motor persiste esa observación en el seguimiento del run y
continúa actualizándola mientras espera objetivos de duración. Las regresiones
`test_forbidden_field_condition_remains_failed_after_value_recovers`,
`test_forbidden_point_condition_remains_failed_after_output_recovers` y
`test_forbidden_trend_remains_failed_after_window_moves_past_it` reproducen
recuperación en campo/S7 y el avance de ventana de tendencia. Pasaron los tres
tests nuevos y la suite backend completa 613/613; `py_compile`,
`git diff --check` y el build de MkDocs con 79 referencias locales también
pasaron. No se ejecutó el smoke browser de ejercicios: faltan Node y Playwright
en este entorno. No se desplegó ni se modificaron previews.

### RF-26 · publicaciones por IP de host (2026-10-23)

La unicidad de los puertos publicados ahora se valida por el binding completo
`(external_host_ip, external_port)`. Así se siguen rechazando conflictos que
comparten IP y puerto, pero se permite reutilizar un puerto en IP locales
distintas, capacidad que ya admiten Docker y el bundle Compose. La validación
del escenario y el preflight de Docker aplican el mismo contrato.
`test_duplicate_external_service_ports_are_rejected_during_scenario_validation`
y `test_rejects_duplicate_published_ports_before_creating_network` cubren el
conflicto; `test_same_external_port_can_bind_to_distinct_host_ips` y
`test_same_published_port_is_allowed_on_distinct_host_ips` cubren el caso válido.
La suite backend completa pasó 615/615, `py_compile`, `git diff --check` y el
build de MkDocs con 79 referencias locales. No se desplegaron escenarios ni se
modificaron previews.
La comprobación Docker real usó `nginx:alpine` efímero en
`127.0.0.1:18088` y `127.0.0.2:18088`; ambos sirvieron HTTP en el mismo puerto.
Los dos contenedores se eliminaron al terminar.

### RF-28 · marca de tiempo inválida en métricas del canvas (2026-10-23)

El mapa ya valida que `resource_metrics_sampled_at` sea una fecha finita antes
de convertirla a ISO-8601 para el tooltip. Una muestra con fecha ausente o
inválida mantiene el renderizado y muestra que la hora no está disponible.
También se evita formatear CPU cuando llega un valor no numérico o infinito.
La regresión quedó cubierta ampliando
`test_runtime_canvas_displays_container_resource_metrics`; pasó el test
enfocado. En la revisión posterior de RF-18, la suite backend completa pasó
617/617, la trazabilidad 3/3 y MkDocs compiló con 79 referencias locales. No se
ejecutó una prueba en navegador real de esta regresión.


### RF-18 · catálogo modular de protocolos (2026-10-23)

Se añadió un registro común de perfiles de protocolo con transporte, rol,
estado y evidencia. `GET /api/scenarios/protocols` diferencia perfiles
implementados de los planificados e incluye el cliente RTU virtual de SCADA; adaptadores no pueden referenciar IDs
desconocidos ni perfiles planificados. Los perfiles previstos (OPC UA, DNP3,
IEC 60870-5-104, EtherNet/IP, PROFINET e IEC 61850) son solo roadmap y no se
exponen como capacidades operativas. Las regresiones cubren registro, rechazo
de perfiles incompletos y respuesta API. Las pruebas focales pasaron; la primera suite completa detectó y permitió corregir el permiso de lectura de la nueva ruta. Después del ajuste, la suite backend completa pasó 617/617. La trazabilidad pasó 3/3 y el build de MkDocs estricto incluyó 79 referencias locales.


### RF-13 · SCADA como cliente Modbus RTU virtual (2026-10-23)

El registro de capacidades de SCADA ahora declara el perfil cliente RTU virtual,
que ya estaba implementado mediante PyModbus SerialClient y el túnel raw TCP
privado. Se reconstruyeron imágenes temporales de Modbus y SCADA desde este
checkout con Docker Engine 29.8.1 y se ejecutó
`integration/modbus_rtu_smoke.py`: el cliente PyModbus verificó FC01–06, FC15/16,
FC22/23 y FC43/14; operaciones gestionadas, fallos/recovery, auditoría sin
valores, escritura de holding register iniciada por SCADA y su lectura desde
otro cliente, además de la adquisición de seis puntos RTU tras escrituras HMI.
El primer recorrido reveló un falso positivo en la aserción de auditoría, que
buscaba valores decimales incluso dentro del hash `trace_id`; ahora valida los
campos estructurados y excluye el hash opaco. El smoke repetido pasó y limpió su
escenario temporal. No se publicaron puertos del host ni se tocaron previews.
El túnel no representa un bus RS-485 eléctrico ni comunicación multi-drop.


### CA-03 · lazo cerrado SCADA–Modbus RTU–proceso (2026-10-23)

Se extendió `integration/modbus_rtu_smoke.py` con una bomba, una válvula
proporcional y un tanque independientes. SCADA escribió la coil de marcha y un
holding register con escala 0–10.000 → 0–100 % mediante su cliente RTU; el smoke
releyó el registro por otro cliente, verificó las escrituras en auditoría y
observó por API del runtime de campo apertura 77,77 %, caudal superior a
30 L/min y volumen del tanque creciente. La lectura SCADA posterior confirmó la
coil activa y seis puntos con calidad buena. La primera ejecución encontró que
la espera aceptaba un snapshot anterior a la escritura de marcha; se ajustó para
exigir coil activa antes de terminar. La repetición pasó. Se usó Docker Engine
29.8.1 y un escenario temporal eliminado al finalizar. El lazo usa RTU virtual
8N1 por túnel raw TCP, no bus RS-485 físico.
### RF-35 · fallo de ciclo de vida por nodo — 2026-10-26

`backend/tests/test_api.py::ScenarioApiTests::test_failed_node_lifecycle_is_audited_without_copying_docker_error_detail`
verifica que un error Docker durante `restart` devuelva HTTP 409, deje la operación
en el journal con estado reintentable (`pending`, con `attempts=1`) y agregue el
evento `scenario.node_lifecycle_failed` a la cadena del escenario. El evento
conserva node ID, acción, operation ID y categoría estable del error; no copia el
texto crudo comunicado por Docker, para evitar duplicar posibles datos sensibles.
También verifica que el endpoint de integridad valida la cadena después de añadir
el evento. La prueba usa un DockerManager simulado y valida el contrato API/auditoría, no la
recuperación real del daemon; esta continúa cubierta por smokes de Docker separados.
### RF-36 · telemetría visible en vivo — 2026-10-26

En el checkout actual pasaron `backend/tests/test_event_hub.py` (2 pruebas
focales): cambios de CPU y de healthcheck/calidad generan eventos de runtime
para el WebSocket. También pasó
`backend/tests/test_field_objects.py::FieldApiTests::test_field_values_api_preserves_runtime_diagnostics`,
que confirma que `/field/values` entrega diagnósticos del solver, ciclo y
sincronización al editor. `integration/field_ui.cjs`, ya ejecutado en Brave según
la validación del 2026-10-06, comprueba que el feedback de válvula cambia en el
mapa tras una escritura PLC y un fallo/restauración. Los smokes UI/Docker citados
son evidencia anterior; no se volvieron a ejecutar en este corte. RF-36 cubre la
vista de estado/valores mientras opera el escenario. Retención de históricos,
muestreo durante paradas y pérdidas al desbordar se registran como límites de
RF-13/RF-37, no como requisitos adicionales de esta vista en vivo.
### RF-39/RF-35 · apertura fallida del terminal participante — 2026-10-26

`backend/tests/test_auth.py::AuthenticationTests::test_failed_participant_terminal_open_is_audited_and_releases_station_lease`
pasó. Con usuario participant miembro del escenario y estación con acceso
explícito, simula un rechazo de Docker antes de aceptar el WebSocket. El socket
se cierra con código 1011, se registra `participant.terminal_open_failed` con
node ID, usuario, rol y categoría estable (sin mensaje crudo) y no se registra
`terminal_opened`. La prueba adquiere inmediatamente el mismo lease desde otro
worker simulado y lo libera. Verifica el contrato con manager simulado, no un
fallo de daemon real; el smoke `participant_terminal_smoke.py` sigue cubriendo la
apertura/cierre y desconexión abrupta en Docker real.
## RNF-15: auditoría de recuperación del healthcheck — 2026-10-26

Se amplió `test_node_runtime_audit_records_only_observed_state_transitions`
para recorrer y comprobar en orden la transición `running → exited → running →
unhealthy → healthy`. La prueba confirma que el detalle del fallo aparece solo
en la transición `unhealthy`, que la recuperación limpia el error y que varios
sondeos idénticos no duplican eventos. El endpoint ordena los eventos de más
reciente a más antiguo; la prueba invierte la lista para validar la cronología
real y evitar aserciones ambiguas por índice.
## RF-32: alcance del binding externo en el inspector — 2026-10-26

El inspector S7/Modbus ahora explica junto al control que la publicación está
desactivada por defecto, que `127.0.0.1` limita el acceso al host local y que
para clientes de otra máquina se debe seleccionar una IPv4 de interfaz y
restringirla con el firewall. También indica que S7/Modbus no autentican a sus
clientes. `test_s7_and_modbus_inspectors_allow_explicit_external_bind_ip`
comprueba estos avisos en el recurso JS servido por la aplicación. La capacidad
Docker de binding externo existe, pero su acceso desde otra máquina y la regla
de firewall siguen sin una prueba de integración en una segunda máquina.
## RF-32: protocolo desde un peer Docker del host — 2026-10-26

`integration/external_protocol_probe.py` pasó con
`ANVIL_VERIFY_BRIDGE_PEER=1`, Docker Engine 29.8.1 y las imágenes locales
`anvil/plc-s7:rf32-bindfix`, `anvil/modbus-tcp:dev` y
`anvil/protocol-ingress:rf32-bindfix`. Desde el proceso host, Snap7 completó
COTP, identidad/estado/servicios CPU y lectura/escritura de DB; PyModbus leyó y
escribió una coil. Dos contenedores cliente auxiliares separados, no-root y
restringidos, repitieron lectura/escritura contra `172.17.0.1`. El smoke salió
con código 0 y limpió escenario, clientes, redes y bindings temporales. No
construyó imágenes ni cambió tags, previews o servicios existentes.

Esta prueba valida el binding de otra interfaz del mismo host y un peer del
bridge Docker; no prueba una segunda máquina en la LAN ni su firewall.

## RNF-01: servicios Snap7 y espacios S7 desde el host — 2026-10-26

Se amplió `integration/external_protocol_probe.py` para que el PLC de prueba
declare canales M, I y Q y el cliente Snap7 compruebe lectura/escritura de M y Q,
lectura de I y lectura/escritura DB a través del binding loopback. El mismo
cliente consulta COTP, información/estado de CPU, order code, parámetros de
comunicación y protección; el probe comprueba también la identidad del perfil
seleccionado. PyModbus mantiene la comprobación de lectura/escritura de coil.
La ejecución local del 2026-10-26 pasó con Docker Engine 29.8.1 y las imágenes
`anvil/plc-s7:local-rf16-services`, `anvil/modbus-tcp:local-rf17-rtu` y
`anvil/protocol-ingress:local-rf16`. Resultado: perfil `s7-315-2-pn-dp`, estado
`S7CpuStatusRun`, PDU máximo 480, acceso Snap7 DB/M/I/Q y coil Modbus mediante
`127.0.0.1`; el smoke eliminó su escenario temporal. No construyó imágenes ni
tocó previews. M/I/Q solo están disponibles cuando el escenario declara esos
espacios. Este resultado verifica clientes Snap7/PyModbus en el mismo host;
no acredita acceso desde otra máquina, compatibilidad universal con herramientas
de terceros ni equivalencia con hardware Siemens.

## IF-05/RF-37: paquete integral de artefactos — 2026-10-26

El ZIP de evidencias incorpora ahora el bundle Compose del escenario (incluye
`docker-compose.yml`, `scenario.json`, referencias de imagen y guía), dentro del
inventario firmado por hash del manifiesto, junto con auditoría, logs, CSV SCADA
y el PCAP seleccionado cuando se solicita. Se mantienen también las descargas
individuales. `test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap`
pasó: abrió el ZIP exterior, verificó inventario/hash y auditabilidad, abrió el
ZIP de despliegue anidado y cotejó nombre/topología e inventario de imágenes; el
PCAP quedó incluido y verificable. Esta ruta usa el mismo tope de tamaño
descomprimido existente. No incluye las capas Docker de las imágenes; esas se
exportan aparte mediante `export-images.sh` desde el paquete Compose.

## RF-27: iniciar un nodo detenido — 2026-10-26

Aunque el endpoint y `DockerManager` ya aceptaban `start`, las pruebas de ciclo
por nodo ejercitaban restart/pause/resume/stop, pero no el reinicio desde estado
parado. Se añadió el paso stop→start en `test_node_lifecycle_acts_only_on_exact_scenario_node`
y en `test_node_lifecycle_is_scoped_to_deployed_scenario_and_audited`; ambas
comprueban la llamada Docker/estado `running`, el alcance al nodo del escenario
y la entrada de journal completada. Pasaron junto con las tres pruebas de
trazabilidad SRS (5 pruebas en total). No se alteró la lógica de ciclo de vida:
el cambio cierra una brecha de cobertura verificable.
## RF-38: recuperar interceptación tras reinicio del gateway — 2026-10-26

El scheduler identifica cada gateway inspector Modbus por ID de contenedor y
`StartedAt`, ambos obtenidos del Docker Engine. En cada ciclo de un ejercicio
con reglas activas, compara esa identidad con la observada cuando aplicó las
reglas. Si cambió, recompone las reglas desde el evento de cronología ya
aplicado y las reinstala en la ruta; no repite acciones de proceso ni avanza el
índice de eventos. La auditoría `security.modbus_interception_recovered` se
emite una vez por cambio detectado. Si no se puede verificar o restaurar la
ruta, el ejercicio falla explícitamente y ejecuta limpieza best-effort.

`test_modbus_interception_exercise_applies_audits_and_cleans_rules_on_cancel`
pasó con la simulación de diez reglas activas, pérdida de estado por reinicio,
rehidratación, segundo tick sin auditoría duplicada y cancelación que limpia la
regla restaurada. Además, se ejecutó el smoke end-to-end con Docker Engine
29.8.1 e imágenes locales ya disponibles (`plc-s7:ca07-audit-20261019`,
`scada:codex-ca01-20261019`, `modbus-tcp:ca07-audit-20261019`,
`protocol-ingress:ca07-audit-20261019`, `field:codex-ca01-20261019`).
`integration/exercise_smoke.py` reinició el gateway real después de activar una
regla FC03 y antes de restaurarla; el cliente PyModbus desde la estación
participante volvió a leer 65000 después de que el scheduler rehidratara la
regla. El índice de cronología siguió en 1, se registró una sola recuperación,
el segundo ciclo no duplicó el evento y la acción clear posterior quitó la regla.
El smoke completo pasó con score 100 y su `finally` detuvo/eliminó el escenario;
se confirmó que no quedaban contenedores con su prefijo ni redes con su etiqueta.
No se construyeron imágenes, y no se tocaron servicios de preview.

## RF-27: destrucción intencional de un runtime por nodo — 2026-10-26

Se añadió **Destruir runtime** al inspector para quitar el contenedor de un
nodo sin borrar su dispositivo ni configuración del escenario. La acción pide
confirmación, limita la eliminación a contenedores Anvil etiquetados para ese
escenario y nodo, conserva volúmenes y rechaza recursos de red como switches.
El journal y la auditoría registran la intención. El reconciliador deja el nodo
ausente hasta una acción manual **Reconstruir nodo ausente**/**Iniciar** o un
despliegue completo; ese despliegue cancela la marca de destrucción porque
recrea todo el plan.

Pasaron siete pruebas focalizadas: los dos casos de `DockerManager`, el flujo
API destruir→recrear y preservar configuración→detener→desplegar, la supresión
de recreación automática y la disponibilidad del control web. No se desplegó
esta versión. Además, `integration/node_destroy_smoke.py` pasó en Docker Engine
29.8.1 con tres contenedores efímeros aislados: eliminó el objetivo, mantuvo el
peer del escenario y un contenedor de otro escenario en ejecución, comprobó el
estado devuelto y limpió todos los recursos. No publicó puertos ni montó
volúmenes.
Se añadió `test_pending_operator_destroy_is_not_auto_recreated_while_recovery_retries`:
si Docker falla durante la recuperación de una intención `destroy` aún
pendiente, el reconciliador no programa una acción `recreate` que contradiga
la orden del usuario. La prueba también conserva la recuperación automática
normal para nodos cuya pérdida no fue intencional.

Se añadió `test_pending_node_operation_is_cancelled_after_scenario_stop` para
verificar que una intención durable no vuelve a iniciar un dispositivo tras
parar su escenario. La suite backend completa pasó **644 pruebas y 230
subtests**. `py_compile` de
los módulos de Docker, reconciliación, API, presupuesto, la regresión y el
smoke de Docker; además de `git diff --check`, también
pasaron. No se pudo ejecutar `node --check` porque Node.js no está disponible
en el entorno; la prueba frontend Python sí pasó.
`DockerManagerTests.test_modbus_route_interception_control_uses_only_fixed_nonroot_exec`
pasó y verifica lectura de la identidad desde el contenedor gateway exacto y
que el control de reglas siga usando un `exec` fijo no-root. No se desplegaron
runtimes ni se modificaron previews en esta prueba.
## RF-37: bundle de evidencias con consumo diferido de PCAP — 2026-10-26

La exportación de ZIP ahora lee/detiene las sidecars PCAP sin eliminarlas, añade
el evento `network.packet_capture_exported` en una transacción no confirmada y
construye el bundle. Si el build falla por tamaño, se cierra el spool, se hace
rollback del evento y la captura detenida queda disponible para reintentar. Tras
construir el ZIP y calcular su hash de manifiesto, se confirma el evento y se
consumen las sidecars. Si Docker no permite retirar una sidecar tras ese commit,
la respuesta conserva el ZIP, agrega `network.packet_capture_cleanup_failed` y
expone `X-Anvil-Capture-Cleanup: pending` para que el operador conozca la
limpieza pendiente.

`test_failed_evidence_bundle_keeps_selected_capture_and_does_not_audit_export`
provocó un límite 413, comprobó que no hubiera evento de exportación ni pérdida
de captura y reintentó correctamente, verificando el evento dentro del ZIP.
`test_evidence_bundle_packages_audit_scada_csv_and_selected_pcap` conserva la
verificación de manifiesto/inventario y contenido; los dos tests focales del
manager comprobaron consumo por defecto y staging no destructivo. Los tests API
seleccionados pasaron 3/3 y los del manager 2/2.

### RF-37 · verificación estricta y preservación del PCAP ante fallos — 2026-10-26

El verificador offline ahora rechaza claves duplicadas en JSON y formatos o
versiones de manifiesto que no reconoce, además de validar rutas, inventario,
tamaños y SHA-256. `backend/tests/test_evidence_bundle_cli.py` pasó 6/6. El
gestor Docker ya no consume sidecars cuando la lectura o validación PCAP falla;
`backend/tests/test_docker_manager.py` pasó los tres casos focales (consumo tras
éxito, staging diferido y retención ante PCAP inválido). La API cubrió bundle
correcto, fallo 413 con reintento, descarga directa y fallo simulado de retirada
de sidecar: 5 pruebas pasaron. También pasaron `py_compile`, los tests de
trazabilidad SRS (3/3), `git diff --check` y `mkdocs build --strict`. El fallo de
limpieza posterior a un commit no revierte la exportación válida: queda señalado
en auditoría/respuesta para que el operador pueda resolverlo.

El smoke Docker también se repitió con Engine 29.8.1 usando la imagen local
`anvil/plc-s7:ca07-audit-20261019` y una imagen capturadora temporal construida
desde `plc/Dockerfile.capture`. `integration/packet_capture_smoke.py` pasó tanto
la captura filtrada de pareja como la captura del bridge de segmento: encontró
la IPv4 del peer y TCP/102 en cada PCAP, verificó el evento de exportación
dentro del ZIP y confirmó que se retiraron ambas sidecars. El harness detuvo su
escenario aislado y eliminé la etiqueta de la imagen temporal. Esta es evidencia
local en Docker Linux; no es un resultado de GitHub Actions ni una verificación
en Docker Desktop/rootless.

Revalidación completa posterior al cambio: `PYTHONPATH=backend/tests:backend
.venv/bin/python -m pytest backend/tests -q` pasó **625 pruebas y 227
subtests**; `.venv/bin/python -m pytest docker_proxy/tests -q` pasó **39 pruebas
y 30 subtests**. La ejecución de backend sin `PYTHONPATH` no completó la
colección (`ModuleNotFoundError: test_api` desde `test_field_objects.py`); la
segunda invocación con el path de tests requerido completó sin fallos.

### RNF-09 · preflight de daemon Docker rootless — 2026-10-26

Se añadió `integration/rootless_preflight.py`, un comprobador de solo lectura
para helpers `newuidmap`/`newgidmap`, rangos `/etc/subuid` y `/etc/subgid`, y
la marca rootless consultada en el socket Unix explícito (`--socket` o
`$XDG_RUNTIME_DIR/docker.sock`). `test_rootless_preflight.py` y
`test_compose_rootless.py` pasaron 5 pruebas y 6 subtests. En este host el
preflight falló de forma esperada: no hay `newuidmap`/`newgidmap`, los rangos
subuid/subgid son ambos 65.536 y el socket `/run/user/1000/docker.sock` no
existe. `docker info` del contexto predeterminado informa opciones de seguridad
sin `rootless`, por lo que es un daemon rootful. No instalé paquetes ni cambié
el daemon. El preflight permite evaluar otro host/socket, pero no constituye
una prueba runtime rootless; esa validación continúa pendiente.

### RF-28 · presupuesto agregado de recursos — 2026-10-26

Antes de desplegar, Anvil escribe el estado `deploying` y suma en una misma
transacción SQLite los límites Docker de los escenarios activos. Esto reserva
capacidad entre workers que comparten DB; un plan inválido falla de forma
cerrada. Los estados `deploying`, `running`, `partial` y `error` cuentan; stop
exitoso libera capacidad. La política usa techos de límites configurados, no el
consumo instantáneo. Los presupuestos del host se pueden ajustar mediante
`ANVIL_HOST_MAX_NODES`, `ANVIL_HOST_MAX_MEMORY_BYTES` y
`ANVIL_HOST_MAX_NANO_CPUS`; los Compose exponen valores predeterminados 64, 4
GiB y 15 CPU-quota.

Pasaron `test_host_resource_budget_rejects_concurrent_scenario_limits_and_releases_on_stop`,
que rechaza un segundo escenario hasta detener el primero, y
`test_concurrent_workers_cannot_double_reserve_sqlite_host_capacity`, que
compite con dos sesiones SQLite independientes y solo deja reservar a una.
También pasaron las pruebas del presupuesto por escenario y de despliegue
fallido/reintento. La suite backend completa pasó **638 pruebas y 230
subtests**, con cuatro avisos de deprecación Starlette. No se modificaron los
previews.

## RNF-07 · mensajes de validación del preflight en español — 2026-10-26

`format_validation_errors` conserva el código y la ruta del campo, y presenta
mensajes en español para errores comunes de esquema: campos obligatorios,
campos no admitidos, tipos, límites numéricos, opciones, longitudes y valores
no finitos. Los validadores de dominio mantienen sus mensajes específicos. Las
pruebas API de escenario persistido inválido y despliegue 422 comprueban que
`devices[0].rack = -1` se muestra como «El valor debe ser mayor o igual que
0.» sin invocar Docker. Pasaron ambas pruebas focalizadas y la suite backend completa (**644 pruebas y
230 subtests**). `py_compile` y `git diff --check` también pasaron.

## RNF-05 · mapa de 100 nodos en Edge — 2026-10-26

`integration/map_performance_ui.cjs` pasó con 100 nodos mixtos y 99 enlaces,
cinco renders completos e interacciones en Microsoft Edge 156.0.4314.42. La
mediana de render fue 2.570 ms y el máximo/p95 2.828 ms; selección, zoom y
paneo tardaron 162, 153 y 405 ms. No hubo errores JavaScript, de consola ni
solicitudes fallidas. Se ejecutó contra una API local efímera, SQLite temporal y
un escenario de prueba eliminado por el propio smoke; no se usaron previews.

La medición detectó una aserción incorrecta en el smoke: esperaba encontrar el
nombre del nodo en `textContent` del inspector, aunque el inspector lo expone
como `value` del campo de nombre. El test ahora espera además la clase de nodo
seleccionado. `test_hundred_node_map_performance_smoke_measures_interactions_in_ci`
verifica esta condición para evitar la regresión. El requisito sigue parcial:
esta medición representa un solo host/navegador, y no acredita topologías de
cientos de nodos ni rendimiento en otros equipos.

## Binding de protocolos desde un peer del bridge Docker — 2026-10-26

`integration/external_protocol_probe.py` pasó con Docker Engine 29.8.1 y el
binding explícito `172.17.0.1`. Snap7 desde el host verificó COTP, servicios de
identidad/estado y lectura/escritura DB, M e I/Q; PyModbus verificó lectura y
escritura de coil. Dos clientes auxiliares no-root en contenedores separados
repitieron lectura/escritura S7 y Modbus desde el bridge por el binding
publicado. Se usaron imágenes locales existentes `anvil/plc-s7:demo-20261009-current`,
`anvil/modbus-tcp:demo-20261009-current` y `anvil/protocol-ingress:demo-20261009-current`;
no son builds de esta revisión. El harness terminó sin error de limpieza y una
consulta posterior no encontró clientes auxiliares de esta prueba. Esta prueba
verifica alcance desde otro contenedor del
mismo host; no prueba una segunda máquina, una LAN ni reglas de firewall.

## Validación del ACK de histórico SCADA — 2026-10-26

La suite `backend.tests.test_scada` pasó 23/23 en 2,937 s. La nueva regresión
`test_historian_does_not_acknowledge_a_batch_with_invalid_samples` entregó al
colector un timestamp malformado y comprobó que no se confirmara el cursor ni
apareciera una muestra en SQLite; en el ciclo siguiente entregó una muestra
válida, verificó persistencia y confirmó únicamente ese cursor. También pasó la
regresión existente de ACK perdido/idempotencia, que reintenta la misma muestra
sin duplicarla. La prueba nueva también repite el lote corrupto y comprueba una
única transición `protocol.read_failed`, seguida de `protocol.read_good`, sin
valores de proceso en la auditoría. La suite completa backend posterior pasó
649 pruebas en 67,496 s. La prueba usa API/SQLite efímeras y no modifica los previews.

La regresión `test_history_drop_accounting_survives_runtime_store_recreation`
pasó de forma aislada. Con una cola SQLite runtime de capacidad 1, generó dos
descartes, recreó el runtime conservando su archivo y confirmó que no se
duplicaba el total. Después eliminó solo la base temporal runtime para simular
un contador reiniciado, verificó el evento `scada.history_drop_counter_reset`
y confirmó que un descarte nuevo elevaba el total una sola vez. Esto valida el
contador durable, no estima las muestras pendientes que se perderían al borrar
externamente el volumen runtime.

## Rollback de reserva de recursos ante excepción inesperada — 2026-10-26

`backend.tests.test_host_resource_budget` y las pruebas de trazabilidad SRS
pasaron 5/5. `test_unexpected_audit_failure_rolls_back_reservation_and_destroy_tombstone`
simuló un fallo de escritura de auditoría después de modificar en la transacción
el estado de despliegue y una intención durable de destrucción. La misma sesión
se reutilizó para otra escritura y commit; tras ello, el escenario permaneció
`stopped` y la intención `destroy` siguió `completed`. La regresión habría
detectado cambios parciales que quedasen pendientes en una sesión reutilizable.
También pasaron `py_compile` y `git diff --check` de los archivos tocados. No se
desplegó ni se reinició ningún preview; esto valida el límite de transacción
SQLite, no una transacción atómica entre SQLite y Docker.
La compilación de documentación con MkDocs no pudo validarse en este entorno:
el `.venv` no tiene instalado el tema `material` configurado (`mkdocs build
--strict` abortó antes de procesar las páginas). No se cambió ni instaló ninguna
dependencia para esta comprobación.

## RNF-04 · deadline compartido con pinning de imágenes — 2026-10-26

El presupuesto temporal de la fase Docker comienza antes de resolver/fijar
imágenes y se pasa como el mismo deadline monotónico a `DockerManager.deploy`.
El pinning lo comprueba antes y después de las operaciones de imagen; el
despliegue comprueba el deadline antes de crear recursos y conserva sus
comprobaciones de redes, contenedores y healthchecks. La validación previa del
escenario ocurre antes de iniciar este presupuesto.

`test_image_pinning_checks_the_shared_deadline_between_docker_calls` verifica
que se aborte el pinning al vencer el deadline antes de retaggear la imagen;
`test_deploy_shares_one_deadline_between_image_pinning_and_runtime_creation`
comprueba que la API envíe el mismo valor a ambas fases. Las clases completas
`test_docker_manager`, `ScenarioApiTests` y la matriz SRS pasaron **164 pruebas**.
La deadline limita las comprobaciones entre llamadas; no puede interrumpir una
llamada síncrona al daemon Docker que se quede bloqueada. Tampoco incluye la
validación/preflight del modelo antes de iniciar la fase Docker. No se desplegó
ni reinició ningún preview.

## RNF-15 · recuperación manual de un nodo unhealthy — 2026-10-26

Se verificó la ruta de recuperación no destructiva para un runtime con healthcheck
fallido: el inspector ofrece reinicio individual, la API ejecuta lifecycle bajo
lease y registra el resultado en journal/auditoría, y Docker Manager espera a
que el contenedor vuelva a estado saludable. Pasaron las pruebas
`test_node_restart_waits_for_recovery_and_reports_failed_health`,
`test_node_lifecycle_is_scoped_to_deployed_scenario_and_audited` y
`test_inspector_exposes_individual_node_lifecycle_controls` (3/3). Un healthcheck
que sigue fallando queda visible para intervención; este control no promete
recuperación automática de fallos persistentes ni reconstruye la aplicación o
los datos internos del dispositivo.

## RNF-05 · arrastre de nodos y actualización de enlaces con 100 nodos — 2026-10-26

Se amplió `integration/map_performance_ui.cjs` para arrastrar un nodo central de
una topología mixta de 100 nodos/99 enlaces y comprobar antes de soltar el ratón
que cambia su posición y las dos líneas SVG Ethernet conectadas. La ejecución
pasó en Microsoft Edge 156.0.4314.42 contra Uvicorn/SQLite efímeros: tres renders
con mediana 2,855 ms y máximo/p95 3,169 ms; selección 140 ms, zoom 73 ms, paneo
368 ms y arrastre del nodo 324 ms. Todo quedó por debajo del límite configurado
de 5 s, sin errores de JavaScript, consola ni solicitudes. El smoke eliminó el
escenario temporal; no desplegó dispositivos Docker ni tocó los previews. Las
pruebas `test_hundred_node_map_performance_smoke_measures_interactions_in_ci`
y la matriz SRS pasaron 4/4. Esto acredita el host/navegador probado, no
topologías mayores ni fluidez equivalente en todos los equipos.

## RNF-15 · detección y recuperación de runtimes sin destruir pares — 2026-10-26

`integration/node_recovery_smoke.py` pasó contra Docker Engine 29.8.1 con una
API/SQLite efímeras. Desplegó dos PLCs sin publicar puertos, comprobó que el
estado y auditoría muestran la pérdida de un nodo, reinició solo el PLC principal
sin reemplazar ninguno de los contenedores, y verificó recuperación del journal
sin repetir un restart que Docker ya había aplicado. Después eliminó un PLC y
confirmó que el reconciliador lo recreó conservando el secundario; finalmente
eliminó ambos PLC y la red gestionada y verificó la reconstrucción completa,
con estado `running`, journal y auditoría. El smoke paró y borró su escenario,
base y recursos; no alteró los previews. Las cinco pruebas focales sobre
transiciones observadas, operaciones individuales, healthcheck fallido,
controles del inspector y coordinación con lease pasaron (5/5). La recuperación
reconstruye los recursos declarados, no repara estado interno corrupto de la
aplicación ni garantiza sanar un healthcheck persistentemente fallido.

## RNF-16 · recuperación de despliegue interrumpido — 2026-10-26

Cinco regresiones de rollback, aislamiento de recursos, lease vencido,
estado retryable y nuevo intento pasaron (5/5). La primera ejecución del smoke
no llegó a desplegar: este daemon ya tenía ocupada toda la ventana fija
`172.29.160.0/24–172.29.249.0/24`, y el tag predeterminado
`anvil/plc-s7:ci` no estaba instalado. Se amplió `choose_subnet()` en
`integration/deployment_recovery_smoke.py` para buscar un `/24` libre en
`10.0.0.0/8`; se repitió pasando por entorno la imagen local existente
`anvil/plc-s7:demo-20261009-current`, sin cambiar tags existentes ni construir
imágenes. El smoke pasó con Docker Engine 29.8.1: desplegó un PLC, simuló la
interrupción después de crear contenedor/red y antes de confirmar el estado,
y verificó que la recuperación del lease limpió recursos de ese escenario y lo
devolvió a `stopped`. El harness eliminó el escenario y su SQLite efímera. La
prueba acredita recuperación eventual e identificable; el daemon Docker y SQLite
no proporcionan una transacción distribuida, por lo que errores persistentes de
Docker se mantienen pendientes y requieren que el scheduler pueda reintentarlos.

## RF-08 · inventario mínimo configurable — 2026-10-26

Se ampliaron pruebas de contrato para enumerar explícitamente los adaptadores
mínimos configurables del catálogo de nodos y validar en un mismo escenario los
tipos independientes de campo: entradas digitales, alarma, motor, válvulas
on/off/proporcional, sensor analógico, bomba, VFD, tanque, tubería, distribuidor,
colector, calentador y reactor. Pasaron
`test_device_catalog_and_virtual_scenario_configs` y
`test_required_process_and_field_component_types_are_configurable` (2/2).
Esto confirma disponibilidad/configuración por esquema; no acredita fidelity
industrial avanzada. El switch sigue siendo el bridge L2 interno de Docker y el
VFD usa un modelo físico simplificado; VLAN, STP, routing y curva de par del
motor quedan fuera de esta capacidad.

## RF-04 · preflight y mensajes accionables — 2026-10-26

Pasaron once pruebas focalizadas (11/11) sobre errores de topología persistida,
conflictos/validación antes de Docker, avisos de actuadores sin lógica, entradas
PLC no consumidas, salidas no conectadas, segmentos físicos incompletos y
recorridos válidos, además del comportamiento del inspector/despliegue ante
avisos. La validación de esquema bloquea el despliegue con rutas de campo y
mensajes correctivos; los avisos de ingeniería se presentan antes del despliegue
y requieren confirmación para continuar. Los avisos no determinan si el proceso
es seguro ni infieren la lógica que el diseñador pretendía; el usuario conserva
la decisión sobre configuraciones incompletas intencionales.

## RF-09 · bloques funcionales de lógica S7 — 2026-10-26

La interfaz/modelo/runtime de PLC permite configurar histéresis ON/OFF, rungs
booleanos con NO/NC y ramas, R_TRIG/F_TRIG, TON/TOF/TP, memorias SR/RS, CTU y
secuencias one-hot, con entradas/salidas asignadas a componentes. Pasaron 69
pruebas de control PLC, configuración de adaptador, editor, mapa y trazabilidad.
También se construyó `anvil/plc-s7:codex-rf09-local` desde `plc/Dockerfile` con
un tag nuevo y `integration/control_logic_smoke.py` pasó con Snap7: verificó
entradas REAL/BOOL, histéresis, TON/TOF/TP, flancos de un scan, contacto NC,
prioridades RS/SR, CTU y secuencia one-hot. El smoke detuvo y limpió su escenario
Docker. Esto cubre el mecanismo configurable equivalente del SRS; no es un
editor Ladder/ST libre ni implementa toda la biblioteca IEC 61131-3, y no afirma
memoria o temporización certificada de PLC físico.

## RNF-09 · encuadre HTTP del gateway Docker — 2026-10-26

El gateway rechaza `Transfer-Encoding` (no implementa cuerpos chunked), cabeceras
`Content-Length` duplicadas o mal formadas y cuerpos mayores de 1 MiB. La
longitud se compara con el límite antes de convertirla a entero, evitando que una
cabecera de miles de dígitos cause una excepción. La regresión
`test_http_handler_rejects_ambiguous_or_malformed_request_framing` verifica
respuestas 400/413 y confirma que ninguna de esas solicitudes alcanza al daemon.
Pasaron las 40 pruebas de `docker_proxy/tests/test_policy.py`, las 3 pruebas de
trazabilidad SRS y `git diff --check`. Esto endurece el borde HTTP del proxy; no
mitiga la autoridad que un gateway comprometido podría ejercer sobre un daemon
rootful, ni sustituye la revisión independiente pendiente.

## RF-31 · mapa de puesta en marcha Modbus — 2026-10-26

La descarga CSV del perfil de dispositivo ahora añade, para cada punto Modbus,
el offset base cero, una referencia orientativa con ceros iniciales, y los
códigos de función de lectura/escritura compatibles con su espacio y permiso.
La prueba API `test_modbus_device_profile_preserves_resolved_addresses_and_access`
verifica coil, discrete input, holding register e input register, además de que
los puntos de solo lectura no exporten funciones de escritura. Pasaron esa
prueba y las tres de trazabilidad SRS (4/4). JSON sigue siendo el único formato
importable y el CSV no es un fichero de fabricante. Las referencias 0xxxx a
4xxxx son orientativas: los clientes pueden presentar direcciones base cero o
traducirlas de otra manera; hay que cotejarlas con la documentación del equipo.

## RF-10 · offsets explícitos para componentes S7 — 2026-10-26

Válvulas, motores, señales BOOL, sensores REAL, bombas y entradas remotas
aceptan `byte_offset` opcional y `bit_offset` en BOOL; los valores omitidos
conservan la asignación automática anterior. La reserva común detecta colisiones
con `io_channel`; REAL y caudal de bomba mantienen alineación a byte par, y la
bomba reserva mando BOOL más caudal REAL en `byte_offset + 2`. El inspector
expone esos campos y `s7Signals()` usa la dirección explícita al resolver
señales de origen para entradas remotas. Pasaron las cinco pruebas focales de modelo/adaptador, API, frontend y esquema
del runtime PLC; la repetición de las suites completas de adaptadores S7,
esquema PLC y frontend más la prueba API de colisión pasó 150/150. No implementa los
operandos simbólicos de TIA ni cambia la asignación por defecto de escenarios
guardados.

La verificación Docker/Snap7 pasó con un contenedor temporal
aislado: el runtime aceptó la configuración del adaptador, una escritura
modificó DB1.DBX2.3 sin alterar bits vecinos y el cliente leyó el sensor REAL
configurado en DB1.DBD8 dentro de su rango. El smoke elimina únicamente su
contenedor al terminar.

```bash
PYTHONPATH=backend .venv/bin/python integration/s7_explicit_address_smoke.py \
  --image anvil/plc-s7:rf10-address-local-20261026
```

La revisión completa del checkout encontró inicialmente que los nuevos
`byte_offset: null`/`bit_offset: null` se filtraban al API y a la conversión de
componentes PLC en objetos de campo. `PlcS7ConfigInput` ahora omite campos
opcionales sin valor al serializar; la migración también excluye nulos al
formar objetos de campo. Se actualizaron los datos de prueba del despliegue
SCADA para aceptar el argumento `deadline` del gestor. Tras esas correcciones,
pasaron las suites completas: 657 pruebas backend, 254 de runtime PLC y 40 del
gateway Docker.


## RF-20/21 · Darcy-Weisbach dependiente del caudal — 2026-10-26

El solver ya no congela el factor de fricción en el caudal máximo. Calcula la
pérdida Darcy al caudal candidato, usa `64/Re` para flujo laminar, Haaland para
flujo turbulento e interpola continuamente entre Reynolds 2300 y 4000. Las
pérdidas se resuelven por bisección en recorridos en serie y rutas de presión
compartida, respetando el límite de cada tramo. La configuración nominal no
cambia.

Las pruebas independientes comparan las pérdidas y caudales esperados, y
comprueban continuidad en ambas transiciones. El smoke Docker
`integration/field_darcy_pipe_smoke.py` se ejecutó con la imagen construida desde
este checkout; dos tuberías de 50 mm en serie dieron 74,260 L/min, 20 kPa de
pérdida y 0 kPa de salida, con `network_mode=none` y sin puertos publicados.
La suite PLC completa pasó 255/255 tras añadir el test de transición. La
continuación del 2026-10-26 añadió cabeza estática por elevación de tubería; su
prueba unitaria y el smoke Docker están documentados en la sección siguiente.
Sigue siendo un modelo estacionario de agua: faltan pérdidas de accesorios individuales, transitorios y caracterización contra hardware.


## RF-20/21 · pérdidas locales equivalentes en tuberías — 2026-10-27

Se añadió `minor_loss_coefficient` (K, adimensional, 0 por defecto) al modelo
de tubería. Con diámetro interior, el runtime suma `K·ρ·v²/2` Pa (convertida a kPa) tanto a la
resistencia nominal como a Darcy-Weisbach; el balance limita el caudal y el
snapshot informa la caída neta. La interfaz permite ajustar K y el diámetro.
La API mantiene el valor al exportar e importar/clonar escenarios.

`test_pipe_minor_loss_coefficient_limits_flow_and_reports_pressure_drop`
contrasta los modelos nominal y Darcy con balances analíticos independientes.
El smoke Docker `integration/field_darcy_pipe_smoke.py` pasó tres casos en un
contenedor sin red externa ni puertos: Darcy en serie (74,260 L/min), desnivel
(79,887 L/min) y K=1000 (52,734 L/min, 100 kPa). La imagen efímera y los
contenedores se retiraron al finalizar. K es una suma equivalente: no define
codos/tes individuales; lazos y otras topologías aún requieren solver nodal.


## RF-20/21 · circuito simple de recirculación con bomba — 2026-10-27

Las bombas ahora exponen una entrada física de succión en L/min. Para una ruta
simple depósito→tubería/válvula→succión de bomba y una ruta de descarga que
vuelve al mismo depósito, el runtime suma las resistencias de ambos recorridos
y resuelve el punto de operación por bisección. Propaga caudal y presión en los
dos lados de la bomba; la prueba comprueba la igualdad entre entrada/salida del
depósito y la presión al retorno.

Pasaron test_single_pump_tank_recirculation_balances_suction_and_discharge_pressure,
la validación del puerto en el modelo/API y el smoke Docker
integration/field_darcy_pipe_smoke.py con imagen recién construida, aislada con
network_mode=none y sin puertos publicados. Obtuvo 98,773 L/min; la presión de
retorno coincidió con 19,6133 kPa del depósito. Los circuitos múltiples,
ramificados y con varios depósitos siguen requiriendo un solver nodal general.


## RF-22 · mando PLC de la recirculación simple — 2026-10-27

`test_plc_command_starts_and_stops_closed_pump_recirculation` envía dos frames
del PLC al bridge de campo y verifica la transición de bomba/parada, el caudal
de succión y el balance de entrada/salida del depósito.
`integration/field_darcy_pipe_smoke.py` construyó una imagen nueva y repitió la
prueba en `network_mode=none`, sin puertos publicados: la bomba arrancó a
98,773 L/min y la orden de parada devolvió caudales y transferencias a cero.
Además, `integration/field_smoke.py` verifica el ciclo mediante un cliente
Snap7 real: el cliente cambia la entrada REAL del PLC, la regla ON/OFF escribe
DB1.DBX0.1 y el puente gobierna la bomba. Se leen el feedback BOOL y el caudal
REAL desde el DB; se observó 98,77 L/min al arrancar y cero al parar. El smoke
completo también pasó sus comprobaciones de Modbus, fallos y recuperación.


## RF-38 · auditoría durable antes de reescribir Modbus — 2026-10-27

La ejecución de las suites completas descubrió una carrera en el relay inline:
el cliente podía recibir una respuesta alterada antes de que SQLite confirmase
el evento durable. `plc/tcp_gateway.py` ahora persiste el evento antes de enviar
la ADU reescrita y cierra el flujo si el almacenamiento falla. Dos regresiones
comprueban orden y fallo cerrado.

La suite completa pasó con backend 661/661, runtime PLC 269/269, gateway Docker
41/41 y trazabilidad SRS 3/3. `integration/modbus_interception_smoke.py` también
pasó con una imagen de PLC construida desde este checkout: cubrió reescrituras
FC01/02/03/05/06/15/16/22/23, conservación del valor original para lecturas,
persistencia del valor forzado en escrituras, auditoría durable, bloqueo directo
interzona y cero puertos publicados. La imagen y los contenedores efímeros se
crearon con etiquetas/redes únicas para esta prueba; sus contenedores y redes se
limpiaron. Los previews no se modificaron. El checkout continúa local, sin
commit ni push.
# Solver hidráulico nodal (2026-10-27)

Se añadió un solver estacionario MNA para redes hidráulicas compatibles e
integración parcial con `FieldEngine`. El motor lo usa en bifurcaciones
acíclicas compatibles (incluidos ramales nominales de una bomba y un distribuidor
`pressure_balanced`) y algunos grafos cíclicos. También admite tuberías Darcy en
ramas compatibles y el acoplamiento de dos bombas (curva cuadrática y cabeza
constante) a través de un colector y un divisor de presión equilibrada. También
resuelve una aspiración desde depósito a una bomba que alimenta ramales paralelos.
Los recorridos acíclicos simples y las topologías aún no cubiertas mantienen el
camino de compatibilidad. Las pruebas unitarias cubren resistencias, cabeza
estática, curvas de bomba, límites y redes singulares; las regresiones de runtime
comprueban el reparto paralelo, la contrapresión de receptores, el flujo inverso
y su efecto en el volumen.

`integration/field_parallel_recombined_smoke.py` pasó usando la imagen
`anvil/field:nodal-local-20261027`, construida desde el `Dockerfile.field`
actualizado para copiar también `hydraulic_solver.py`. El smoke incluyó la nueva
red paralela nominal (50 L/min conservados, 33,3328/16,6672 L/min durante el
llenado), los dos modos de curva de bomba, receptores con distinta presión y
fuentes múltiples. Todos los contenedores usaron `network_mode=none`, cero
puertos publicados y se eliminaron al terminar. El primer intento reveló que
faltaba copiar el módulo Python y que la tolerancia de la prueba debía considerar
la evolución de niveles; ambos problemas se corrigieron antes del pase final.

Verificación: `PYTHONPATH=plc .venv/bin/python -m unittest discover -s
plc/tests -v` pasó **275 pruebas**; `ANVIL_CLEANUP_ORPHANS=false
.venv/bin/python -m unittest discover -s backend/tests -p
test_srs_traceability.py -v` pasó **3/3**. `python3 -m py_compile` para el
solver, adaptador y pruebas, `git diff --check` y `.venv/bin/python -m mkdocs
build --strict` pasaron. El comando `mkdocs` simple no está en el `PATH`, pero
el entorno `.venv` del repositorio sí lo contiene y se usó para compilar.
No se actualizaron previews ni se publicaron cambios. RF-20/21 continúan
parciales: quedan succión acoplada, topologías de varias fuentes fuera del caso
acotado ya cubierto, límites unilaterales completos, caracterización geométrica
y dinámica transitoria.

### Ampliación del solver nodal: Darcy y varias bombas

El solver evalúa la pérdida Darcy al caudal que está resolviendo y usa la
inversión de esa ley para iniciar la solución no lineal. El adaptador nodal la
usa en ramas compatibles y habilita el caso de dos bombas con un colector y un
divisor `pressure_balanced`. La proyección del colector informa ahora su presión
de salida, coherente con la presión de entrada de la ruta común. El test de
Darcy calcula la referencia por bisección independiente; las regresiones de
runtime verifican equilibrio y conservación, y la prueba de varias fuentes
afirma que se usó realmente el solver nodal.

La suite PLC completa pasó **277/277**. El smoke Docker volvió a pasar siete
topologías en `anvil/field:nodal-suction-local-20261027`: incluyó ramas nominales,
Darcy, límites de caudal, receptores con diferente presión estática y dos
bombas (38,557 + 13,797 L/min de entrada; 30 + 22,354 L/min a los depósitos),
además de aspiración acoplada (93,362 L/min desde el depósito y a la bomba;
62,241/31,121 L/min llegan a los receptores).
Los contenedores corrieron aislados con `network_mode=none`, sin puertos
publicados, y se eliminaron al terminar. La imagen temporal local se retiró.
No se actualizaron los previews ni se publicaron cambios.

### Restricciones unilaterales del solver (2026-10-27)

Las ecuaciones nodales validan el sentido del residuo de presión al activar un
límite mínimo o máximo. Se añadieron regresiones para una bomba limitada a
5 L/min, una tubería cuyo caudal de operación queda bajo el máximo y una
restricción inferior de cero que evita el flujo inverso. La suite PLC completa
pasó **278/278**. El smoke Docker vuelve a cubrir el ramal Darcy limitado a
5 L/min dentro de las ocho topologías, con `network_mode=none` y sin puertos
publicados. La resolución de restricciones activas múltiples y los transitorios
siguen fuera de esta cobertura.

### Ciclo Darcy con aspiración acoplada (2026-10-27)

La prueba `test_nodal_solver_resolves_recirculating_process_without_pump_suction_port`
configura un retorno desde la descarga de una bomba, a través de tubería Darcy y
un depósito, hacia la aspiración de la misma bomba. Verifica que el flujo de
aspiración y los caudales del depósito se conservan y contrasta las pérdidas de
los dos tramos con una referencia Darcy independiente.

`integration/field_parallel_recombined_smoke.py` incluye el caso
`darcy-recirculation`. El smoke completo de ocho topologías pasó en una imagen
construida desde este checkout. Los contenedores usaron `network_mode=none`, sin
puertos publicados. El ciclo midió 172,423 L/min; las pérdidas Darcy fueron
88,366 kPa en alimentación y 11,634 kPa en retorno. El depósito recibió y
entregó el mismo caudal. La imagen temporal local se retiró tras la verificación.
Este resultado cubre el ciclo descrito; no demuestra convergencia para grafos
cíclicos generales ni para múltiples ciclos acoplados.

### Tres límites de caudal simultáneos (2026-10-27)

`test_multiple_parallel_flow_limits_activate_together` resuelve una bomba y
tres tuberías Darcy con capacidades 5, 7 y 11 L/min. Los tres topes quedan activos a la vez,
la presión común es 200 kPa y el caudal de la bomba conserva los 23 L/min de la
suma de ramas.

El modo `multiple-active-bounds` de
`integration/field_parallel_recombined_smoke.py` valida el mismo caso a través
del `FieldEngine` dentro de Docker. El smoke completo pasó **9 topologías**, con
`network_mode=none` y cero puertos publicados. Esta prueba cubre máximos
simultáneos en ramas paralelas Darcy; no valida un conjunto arbitrario de cotas
inferiores/superiores activas ni transitorios.

### Varias bombas comparten el límite del depósito de aspiración (2026-10-27)

`test_shared_tank_outlet_limit_couples_multiple_pump_suctions` conecta dos
bombas a un mismo depósito fuente y verifica que el caudal combinado respeta
`outlet_flow_lpm` y el inventario disponible. Con cabezas de 100 y 150 kPa, un
límite configurado de 90 L/min produce el reparto 39,444/50,556 L/min. En un
paso de 60 s, el tanque dispone de solo 50 L: la salida combinada baja a
50 L/min, el inventario llega a cero y el paso siguiente deja de alimentar las
bombas y receptores.

El modo `shared-tank-pump-suction` de
`integration/field_parallel_recombined_smoke.py` repite el escenario en Docker.
Con salida configurada a 100 L/min, mide 45 y 55 L/min en las bombas y conserva
100 L/min hacia los receptores.
El smoke completo de diez topologías pasó con `network_mode=none` y sin puertos
publicados. El alcance cubre varios consumidores del mismo puerto de un tanque;
no representa todavía topologías hidráulicas generales.


### RF-12 · auditoría Axe del sinóptico HMI (2026-10-27)

Se amplió `integration/workspace_ui.cjs` para ejecutar de nuevo la comprobación de
accesibilidad de Axe después de renderizar valores, objetos y enlaces del
sinóptico en la consola HMI. El workflow CI instala Axe-core 4.14.0 y entrega su
ruta al smoke. El 2026-10-27 pasó `integration/workspace_ui_smoke.py` usando
`mcr.microsoft.com/playwright:v1.55.0-noble` y Chromium, con Axe-core 4.14.0. El
recorrido completo, incluida la HMI con sinóptico en escritorio y móvil, terminó
sin infracciones WCAG 2 A/AA. El servidor API y SQLite fueron temporales y se
limpiaron; no se usaron previews. Este es un resultado local, no una ejecución de
GitHub Actions ni certificación general de accesibilidad.


### RF-20/21 · receptor por encima de la altura de cierre (2026-10-27)

El adaptador nodal ya no abandona la topología cuando una rama termina en un
tanque cuya presión estática supera la altura de cierre de las bombas. El solver
activa el límite unilateral de caudal cero en esa rama y conserva el balance de
la alcanzable. `test_parallel_pump_branch_with_unreachable_tank_head_gets_no_flow`
además afirma que se usó la solución nodal. Pasaron los 96 tests de
`test_field_runtime.py`. El smoke Docker `field_parallel_recombined_smoke.py`
pasó 12 topologías aisladas (`network_mode=none`, sin puertos publicados),
incluyendo el receptor a 490,3325 kPa: rama alcanzable 50 L/min, rama alta 0 y
caudal de bomba 50 L/min. Los contenedores y la imagen temporal propia del smoke
se limpiaron. Esta ampliación cubre ese límite en ramas paralelas; no convierte
el adaptador en un solver hidráulico general ni modela transitorios/NPSH.
