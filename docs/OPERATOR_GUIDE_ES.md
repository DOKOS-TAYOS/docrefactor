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
docrefactor serve synthetic-demo/docrefactor.toml --prompt-token
```

El directorio synthetic-demo no debe existir antes de la demo. La instalación puede descargar paquetes públicos; para instalación sin índice consulta el wheelhouse en README.md. No se necesita modelo, API de pago ni GPU. Con `--prompt-token`, utiliza una terminal privada sin grabación y elige un token aleatorio fuerte de 32–256 caracteres ASCII en tu gestor de contraseñas; introdúcelo de forma oculta y usa ese mismo valor para iniciar sesión. No se imprime el token ni se permite entrada con eco. El nombre anterior `--generate-token` sigue aceptado como alias de `--prompt-token`. No compartas ni reutilices el token. Si existe la variable DOCREFACTOR_UI_TOKEN, no uses esta opción. Sin la opción se mantiene el token de entorno o el prompt oculto de 32–256 caracteres ASCII. Abre http://127.0.0.1:8765, inicia sesión y selecciona español. No expongas el servidor a la red ni uses un proxy inverso.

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

Objetivo: comprobar la utilidad de la interfaz y del flujo de auditoría y planificación actual, sin habilitar el ejecutor. Utiliza un checkout actualizado de main que incluya este procedimiento, un entorno virtual limpio y una demo nueva. No introduzcas documentos reales, credenciales de proveedores ni modelos.

Desde la raíz del checkout, con el entorno virtual activado:

```sh
python -m pip install ".[server]"
python -m docrefactor demo synthetic-demo
python -m scripts.l1_demo_check
python -m docrefactor check synthetic-demo/docrefactor.toml
python -m docrefactor scan synthetic-demo/docrefactor.toml
python -m docrefactor report synthetic-demo/docrefactor.toml
python -m docrefactor serve synthetic-demo/docrefactor.toml --prompt-token
```

El verificador solo admite la demo fija recién generada; no acepta rutas arbitrarias. Conserva el valor `source_fingerprint` de la primera respuesta JSON. Si el estado no es `verified`, no continúes con esa demo. El servidor permanece en primer plano: abre http://127.0.0.1:8765 y usa el mismo token introducido de forma oculta en la terminal privada.

Completa este recorrido, sin necesidad de tomar capturas salvo para ilustrar un defecto ficticio:

| Paso | Tarea |
|---|---|
| 1 | Iniciar sesión, alternar idioma y tema, navegar por las vistas. |
| 2 | Explora el árbol de archivos predeterminado; comprueba tamaños, totales registrados y profundidad. Pasa el ratón sobre una fila para ver su ruta relativa completa. Busca `notes.md`, arrastra el divisor del inspector y prueba zoom y desplazamiento en el mapa visual. |
| 3 | Analiza `notes.md`, pulsa Guardar o revisar evidencia y confirma Registrar observación; consulta dependencias y permisos. |
| 4 | Pulsa Clasificar en el flujo superior; introduce extensión `.md` y categoría `records`, añade la regla, previsualiza y aprueba. Pulsa Siguiente: elegir carpetas de destino. Elige categoría `records` y carpeta `empty`, y pulsa Asignar carpeta. |
| 5 | Pulsa Previsualizar borrador, cambia el nombre candidato a `notes-reviewed.md`, vuelve a previsualizar y guarda el borrador bloqueado. |
| 6 | Pulsa Comparar árboles guardados. Despliega `engineering/project-a` en el árbol actual y `empty` en el propuesto. Selecciona `notes.md` o `notes-reviewed.md` para comprobar la correspondencia; cambia al mapa visual si lo deseas. Ejecuta la inspección confirmada y comprueba que no existe ninguna operación ejecutable. |
| 7 | Probar una consulta local, la navegación con teclado y cerrar sesión. |

Cuando termines, detén el servidor con Ctrl+C. Desde el mismo checkout ejecuta (sustituye HUELLA por el valor hexadecimal conservado):

```sh
python -m scripts.l1_demo_check --expect HUELLA
```

Debe devolver `status: verified` y `before_after_match: true`. Comprueba los cinco archivos, seis directorios, contenido esperado, manifiesto, configuración y huella de las observaciones de identidad y metadatos disponibles. No escribe en la demo. No certifica ACL nativas, protección de solo lectura por el SO, ausencia de escrituras transitorias ni seguridad frente a modificaciones concurrentes. El acceso a los archivos puede cambiar su atime.

Devuelve un resumen sin rutas privadas, tokens ni contenido real:

```text
SO / Python / SHA del checkout:
Pasos 1–7 (correcto / fallo / omitido, con causa):
Huella antes/después (correcta / fallo):
Tiempo aproximado y dificultades concretas:
¿Se entiende que inspeccionar o guardar no autoriza mover archivos?
¿El flujo es intuitivo respecto al visor de referencia?
```

No marques una tarea omitida como correcta. Si la interfaz no resulta comprensible, señala qué acción no pudiste localizar o completar. La evaluación sigue siendo independiente y no puede sustituirse por CI. Una segunda evaluación sobre una copia preparada estática y protegida por el SO requiere autorización aparte.

## Interfaz visual (revisión 2.25, CI superada; aceptación independiente pendiente)

Explorar abre el mapa visual. Despliega carpetas mediante las tarjetas, selecciona un documento para mostrar sus acciones en el inspector y usa Lista de archivos para la tabla paginada. Los conectores solo representan pertenencia a carpetas; los colores identifican ramas, no riesgos. La búsqueda muestra resultados planos. Todas las secciones conserva la presentación completa; los diagnósticos se despliegan bajo demanda. Sigue sin haber operaciones de movimiento autorizadas. Repite la evaluación independiente tras la validación del incremento y compara con el visor de Marketing Web Analytics.

En Windows, si el lanzador de consola falla, utiliza `python -m docrefactor` en el entorno virtual y ejecuta el servidor en una terminal interactiva. El informe L1 no contiene el error exacto, por lo que su causa no está diagnosticada.

### Comparación visual de un borrador guardado

Tras guardar el borrador bloqueado, pulsa Comparar árboles guardados. Ambas vistas comparten carpeta, búsqueda y página. Selecciona un documento para consultar sus dos rutas; Mostrar carpeta actual y Mostrar carpeta propuesta permiten localizar sus directorios. La ausencia de una tarjeta en la página no significa borrado. Puedes alternar mapa y lista. No se modifica ningún documento. CI del incremento superada; aceptación independiente pendiente.

### Auditoría visual

En Auditoría, el resumen superior corresponde al inventario completo. Carga el informe del directorio seleccionado para ver los totales locales y las incidencias registradas. Selecciona una categoría de la gráfica para abrir su listado paginado; las rutas restringidas siguen ocultas. Los recuentos no miden gravedad ni garantizan cobertura completa. La misma inspección está disponible en los diagnósticos de Explorar. CI del incremento superada; aceptación independiente pendiente.

### Mapa de referencias observadas

Selecciona un documento con evidencia registrada y abre Dependencias. Elige Entrantes o Salientes; las flechas muestran referencias directas de la página histórica, no pertenencia a carpetas. Selecciona una conexión para consultar sus líneas y cambia a la tabla si necesitas los identificadores. Las referencias sin resolver aparecen separadas y nunca representan documentos identificados. No implica cobertura completa ni autorización de movimiento. CI del incremento superada; aceptación independiente pendiente.

### Espacio de consultas local

En la consola de consultas, selecciona una pregunta sugerida o escribe un comando admitido y elige su presentación. Puedes volver a mostrar las últimas cinco respuestas de esta sesión sin repetir la petición. Las preguntas son independientes: no se interpretan referencias a turnos anteriores. Nueva conversación limpia el historial y el formulario; el historial no se guarda ni se transmite y se descarta al cambiar el ámbito. No hay modelo activo. CI del incremento superada; aceptación independiente pendiente.

## 6. Comparación visual reproducible y nueva aceptación L1

Las vistas de auditoría, inventario, dependencias, borrador y consultas ya han superado sus pruebas de navegador. La aceptación del operador sigue pendiente. Compara con Marketing Web Analytics usando exclusivamente sus fixtures ficticios (ver docs/portable-viewer.md y docs/manual-chatbot.md). No se exige igualdad de píxeles ni equivalencia entre URL y documentos.

Para obtener capturas de DocRefactor en un directorio nuevo, fuera de las raíces auditadas, desde el checkout revisado y el entorno virtual (Bash, perfil Chromium de Linux):

```sh
python -m pip install ".[server,browser-test]"
python -m playwright install chromium
export DOCREFACTOR_VISUAL_EVIDENCE_DIR="$PWD/visual-evidence-l1"
python -m unittest discover -s tests -p test_browser.py -v
unset DOCREFACTOR_VISUAL_EVIDENCE_DIR
```

En PowerShell, establece `$env:DOCREFACTOR_VISUAL_EVIDENCE_DIR = "$PWD/visual-evidence-l1"` antes de las pruebas y usa `Remove-Item Env:DOCREFACTOR_VISUAL_EVIDENCE_DIR` después. Las pruebas que usan nombres de archivo POSIX pueden no pasar en Windows. Las diez capturas PNG corresponden a regiones de cinco vistas, con viewport de 1440×900 y 390×800, no necesariamente a imágenes de esas dimensiones. No se sobrescriben capturas anteriores ni se suben a Actions automáticamente. La opción no debe usarse con datos reales. Las pruebas ordinarias no generan capturas.

En las mismas resoluciones y con el mismo idioma, comprueba: mapa e inspector, claridad de flechas y pertenencia, comparación actual/propuesta, filtros de auditoría, presentación de respuestas y limpieza de historial. Registra para cada vista si se entiende la acción siguiente, si hay desplazamiento horizontal de página no deseado, si el foco es visible y si se distinguen los límites de cobertura y autorización. Anota diferencias concretas frente a Marketing, indicando cuáles impiden completar una tarea. No consideres capturas o CI como sustituto de la evaluación independiente. Continúa con el procedimiento de la sección 5 y conserva el informe de resultados sin datos privados.

### Ajuste del espacio de exploración

En Explorar, con el mapa visual y una ventana de más de 1000 píxeles, usa el control de anchura del inspector (también con flechas, Inicio y Fin). Ampliar mapa desplaza el inspector debajo del lienzo; no elimina la selección ni oculta la evidencia. Restaurar vista lateral recupera la anchura elegida. En pantallas estrechas los paneles se apilan automáticamente. Los ajustes no se guardan y se restablecen al cerrar sesión. CI superada; aceptación independiente pendiente.

### Zoom y desplazamiento del mapa

Usa el deslizador, los botones o Ctrl + rueda sobre el mapa para ajustar el tamaño entre 50% y 150% en pasos de 5 puntos. Arrastra el fondo con el ratón para desplazar el lienzo sin seleccionar tarjetas; el desplazamiento nativo y por teclado sigue disponible. Restablecer tamaño vuelve al 100% y al origen del desplazamiento. No modifica el inventario ni sus límites. CI superada; aceptación independiente pendiente.

### Tema claro y oscuro

El selector Tema de la cabecera permite cambiar entre claro y oscuro tanto en auditoría como en la configuración inicial. Los mapas mantienen sus fondos y colores de ramas para conservar la distinción de relaciones. El cambio no altera datos, selección, filtros ni permisos; es exclusivamente visual. La elección permanece en la página, no se almacena y vuelve a claro al recargar. CI superada; evaluación visual independiente pendiente.

### Resultado requerido para cerrar la evaluación L1

Completa las secciones 5 y 6 con el checkout revisado que incluya el PR #37. Prueba también el tema oscuro, zoom, desplazamiento y anchura del inspector. Registra el SHA, sistema, versión de Python, resultado por tarea, comparación con Marketing, errores exactos sanitizados y verificación del manifiesto. Indica si el flujo es ahora comprensible sin guía o qué pasos siguen impidiendo su uso. No se presupone aceptación ni se requiere evaluar datos reales. Si las capturas no se generan, registra ese hecho; no sustituyas la comparación por los resultados de CI. La etapa de recuperación L2 permanece bloqueada hasta acordar sus límites de autorización, persistencia y aislamiento.

## Revisión 2.27: resultado parcial y continuidad

El operador ha confirmado que el servidor funciona y ha mostrado las vistas principales en tema oscuro. Ha pedido iconos, mejores estados hover y navegación más intuitiva, sin detener el desarrollo funcional por el pulido visual. No se ha recibido todavía el recorrido completo ni la comparación de huellas. Se mantienen pendientes la aceptación L1 y las garantías de seguridad. Las mejoras de interfaz se agrupan con el desarrollo normal; no es necesario repetir la evaluación tras cada PR. En L1 solo se emplean datos ficticios. El trabajo no mutante puede continuar sin habilitar copias ni movimientos reales.

También se admite `--prompt-token` (alias histórico `--generate-token`) en `serve-setup`, con una credencial independiente introducida sin eco y sin transición automática de sesión. No utilices una sesión grabada ni compartas el token.

En la consola, Revisión de clasificación ofrece accesos directos a archivos sin clasificar, sugerencias por carpeta y sugerencias por referencias. Requieren una taxonomía aprobada vigente; no aprueban categorías ni modifican documentos. Estos accesos seleccionan la presentación de tabla. CI pendiente.

### Reevaluación L1: recorrido guiado (revisión 2.37)

El operador de la revisión anterior no pudo descubrir cómo continuar a partir del paso 3. La navegación principal ahora separa Explorar, Clasificar, Organizar y Consultar; las acciones técnicas secundarias tienen iconos con nombres accesibles y ayuda. Los editores de reglas y destinos ofrecen campos y selectores, con el texto avanzado disponible bajo demanda. La clasificación y el borrador siguen siendo históricos, con previsualización y confirmación exactas; no hay movimiento autorizado. Los cambios requieren CI y nueva prueba independiente. No vuelvas a usar una demo ya alterada para comparar con la huella de otra sesión.

La comparación de borradores guardados abre dos árboles independientes y permite desplegar sus ramas, con la misma identidad resaltada si ambos archivos son visibles. El mapa por niveles y la búsqueda compartida siguen disponibles. Las rutas propuestas son hipotéticas, no movimientos ejecutados. Validación CI de este incremento y reevaluación independiente pendientes.

### Reevaluación visual: interfaz compacta (revisión 2.39)

La barra principal tiene una sola navegación con nombres visibles. El icono de sol/luna alterna el tema y el botón Guía abre el recorrido completo dentro de la aplicación. Los botones (?) muestran ayuda al pasar el ratón, enfocarlos o pulsarlos. Explorar abre el árbol; la tabla queda como vista avanzada y el mapa visual mantiene sus controles de zoom. Los totales de carpeta cuentan descendientes registrados (sin incluir la propia carpeta), los bytes lógicos y la profundidad máxima relativa. `≥` indica una cota inferior por el límite de consulta o por tamaños desconocidos; un total no disponible no equivale a cero. No son mediciones en vivo ni cobertura completa del origen. En escritorio arrastra el divisor del inspector; las flechas ajustan su ancho, Inicio/Fin aplican los límites e Intro o doble clic restablece el valor. Los paneles se apilan en ventanas estrechas. Estas instrucciones sustituyen las antiguas referencias al selector de tema y al control de anchura. CI y aceptación independiente de este incremento pendientes.


## Checkpoint final consolidado del piloto restringido (roadmap 2.64)

L1 se aceptó con reservas de usabilidad; L2 y L3 se aceptaron exclusivamente para los perfiles sintéticos documentados. El mantenedor ha acordado cerrar primero el piloto con reglas de clasificación definidas y aprobadas por el usuario y revisión asistida. La calidad de las sugerencias automáticas sigue sin aceptarse; los dos candidatos experimentales no se han adoptado. No se afirma que exista una edición manual de categoría por documento. No repitas la recuperación nativa, no generes otro holdout semántico ni habilites escritura sobre documentos reales. Esta única sesión humana evalúa el alcance restringido; no autoriza lanzamiento.

1. Utiliza la revisión integrada que incluya este checkpoint y que tenga CI satisfactoria, según el roadmap. Registra el SHA exacto. Crea un entorno limpio (Python 3.11 o 3.12) y construye/instala el paquete desde ese checkout revisado según el README. La CI validó wheels por plataforma, pero no los publicó ni los retuvo como artefactos descargables; no existe un nuevo lanzamiento. Registra commit, SO, Python, perfil instalado y resultado de la comprobación de dependencias. Sigue la sección 1 y el procedimiento offline del README cuando corresponda. Crea una demo nueva, ejecuta las comprobaciones inicial y final de huella descritas en la guía. No uses las instrucciones históricas de revisiones anteriores como gates vigentes.
2. Usa la demo nueva y las tareas de las secciones 2, 3 y 5: define y aprueba deliberadamente una regla de taxonomía, comprueba los resultados, los archivos sin clasificar y la necesidad de revisión. No interpretes las sugerencias por carpeta o referencias como decisiones validadas; una abstención no equivale a fallo de seguridad. Comprueba que las categorías y las propuestas dependen de la revisión aprobada y no autorizan operaciones. Registra los minutos reales de trabajo y las dificultades. No repitas los experimentos semánticos ni ajustes sus algoritmos; se aplazan a otra fase. No compartas textos, rutas privadas ni datos por documento.
3. Recorre Explorar, Clasificar, Organizar y Consultar con la demo. Verifica búsqueda y consultas bilingües, contexto declarado frente a política, taxonomía y clasificación, evidencia incompleta, versiones y elección humana explícita, colisiones y renombrado hipotético, dos árboles y borrador bloqueado. Registra por tarea completada/parcial/abstención/fallo, tiempo, correcciones y si el significado era comprensible sin ayuda. Ningún borrador autoriza mover, archivar o eliminar.
4. Comprueba en español e inglés navegación por teclado, orden y visibilidad del foco, botones con nombre accesible, diálogos/ayuda, lector de pantalla si está disponible, ampliación y ventana estrecha. Distingue probado, no probado y defecto reproducible; no presupongas conformidad WCAG. Anota cualquier barrera concreta, no una calificación genérica. Comprueba huella final y cierra sesión/servidor.
5. Entrega solo un resumen: revisión y perfil instalado, resultado de pip check, huellas inicial/final, tareas completadas/parciales/fallidas/no probadas, tiempos y correcciones, accesibilidad/localización y limitaciones. Indica expresamente si aceptas el piloto restringido con reglas manuales y sugerencias automáticas no validadas, o qué defectos reproducibles bloquean esa aceptación. El repositorio conserva los resultados técnicos de CI; no hace falta repetirlos manualmente. La evaluación independiente y la decisión formal siguen pendientes; la CI no las sustituye.

Los nuevos benchmarks de desarrollo se ejecutan sin argumentos de rutas con `python -m docrefactor.inventory_task_benchmark` y `python -m docrefactor.workflow_task_benchmark` en la instalación revisada. Son ejemplos públicos de regresión, no el holdout. El commit de código de la PR #94 superó CI, investigación y distribución (20/20 trabajos). Consulta también la CI posterior a la integración antes de comenzar. La instalación local, la revisión independiente y la aceptación del piloto todavía no se han realizado.

No se requiere generar muestras de clasificación nuevas para este checkpoint. La CI de distribución verifica la instalación desde wheel y los activos empaquetados; si aún no hay evidencia del commit vigente, utiliza el workflow existente Distribution and scale en main (ejecución manual). No repitas por separado el benchmark de 100k archivos en tu equipo. Una revisión de agente puede preparar evidencias técnicas, pero la decisión de aceptación corresponde al operador humano.

## Recorrido M1 actual: auditoría, borrador y derivada reversible

Vigente desde el roadmap 3.07. Sustituye las instrucciones históricas que indicaban que todas las operaciones de movimiento estaban sin implementar. La aceptación independiente de #140 cubre 28 pruebas nativas en WSL (sin fallos ni omisiones), no la aceptación humana de esta guía. Usa exclusivamente una demo nueva y datos ficticios. El ejecutor experimental solo funciona desde un checkout Linux compatible, no desde Windows nativo ni desde la interfaz web. La auditoría y el borrador permanecen de solo lectura.

### 1. Preparar y guardar el borrador

Desde el checkout de confianza, con Python y el entorno de la sección 1, comprueba el SHA y usa una ruta nueva, privada, absoluta, en un sistema de archivos local Linux (no un montaje de Windows). No reutilices una sesión de recuperación anterior. El directorio debe tener modo 0700, un solo origen copy y configuración sin restricciones ni políticas gestionadas. Deben existir las herramientas de aislamiento del README: unshare, setpriv y strace de confianza, kernel con namespaces de usuario sin privilegios y Landlock ABI 3+. Nunca ejecutes como root ni debilites la política del equipo para conseguir un resultado positivo.

```bash
git rev-parse HEAD
git status --short
PYTHONPATH=src python3 -m docrefactor generated-local-check
```

Un test de namespaces positivo no prueba el aislamiento de cada operación. Si el entorno no admite el perfil, conserva la evidencia y detente.

Crea la demo como en la sección 1, utilizando una ruta nueva de tu elección. Por ejemplo, desde el checkout:

```bash
WS="$HOME/docrefactor-m1-demo"
PYTHONPATH=src python3 -m docrefactor demo "$WS"
PYTHONPATH=src python3 -m docrefactor check "$WS/docrefactor.toml"
PYTHONPATH=src python3 -m docrefactor scan "$WS/docrefactor.toml"
```

Abre la interfaz local según la sección 1, usando esa configuración. En Organizar, elige Seleccionar archivos individuales. Para el caso ordinario, selecciona report.txt de engineering/project-b, como destino empty y conserva su nombre; para un caso de duplicados separado, elige report.txt de engineering/project-a como conservado y report-copy.txt como candidato a archivar en empty. Cada caso requiere su propio workspace nuevo, consentimiento explícito de lectura cuando proceda y borrador guardado. Para versiones utiliza otra demo ficticia con hermanos de nombre design_v1.txt, design_v2.txt y design_v3.txt creados antes de escanear, de contenido UTF-8 sencillo distinto; designa expresamente cuál conservar y selecciona uno o dos de los otros hacia una carpeta existente distinta. No se infiere que el documento más reciente sea el correcto.

Previsualiza, guarda y verifica el borrador en los dos árboles. Selecciona solo uno o dos movimientos independientes, sin exclusiones, en carpetas existentes y nombres portables. No interpretes el borrador bloqueado como autorización. Detén el servidor antes del ciclo nativo. No rescanees ni cambies la configuración o designación entre backup y revisión de movimiento.

```bash
PYTHONPATH=src python3 -m docrefactor plan-current "$WS/docrefactor.toml"
PYTHONPATH=src python3 -B scripts/local_prepared_code_identity.py
```

Conserva de forma privada e independiente del árbol de recuperación el SHA, los dos code_digests y revision_digest del borrador vigente. Estos valores tienen propósitos distintos. No derives aprobaciones ni anclas leyendo los archivos del journal. La colección íntegra debe admitir la gramática independiente TXT/Markdown del README (hasta 1 MiB por documento para movimiento, sin enlaces externos, imágenes, código ni sintaxis desconocida); el límite de recuperación es 32 archivos de hasta 16 MiB y 64 MiB total, pero no amplía el perfil de movimiento.

### 2. Cuatro autorizaciones separadas

Los siguientes comandos son previsualizaciones: ejecuta cada uno individualmente. Sustituye REVISION, BACKUP, RESTORE y FORWARD por los valores exactos obtenidos y conservados del paso correspondiente. No copies valores de otra operación. Para confirmar una etapa, repite exactamente su comando añadiendo --approval-digest DIGEST --confirm, con el approval_digest que devolvió esa previsualización, únicamente tras revisar qué acción y ámbito autoriza.

| Etapa | Resultado que se debe conservar |
|---|---|
| Backup | verified_backup, backup_anchor |
| Restore | verified_restore, restore_anchor |
| Forward | guarda approval_digest antes de confirmar; verified_forward después |
| Rollback | approval_digest nuevo del prefijo actual, verified_rollback después |

```bash
# Backup: preview.
PYTHONPATH=src python3 scripts/local_prepared_copy.py --config "$WS/docrefactor.toml" --revision-digest REVISION
# Restore: preview using the verified backup anchor.
PYTHONPATH=src python3 scripts/local_prepared_copy.py --restore-workspace "$WS" --backup-anchor BACKUP
# Forward: preview only if the standalone scope attestation is true.
PYTHONPATH=src python3 scripts/local_prepared_move.py --config "$WS/docrefactor.toml" --revision-digest REVISION --backup-anchor BACKUP --restore-anchor RESTORE --standalone-copy
# Inverse: preview using the independently retained forward approval.
PYTHONPATH=src python3 scripts/local_prepared_move.py --rollback-workspace "$WS" --forward-approval FORWARD
```

La copia de entrada y el backup no son operandos del movimiento. El destino de la operación es únicamente prepared-recovery/restore. La restauración y el rollback no necesitan la copia de entrada ni la base de datos original; la revisión forward sí. La declaración standalone-copy solo es válida si la derivada está sin usar y no existen dependencias externas o implícitas. No presupongas que una cobertura parcial demuestra ausencia de dependencias. Nunca uses estos comandos en un origen real ni para una colección de formatos no admitidos.

### 3. Si algo falla o se interrumpe

```bash
PYTHONPATH=src python3 scripts/local_prepared_status.py --workspace "$WS"
PYTHONPATH=src python3 scripts/local_prepared_status.py --workspace "$WS" --forward-approval FORWARD
```

El primer comando solo observa marcadores privados; su presencia no demuestra verificación. El segundo, con una aprobación forward conservada fuera del workspace, solicita la previsualización nativa de rollback. Si devuelve rollback_preview_verified, revisa su nuevo digest y utiliza el comando separado de rollback, nunca la previsualización de forward. Si el estado es incompleto, incompatible o inesperado, conserva todos los outputs y el checkout original; no borres registros, no reconstruyas anclas a partir de ellos ni repitas forward. No hay migración de journal ni recuperación general ante pérdida de volumen o fallo de energía.

### 4. Aceptación independiente de la experiencia

En una sesión consolidada, comprueba la instalación limpia del paquete vigente y la guía de auditoría en Windows/Linux; realiza el recorrido nativo solo en Linux no root, con una demo nueva por caso. Registra el SHA, perfil y resultados de cada etapa; compara huellas de los archivos de entrada y backup antes/después, comprueba que la derivada cambia únicamente según el borrador y que el rollback restituye las ubicaciones. Incluye una negativa de referencia que cambiaría de identidad o destino ocupado, sin alterar los controles. Evalúa claridad del paso siguiente, teclado, foco, ampliación, traducción y rechazo sin necesidad de conocer la arquitectura interna. No hace falta repetir manualmente los benchmarks previos ni los 28 tests si el código compatible es idéntico y la CI vigente pasa. Informa de los pasos completados, omitidos, fallidos y confusos, tiempos aproximados y si aceptarías ese alcance experimental. No compartas rutas privadas, documentos, anclas ni tokens. La aceptación humana sigue pendiente; no es autorización de lanzamiento.


### Continuidad desde la interfaz

Al cargar o guardar un borrador manual bloqueado aparece «Continuar en una terminal Linux de confianza». El campo de solo lectura contiene su último digest guardado, no una aprobación. Se oculta al editar o previsualizar y se borra al cambiar de ámbito o cerrar sesión. Identifica el tipo de borrador y el número de movimientos; avisa de los límites básicos, sin comprobar la admisión nativa. Copia manualmente el digest si procede y verifica en la terminal que coincide con plan-current. No se ejecutan comandos ni se transfieren datos desde el navegador.

### Cola de revisión documental (M2, sin modelo)

En Lotes de extracción, carga la cola de revisión para localizar los documentos sin observación, pendientes de revisión humana o con etiqueta S2/S3/S4. Las etiquetas independientes proceden únicamente de la última revisión de la última evidencia del escaneo vigente; una nueva observación deja pendiente otra revisión. Los recuentos están acotados a 10.000 archivos registrados y se muestran como máximo 100 coincidencias. Se cuentan los archivos con lectura o IA denegada sin mostrar sus nombres. Si cambia un filtro, el ámbito o una evidencia mediante la interfaz, vuelve a cargar la cola. Esta búsqueda no vuelve a leer los documentos, no verifica su estado en vivo y no autoriza exportación ni movimientos. Un estado desconocido no significa ausencia de riesgo.

Puedes acotar la cola mediante el campo Carpeta: indica una ruta relativa registrada, como `engineering/project-a`, o `.` para el origen completo. Los límites y recuentos se refieren a esa carpeta y sus descendientes. Las carpetas desconocidas o restringidas se rechazan con el mismo error. Cambiar la carpeta borra los resultados históricos mostrados; cambiar de origen o cerrar sesión también reinicia la carpeta y la selección del lote. Los documentos sin observación pueden añadirse individualmente al borrador del lote, sin iniciar lecturas ni procesamiento automático. La previsualización, aprobación exacta y confirmación de cada paso siguen siendo necesarias.

Para localizar hallazgos de riesgo, combina Carpeta y Estado de revisión con Etiqueta de revisión positiva (por ejemplo, Credenciales) y, opcionalmente, una observación positiva: Sospechado o Presente. Las opciones proceden de las capacidades del servicio. No se puede buscar ausencia de riesgo ni autorización. Si corriges una revisión o registras nueva evidencia, vuelve a cargar la cola; los resultados anteriores se invalidan.

En las filas con observaciones registradas, Evidencia guardada abre el inspector del documento correspondiente. Abrirlo no vuelve a leer el archivo ni cambia su clasificación. Registrar, revisar o corregir una evidencia sigue requiriendo la confirmación existente. Las filas sin observación conservan la selección para el lote.

Tras cargar la cola, abre Hallazgos positivos por etiqueta para ver cuántos documentos revisados tienen etiquetas positivas y los recuentos de observaciones sospechadas y presentes por categoría. Estos recuentos corresponden al ámbito permitido examinado antes de los filtros de resultados; no representan una auditoría exhaustiva. Las etiquetas pueden coincidir en un mismo documento y cero no significa ausencia de riesgo. El resumen se borra al invalidar la cola.
