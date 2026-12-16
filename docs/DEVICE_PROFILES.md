# Perfiles portables de dispositivo

Anvil exporta e importa la configuración de un nodo en JSON con formato
`anvil-device-profile`, versión 1. El perfil conserva el tipo, protocolo,
configuración validada y el mapa de direcciones que Anvil resuelve para el
dispositivo. La importación vuelve a validar la configuración y recalcula el
mapa; el `resolved_mapping` que venga dentro del archivo es informativo y no se
usa como fuente de permisos ni de direcciones.

El inspector también permite descargar **Exportar mapa CSV**. Esta tabla
incluye protocolo, transporte, Unit ID/puerto o rack/slot cuando aplican, y una
fila por señal con nombre, dirección, tipo, permiso, área/unidad y límites. Para
Modbus añade la dirección base cero, una referencia orientativa (`00001`,
`10001`, `30001` o `40001` más el offset), y códigos de función de lectura y
escritura compatibles con el tipo y el permiso del punto. Las referencias
`0xxxx`/`1xxxx`/`3xxxx`/`4xxxx` son convenciones de documentación; algunos
clientes muestran direcciones base cero o convierten referencias de manera
distinta. Se puede abrir en una hoja de cálculo para cotejarla con el mapa de
E/S del equipo.
El CSV es solo una hoja de comparación: no se puede importar como perfil Anvil
y no genera archivos TIA Portal ni formatos de configuración de fabricante.
El perfil JSON sigue siendo el único formato de importación. Los textos que
podrían interpretarse como fórmulas se escapan en el CSV.

La importación no restaura una publicación de puertos en el host: el perfil solo
transporta la configuración y el mapa del dispositivo. Tras importarlo, el
usuario debe habilitar explícitamente `external_access` y elegir un puerto local
del host desde el inspector si necesita acceso desde el propio host. Por defecto
el dispositivo sigue dentro de la red interna; para S7/Modbus el despliegue
publica un relay dedicado y vincula el puerto a `127.0.0.1`, no expone
directamente el contenedor del PLC. La conectividad verificada y sus límites se
describen en [Acceso controlado](ACCESS.md).

En el inspector de un PLC S7 o un dispositivo Modbus TCP/RTU usa **Exportar
perfil JSON** o **Importar perfil JSON**. Para importar, Anvil solicita un nuevo
Node ID y una IP libre, y conserva la zona del dispositivo seleccionado. El
escenario debe estar detenido y guardado. La API devuelve `409` si está activo
y `422` ante configuración, dirección, zona o versión inválidas.

## API

```text
GET  /api/scenarios/{scenario_id}/devices/{node_id}/profile
GET  /api/scenarios/{scenario_id}/devices/{node_id}/profile.csv
POST /api/scenarios/{scenario_id}/devices/import
```

La exportación responde, por ejemplo:

```json
{
  "format": "anvil-device-profile",
  "schema_version": 1,
  "device_type": "plc-s7",
  "name": "PLC principal",
  "protocol": "S7comm",
  "config": { "rack": 0, "slot": 1, "components": [] },
  "resolved_mapping": [],
  "fidelity_note": "..."
}
```

Para reimportar, envía el perfil más los datos de colocación. La respuesta es
el escenario actualizado:

```json
{
  "profile": { "format": "anvil-device-profile", "schema_version": 1 },
  "node_id": "plc-copia",
  "ip": "172.30.10.11",
  "zone_id": "default"
}
```

En la API real se envía el objeto `profile` completo exportado, no solo el
fragmento abreviado del ejemplo.

Los perfiles facilitan comparar áreas S7/DB, marcas, entradas/salidas y
direcciones Modbus con un equipo equivalente; usa el CSV si necesitas una tabla
para cotejar o compartir. El CSV no se acepta en el endpoint de importación.
No generan archivos TIA Portal, GSDML, EDS ni configuración de fabricante, y
no certifican equivalencia de scan, temporizadores, permisos o comportamiento.
Antes de usar el mapa con hardware real, contrástalo con la documentación del
fabricante y prueba en un entorno controlado.
