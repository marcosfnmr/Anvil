# Anvil UI · Sistema de diseño

Esta guía rige la presentación de Anvil. [El diseño técnico](docs/DESIGN.md) conserva el contrato de arquitectura del producto. La referencia ejecutable es [el catálogo](backend/static/design-system/index.html), disponible en `/design-system/` cuando la imagen contiene estos archivos. El catálogo es estático y visible sin sesión. Solo contiene ejemplos ficticios.

## Diagnóstico del punto de partida

La revisión de `fc1a5ae` comprende las seis hojas CSS propias de primer nivel, el HTML, los módulos ES, los registros de componentes y nodos, los recursos de Drawflow y el montaje de archivos estáticos. Las cifras excluyen el CSS de terceros. Los colores se cuentan por literal hexadecimal, incluyendo transparencias. Algunas diferencias son intencionadas, especialmente en las representaciones de proceso.

| Evidencia | Consecuencia | Decisión |
|---|---|---|
| 2.120 líneas propias, 277 literales hexadecimales distintos y 18 tamaños de letra fijos | Una corrección de contraste puede no alcanzar todos los estados | Usar nombres por función y una escala en rem |
| `--muted` cambia en `style.css`, `accessibility.css` y `workspace.css` | El resultado depende del último fichero cargado | Un único propietario para cada token |
| Cabecera, paneles, `.button` y `.tiny-button` reciben reglas de tres hojas | La misma acción mide entre 30 y 40 px según pantalla, con texto de hasta 10 px | Separar intención y tamaño de control |
| Botones compactos generados por `app.js`, `inspector.js`, `runtime.js` y `exercise-editor.js` | Se repiten estructura y variantes | Adoptar el mismo contrato HTML en plantillas estáticas y dinámicas |
| Diez diálogos HTML y confirmaciones del navegador en flujos de edición | Cambian el foco, el cierre y las confirmaciones | Definir un patrón nativo, migrando cada flujo con pruebas |
| Nueve umbrales distintos de anchura máxima | Reglas que se solapan y cambios de densidad difíciles de prever | Agrupar por necesidad de espacio y verificar el editor aparte |

## Elección de biblioteca

Anvil UI usa CSS nativo, HTML semántico y módulos ES cuando hace falta interacción. Está integrado en la distribución estática que ya sirve FastAPI. No requiere dependencias de navegador adicionales, CDN, compilación ni una segunda aplicación. Una biblioteca de React introduciría un segundo sistema de renderizado. Una hoja global con estilos de normalización afectaría a las posiciones de Drawflow. Se conserva el registro industrial de `static/components/` y `static/nodes/` para los dispositivos.

La opción A se aplica a todas las vistas desde una única entrada. El catálogo comparte los componentes y los patrones de operación. Sus ejemplos usan datos ficticios y funcionan sin sesión.

## Organización y consumo

```text
backend/static/
  ui/
    application.css        entrada de la aplicación, orden de las capas
    controls.css           controles, formularios, diálogos y acceso
    shell.css              navegación, cabecera, catálogo y escenarios
    editor.css             lienzo, inspector, árbol y diagnóstico
    operations.css         telemetría, histórico, HMI, calidad y terminal
    desk.mjs               selección y presentación del espacio de ingeniería
    equipment.mjs          correspondencia entre tipos y símbolos
    engineering.css        barras, paneles, lienzo, conexiones y nodos
    equipment.svg          símbolos vectoriales de equipos y proceso
    tokens.css             valores semánticos, sin selectores de elementos
    components.css         punto de entrada, importa tokens y define componentes
  design-system/
    index.html             ejemplos y estructura accesible
    catalog.css            disposición exclusiva de la guía
    catalog.js             interacción local y muestras leídas del CSS
  components/              modelos visuales de instrumentación existentes
  nodes/                   registro de nodos del escenario
integration/
  design_system_test.mjs   referencias, contraste y aislamiento
```

Al crecer, dividir `ui/components.css` en `ui/components/button.css`, `field.css`, `feedback.css` y `data.css`, manteniendo un único punto de entrada. Reservar `ui/patterns/` para composiciones compartidas como filtros y barras de acciones. Las vistas conservan la distribución propia. Crear módulos de comportamiento en `ui/behaviors/` solo cuando haya interacción repetida que el HTML nativo no resuelva.

Para una superficie nueva, importar una sola vez e incluir la clase de ámbito en un contenedor acotado.

```html
<link rel="stylesheet" href="/ui/components.css">
<section class="av-ui" aria-label="Acciones del borrador">
  <button type="button" class="av-button av-button--primary">Guardar</button>
  <button type="button" class="av-button av-button--ghost">Cancelar</button>
</section>
```

La aplicación utiliza `ui/application.css` después del CSS de Drawflow. El ámbito de pantalla es `.av-app` y la base compartida es `.av-ui`. El catálogo carga la biblioteca y los patrones de operación. Los identificadores, eventos y atributos de dominio pertenecen a los controladores de cada pantalla.

## Fundamentos visuales

[Los tokens](backend/static/ui/tokens.css) son la fuente de valores. Se usa el prefijo `--anvil-`. La opción A es la referencia aprobada. La barra azul identifica el proyecto. El árbol a la izquierda organiza equipos, el lienzo central conserva el espacio de trabajo y el inspector a la derecha sigue la selección. Los diagnósticos se consultan debajo del lienzo. Usar paneles claros, bordes finos y controles compactos.

| Función | Sufijos | Valores iniciales |
|---|---|---|
| Fondo, panel y superficie elevada | bg, panel, raised | `#F4F7FA`, `#FFFFFF`, `#E6EDF3` |
| Texto principal, secundario y sobre azul | text, muted, ink | `#20394C`, `#475F72`, `#FFFFFF` |
| Separación decorativa y límite interactivo | line, control | `#C6D3DD`, `#667E90` |
| Acción, puntero, pulsación y foco | accent, hover, pressed, focus | `#00639C`, `#005689`, `#003F67`, `#005F99` |
| Correcto, información, aviso y error | success, info, warning, danger | `#006644`, `#145C90`, `#874600`, `#AC2831` |
| Cabecera, selección, enlace de red y equipo | brand, selection, wire, symbol | `#124A70`, `#DEEFFD`, `#0C8574`, `#183E59` |

- **Tipografía.** `sans` usa Segoe UI, Arial y la familia sans-serif del sistema. `mono` se reserva para direcciones, código, identificadores y muestras numéricas. No se descargan fuentes. En tablas se alinean cifras tabulares.
- **Jerarquía.** `caption` 12 px para notas, `label` 13 para etiquetas, `body` 14 para lectura, `heading` 16 para secciones y `title` 22 para título principal, con raíz de 16 px. Pesos 400, 600 y 700. Interlineado 1,5 y 1,2 en títulos.
- **Espacio.** Los sufijos `space-1/2/3/4/5/6/8/12/16` equivalen a 4, 8, 12, 16, 20, 24, 32, 48 y 64 px. Separar icono y texto con 8, campos con 16, grupos con 24 y secciones con 32 o más.
- **Geometría.** Borde de 1 px, radios `radius-sm/md/lg` de 2, 3 y 4 px. `round` para indicadores. `shadow-sm` para tarjetas y `shadow-lg` para superficies flotantes. La sombra nunca es la única señal de interacción.
- **Controles.** Alturas mínimas `size-sm/md/lg` de 28, 32 y 40 px. En punteros gruesos se reservan al menos 44 px. Iconos de 18 px con trazo uniforme, sin sustituir el nombre accesible.
- **Movimiento.** Transiciones de 140 ms, sin alterar coordenadas del lienzo. Con movimiento reducido se elimina la animación y se conserva la etiqueta de carga.

## Equipos y lienzo

Usar [equipment.svg](backend/static/ui/equipment.svg) con `<use>` del mismo origen. Cada símbolo tiene una caja de 96 × 64, trazo de 2,5 unidades y contorno heredado de `currentColor`. Los rellenos internos distinguen piezas físicas. No indican estado. Los iconos de navegación siguen usando su propia rejilla de 24 × 24. La copia de `prototypes/ot/equipment.svg` permite servir la maqueta de forma independiente.

En `#red`, seleccionar con clic, Intro o Espacio. Mantener el nombre del equipo y su estado accesible en el control padre. La IP se puede ocultar. Reservar el azul para selección y el verde azulado para enlaces con protocolo visible. La tabla refleja los enlaces del equipo seleccionado. El catálogo ofrece ejemplos ficticios sin conexión al editor. El botón de copia genera una referencia al símbolo alojado en Anvil.

## Contratos de componentes

| Base | Variantes y estados | Regla de uso |
|---|---|---|
| `.av-button` | Secundario por defecto, `--primary`, `--ghost`, `--danger`. Tamaños `--sm` y `--lg` | Una acción principal por grupo. Usar disabled durante la carga con aria-busy y texto. Probar hover, active y focus-visible |
| `.av-field`, `.av-input`, `.av-check` | Texto, número, selector, casilla, obligatorio, inválido y desactivado | Etiqueta persistente. Asociar instrucciones y errores mediante aria-describedby. Combinar aria-invalid y `.av-error` |
| `.av-badge`, `.av-alert` | Neutro o data-tone success, info, warning, danger | Insignia para estado breve. Aviso para explicar el impacto o la acción. Anunciar solo actualizaciones relevantes |
| `.av-card`, `.av-table` | Tarjeta simple o con tabla | Título explícito, encabezados con scope, unidades visibles, lectura ausente indicada con texto. No sustituir un dato ausente por cero |
| `.av-dialog` | Confirmación mediante dialog y showModal | Título y descripción asociados. Foco en la acción segura, Esc cancela y el foco vuelve al origen |
| `.av-title`, `.av-heading`, `.av-caption`, `.av-code`, `.av-icon` | Roles tipográficos e iconos | Mantener el nivel semántico de encabezado. Ocultar iconos decorativos a tecnologías de asistencia |

## Accesibilidad y adaptación

Objetivo de aceptación WCAG 2.2 AA. La comprobación de tokens solo cubre pares base. Verificar los estados compuestos, transparencias, colores forzados y foco en la superficie final. Contraste mínimo 4,5 a 1 en texto normal y 3 a 1 en texto grande, controles y foco. Usar teclado completo, orden de lectura lógico, foco visible sin quedar bajo cabeceras, texto alternativo y avisos que no dependan del color. Evitar que la telemetría anuncie cada muestra. Mantener el recorrido alternativo al arrastre en el editor.

| Anchura del catálogo | Comportamiento |
|---|---|
| Más de 70 rem | Índice lateral y cinco muestras por fila |
| Hasta 70 rem | Tres muestras por fila |
| Hasta 54 rem | Navegación plegable, cierre con Esc y contenido a ancho completo |
| Hasta 40 rem | Formularios en una columna, dos muestras por fila y acciones con salto de línea |

Comprobar 320, 390, 768, 1024 y 1440 px y zoom al 200 %. El desplazamiento horizontal se limita a tablas y superficies bidimensionales con nombre accesible. Las páginas de operación conservan sus controles esenciales visibles y sus unidades. En pantallas estrechas el editor puede desplazar su lienzo sin desplazar el documento.

## Composición del producto

Las seis hojas antiguas y el adaptador temporal se han retirado. No añadir una capa de correcciones por pantalla. Cambiar el componente o patrón correspondiente. Mantener el CSS de terceros intacto.

| Superficie | Estructura y comportamiento |
|---|---|
| Acceso y administración | Formulario centrado, errores próximos a los campos, diálogos nativos y formularios de usuario agrupados. |
| Escenarios | Barra de acciones y lista compacta con nombre, estado textual y número de dispositivos. En móvil el estado ocupa una segunda línea. |
| Catálogo | Búsqueda, filtros por función, recuento y rejilla adaptable. La misma tarjeta admite ratón, teclado y arrastre. |
| Ingeniería | Barra de proyecto, acciones de operación, árbol, lienzo punteado, inspector y diagnóstico inferior. El pie conserva la indicación de API. |
| Configuración | Selector de dispositivo y secciones por función. Solo el controlador decide qué puede editar el usuario. |
| Telemetría y HMI | Señal, valor, unidad y calidad. El histórico mantiene los intervalos sin datos. Los avisos y alarmas conservan texto. Mantener los bloqueos del controlador al perder vigencia. |
| Ejercicios, registros y auditoría | Pestañas por tarea, secuencias agrupadas y fuentes monoespaciadas en registros y terminales. |

El árbol usa el selector existente y el inspector muestra la selección actual. La vista de red prioriza el símbolo, el nombre, la dirección y el estado. «Detalles de equipos» expande los parámetros y etiquetas de puertos. Los avisos de ejecución permanecen visibles. El trazado usa los rectángulos reales de los puertos. Centrar modifica la transformación de vista, sin escribir las posiciones del escenario.

Los 23 tipos registrados tienen símbolo. Para añadir un tipo, actualizar el sprite, el mapa de tipos, el ejemplo de catálogo y la prueba de integridad. Los tipos desconocidos conservan su distintivo de texto. Mantener los nombres accesibles en el control padre.

Hasta 66 rem el inspector pasa bajo el lienzo. Hasta 60 rem la navegación pasa a la parte superior y se conserva la selección alternativa desde Configuración. Hasta 48 rem la telemetría distribuye cada señal en dos columnas. Hasta 40 rem los controles y filas del proyecto se reorganizan. El zoom del mapa es independiente del zoom del navegador.

## Mandos y diagnóstico

El icono de encendido y el texto «Desplegar» identifican la acción principal. Reiniciar, pausar, reanudar y detener mantienen su etiqueta incluso cuando están desactivados. Si el perfil carece de permisos para operar, la barra explica qué roles pueden desplegar. El controlador de permisos sigue siendo la única fuente de esa decisión.

El botón «Diagnóstico» controla el panel mediante `aria-expanded` y `aria-controls`. Se puede plegar con Intro o Espacio. El historial sigue recibiendo eventos al ocultarlo y el enlace a Telemetría queda disponible. El ejemplo de `/design-system/#mandos` permite comprobar el patrón con estados simulados.

## Verificación y publicación

Ejecutar `node --test integration/design_system_test.mjs` desde la raíz. Para una vista previa de desarrollo usar `python3 -m http.server 8417 --bind 127.0.0.1 --directory backend/static` si el puerto está libre. Abrir `http://localhost:8417/design-system/`. El enlace de vuelta apunta a la raíz del servidor.

La aplicación monta los archivos estáticos con soporte de índices HTML. El servidor redirige `/design-system` a `/design-system/`. La imagen Docker contiene una copia de los recursos, por lo que una instancia en ejecución incorporará esta ruta al siguiente despliegue. Programarlo sin ejercicios activos.

Con Playwright instalado, ejecutar `ANVIL_BASE_URL=http://localhost:8000 node integration/engineering_ui.cjs`. Esta prueba intercepta las solicitudes a la API, recorre los perfiles administrador y diseñador y comprueba la navegación por teclado y la simulación del catálogo.
