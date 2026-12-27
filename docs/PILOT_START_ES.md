# DocRefactor: prueba piloto local

**Estado (2026-12-13):** piloto restringido aceptado con reservas por el mantenedor, sobre la revisión `bf18db97547315f428d411c921b180614550a8f6`. La evaluación independiente mediante agente completó las siete tareas en Windows, con huellas coincidentes y sin defectos bloqueantes reproducibles. Esta guía permite repetir la prueba; no constituye una nueva tarea obligatoria ni autorización de producción. Consulta el [cierre documentado](DEVELOPMENT_STATUS.md#restricted-pilot-acceptance-2026-12-13).

**Alcance:** demo ficticia, auditoría y planificación de solo lectura, Windows/Linux x86-64 con Python 3.12. Sin IA, servicios externos ni documentos reales. No es una versión de producción. El paquete de prueba no contiene el ejecutor nativo ni habilita movimientos sobre los originales.

## 1. Instalar y arrancar

Descarga el ZIP de tu sistema en Artifacts del workflow Distribution and scale del candidato revisado. Úsalo solo cuando CI y Distribution and scale hayan pasado sobre ese candidato. Descomprime en una carpeta nueva y privada. REVISION.txt indica el checkout realmente construido; SHA256SUMS.txt permite contrastar los hashes de los wheels. Son huellas de integridad, no firma ni certificación de autenticidad. No descargues paquetes de una ejecución no revisada. Los artefactos de prueba caducan a los siete días; no son GitHub Releases.

Windows (PowerShell, desde la carpeta descomprimida):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --only-binary=:all: --find-links wheelhouse "docrefactor[server]==0.1.0a1"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m docrefactor demo synthetic-demo
.\.venv\Scripts\python.exe l1_demo_check.py
.\.venv\Scripts\python.exe -m docrefactor check synthetic-demo/docrefactor.toml
.\.venv\Scripts\python.exe -m docrefactor scan synthetic-demo/docrefactor.toml
.\.venv\Scripts\python.exe -m docrefactor serve synthetic-demo/docrefactor.toml --prompt-token
```

Linux (Bash, desde la carpeta descomprimida):

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install --no-index --only-binary=:all: --find-links wheelhouse "docrefactor[server]==0.1.0a1"
.venv/bin/python -m pip check
.venv/bin/python -m docrefactor demo synthetic-demo
.venv/bin/python l1_demo_check.py
.venv/bin/python -m docrefactor check synthetic-demo/docrefactor.toml
.venv/bin/python -m docrefactor scan synthetic-demo/docrefactor.toml
.venv/bin/python -m docrefactor serve synthetic-demo/docrefactor.toml --prompt-token
```

Ejecuta cada comando por separado; detente si falla, si la demo ya existe o si el verificador no devuelve verified. Guarda la huella source_fingerprint localmente. Usa una terminal interactiva privada, sin grabación y sin variable DOCREFACTOR_UI_TOKEN previa. Elige un token aleatorio fuerte de 32–256 caracteres ASCII e introdúcelo en el prompt oculto. Abre http://127.0.0.1:8765 e inicia sesión con ese mismo token. No lo compartas ni expongas el servidor a la red.

## 2. Una sesión de prueba

1. Explora el inventario; comprueba cinco archivos y seis directorios. Busca notes.md y alterna idioma, zoom y teclado.
2. Guarda una observación de notes.md con confirmación; revisa sus dependencias y permisos. Registra una etiqueta ficticia S3 con credenciales sospechadas y corrígela a S4/presente. Comprueba el historial y la cola por carpeta; no es una clasificación automática ni clearance.
3. Comprueba la igualdad de los dos informes hermanos en project-a. No borres nada.
4. En Clasificar, aprueba una regla .md=records. Comprueba los documentos sin categoría; no interpretes sugerencias como decisiones.
5. En Organizar, asigna records a empty, previsualiza, cambia el nombre propuesto a notes-reviewed.md, vuelve a previsualizar y guarda el borrador bloqueado.
6. Compara los árboles: selecciona notes.md en el actual y notes-reviewed.md en el propuesto. Comprueba la correspondencia; ninguna operación sobre el original es ejecutable.
7. Prueba una consulta local, cierra sesión y detén el servidor con Ctrl+C. Repite el verificador de demo con --expect HUELLA (valor guardado). Debe indicar verified y before_after_match true.

En Windows, la última comprobación es `.\.venv\Scripts\python.exe l1_demo_check.py --expect HUELLA`; en Linux, `.venv/bin/python l1_demo_check.py --expect HUELLA`. La huella comprueba el fixture fijo, no una prueba completa de aislamiento nativo.

## 3. Extensión reversible Linux (opcional, separada)

El piloto de auditoría funciona sin ella. Para probar una reorganización real sobre una derivada ficticia, utiliza un checkout revisado compatible con la revisión de código, no este wheel ni Windows nativo. Sigue el recorrido M1 actual del [operador](https://github.com/DOKOS-TAYOS/docrefactor/blob/main/docs/OPERATOR_GUIDE_ES.md), con preflight Linux no root, demo nueva, aprobación independiente de backup, restore, forward e inverse y huellas retenidas fuera del workspace. Si falta aislamiento, no ejecutes ni debilites controles. No hay movimientos de fuentes reales. Windows nativo queda diferido.

## 4. Resultado

Indica solo SO, Python, revisión del paquete, resultado de los siete pasos (correcto/fallo/no probado), huella final, errores sanitizados y si el piloto resulta comprensible y útil. No compartas rutas privadas, tokens, bases de datos ni documentos. Indica por separado si la extensión Linux fue probada y su resultado. No hay que repetir las pruebas automatizadas de 100k archivos. La evaluación y aceptación del piloto ya están documentadas. Para cualquier nueva sesión, registra únicamente la evidencia realmente observada; no presupongas que los resultados anteriores se aplican a otra revisión.

