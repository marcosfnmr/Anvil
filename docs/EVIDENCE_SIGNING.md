# Firmar y verificar evidencias Anvil

Los bundles de evidencias llevan un manifiesto con hashes SHA-256. Eso detecta
cambios en los archivos frente al manifiesto, pero por sí solo no autentica el
manifiesto ni al creador. Para atribución verificable, Anvil incluye una
herramienta offline que produce una firma Ed25519 separada del ZIP.

La firma cubre el SHA-256 exacto de `manifest.json`. El verificador comprueba
primero el inventario del ZIP y después la firma con una clave pública que el
operador debe proporcionar como confiable. El sidecar no incluye una clave
pública en la que deba confiar automáticamente.

## Preparar la herramienta

Desde la raíz del repositorio instala su dependencia aislada de herramientas:

```bash
python -m pip install -r integration/requirements.lock
```

La dependencia no se incluye en las imágenes de runtime.

## Crear las claves

Genera una clave privada Ed25519 PKCS#8 cifrada con una frase de paso y una
clave pública PEM:

```bash
python integration/sign_evidence_bundle.py keygen \
  --private-key /ruta-segura/anvil-evidence-private.pem \
  --public-key /ruta-compartida/anvil-evidence-public.pem
```

La herramienta solicita la frase dos veces y exige al menos 12 caracteres. La
clave privada se crea sin sobrescribir archivos y con permisos `0600` en
sistemas POSIX. En Windows, almacénala en un directorio con ACL restringida.
Haz una copia de seguridad cifrada. Distribuye la clave pública por un canal
autenticado y conserva su huella (`key_id`) junto con la identidad del
responsable. Anvil no gestiona un vault, revocación ni rotación centralizada.

## Firmar un bundle

Descarga primero el ZIP de evidencias. La firma rechaza bundles que no pasan la
verificación de inventario:

```bash
python integration/sign_evidence_bundle.py sign /ruta/anvil-evidence.zip \
  --private-key /ruta-segura/anvil-evidence-private.pem
```

La frase de paso se solicita de forma interactiva. Se crea
`/ruta/anvil-evidence.zip.sig.json` sin sobrescribir un sidecar existente.
Comparte el ZIP y el sidecar; la clave privada no se comparte.

## Verificar integridad y autoría

Verifica el ZIP y el sidecar usando la copia confiable de la clave pública:

```bash
python integration/sign_evidence_bundle.py verify /ruta/anvil-evidence.zip \
  --trusted-public-key /ruta-confiable/anvil-evidence-public.pem
```

La opción `--signature` permite indicar otra ruta de sidecar. El resultado JSON
incluye `valid`, el algoritmo, la huella de la clave y el hash del manifiesto.
El comando termina con código `0` si inventario, firma y clave concuerdan, o
`2` si alguna comprobación falla. También se rechazan claves de tipo distinto,
campos de sidecar desconocidos/duplicados y sidecars mayores de 16 KiB.

Si el propietario de la clave privada o su estación estaban comprometidos al
firmar, la firma no elimina ese riesgo. Para confiar en el resultado hay que
validar la clave pública por separado. Esta firma acredita la integridad del
bundle frente a esa clave, no la veracidad física de las muestras ni la
completitud de datos que nunca fueron adquiridos.
