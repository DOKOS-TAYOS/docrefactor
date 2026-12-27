# Recorrido MVP-A: demo representativa y arranque local

MVP-A cerrado técnicamente con #153; el MVP restringido se aceptó el 13-12-2026 y quedó integrado en #155. Consulta las [evidencias y reservas](DEVELOPMENT_STATUS.md#mvp-c-restricted-mvp-acceptance-2026-12-13). Para una instalación offline desde el artefacto de prueba, sigue primero la [guía del bundle](MVP_TRIAL_ES.md) en lugar de instalar desde Internet. Solo datos ficticios y copias estáticas expresamente autorizadas. No se habilita ninguna operación sobre documentos originales.

## Arranque

Instala el perfil de servidor en un entorno virtual privado desde un checkout revisado o wheelhouse validado. Con Python 3.12 y el entorno activado:

```sh
python -m pip install ".[server]"
docrefactor serve-demo fictional-mvp
```

Ejecuta el segundo comando desde un directorio local de confianza, con terminal privada interactiva y sin DOCREFACTOR_UI_TOKEN previo. Crea exclusivamente un destino nuevo, nunca reutiliza uno existente. Elige un token aleatorio fuerte de 32–256 caracteres ASCII en tu gestor de contraseñas, introdúcelo en el prompt oculto y luego inicia sesión con ese mismo token en el formulario de la URL loopback que muestra la terminal. No compartas el token ni expongas el servidor. El escaneo requiere tu acción explícita. Si el puerto está ocupado, detén el proceso; conserva el espacio creado y arranca con `docrefactor serve fictional-mvp/docrefactor.toml --prompt-token --port 8767` tras comprobar el destino. También puedes crear solo la demo con `docrefactor demo fictional-mvp --representative`. El piloto anterior conserva su comando y verificador.

## Recorrido

1. Escanea. La colección operativa contiene 19 archivos y 8 directorios, incluido el raíz; se espera un inventario completo. La cobertura de contenido y ACL sigue sin verificarse.
2. Busca notes.md desde el origen. Deben aparecer dos rutas; el indicador distingue carga de inventario y vista vacía. La búsqueda compara rutas/nombres registrados, no texto documental. Cambia a español y verifica la etiqueta de cobertura.
3. Comprueba los dos informes hermanos de engineering/project-a. El informe de project-b no es candidato a retirada por igualdad entre directorios.
4. Inspecciona links.md con confirmación; contiene una referencia a report.txt y una a un destino ausente. Verifica los límites de cobertura. opaque.bin es un formato no compatible. Designa explícitamente una versión de design_v1/v2/v3 si procede; v1 es la versión vigente del escenario, no la más reciente.
5. Clasifica .md como records y previsualiza la asignación a empty. Los notes.md de ambos proyectos tienen el mismo nombre: comprueba los conflictos, cambia el nombre propuesto del de project-b a notes-project-b.md, vuelve a previsualizar y guarda el borrador bloqueado. No se mueve ningún documento.
6. Compara los árboles, conserva la evidencia y cierra sesión. La prueba automatizada comprueba el inventario, igualdad y huellas de bytes/mtime antes/después; la evaluación independiente del recorrido instalado forma parte de la aceptación restringida del MVP-C. No uses el verificador fijo l1_demo_check para esta colección diferente.

## Comprobación separada de restricciones

Crea otra demo exclusivamente nueva con `docrefactor demo fictional-restricted --representative-restricted`. Contiene 20 archivos y 9 directorios; la política de escaneo deniega el archivo .secret. Arranca mediante `docrefactor serve fictional-restricted/docrefactor.toml --prompt-token`. Escanea y verifica el inventario parcial de 19 archivos. No debe mostrar el archivo denegado en la búsqueda ni permitir un plan, ni siquiera manual. No elimines la restricción para conseguir una previsualización. El plan operativo se prueba en la colección anterior, separada y completa.

Para seleccionar otras copias ficticias expresamente autorizadas, utiliza el flujo existente `serve-setup` con argumentos --root explícitos; previsualiza y confirma la selección en el servidor separado, detén la configuración e inicia el servidor de auditoría con el TOML generado. No se enumeran carpetas personales automáticamente. Véase [guía del operador](OPERATOR_GUIDE_ES.md). Nunca ejecutes contra datos personales o de producción.
