# Modelo de proceso físico

## Qué significa «proceso» en Anvil

El **proceso** es la parte que representa cómo cambian las magnitudes de una
planta: por ejemplo, el caudal que entra en un depósito, el nivel que sube y
la medida que entrega un sensor. Es diferente de la **lógica de control** del
PLC y de la **comunicación** S7/Modbus. El proceso consume órdenes/estados de
actuadores y produce medidas; las conexiones de señal llevan esos valores al
controlador y las peticiones del protocolo permiten que clientes los lean.

En el modelo actual, una **conexión física** une puertos de proceso compatibles;
una **conexión de señal** une el puerto de un sensor/actuador con un punto de
E/S de un PLC/Modbus. Para que el ciclo esté cerrado, se pueden necesitar ambas
relaciones además de la lógica del controlador. El objeto bomba no arranca solo
por estar conectado a un depósito: necesita que su puerto `command` reciba una
orden. Tampoco una tubería crea una señal de entrada al PLC.

Las unidades ayudan a interpretar la magnitud: `L/min` es caudal volumétrico,
`L` volumen, `%` fracción de llenado, `kPa` presión, `°C` temperatura y `kW`
potencia térmica. Los modelos reducidos
pueden usar supuestos y límites distintos a la ingeniería de una planta. Las
propiedades exactas de cada objeto están en [Elementos de campo](FIELD_OBJECTS.md).

El runtime de campo simula estados y señales de elementos independientes. Su
objetivo es permitir pruebas de integración y ejercicios coherentes: una
entrada puede accionar la lógica del PLC, cambiar el actuador y afectar una
medida física que vuelve al PLC.

### Ejemplo: de la magnitud física a una lectura S7

Si una bomba llena un tanque, el runtime calcula el caudal de entrada y
actualiza el volumen/nivel según el balance y el tiempo. Un sensor configurado
en modo `process` obtiene su lectura del nivel y la entrega por su puerto
`value`. La señal lleva ese valor a una entrada del PLC. El PLC puede evaluarlo
con un bloque ON/OFF y mandar una salida; otra señal lleva la salida a
`pump.command` o `valve.command`. El actuador cambia el caudal modelado, que
vuelve a modificar el nivel. Finalmente, una HMI o cliente Snap7 consulta la
dirección de entrada del PLC.

Este bucle tiene proceso, instrumentación, control, señal y protocolo. El
protocolo no calcula el tanque; el sensor no ejecuta la lógica; y la conexión de
red entre HMI y PLC no cablea el campo. Si la HMI presenta un valor equivocado,
compara sucesivamente el nivel del proceso, la lectura de sensor, el canal PLC
y la respuesta S7. El [tutorial](tutorial.md) muestra cómo construirlo en el
editor.

## Estado y puertos

Cada objeto tiene un ID, un tipo, un nombre, propiedades y posición. Los puertos
definen dirección, tipo y unidad. El tipo `BOOL` no se conecta a un `REAL` sin
conversión; una lectura en porcentaje no debe conectarse como presión. Los
puertos compatibles se enumeran en [FIELD_OBJECTS.md](FIELD_OBJECTS.md).

El grafo usa colecciones diferentes para conexión de señal y conexión de
proceso. La API valida referencias, puertos, unidades, repetición de IDs y
entradas con múltiples fuentes. Las conexiones físicas no crean direcciones de
protocolo ni privilegios de escritura.

## Cálculo de nivel y caudal

El volumen del depósito cambia con el balance entre entrada, salida, demanda y
fuga. El caudal se expresa en L/min; el nivel se limita entre cero y la
capacidad. Una bomba activa entrega el caudal disponible dentro de los límites
del modelo. La válvula on/off limita el flujo a su caudal nominal y lo bloquea
cuando está cerrada. La capacidad actual de una proporcional es su caudal
nominal por el porcentaje de apertura; ese límite se aplica también a la fuente
antes de reportar el caudal, para conservar el balance en el camino. Por
ejemplo, una válvula nominal de 80 L/min al 25 % deja pasar hasta 20 L/min. El
retardo/fallo determina cuándo se aplica la posición modelada. Esto no calcula
la curva de caudal frente a presión (Cv) de una válvula real.

Cuando varias ramas salen de `tank.outlet`, el límite configurado
`outlet_flow_lpm` se aplica a la suma de los caudales. En topologías admitidas
por el solver nodal, la capacidad compartida participa en el punto de operación
de las bombas: no se calcula un caudal independiente por rama para recortarlo
después. `test_shared_tank_outlet_limit_couples_multiple_pump_suctions` verifica
dos bombas con cabezas distintas, conserva el caudal hasta los receptores y
comprueba que el agotamiento del inventario reduce la salida combinada a cero.
El modelo solo cubre esta topología compatible; no representa aún una red
hidráulica general.

En cada paso de simulación de duración `dt` segundos, el volumen nuevo es el
volumen anterior más `(caudal_entrada - caudal_salida - demanda - fuga) × dt / 60`,
limitado entre cero y la capacidad. La división por 60 convierte L/min en
litros por segundo de simulación. Demanda y fuga se cuentan solo mientras el
depósito tiene líquido. Esto es un balance de volumen concentrado, no una
simulación de tuberías con propagación y retardo.

El depósito añade una temperatura uniforme `T` (°C). Para volumen existente,
caudal entrante `Qin`, temperatura de alimentación `Tin`, temperatura ambiente
`Tamb` y coeficiente de pérdida térmica `k`, el runtime integra
`dT/dt = (Qin/V)(Tin − T) − k(T − Tamb)` con la solución exacta por paso.
`Qin` se expresa en L/min, `V` en L y `k` en 1/min; se usa el volumen al inicio
del paso. Si el depósito está vacío y entra líquido, su temperatura pasa a
`Tin`. Si no hay entrada, el calor se disipa exponencialmente hacia `Tamb`;
con `k=0` conserva temperatura salvo que entre caudal a otra temperatura.
Conecta el puerto `temperature` a un sensor `process` en °C para observarla
desde el PLC/Modbus. Es mezcla perfecta y una ley térmica lineal: no modela
gradientes, conducción, evaporación ni cambios de fase.

### Calentador on/off del depósito

Un objeto `heater` recibe un mando BOOL en `command`. Mientras su estado físico
está activo y sin fallo, entrega su potencia configurada en `max_power_kw` por
el puerto `heat` (kW). Para que afecte al proceso, conecta físicamente
`heater.heat → tank.heat_input`; para controlarlo, conecta una salida BOOL del
PLC o una coil escribible a `heater.command`. Son dos conexiones distintas:
el cable de señal transporta el mando, y el enlace de proceso transfiere la
potencia al depósito. El sensor puede enlazarse a `tank.temperature` (°C) y
después a una entrada del PLC. El puerto `heater.heat` también devuelve como
REAL la potencia instantánea (kW), por si el controlador o la HMI necesitan
leerla.

Para un volumen líquido `V` en litros y potencia `P` en kW, el aporte térmico
se aproxima como `P × 60 / (4.186 × V)` °C/min. Se usa el calor específico del
agua (4.186 kJ/kg·°C) y 1 L ≈ 1 kg. El runtime integra ese aporte junto con la
mezcla de entrada y las pérdidas lineales. Sin líquido no se acumula calor; al
entrar líquido en un depósito vacío, se toma la temperatura de alimentación.

`test_plc_commanded_heater_adds_configured_power_to_tank_temperature` comprueba
que la orden del PLC activa el aporte, eleva la temperatura y actualiza la
lectura del sensor; también verifica que un fallo elimina el aporte. La prueba
Docker `field_valve_balance_smoke.py` repite el recorrido en un runtime aislado.
El calentador es ideal y entrega potencia constante: no representa eficiencia,
inercia del elemento, histéresis, límites de temperatura, protecciones
eléctricas ni distribución espacial del calor. Las protecciones deben formar
parte de la lógica del escenario.

Para cerrar el lazo con la lógica ON/OFF del PLC, conecta
`tank.temperature → medición del sensor process → sensor.value → entrada REAL del PLC`, configura el bloque
ON/OFF para esa entrada y enlaza su salida BOOL a `heater.command`. Mantén
`heater.heat → tank.heat_input` como conexión física. En cada scan, el PLC lee
la muestra de temperatura, evalúa consigna e histéresis y entrega el mando al
ciclo de campo; la energía modifica la temperatura que recibe el scan siguiente.
La prueba
`test_closed_loop_plc_logic_controls_field_heater_from_temperature_feedback`
ejecuta la lógica ON/OFF real, el ciclo de PLC y `FieldEngine` con reloj
determinista; confirma encendido por temperatura baja, apagado al superar la
banda y lectura de vuelta. Esta prueba compone ambos runtimes en proceso; la
separación de contenedores y transporte HTTP del bridge se verifica por sus
pruebas propias, no por esa regresión concreta.

El modelo de presión es concentrado y estacionario. Los recorridos acíclicos
simples mantienen el asignador de compatibilidad: calcula cabeza de
bombas/variadores y pérdidas, y propaga el proceso en una pasada. Las
bifurcaciones compatibles y algunos circuitos cíclicos pasan por el solver
nodal descrito a continuación. Los grafos cíclicos que no admite ese solver
repiten la propagación hasta que caudales y entradas quedan estables dentro de
una tolerancia absoluta/relativa de `1e-9`, o hasta `número de conexiones
hidráulicas + 1` pasadas; si no converge, el runtime conserva el último estado
acotado y lo marca como no convergido.

El solver nodal construye un sistema de presiones de unión y caudales de
elemento con conservación de masa,
ley cuadrática de resistencia, cabeza estática, curvas constante/cuadrática de
bomba y límites duros de caudal. Las tuberías Darcy-Weisbach calculan la pérdida
según el caudal, con `64/Re` en régimen laminar, Haaland en turbulento e
interpolación entre ambos; incluyen también el coeficiente de pérdidas locales.
Las capacidades mínima/máxima se tratan como restricciones unilaterales: el
límite solo permanece activo si el residuo de presión empuja el flujo fuera del
intervalo. Resuelve las ecuaciones con Newton amortiguado y eliminación
Gaussiana con pivoteo. Los depósitos fijan presión hidrostática
en cada puerto; se admiten caudales pasivos inversos y se contabilizan en el
balance de volumen. Sus casos acíclicos verificados incluyen ramas paralelas
de una bomba hacia dos depósitos y un distribuidor `pressure_balanced` con
receptores a distinta presión estática. Los ciclos compatibles con tuberías
nominales y Darcy se prueban en
`test_nodal_solver_resolves_recirculating_process_without_pump_suction_port`.
`plc.tests.test_hydraulic_solver` cubre ecuaciones, límites y flujo inverso.

La cobertura aún es parcial: los recorridos acíclicos simples siguen en el
asignador existente. Una aspiración conectada a un depósito y una red de descarga
ramificada se resuelven conjuntamente por nodos; también siguen disponibles los
circuitos simples de aspiración del camino anterior. Se admiten tuberías
Darcy-Weisbach en bifurcaciones y ciclos compatibles. Entre los casos verificados hay
dos bombas (una cuadrática y otra de cabeza constante), un colector, un divisor
`pressure_balanced` y receptores con distinta presión estática. El adaptador usa
tubería nominal, válvula,
reactor, colector, distribuidor en modo `pressure_balanced`, bomba/VFD y
fronteras de tanque. No modela NPSH, válvulas antirretorno, accesorios
individuales, dinámica transitoria ni todos los casos límite de saturación.
La integración con el catálogo físico no es todavía un solver nodal general
del producto. Ante una topología no compatible o un fallo de convergencia se
conserva el resultado del asignador/propagador de compatibilidad.
Si las ramas de una misma bomba o variador vuelven a un colector, la capacidad
de la tubería común posterior limita el total antes de repartir el caudal. El
reparto conserva las capacidades relativas de las ramas. Para colectores en
serie, el solver admite una cadena acíclica en la que cada etapa recibe el flujo
de la etapa anterior y una o más ramas locales con bombas/VFD; cada rama y cada
tramo entre colectores debe ser una ruta simple de tuberías, válvulas o reactores,
y la última etapa debe terminar en una ruta simple a un depósito. Con al menos
dos fuentes de bomba/VFD, el runtime busca un único punto de operación que
acopla las presiones de todos los colectores para bombas de cabeza constante,
bombas cuadráticas y VFD: la pérdida de cada tramo intermedio
depende del caudal acumulado aguas arriba y modifica el punto de trabajo de las
bombas de las etapas siguientes. `test_quadratic_sources_share_pressure_across_serial_collectors`
y el caso correspondiente en `field_valve_balance_smoke.py` verifican una red
de tres bombas, dos colectores y pérdidas distintas. En un solo colector se
aplica la misma contabilización para una rama limitada con bomba cuadrática y
otra fuente; `test_quadratic_and_constant_head_pumps_share_a_parallel_header`
y el smoke Docker verifican el caudal tope y la presión de salida de esa rama.
El solver de cabeza compartida también cubre colectores alimentados únicamente
por bombas de cabeza constante: `test_constant_head_pumps_share_a_pressure_coupled_header`
comprueba 25 L/min por rama, 50 L/min total y la presión común de 10 kPa.
La misma prueba inyecta y retira un fallo de bomba: el caudal de la averiada cae
a cero, la restante recalcula su punto de operación y el flujo se conserva hasta
el tanque; al restaurarla vuelven los 25+25 L/min.
Las combinaciones simples de dos bombas/VFD en un colector se detallan en la
trazabilidad RF-20/21.

Para una topología acíclica acotada, una bomba de cabeza constante o un VFD
también puede alimentar varios recorridos independientes con pérdidas que
terminan en el mismo colector y comparten una ruta final simple a un depósito.
El runtime busca por bisección la presión común: invierte por separado la
curva de pérdida de cada rama (incluido Darcy–Weisbach), suma los caudales y
los contrasta con el caudal que admite el colector y su ruta final. Los límites
nominales de rama siguen siendo restricciones duras y su cabeza residual queda
registrada en el elemento limitante. `test_parallel_recombined_branches_balance_pressure_at_the_collector`
comprueba en el runtime dos tuberías Darcy de geometría distinta, la presión
equilibrada en el colector, la pérdida del colector y el caudal conservado por
una tubería de salida con pérdida. `integration/field_parallel_recombined_smoke.py`
repite dos casos en contenedores `network_mode=none`, sin puertos publicados, y
comprueba por HTTP caídas iguales y conservación. Incluye la cabeza constante y
una bomba cuadrática con una rama limitada a 5 L/min. También cubre bombas con
`curve_model: "quadratic"`: el runtime busca el caudal de la
bomba y el punto común acoplados; `test_quadratic_pump_parallel_recombined_branches_share_pressure`
comprueba la curva y el balance. La regresión de presión constante también
limita una rama a 5 L/min, verifica que el elemento saturado absorbe la cabeza
residual y que la otra rama conserva la presión común. Este caso de una fuente
no cubre otras fuentes en las ramas que se reúnen en ese colector, ramales que
no se reúnan en el mismo colector ni ciclos; esos casos conservan el solver
 especializado o el propagador de compatibilidad descrito a continuación.

El smoke también verifica en ramas paralelas Darcy el coeficiente agregado de
pérdida local K: el ramal con K=20 transporta menos caudal y ambas ramas
conservan la caída de presión común. La prueba unitaria contrasta las pérdidas
con una referencia Darcy independiente. K representa la suma equivalente de
accesorios; el simulador todavía no configura codos, tees o válvulas como
elementos geométricos individuales dentro de esta ecuación.
En la topología Docker del smoke, cada salida de rama alimenta un sensor de
presión en modo `process`; su lectura coincide con la presión de salida de la
tubería y se verifica en la misma instantánea, mostrando el dato físico que
puede enlazarse después con un canal de PLC/HMI/SCADA.

Cuando una rama local alcanza su capacidad nominal, el caudal queda limitado y
el exceso de cabeza se registra como pérdida adicional en el elemento resistivo
que impone ese límite; así el extremo de la rama conserva la presión común del
colector. También se resuelve el límite de caudal de la ruta común final al
receptor: el solver limita conjuntamente las fuentes y registra la cabeza
residual en el elemento que impone ese máximo. Los smokes cubren ambos casos en
un colector y en una cadena de colectores. Un límite activo en un tramo simple entre colectores se resuelve por bloques:
el caudal del tramo queda fijado a su capacidad y las presiones de los dos
colectores se calculan por separado; la diferencia de presión se registra en el
elemento limitante. `test_saturated_interstage_pipe_decouples_collector_pressures`,
`test_two_saturated_interstage_pipes_conserve_flow_across_three_collectors`
verifican independencia del orden de enlaces y capacidades decrecientes:
si el tramo aguas arriba admite 60 L/min y el siguiente solo 40 L/min, ambos
transportan 40 L/min y solo el segundo fija el límite activo. Comprueba además
presiones y conservación al pasar por el colector intermedio. La misma
regresión sustituye la bomba cuadrática de la etapa intermedia por una bomba
de cabeza constante y comprueba que conserva el punto de operación de 20 L/min
sin cambiar las presiones ni los límites de la cadena. La prueba
`test_saturated_interstage_pipe_decouples_collector_pressures` incluye además
un tanque con 9,80665 kPa de presión estática: mantiene el límite intermedio de
40 L/min y el terminal de 45 L/min, y comprueba que la tubería terminal absorbe
la presión residual después de descontar la presión del tanque. `field_valve_balance_smoke.py`
verifica la topología en Docker; el smoke limita dos tramos consecutivos en una cadena de tres colectores y mide 50/30 kPa con sensores conectados a sus salidas. Las redes con rutas
múltiples, distribuidores dentro de la cadena o ciclos siguen usando el
asignador/propagador compatible.

Un colector simple también puede recibir caudal de varios depósitos con alturas
estáticas distintas, por ramas simples de tubería. El solver calcula la presión
común y limita cada salida tanto por el caudal configurado del depósito como por
la pérdida de su rama; el propagador registra el caudal drenado desde cada
depósito para que su nivel y el del receptor cambien conservando volumen.
`test_parallel_tank_sources_share_header_pressure_and_conserve_flow` contrasta
el punto común con una solución independiente por bisección y comprueba la
variación de ambos depósitos tras un minuto. Esta prueba no cubre varios
depósitos que aporten como fuentes a distintas cabeceras de una cadena, flujo
inverso ni válvulas de retención.

`integration/field_tank_chain_smoke.py` construye la imagen `Dockerfile.field`,
arranca el runtime con `network_mode=none` y sin puertos publicados, y comprueba
por HTTP la segunda cabecera con aporte de depósito, la presión hidrostática y
la conservación del caudal hasta el receptor. Ejecútalo con
`python integration/field_tank_chain_smoke.py` desde un entorno con Docker y
el SDK Python instalado (`python -m pip install docker==7.2.0`).

La cobertura de presión sigue siendo parcial: la mayoría de las ramas y todos
los grafos acíclicos conservan las reglas especializadas anteriores; algunos
ciclos compatibles ya se resuelven con presiones nodales y flujo inverso. No se
calcula dinámica transitoria y las rutas nominales cuadráticas no representan
geometría ni curvas de fabricante.
El `flow_splitter` conserva el modo `ratio` por defecto: aplica
`split_ratio_pct` y redirige caudal ante límites de rama para mantener la
compatibilidad. En `split_mode: "pressure_balanced"`, el solver acotado también
admite un distribuidor inmediatamente después del colector, con dos rutas
simples resistivas hasta depósitos distintos. Calcula el caudal de cada ruta a
partir de su pérdida y presión estática, y resuelve el punto común con las
ramas aguas arriba. `test_pressure_balanced_splitter_fills_receivers_with_different_static_heads`
y el tercer caso de `integration/field_parallel_recombined_smoke.py` verifican
el reparto, las presiones de ambos receptores y la conservación; el test y el
cuarto caso del smoke repiten el equilibrio con la curva de bomba cuadrática.
No admite
rutas de salida ausentes, ramificadas o cíclicas en este modo; esas topologías
siguen usando el comportamiento de compatibilidad.
El mismo distribuidor final se resuelve cuando las dos entradas del colector
reciben caudal de fuentes independientes compatibles (bombas, VFD o depósitos)
por rutas simples. `test_multiple_sources_feed_pressure_balanced_splitter_receivers`
y el quinto caso del smoke Docker verifican dos bombas, una con curva cuadrática,
presión común en las salidas y conservación hacia los dos receptores.
En el smoke se midieron 38,557 y 13,797 L/min desde las bombas, 30 y
22,354 L/min hacia los depósitos, y 148,976 kPa en la salida común del divisor.
Las bombas pueden mantener presión constante (`curve_model: "constant_head"`,
valor predeterminado) o usar una curva cuadrática (`curve_model: "quadratic"`):
`H(Q) = max_head_kpa × max(0, 1 − (Q / flow_max)²)`. En caminos configurados,
la capacidad se obtiene buscando la intersección con las pérdidas del sistema.
En un camino simple hasta un depósito, la presión estática del depósito se
resta antes de cubrir la resistencia tanto para bombas cuadráticas como para
fuentes de cabeza nominal constante (incluido el VFD):
`H(Q) = P_tanque + K Q²`. Para las fuentes constantes, el caudal límite de
presión se obtiene de `sqrt((H − P_tanque) / K)`; la curva cuadrática resuelve
la intersección de ambos lados.
Es una curva genérica de cierre a caudal cero; no representa curvas de
fabricante ni selección por velocidad, eficiencia o NPSH.
Al dimensionar las ramas paralelas de un origen, el cálculo descuenta también
la presión estática del tanque terminal: una rama sin cabeza disponible recibe
caudal cero y las ramas viables conservan el balance. La regresión
`test_parallel_pump_branch_with_unreachable_tank_head_gets_no_flow` cubre ramas
directas; `test_quadratic_pump_splitter_reroutes_away_from_unreachable_receiver`
verifica también que una bomba de curva cuadrática y su distribuidor redirigen
el flujo hacia la rama viable cuando la otra recibe 490 kPa frente a una cabeza
de bomba de 100 kPa.

El snapshot del runtime y `GET /field/values` incluyen modo, indicador de
convergencia, pasadas ejecutadas y límite. El mapa del editor advierte si una
lectura llega de un ciclo que agotó ese límite.

## Sensores y calidad

## Reactor CSTR ideal

El objeto `reactor` aplica un balance dinámico de concentración para una
especie en un tanque continuo, isotermo y perfectamente mezclado. El flujo
`Q` atraviesa el reactor sin cambio y la concentración `C` se acerca a la
concentración de alimentación `Cin`; una reacción irreversible de primer
orden elimina la especie con constante `k`. Para un volumen efectivo `V`, el
runtime usa, sobre cada paso `dt` en segundos, la solución exacta de:

`dC/dt = (Q/V) (Cin − C) − k C`

con `Q` en L/min, `V` en L y `k` en 1/min. Por tanto, `lambda = Q/V + k`,
`Ceq = (Q/V × Cin) / lambda` y `C(t+dt) = Ceq + (C(t) − Ceq) exp(−lambda × dt/60)`.
Si no hay caudal ni reacción, conserva la concentración; si no hay caudal pero
sí reacción, la concentración decae exponencialmente. El sensor en modo
`process` conectado al puerto `concentration` observa el valor actualizado en
mg/L.

Este modelo sirve para probar instrumentación, lógica y tendencias sencillas.
No simula geometría, gradientes, temperatura, energía, transferencia de masa,
balances de varias especies, reacciones reversibles ni cinética distinta de
primer orden. El paso estable del proceso no sustituye una integración de
termodinámica o un simulador de proceso especializado.

Un sensor analógico independiente tiene rango `min_value`–`max_value`, unidad
informativa y modo de simulación. En `constant`, entrega el punto medio del
rango (por ejemplo, 50 para 0–100); no se configura un valor inicial arbitrario.
En `sine_wave`, oscila entre los extremos con el periodo configurado y parte del
punto medio. Ambos modos admiten ruido uniforme acotado con amplitud máxima
`noise × (max_value - min_value)`; el resultado se limita al rango. Una semilla
hace reproducible la secuencia para el mismo objeto, configuración y orden de
muestras. Sin semilla, el generador se inicializa aleatoriamente.

En modo `process`, el sensor necesita una conexión a una magnitud compatible.
Si la fuente es un nivel porcentual 0–100, ese porcentaje se mapea linealmente
al rango del sensor: un depósito al 50 % produce el punto medio. Si la fuente
es presión, se toma el valor en kPa y se limita al rango del sensor; si es caudal,
se lee el caudal calculado del puerto conectado en L/min y se limita al rango.
Los taps de medida pueden observar una salida que continúa hacia otro equipo:
no crean una bifurcación ni forman parte del balance hidráulico. La etiqueta
`unit` no convierte unidades automáticamente; debe ser coherente con la fuente.
El modo `process` ignora onda, ruido y semilla.

`waiting` indica que no llegó una primera muestra; `good`, que el intercambio
está actualizado; `stale`, que se conserva el último valor pero no se renovó
dentro del timeout; y `fault`, que el objeto o conexión está en fallo. El
timeout actual del intercambio de campo es dos segundos. Un valor aún visible
con calidad `stale` o `fault` no es una medición actual confirmada. Al perderse
el transporte, el último valor se conserva temporalmente en vez de sustituirse
por cero.

El control de fallo del sensor congela su última lectura. `override` sustituye
esa lectura hasta que se envía `null` para liberarlo. En actuadores, `fault`
mantiene la posición/estado modelado; no es una orden de apertura o cierre. La
orden normal llega por `command`. Conviene distinguir la orden, el estado del
modelo y el dato que lee el controlador.

El runtime de campo intercambia señales con PLC/Modbus por un contrato HTTP
interno, separado de S7/Modbus. Esta conexión de software no reproduce un bus
eléctrico; S7/Modbus se usa cuando un cliente solicita datos al servidor del
dispositivo.

## Cómo interpretar una demo

Usa las líneas del mapa para explicar tres relaciones: recorrido del fluido,
cableado de medida/mando y camino de comunicación del protocolo. Para probar
causalidad:

1. Lee la variable inicial desde S7/Modbus.
2. Cambia una orden permitida del controlador.
3. Comprueba el estado físico y el caudal.
4. Comprueba el cambio de sensor.
5. Lee de nuevo por el protocolo.

Si cualquiera de esos pasos no concuerda, el panel de diagnóstico indica si el
problema está en la red, señal, runtime de campo o modelo. Las limitaciones de
ingeniería hidráulica están documentadas en [mapa de proceso](PROCESS_MAP.md)
y en [fidelidad](DEVICE_FIDELITY.md).
