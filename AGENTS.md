# Anvil · Reglas de presentación

Estas reglas se aplican al frontend de este repositorio. Consulta [DESIGN.md](DESIGN.md) para el sistema visual y [docs/DESIGN.md](docs/DESIGN.md) para la arquitectura técnica.

## Antes de cambiar una pantalla

- Revisa el componente equivalente en `backend/static/design-system/` y sus estilos en `backend/static/ui/`. Comprueba qué selectores, eventos, estados, permisos y pruebas usan los módulos existentes.
- Mantén los cambios visuales separados de API, gestión de sesiones, reglas de negocio, lógica de simulación y control de dispositivos. Conserva IDs, atributos data, nombres de campos, unidades y comportamiento del teclado.
- Mantén HTML semántico, CSS y módulos ES locales. Justifica cualquier dependencia nueva con una necesidad concreta y su impacto en distribución, accesibilidad y uso sin conexión.

## Al implementar

- Sigue la opción A de ingeniería OT. Usa barras y paneles de `ui/engineering.css`. Para el lienzo añade símbolos a `ui/equipment.svg`, conserva su caja de 96 × 64 y actualiza la copia de `prototypes/ot/`. Comprueba la selección con ratón y teclado. Mantén separados el dibujo, el estado del equipo y sus puertos.

- La entrada de producto es `ui/application.css`. La biblioteca reutilizable usa `ui/components.css` y el ámbito `.av-ui`. Mantén las reglas de producto en controls, shell, editor u operations. No vuelvas a cargar las antiguas hojas de primer nivel. Los tokens `--anvil-*` se definen en `ui/tokens.css`. Reutiliza el nombre semántico antes de incorporar otro. No redefinas tokens en hojas de pantalla.
- Usa clases `av-*` y modificadores `--variante`. Separa intención y tamaño. Mantén las reglas de página fuera de la biblioteca. Evita selectores por ID en componentes compartidos, estilos globales, valores visuales arbitrarios y aumentos de especificidad para tapar conflictos.
- Reserva `backend/static/components/` y `nodes/` para el dominio industrial. Mantén independientes los estilos de Drawflow y sus coordenadas. No edites recursos de terceros para resolver diferencias visuales.
- Distingue estados mediante texto además de color. Usa etiquetas, foco visible, diálogo nativo y errores asociados. Conserva el valor ausente, el dato obsoleto y el fallo como estados diferentes. No expongas credenciales, datos reales, llamadas de operación ni dependencias de sesión en el catálogo.
- Añade cada componente o variante al catálogo con un ejemplo reproducible, sus estados y HTML copiable. Documenta las decisiones en DESIGN.md. Mantén la guía independiente de los scripts y estilos del editor.

## Antes de entregar

- Ejecuta `node --test integration/design_system_test.mjs` y las pruebas de las vistas afectadas. Revisa cambios con `git diff --check`.
- Verifica teclado, foco, diálogos, contraste, zoom al 200 %, movimiento reducido y anchos de 320, 390, 768, 1024 y 1440 px. Documenta las comprobaciones que no hayas podido realizar.
- Revisa cada superficie afectada con ejemplos vacíos y con datos. Compara los flujos y capturas con la versión anterior antes de retirar reglas que puedan tener otros consumidores. No reinicies una instalación con escenarios activos para previsualizar estilos.
