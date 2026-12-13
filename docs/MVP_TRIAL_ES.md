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

Detente si algún comando falla. Usa una terminal interactiva privada y el token generado; no lo compartas ni expongas el servidor. El destino debe ser nuevo y no se escanea automáticamente. Mantén el entorno y los scripts originales mientras exista una recuperación pendiente.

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
