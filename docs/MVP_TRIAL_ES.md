# DocRefactor: evaluación del MVP restringido (0.1.0a1)

Candidato temporal, no release. Solo datos sintéticos, sin modelos ni servicios de pago. No usar documentos reales, almacenes activos ni permisos adicionales. El mantenedor aceptó formalmente el MVP restringido el 13-12-2026; consulta las [evidencias y reservas](DEVELOPMENT_STATUS.md#mvp-c-restricted-mvp-acceptance-2026-12-13). No es una autorización de release.

| Perfil | Auditoría y borradores | Materialización |
|---|---|---|
| Windows, Python 3.12 | Sí | No |
| Linux/WSL compatible, Python 3.12 | Sí | Solo derivada aislada de texto, uno o dos movimientos manuales independientes |

## 1. Instalación desde el artefacto

Descarga el ZIP de Actions del run revisado Distribution and scale, solo tras comprobar la CI y distribución correspondientes al candidato exacto. Registra el SHA-256 del ZIP publicado por Actions y compáralo con tu descarga antes de extraerlo en un directorio nuevo local y privado. Revisa REVISION.txt y BUILD_INFO.json: indican el checkout real construido (en un PR puede ser un commit de merge) y el perfil. No confundir la huella con una firma ni dar por certificada la autenticidad.

Desde la raíz extraída, comprueba los hashes de SHA256SUMS.txt. Linux: `sha256sum -c SHA256SUMS.txt`. En Windows PowerShell:

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
    $expected, $relative = $_ -split '  ', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $relative).Hash -ne $expected) {
        throw 'Hash mismatch'
    }
}
```

Ante cualquier discrepancia, detente. Los hashes verifican integridad, no procedencia por sí solos. El bundle incluye evidencia de wheel/instalación y un inventario de componentes y avisos, no certificación completa de licencias, SBOM, autenticidad o seguridad del sistema operativo.

Con Python 3.12, ejecuta desde la raíz del bundle:

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --only-binary=:all: --find-links wheelhouse "docrefactor[server]==0.1.0a1"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m docrefactor serve-demo fictional-mvp
```

Linux Bash:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --no-index --only-binary=:all: --find-links wheelhouse "docrefactor[server]==0.1.0a1"
python -m pip check
python -m docrefactor serve-demo fictional-mvp
```

Detente si algún comando falla. Usa una terminal interactiva privada, elige un token aleatorio fuerte de 32–256 caracteres ASCII e introdúcelo de forma oculta; usa ese mismo token al iniciar sesión y no lo compartas ni expongas el servidor. El destino debe ser nuevo y no se escanea automáticamente. Mantén el entorno y los scripts originales mientras exista una recuperación pendiente.

## 2. Auditoría y planificación (ambos perfiles)

Realiza el recorrido de MVP_START_ES.md con el paquete instalado (no repitas su instalación desde checkout). En Windows, usa el mismo prefijo `.\.venv\Scripts\python.exe -m docrefactor` para los comandos de CLI si no has activado la venv. Escanea los 19 archivos, verifica búsqueda, duplicados hermanos, designación de versión, referencias válidas/rotas, una regla de clasificación, colisión de nombres, edición y guardado del borrador bloqueado, y los árboles comparados. Comprueba español/inglés, teclado, zoom, cierre de sesión y parada del servidor. Verifica huellas independientes de la colección antes/después, incluyendo rutas y contenido; no confundir con certificación de ACL o escrituras transitorias.

Prueba la variante separada de 20 archivos con --representative-restricted según la misma guía; confirma que el inventario parcial impide la planificación. Nunca suprimas la restricción. En Windows termina aquí: no hay materialización nativa.

## 3. Materialización y recuperación (solo Linux/WSL)

En Linux/WSL, separa la venv del servidor de la ejecución nativa. El directorio native contiene únicamente código fuente revisado y los scripts necesarios, no un checkout Git. El arranque aislado de Python 3.12 desde una venv con enlaces simbólicos puede producir una cadena sys.executable distinta y el verificador rechazará la traza correctamente. Usa directamente el binario canónico del mismo Python 3.12 que instaló la venv, sin cambiar el verificador ni las políticas del sistema. Desde la raíz del bundle:

```bash
NATIVE_PY="$(readlink -f .venv/bin/python)"
test -n "$NATIVE_PY" && test -x "$NATIVE_PY"
"$NATIVE_PY" -c 'import sys; assert sys.version_info[:2] == (3, 12)'
NORMAL="$(env -i PATH=/usr/bin:/bin LC_ALL=C HOME=/nonexistent "$NATIVE_PY" -c 'import sys; print(sys.executable)')"
ISOLATED="$(env -i PATH=/usr/bin:/bin LC_ALL=C HOME=/nonexistent "$NATIVE_PY" -I -S -c 'import sys; print(sys.executable)')"
test "$NORMAL" = "$NATIVE_PY" && test "$ISOLATED" = "$NATIVE_PY"
cd native
"$NATIVE_PY" -B scripts/local_prepared_code_identity.py
```

Ejecuta cada comprobación por separado y detente ante cualquier salida no satisfactoria, incluso si la shell permite continuar. No cambies el intérprete entre fases. Este procedimiento de invocación canónica fue validado en la evaluación independiente WSL; las comparaciones de rutas no sustituyen el preflight ni ninguna autorización. Para todos los comandos nativos de las guías B y M1 (identidad, backup, restore, forward, informe, estado y rollback), sustituye python/python3 por `"$NATIVE_PY"`. Para la interfaz y el servidor conserva el Python de la venv instalada.

Deben coincidir exactamente con native_code_digests de ../BUILD_INFO.json. Conserva los valores y REVISION.txt de forma independiente de la recuperación. Para los comandos que siguen, la revisión se identifica con ese fichero, no con git rev-parse. En la guía OPERATOR_GUIDE_ES.md omite la instalación desde checkout y los comandos Git; conserva todas las demás restricciones. Usa los dos documentos del bundle (MVP_B_MATERIALIZATION_ES.md y OPERATOR_GUIDE_ES.md, sección del recorrido M1) para los comandos de las cuatro autorizaciones. No copies valores de otra operación. Si prefieres un checkout Git, debe contener los mismos bytes y las mismas identidades de código.

Ejecuta el preflight `PYTHONPATH=src "$NATIVE_PY" -B -m docrefactor generated-local-check` con un usuario no root y sistema de archivos local Linux. Exige los tres campos namespace/trace indicados en la guía B. Mantén todas las pruebas de aislamiento y Landlock; ante una negativa detente. No cambies la seguridad del sistema.

Crea una nueva colección de 18 archivos con --materialization según la guía B (usa un workspace privado nuevo fuera del bundle y un entorno Linux local). Registra el inventario/huella inicial antes de escanear. En el navegador inspecciona duplicados y versiones ficticias, aprueba una regla de clasificación, revisa la evidencia y crea el borrador manual de los dos movimientos indicados. Comprueba que la selección manual es la que queda guardada y que los demás 16 archivos permanecen en sus rutas; no es una operación general basada en categorías. Detén el servidor y sigue las previsualizaciones y confirmaciones separadas de backup, restore y forward. No derives anclas del workspace. Conserva originales, backup, derivada y anclas sin cambios externos.

Ejecuta el informe local con la aprobación forward conservada fuera del workspace: exige verified_materialized_collection, 18 archivos, 2 reubicados, 16 sin cambios, 0 omitidos/borrados. Comprueba las correspondencias, bytes de destino y conservación de originales y backup. Comprueba la negativa del informe con aprobación incorrecta (no confirmes una ejecución incorrecta). Obtén la previsualización independiente de rollback y confirma su digest exacto; exige verified_rollback y compara las huellas restauradas con las iniciales. El informe debe rechazar certificar el forward después del rollback. Si falla alguna fase conserva la evidencia y no repitas forward ni elimines archivos de recuperación.

## 4. Informe independiente de aceptación

En una sesión consolidada registra revisión y hash del artefacto, plataforma/Python, instalación, tareas de auditoría/planificación, teclado/zoom/idiomas, resultado nativo (solo Linux/WSL), huellas y negativas, duración aproximada por bloque, pasos confusos y defectos reproducibles. Distingue lo ejecutado, fallido, no admitido y omitido. No compartas rutas privadas, tokens, anclas, bases de datos ni documentos. No repitas benchmarks de escala. No pruebes formatos o tamaños fuera del alcance. La decisión formal de aceptar el MVP y cualquier release son separadas.


## 5. Suplemento de consolidación para el candidato model-free hacia 0.2.0

Este suplemento solo se aplica a un bundle posterior que incluya explícitamente
las mejoras V2-A/C/D y las pruebas instaladas de E1. No modifica la aceptación
histórica del MVP ni cambia la versión del paquete (0.1.0a1 durante desarrollo).
Verifica CI, Distribution and scale, revisión construida y hashes como en la
sección 1. No uses un artefacto anterior para aceptar las novedades.

En Windows y Linux/WSL, con Python 3.12 y la instalación offline anterior:

1. En la demo representativa de 19 archivos, antes de grabar evidencias,
   consulta `review coverage` y `cobertura documental`: 19 permitidos,
   19 sin observación. En la consola usa los formatos tabla y raw.
   Inspecciona y registra únicamente el documento ficticio
   `engineering/project-a/links.md` con los controles de confirmación,
   comprueba la referencia resuelta y la no resuelta, y revisa explícitamente
   la observación como S3. Consulta
   `explain evidence: engineering/project-a/links.md` y
   `explicar evidencia: engineering/project-a/links.md`; exige el mismo ID
   de evidencia, digest, revisión S3 y cobertura histórica. La cobertura
   agregada debe mostrar 18 sin observar y una revisada. Un documento
   conocido sin observación no debe aparecer como revisado. Una ruta
   inexistente y una instrucción fuera de la gramática deben rechazarse;
   el formato graph para cobertura debe abstenerse.
2. Sigue el borrador de MVP_START_ES.md. Inspecciona el borrador guardado
   explícitamente y comprueba las cuatro prioridades de revisión de
   referencias históricas, que suman las operaciones seleccionadas. La
   referencia de links.md al report.txt no trasladado cambia de relación;
   la referencia no resuelta sigue sin resolverse. El plan permanece
   bloqueado, con cero operaciones ejecutables. Editar o cambiar de origen
   invalida la inspección. No realices ningún movimiento de originales.
3. En otro directorio nuevo y privado, desde el entorno instalado, crea
   el corpus ficticio mixto versionado:
   `python -c "from pathlib import Path; from docrefactor.gold_corpus import create; create(Path('fictional-v2-mixed'), version=3)"`.
   Arranca `python -m docrefactor serve fictional-v2-mixed/docrefactor.toml --prompt-token`.
   Escanea y compara readiness con el manifiesto: 55 archivos, 46 candidatos,
   8 bloqueados por metadatos/compatibilidad, 1 lectura denegada. En el
   perfil base/servidor sin extra PDF, usa el filtro de candidatos,
   previsualización, confirmación y un checkpoint confirmado por archivo.
   Si completas los 46 pasos, se esperan 30 observaciones completadas,
   10 parciales, 6 rechazos de checkpoint y 8 bloqueados sin observación;
   la cobertura conversacional debe reconciliar 54 permitidos, 14 sin
   observar, 40 pendientes de revisión y cero revisados si no has
   efectuado revisiones, más 1 omitido. Comprueba los filtros de parciales
   y rechazos previos. Nunca intentes abrir el archivo denegado ni cambies
   las restricciones. Registra cualquier resultado parcial o no ejecutado.
4. En cada colección verifica por separado rutas y SHA-256 de los archivos
   sintéticos antes/después, teclado, zoom, cambio de idioma, cierre de
   sesión y parada del servidor. Registra revisión del bundle, plataforma,
   Python, tareas exactas y tiempos aproximados, fallos/omisiones y
   observaciones de accesibilidad. No envíes bases de datos, tokens ni
   documentos, rutas privadas o anclas.

La materialización sigue limitada al perfil Linux/WSL de la sección 3, con
una o dos operaciones independientes y todas sus aprobaciones. No se
habilitan nuevas operaciones ni modelos. La prueba independiente y la
decisión de aceptación del candidato siguen pendientes; la CI no las sustituye.

Usa V2_TRIAL_RECORD_ES.md del bundle para registrar tus resultados, inicialmente
no ejecutados. Cuando el bundle incluya LICENSE_NOTICE_INDEX.json y
LICENSE_NOTICES, comprueba sus hashes con SHA256SUMS.txt y la correspondencia
con WHEEL_EVIDENCE.json y COMPONENT_INVENTORY.json. Son copias verificadas
de los avisos dist-info de los wheels, no una certificación jurídica ni una
SBOM completa.


Si el bundle incluye SBOM.cdx.json y BUILD_PROVENANCE.json, comprueba ambos
con SHA256SUMS.txt. Contrasta los componentes, versiones y hashes con el
wheelhouse y el índice de avisos; la SBOM CycloneDX 1.6 cubre los wheels del
perfil base/servidor Python 3.12 y las dependencias Python activas. Incluye
huellas de miembros binarios detectados por nombre, no sus dependencias
internas o del sistema. La evidencia de compilación vincula revisión, árbol
Git, workflow, run y archivos del bundle; no está firmada. No equivale a
una atestación de autenticidad, SBOM completa o autorización de release.


El PR de consolidación E3c exige además que el paso «Validate CycloneDX
schema in isolated CI-only environment» del run de distribución haya
terminado correctamente antes de utilizar el bundle. Contrasta el SHA-256
de SBOM.cdx.json con el registro del paso. Es validación estructural
Draft-07 contra los esquemas oficiales de la revisión fijada (sin
aserciones opcionales format), no una comprobación de autenticidad o
cobertura completa. Sigue registrando resultados humanos por plataforma
en V2_TRIAL_RECORD_ES.md; los resultados de CI no los rellenan.
