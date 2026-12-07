# Guía de operación en español: vista previa local

Esta guía describe el flujo existente, no una versión de producción. Utiliza primero datos ficticios. Una copia preparada, estática, expresamente autorizada y protegida contra escritura por el sistema operativo puede utilizarse para una evaluación independiente; no utilices almacenes corporativos activos, contenido hostil ni rutas concurrentemente modificadas. El estado SQLite debe quedar en almacenamiento local privado, fuera de todas las raíces. No compartas rutas, resultados, tokens ni bases de datos.

## 1. Instalación y demo

Con Python 3.11 o 3.12 en Windows o Linux, desde un checkout revisado:

```sh
python -m venv .venv
```

Activa el entorno: PowerShell `.\.venv\Scripts\Activate.ps1`, Bash `source .venv/bin/activate`. Después:

```sh
python -m pip install ".[server]"
docrefactor demo synthetic-demo
docrefactor check synthetic-demo/docrefactor.toml
docrefactor scan synthetic-demo/docrefactor.toml
docrefactor report synthetic-demo/docrefactor.toml
docrefactor serve synthetic-demo/docrefactor.toml
```

El directorio synthetic-demo no debe existir antes de la demo. La instalación puede descargar paquetes públicos; para instalación sin índice consulta el wheelhouse en README.md. No se necesita modelo, API de pago ni GPU. Introduce un token fuerte aleatorio de 32–256 caracteres ASCII en el prompt del servidor. Abre http://127.0.0.1:8765, inicia sesión y selecciona español. No expongas el servidor a la red ni uses un proxy inverso.

## 2. Auditoría

Usa la navegación por secciones para saltar a Explorar, Contexto, Taxonomía o Borrador de reorganización. Al abrir explícitamente un resultado de análisis, su encabezado recibe el foco si no has desplazado el foco a otro control. Cerrar el resultado devuelve el foco a Explorar. Comprueba la raíz seleccionada, los resultados y las incidencias. Navega por el árbol y busca archivos. Un resultado parcial no significa que los elementos ausentes no existan. Puedes ejecutar análisis de igualdad entre hermanos, consultar permisos nativos y analizar un archivo compatible mediante confirmaciones explícitas. La igualdad no autoriza eliminar; la observación ACL no verifica derechos efectivos.

En la demo, busca notes.md. Guarda una observación derivada, consulta sus dependencias y revisa la evidencia exacta. La cobertura incompleta no permite declarar un documento seguro. Un nuevo escaneo invalida decisiones históricas para el inventario actual. En Versiones, si existe una familia candidata, selecciona deliberadamente la versión actual, sin confiar en la fecha por sí sola. No se archivan archivos.

## 3. Organización y propuesta

En Contexto registra hechos y preferencias ficticios, indicando su procedencia. En Taxonomía, prueba una regla como `.md=records`, revisa la propuesta y aprueba su digest exacto. En Borrador de reorganización, utiliza una asignación de la categoría a un directorio ya existente (por ejemplo `records=empty` en la demo si aparece en el árbol). Revisa las rutas candidatas; puedes editar el nombre final de cada archivo candidato conservando su extensión y el directorio asignado. Vuelve a previsualizar después de cada edición para recalcular colisiones y bloqueos. Excluye las que deban permanecer, guarda el borrador y compara los árboles históricos. La inspección requiere confirmación adicional. Las observaciones de acceso nativo y de impacto sobre referencias históricas no autorizan movimientos ni prueban ausencia de dependencias. Las operaciones siguen bloqueadas: guardar un borrador no autoriza ejecutar movimientos.

Para una copia preparada distinta de la demo, detén el servidor, crea un workspace nuevo con `docrefactor init audit-workspace` y configura las raíces autorizadas en su TOML. Alternativamente, el modo serve-setup selecciona únicamente las rutas absolutas autorizadas al arrancar (README.md). No reutilices el token de setup para auditoría. Verifica permisos OS, espacio y estado fuera de las raíces antes de escanear; no elimines el estado para eludir restricciones.

## 4. Evaluación del operador

Registra versiones de Python y SO, commit/paquete, tiempos aproximados, pasos que funcionaron, etiquetas/confusiones, barreras de teclado o lector de pantalla, incidencias y abstenciones. No registres datos reales, tokens, nombres de archivo privados ni rutas. Comprueba que se distingue entre observación, revisión, propuesta y autorización, que los resultados parciales se entienden y que ninguna acción de análisis o borrador modifica la fuente. Anota cualquier defecto reproducible con una demo ficticia.

La guía no sustituye una evaluación independiente ni certifica accesibilidad. No utilices modelos, conectores reales, exportación de corpus, recuperación activa o borrado. Consulta PRODUCT_ACCEPTANCE_REVIEW.md para las carencias y README.md para los comandos exactos.

## 5. Evaluación independiente L1 (primero solo demo ficticia)

Objetivo: comprobar la utilidad del flujo actual, no la aceptación del ejecutor. Utiliza un checkout actualizado de main que incluya el PR #26 y el documento de planificación 2.23, y un entorno virtual limpio. Sigue los comandos de la sección 1. No introduzcas documentos reales, credenciales de proveedores ni modelos.

Antes de abrir la aplicación, conserva una huella de los archivos ficticios. Ejemplo en PowerShell, desde el directorio que contiene synthetic-demo:

```powershell
$before = Get-ChildItem synthetic-demo/copy -Recurse -File |
    Get-FileHash -Algorithm SHA256 |
    Sort-Object Path
```

En la interfaz, comprueba: iniciar sesión y alternar idioma sin perder la navegación; buscar notes.md; analizarlo y guardar evidencia; revisar dependencias y permisos; crear la regla .md=records y mapear records=empty; previsualizar, cambiar el nombre a notes-reviewed.md, volver a previsualizar y guardar; comparar árboles y realizar la inspección confirmada; comprobar que no existe ninguna operación ejecutable; cerrar sesión. Prueba también el recorrido con teclado. Si un paso no es posible, anota la causa, no lo marques como superado.

Al acabar:

```powershell
$after = Get-ChildItem synthetic-demo/copy -Recurse -File |
    Get-FileHash -Algorithm SHA256 |
    Sort-Object Path
Compare-Object $before $after -Property Path, Hash
```

La última orden no debe producir diferencias. Contrasta también el número de archivos y directorios con manifest.json y comprueba que empty sigue vacío. Esta comprobación de bytes/nombres no certifica por sí sola ACL, metadatos ni ausencia de escrituras transitorias.

Devuelve únicamente el resumen siguiente, sin rutas ni tokens ni capturas con información privada:

- SO, Python y SHA del checkout.
- Instalación, auditoría, evidencia, dependencias, borrador, árbol, inspección, teclado y cierre de sesión: correcto / fallo / omitido, con causa.
- Comparación de huellas y manifiesto: correcto / fallo.
- Tiempo aproximado y dificultades concretas; reproducibilidad con datos ficticios.
- ¿Se entiende que una inspección o un borrador no autorizan mover archivos?

Si todo funciona, registra el resultado antes de considerar una segunda evaluación sobre una copia preparada estática, expresamente autorizada y protegida por el SO. No uses el simple atributo de solo lectura como prueba de que el proceso no puede modificar, crear o eliminar entradas. No se autoriza esa segunda evaluación ni la ejecución de movimientos mediante esta guía.

## Interfaz visual (incremento 2.24, validación pendiente)

Explorar abre el mapa visual. Despliega carpetas mediante las tarjetas, selecciona un documento para mostrar sus acciones en el inspector y usa Lista de archivos para la tabla paginada. Los conectores solo representan pertenencia a carpetas; los colores identifican ramas, no riesgos. La búsqueda muestra resultados planos. Todas las secciones conserva la presentación completa; los diagnósticos se despliegan bajo demanda. Sigue sin haber operaciones de movimiento autorizadas. Repite la evaluación independiente tras la validación del incremento y compara con el visor de Marketing Web Analytics.

En Windows, si el lanzador de consola falla, utiliza `python -m docrefactor` en el entorno virtual y ejecuta el servidor en una terminal interactiva. El informe L1 no contiene el error exacto, por lo que su causa no está diagnosticada.

### Comparación visual de un borrador guardado

Tras guardar el borrador bloqueado, pulsa Comparar árboles guardados. Ambas vistas comparten carpeta, búsqueda y página. Selecciona un documento para consultar sus dos rutas; Mostrar carpeta actual y Mostrar carpeta propuesta permiten localizar sus directorios. La ausencia de una tarjeta en la página no significa borrado. Puedes alternar mapa y lista. No se modifica ningún documento. Validación del incremento pendiente.

### Auditoría visual

En Auditoría, el resumen superior corresponde al inventario completo. Carga el informe del directorio seleccionado para ver los totales locales y las incidencias registradas. Selecciona una categoría de la gráfica para abrir su listado paginado; las rutas restringidas siguen ocultas. Los recuentos no miden gravedad ni garantizan cobertura completa. La misma inspección está disponible en los diagnósticos de Explorar. Validación del incremento pendiente.

### Mapa de referencias observadas

Selecciona un documento con evidencia registrada y abre Dependencias. Elige Entrantes o Salientes; las flechas muestran referencias directas de la página histórica, no pertenencia a carpetas. Selecciona una conexión para consultar sus líneas y cambia a la tabla si necesitas los identificadores. Las referencias sin resolver aparecen separadas y nunca representan documentos identificados. No implica cobertura completa ni autorización de movimiento. Validación pendiente.

### Espacio de consultas local

En la consola de consultas, selecciona una pregunta sugerida o escribe un comando admitido y elige su presentación. Puedes volver a mostrar las últimas cinco respuestas de esta sesión sin repetir la petición. Las preguntas son independientes: no se interpretan referencias a turnos anteriores. Nueva conversación limpia el historial y el formulario; el historial no se guarda ni se transmite y se descarta al cambiar el ámbito. No hay modelo activo. Validación pendiente.
