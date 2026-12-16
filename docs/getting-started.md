# Instalación y primer arranque

Esta guía lleva desde un checkout limpio hasta el formulario de inicio de
sesión. Para operación continua, lee después [Operaciones](OPERATIONS.md) y
[Cuentas y permisos](PLATFORM_ACCESS.md).

## Requisitos

- Git.
- Docker Engine **28 o posterior** y Docker Compose v2.
- Acceso del usuario operador al daemon Docker.
- Puertos disponibles: 8000 para la interfaz predeterminada y los puertos de
  runtime que se quieran publicar explícitamente.

La versión mínima de Docker importa: las redes con gateway `isolated` se usan
para evitar que el host tenga una dirección dentro de la zona. No ejecutes la
instancia en un equipo con servicios OT de producción.

## Instalar

Abre una terminal Linux o WSL2 en la carpeta del proyecto. En Windows activa
la integración de Docker Desktop con la distribución WSL. Usa Python 3.11 o posterior.

```bash
./anvil install
./anvil doctor
```

Desde PowerShell en la carpeta del proyecto también puedes ejecutar
`.\anvil.cmd install` y `.\anvil.cmd doctor` con WSL configurado.
Las rutas de restauración deben ser accesibles desde WSL.

Si el sistema de archivos pierde el permiso de ejecución usa `python3 anvil install`.
El instalador construye las siete imágenes de simulación, el backend y la pasarela.
Comprueba la conexión a Docker y espera a que la aplicación esté lista.
En una máquina que ya tenga las bases fijadas por digest y la imagen de captura,
`./anvil install --local-bases` evita consultar el registro para esas bases.
La instalación de dependencias puede requerir conexión si faltan capas en caché.

## Primera cuenta y arranque

Abre <http://127.0.0.1:8000/>. Si aún no hay usuarios, usa el valor de
`ANVIL_BOOTSTRAP_TOKEN` de `.env` para crear el administrador. No compartas
el archivo. Después ejecuta `./anvil finalize` para retirar el secreto y
recrear el backend. El siguiente `./anvil start` también lo retira automáticamente.
El puerto 8000 solo se publica en la interfaz local por defecto.

En una base existente, inicia sesión con una cuenta creada por un administrador.
Si olvidaste la contraseña, Anvil no envía un enlace de recuperación. Un admin
puede restablecerla desde la administración de cuentas; para más información,
consulta [cuentas, roles y sesiones](PLATFORM_ACCESS.md).

## Comprobar salud

```bash
docker compose ps
curl --fail http://localhost:8000/api/health
curl --fail http://localhost:8000/api/ready
```

`health` indica que el proceso HTTP responde. `ready` también comprueba la base
SQLite y la conexión al gateway Docker. OpenAPI está en
<http://localhost:8000/docs>.

## Parar sin borrar los datos

Detén primero los escenarios desde Anvil y después para el backend:

```bash
./anvil stop
```

No añadas `--volumes` si quieres mantener la base de datos. Las redes y
contenedores de escenario tienen su propio ciclo de vida y se deben detener
desde el panel. La guía de [operación](OPERATIONS.md) detalla actualización,
copias y diagnóstico.

## Alternativa: preview de demo

Este checkout también puede tener un preview aislado en un puerto distinto del
stack de desarrollo. Consulta [DEMO_PREVIEW.md](DEMO_PREVIEW.md) para saber qué
build está publicado localmente; no presupongas que comparte base o versión con
el Compose predeterminado.
