# Recorrido MVP-A: demo representativa y arranque local

Estado: candidato de desarrollo, pendiente de CI e evaluación independiente. Solo datos ficticios y copias estáticas expresamente autorizadas. No se habilita ninguna operación sobre documentos originales.

## Arranque

Instala el perfil de servidor en un entorno virtual privado desde un checkout revisado o wheelhouse validado. Con Python 3.12 y el entorno activado:

```sh
python -m pip install ".[server]"
docrefactor serve-demo fictional-mvp
```

Ejecuta el segundo comando desde un directorio local de confianza, con terminal privada interactiva y sin DOCREFACTOR_UI_TOKEN previo. Crea exclusivamente un destino nuevo, nunca reutiliza uno existente. Introduce el token en la URL loopback que muestra la terminal. No compartas el token ni expongas el servidor. El escaneo requiere tu acción explícita. Si el puerto está ocupado, detén el proceso; conserva el espacio creado y arranca con `docrefactor serve fictional-mvp/docrefactor.toml --generate-token --port 8767` tras comprobar el destino. También puedes crear solo la demo con `docrefactor demo fictional-mvp --representative`. El piloto anterior conserva su comando y verificador.

## Recorrido

1. Escanea. La colección física contiene 20 archivos y 9 directorios, incluido el raíz; se espera inventario parcial con 19 archivos observados por la restricción .secret. Consulta las incidencias, no interpretes la omisión como ausencia física ni intentes eludirla.
2. Busca notes.md desde el origen. Deben aparecer dos rutas; el indicador distingue carga de inventario y vista vacía. La búsqueda compara rutas/nombres registrados, no texto documental. Cambia a español y verifica la etiqueta de cobertura.
3. Comprueba los dos informes hermanos de engineering/project-a. El informe de project-b no es candidato a retirada por igualdad entre directorios.
4. Inspecciona links.md con confirmación; contiene una referencia a report.txt y una a un destino ausente. Verifica los límites de cobertura. opaque.bin es un formato no compatible. Designa explícitamente una versión de design_v1/v2/v3 si procede; v1 es la versión vigente del escenario, no la más reciente.
5. Clasifica .md como records y previsualiza la asignación a empty. Los notes.md de ambos proyectos tienen el mismo nombre: comprueba los conflictos y revisa los nombres de forma explícita antes de guardar el borrador bloqueado. No se mueve ningún documento.
6. Compara los árboles, conserva la evidencia y cierra sesión. La prueba automatizada comprueba el inventario, igualdad y huellas de bytes/mtime antes/después; la aceptación de todo el recorrido instalado sigue pendiente. No uses el verificador fijo l1_demo_check para esta colección diferente.

Para seleccionar otras copias ficticias expresamente autorizadas, utiliza el flujo existente `serve-setup` con argumentos --root explícitos; previsualiza y confirma la selección en el servidor separado, detén la configuración e inicia el servidor de auditoría con el TOML generado. No se enumeran carpetas personales automáticamente. Véase [guía del operador](OPERATOR_GUIDE_ES.md). Nunca ejecutes contra datos personales o de producción.
