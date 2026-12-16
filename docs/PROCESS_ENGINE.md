# Motor de proceso y runtime de campo

## Proceso industrial y su modelo en Anvil

En una planta, el proceso es la transformación física que se desea controlar:
por ejemplo, mover agua, llenar un depósito o mantener presión. La
instrumentación observa magnitudes y los actuadores las modifican. El PLC
decide las órdenes a partir de entradas; los protocolos permiten intercambiar
datos, pero no sustituyen el comportamiento físico ni la lógica de control.

Anvil separa esas responsabilidades. Los objetos de campo representan sensores,
válvulas, bombas y equipos; un runtime independiente por escenario calcula sus
estados y un modelo concentrado de proceso. Los canales de PLC/Modbus reciben o
envían señales al runtime. HMI y SCADA luego consultan esos puntos usando el
protocolo del dispositivo. Esta separación permite seguir cada tramo de una
variable y encontrar qué conexión falta.

### Las tres relaciones del mapa

1. **Proceso:** representa caudal o una medida física entre equipos (por
   ejemplo, bomba → tubería → depósito). Cambia magnitudes simuladas.
2. **Señal:** lleva un dato tipado entre un puerto de campo y un punto de E/S
   del PLC o Modbus (por ejemplo, `sensor.value` → entrada BOOL/REAL, o una
   salida → `valve.command`).
3. **Red/protocolo:** permite que un cliente HMI/SCADA u otro PLC alcance el
   servicio e inicie una petición S7/Modbus para una dirección concreta.

Una línea de proceso no conecta una entrada del PLC; una señal no crea una
ruta entre zonas; una ruta de red no selecciona tags. Las tres pueden ser
necesarias para una demostración completa. El [mapa](PROCESS_MAP.md) explica
cómo reconocerlas visualmente y [conceptos](concepts.md) muestra el recorrido
de extremo a extremo.

## Conceptos clave

El **proceso** es el comportamiento modelado de la planta (por ejemplo, nivel
de depósito o caudal). El **runtime de campo** es el servicio que calcula ese
estado; un **puerto** es un extremo lógico tipado como `value`, `command` o
`process_out`, no una borna eléctrica ni un puerto TCP. Una **conexión de
proceso** transporta magnitudes del modelo; una **conexión de señal** enlaza
un puerto de campo con un punto de E/S PLC/Modbus. El protocolo y la red son
capas distintas, necesarias cuando un cliente HMI/SCADA consulta ese punto.

Los términos de proceso y sus unidades se definen en el
[glosario](glossary.md); las ecuaciones y supuestos están en
[Modelo de proceso](process-model.md).

## Qué es el motor de proceso

En automatización, el **proceso** es la parte física que cambia: por ejemplo,
el caudal que circula, el volumen de un depósito o la posición de una válvula.
El **motor de proceso** calcula esas magnitudes a partir de los equipos,
conexiones y órdenes que se han definido. No es el PLC, el protocolo de
comunicación ni el mapa visual.

En Anvil, el motor se ejecuta en un contenedor interno `field-runtime` por
escenario cuando hay objetos de campo. El contenedor mantiene el estado de
bombas, válvulas, motores, sensores y equipos de proceso, calcula las relaciones
de proceso y entrega/recibe señales de los nodos PLC/Modbus. Se ejecuta en
Docker; no necesita que el navegador permanezca abierto.

El scan del PLC y el sondeo del puente de campo usan plazos monotónicos para
mantener su cadencia nominal sin sumar el tiempo de trabajo a cada intervalo.
Cuando una iteración supera el plazo, se omiten los slots vencidos y se registra
un aviso, en lugar de intentar recuperar con una ráfaga. Cada PLC conserva su
propio reloj y fase; el runtime de campo agrupa sus frames mediante una barrera
acotada por generación cuando todos los bridges están presentes. Esta barrera
no sincroniza los relojes de los PLC ni ofrece garantías de tiempo real.

Un escenario puede combinar estas capas:

```text
Conexiones de proceso → runtime de campo → magnitudes calculadas
Conexiones de señal   ↔ runtime de campo ↔ puntos de E/S PLC/Modbus
Protocolo S7/Modbus   ↔ servidor PLC/Modbus ↔ cliente HMI/SCADA
Red/ruta              → permite alcanzar el servidor desde el cliente
```

Cada flecha tiene un contrato distinto. La tubería cambia el modelo de proceso;
la señal mueve un valor entre un objeto de campo y un punto de E/S; S7/Modbus
permite que un cliente solicite datos al servidor; la red permite que el cliente
llegue a ese servicio. Ninguna de estas relaciones crea automáticamente las
demás.

## Qué calcula y qué no

El motor actual implementa modelos concentrados de proceso para los tipos de
objeto y topologías admitidos. Puede calcular caudal, balance de volumen del
depósito, apertura/velocidad modeladas, presión aproximada, límites de tubería,
división y suma de caudal, así como medidas de sensores derivadas de esas
magnitudes. Los detalles y supuestos están en [Modelo de proceso](process-model.md)
y [Elementos de campo](FIELD_OBJECTS.md).

No es un solver hidráulico o físico general. No reproduce geometría 3D,
transitorios de presión, cavitación, curvas de fabricante completas, dinámica
eléctrica ni incertidumbre de hardware. Las unidades y ecuaciones son las que
declara el modelo Anvil; una prueba del runtime demuestra ese modelo, no su
equivalencia con una planta concreta.

En una ruta simple de un depósito fuente a un depósito receptor, el caudal por
gravedad depende de la diferencia entre sus presiones hidrostáticas y de las
pérdidas de tuberías/válvulas configuradas. Si la ruta vuelve al mismo depósito
al mismo nivel, la diferencia de presión es cero y no circula caudal por el mero
hecho de que el grafo sea cíclico. Esto no calcula presiones en ciclos de red
generales ni resuelve distribuidores con presión acoplada.

## Qué configura quien diseña el escenario

La configuración se guarda en el escenario y se compila para el runtime al
desplegar:

1. Se añaden objetos independientes (por ejemplo, bomba, tubería, depósito,
   sensor o válvula) con sus parámetros, estado inicial y ubicación.
2. Se conectan puertos compatibles mediante conexiones de **proceso** para
   definir por dónde se transmite una magnitud.
3. Se conectan puertos `value` o `command` a puntos de PLC/Modbus mediante
   conexiones de **señal**. Los tipos y conversiones permitidos se validan.
4. El PLC ejecuta la lógica configurada en sus ciclos, o un cliente autorizado
   escribe un punto de salida. El runtime de campo recibe la orden y actualiza
   el objeto/proceso.
5. HMI/SCADA leen los puntos del servidor protocolario como clientes; no leen
   directamente el runtime de campo por el mero hecho de compartir una zona.

Las señales de campo conectadas de un escenario se ejecutan en un único runtime
y deben pertenecer a una zona de campo compatible. Las señales entre zonas
requieren la ruta HTTP interna explícita que muestra el inspector. No se crea
una ruta IP general.

## Interfaz entre Anvil y el runtime

El backend adapta el esquema persistido a `FIELD_CONFIG` (JSON) al crear el
contenedor. La implementación actual escucha en TCP/8765 dentro de la red del
escenario, sin publicar ese puerto en el host. Las operaciones internas son:

| Operación | Petición | Respuesta | Uso |
| --- | --- | --- | --- |
| `GET /snapshot` | Sin cuerpo | Objetos con estados/valores y calidad de conexiones | Vista de valores del campo y diagnóstico |
| `POST /exchange` | `node_id`, `outputs` indexado por ID de conexión y secuencias opcionales `output_scan_sequence`, `bridge_request_sequence`, `bridge_session_id` | `inputs`, `generation`, ecos de secuencia/sesión y `acknowledged_output_scan_sequence` + `acknowledged_generation` | Ciclo de intercambio PLC/Modbus ↔ señales de campo |
| `POST /control` | ID de objeto y cambio admitido, como fallo u override de sensor | Snapshot del estado actual | Operación del escenario autorizada por la API |

El cuerpo está limitado a 1 MiB. El scheduler usa el periodo monotónico
`field_runtime.cycle_ms` (100 ms por defecto), pero la integración física avanza
un paso lógico fijo de ese tamaño, independiente del tiempo de pared consumido
por la barrera o la carga del host. Si vence un slot, se omite sin simular
tiempo adicional y no se ejecutan ráfagas de recuperación. La respuesta de los
actuadores y los sensores periódicos usan el mismo reloj lógico; salud de enlaces
y latencias siguen usando reloj real.
El snapshot incluye `process_cycle` con el periodo objetivo, número de ticks,
overruns, slots omitidos y duración observada del último tick y el máximo en
milisegundos (incluye la espera de sincronización). Son contadores desde el
arranque de ese contenedor; `simulated_time_seconds` cuenta los pasos físicos
ejecutados, no el tiempo de pared. Dada la misma secuencia de frames completos,
controles, configuración y semillas de sensores, los pasos numéricos son
reproducibles; esto no fija
el orden/tick en que scans reales llegan ni garantiza un plazo, tiempo real o
sincronía física entre PLC. Las métricas no son persistentes. Si se han omitido
slots, el editor muestra una
advertencia accesible con el objetivo, los slots perdidos y el máximo observado.
El mismo aviso informa cuando la barrera multi-PLC no ha recibido aún un scan
nuevo de todos los participantes y deja claro que la física sigue usando el
último conjunto completo aplicado.
Para repetir la medición de carga en un contenedor sin puertos ni red se puede
ejecutar:
`python integration/field_cycle_load_smoke.py --image anvil/field:ci --duration-seconds 5 --sensor-count 3000 --cycle-ms 10`.
El 2026-10-16, una ejecución local con 3000 sensores constantes, 500 mCPU y
objetivo de 10 ms contó 421 ticks, 41 overruns y 79 slots omitidos; el tick máximo
observado fue 52.846 ms. Es una sola muestra de este host y no una capacidad
soportada universal. El workflow local de CI incluye el benchmark para observar
variaciones, sin umbral de rendimiento dependiente del hardware; aún no tiene
resultado remoto.
Repetición local del 2026-10-19, con el mismo tamaño y límite: 477 ticks,
22 overruns/slots omitidos y máximo observado de 15.525 ms. Se construyó la
etiqueta `anvil/field:rf22-current-audit-local` desde el `field_server.py` del
checkout y se ejecutó en Docker sin red ni puertos publicados. La variación entre
las dos muestras confirma que estos números caracterizan solo cada ejecución,
no un presupuesto de capacidad.
`/snapshot` lee el estado actual; `/exchange` acepta las últimas salidas y devuelve
las entradas de la generación ya calculada; `/control` actualiza un mando o
perturbación, que afecta al proceso en el siguiente tick. Ninguna petición adelanta
la física. En cada tick el motor espera hasta el timeout de sincronización por un
frame nuevo de todos los dispositivos PLC-campo. Si falta alguno, la física avanza
con el último conjunto completo y los frames que sí llegaron quedan en buffer; no
aplica parcialmente la generación. Cuando todos están disponibles, los aplica
juntos en orden estable de `node_id`. El ack identifica la secuencia de scan
aplicada y la generación en que se aplicó. El runtime valida
el frame completo antes de aceptarlo, rechaza tipos/rangos inválidos con HTTP 422
y frames obsoletos o contradictorios con HTTP 409. Usa calidad
`waiting`, `good`, `stale` o `fault` para distinguir una lectura ausente,
reciente o degradada. El backend llama al runtime gestionado dentro de Docker;
estas rutas internas no son endpoints públicos para un navegador o cliente
externo. Las operaciones de control de usuario pasan por la API de escenario y
se registran en auditoría.

En un enlace PLC S7, `output_scan_sequence` identifica el scan que produjo la
salida y `bridge_request_sequence` correlaciona cada sondeo. Cada bridge genera
un `bridge_session_id` UUID por proceso. Las peticiones repetidas del mismo scan
y valores son idempotentes; si los valores difieren para el mismo scan, se
rechazan. El runtime rechaza una secuencia de petición repetida/antigua y scans
menores que el último aceptado. Al recibir una nueva sesión, reinicia los
contadores de ese nodo y retira la sesión anterior; frames atrasados de sesiones
retiradas se rechazan. El bridge conserva la generación de entrada consumida, la
secuencia de salida confirmada y su generación de aplicación en la metadata
`communication` de las lecturas S7/Modbus enlazadas a campo. Si no llega un frame
de un PLC, el proceso no se bloquea y conserva su último mando aplicado; la
calidad del enlace pasa a `stale` tras el timeout del runtime de campo (2 s por
defecto). La siguiente sesión/scan válido
restaura la comunicación. El worker del runtime usa una barrera acotada por generación. Espera a un frame
nuevo de cada dispositivo con enlace PLC-campo hasta
`field_runtime.synchronization_timeout_ms` (1–5000 ms; 50 ms por defecto). Si falta
alguno, el tick físico avanza con el último conjunto completo: no aplica frames
parciales y los conserva en buffer hasta que todos los participantes estén listos.
Cuando completa, aplica todos los frames juntos en orden estable y confirma la
generación aplicada. La espera libera el lock para que `/exchange` pueda entregar
el frame que falta. Un timeout largo puede provocar slots perdidos del ciclo; el
SO no es de tiempo real. Un peer legacy puede omitir metadata si sus secuencias
no entran en conflicto; sin secuencia no aporta un frame nuevo a la barrera.

El escenario configura el periodo del motor físico mediante
`field_runtime.cycle_ms` (10–5000 ms, 100 ms por defecto), la espera máxima de la
barrera mediante `field_runtime.synchronization_timeout_ms` (1–5000 ms, 50 ms por
defecto) y el umbral para marcar stale un enlace mediante
`field_runtime.bridge_timeout_ms` (100–60000 ms, 2000 ms por defecto). El editor
expone los tres valores en «Ritmo del proceso»; el compilador los pasa al runtime
de campo y a los bridges PLC para que la coordinación y la calidad del enlace
usen la política del escenario. Si la espera de barrera es mayor que el ciclo,
el runtime puede omitir slots; el plazo no es una garantía temporal del SO. El
timeout de enlace no modifica el scan individual del PLC.

En escenarios con zonas Purdue, `field_runtime.zone_id` selecciona la zona
Docker del único motor físico central. Se puede dejar vacío para conservar la
selección automática histórica. Los objetos de campo mantienen su propia
`zone_id`, de modo que el mapa representa dónde están instalados aunque el
motor se ejecute en otra red. Cada PLC que intercambia señales con el motor
desde otra zona necesita una conexión con `route_enabled` explícito; activarla
crea un gateway HTTP dedicado para ese PLC. La opción aparece en el inspector
del objeto de campo. Al migrar un escenario legacy a una copia con una zona de
runtime seleccionada, los objetos heredan la zona de su PLC y los cruces se
crean bloqueados (`route_enabled: false`), para que el operador autorice cada
gateway después de revisar el mapa. Sin zona de runtime explícita se conserva
la validación anterior de una sola zona de campo conectada.

El contrato interno declara la versión `2` y el endpoint `/capabilities` la
publica junto con las rutas disponibles. La configuración de runtime también
incluye esa versión y el motor oficial rechaza otra que no conozca. El
motor interpreta una configuración persistida antigua sin el campo como la
versión actual al recrearla. Las nuevas configuraciones siempre incluyen la
versión explícita. El healthcheck exige v2, por lo que una imagen v1 no queda
marcada como runtime de campo sano. El
adaptador instala una sonda Docker que consulta ese endpoint y el gestor espera
el estado `healthy`, incluso si la imagen seleccionada no definió su propio
healthcheck. Por ello, una imagen alternativa debe ofrecer la respuesta
compatible en `/capabilities` y disponer de Python para ejecutar la sonda.
Esto detecta contrato incompatible durante el despliegue cuando la imagen
respeta la sonda impuesta; no convierte `/exchange` en API pública estable ni
es una frontera de seguridad frente a una imagen deliberadamente engañosa.
`ANVIL_FIELD_IMAGE` permite seleccionar la imagen al desplegar, pero no hay
registro de motores, migración automática de configuración ni sandbox para
plugins de terceros. El código integrado está en `plc/field_server.py` y su
adaptador de despliegue en `backend/devices/field_runtime.py`.

## Cómo comprobar el flujo

Para una demostración completa, sigue el [tutorial de la estación de bombeo](tutorial.md):
conecta una bomba a un depósito, conecta el sensor a una entrada del PLC y la
salida del PLC a la válvula. Despliega el escenario y verifica por separado:

- **Proceso:** volumen, caudal y estado de actuadores en el snapshot del campo.
- **Señal:** calidad `good` y valor coherente en la entrada PLC/Modbus.
- **Control:** salida cambia por lógica o escritura autorizada y llega al puerto
  `command` de la válvula.
- **Protocolo:** HMI/SCADA lee una dirección configurada desde el servidor y
  recibe una calidad válida.
- **Red:** diagnóstico confirma que el cliente alcanza el servidor por su zona
  o ruta declarada.

`integration/process_pipe_smoke.py` verifica topologías y balance del modelo en
Docker; `integration/field_route_smoke.py` prueba intercambio de señales
PLC↔campo a través de zonas. Ninguna de las dos es una validación frente a
instrumentación o planta física.


## Reloj virtual y calidad física

Con el escenario en marcha y objetos de campo, abre **Ritmo del proceso**.
Los operadores pueden pausar, reanudar, reiniciar la planta en pausa y avanzar
un ciclo. Las velocidades son ×0,1, ×0,5, ×1, ×2, ×5 y ×10. El motor conserva
el intervalo de integración y mantiene las entradas durante los subpasos.
Los temporizadores S7 enlazados siguen la escala al recibirla por el puente.
Los equipos externos, comunicaciones, SCADA y ejercicios siguen en tiempo real.
Un reinicio vuelve al estado físico de diseño y conserva el programa y la memoria
del PLC. Para repetir el ruido configura una semilla y usa las mismas entradas.
No hay sincronización determinista entre todos los contenedores.

El inspector permite calibrar sensores, configurar deriva, banda muerta y retardo
de medida, inercia y desgaste del variador, y una oscilación ambiental en depósitos.
El desgaste reduce el techo de velocidad por hora de marcha y la inercia sigue
una respuesta de primer orden. El retardo se expresa en segundos simulados y se
cuantiza al ciclo. No representa el tiempo de residencia del fluido en la tubería.

El panel identifica el método hidráulico y avisa si el cálculo nodal falla.
El balance muestra el volumen almacenado, reboses, error de almacenamiento por
depósito, trabajo hidráulico y calor suministrado en el ciclo. Son indicadores
locales. No certifican el balance energético completo de la instalación.

Para activar el transporte térmico, indica el volumen interior de la línea de
entrada del depósito receptor en litros. El agua inicial está a la temperatura
de alimentación. La línea desplaza el volumen realmente bombeado en orden de
entrada. La fuente térmica puede ser otro depósito conectado en serie mediante
válvulas, tuberías o bombas. Si hay un mezclador o no se encuentra un depósito
aguas arriba, se usa la temperatura de alimentación configurada. Con cero litros
se conserva el modelo anterior. La línea agrupa las dos porciones más antiguas
al superar 256, conservando su volumen y calor sensible.
