# MVP-B: materialización acotada y comprobación del resultado

## Contrato de esta entrega

Perfil restringido del bloque B aceptado el 13-12-2026; no habilita operaciones nuevas sobre documentos. Para la prueba del MVP distribuido, sigue primero MVP_TRIAL_ES.md. Reutiliza exactamente los perfiles `prepared-copy-linux-v3` y `prepared-standalone-text-move-v4` y sus aprobaciones, confinamiento, anclas y recuperación ya definidos. El destino autorizado es exclusivamente el nuevo hijo privado `prepared-recovery/restore` del espacio de trabajo revisado, fuera del origen `copy` y de `.docrefactor`. La copia de entrada y el backup no son operandos de movimientos. No se publica fuera de ese espacio, no se borran originales, no se sobrescribe ningún destino y no se cambia ningún formato de journal ni fichero del cierre de código nativo.

El perfil admite un único operador, Linux no root compatible, colección local de confianza y estática, sin restricciones gestionadas, hasta los límites nativos existentes, texto UTF-8 y Markdown de gramática estricta, uno o dos movimientos manuales independientes a carpetas existentes. Se conservan todos los archivos, incluidos duplicados y versiones. No se generaliza la cobertura de dependencias, ni se promete preservación de todos los metadatos de directorio o permisos efectivos. Las comprobaciones de bytes y metadatos de archivo son las del perfil existente. No hay ejecución nativa Windows, cambios sobre los originales, reescritura de referencias, transferencia de datos, nueva concesión de permisos ni uso real.

El informe nuevo es una lectura privada posterior a la operación. Exige la aprobación forward conservada fuera del workspace, el receipt forward exacto sin rollback, la identidad de código y la verificación aislada fresca de todos los archivos de backup/derivada y de su prefijo de movimientos. Solo el prefijo completo se presenta como `verified_materialized_collection`. No es una aprobación, no ejecuta rollback, no reabre el origen ni certifica que el origen no haya cambiado desde la operación. No confundir la huella original observada por la prueba independiente con una nueva verificación del origen. El informe no escribe archivos ni sube datos: su salida JSON contiene rutas relativas y hashes privados. Una salida fallida no autoriza reintentos de forward, limpieza ni uso de una derivada parcial.

## Recorrido sintético

Desde el checkout revisado compatible, usa una terminal Linux privada, un directorio padre de confianza y un destino nuevo, nunca root ni montajes Windows. Lee primero la [guía del operador](OPERATOR_GUIDE_ES.md#recorrido-m1-actual-auditoría-borrador-y-derivada-reversible), incluidos requisitos de namespaces, strace y Landlock, y ejecuta el preflight `generated-local-check`. El estado general `partial` es esperado: el preflight no certifica por sí solo la recuperación ni la observación independiente de cada operación. Exige `namespace_witness_verified`, `namespace_trace_calibrated` y `namespace_worker_trace_verified` con valor `true`, como hacen los ejecutores existentes. Si alguno falta o es falso, detente. Las fases nativas deben superar sus propios controles, incluido Landlock; no relajes el sistema.

```bash
WS="$HOME/docrefactor-mvp-materialization"
PYTHONPATH=src python3 -m docrefactor demo "$WS" --materialization
PYTHONPATH=src python3 -m docrefactor check "$WS/docrefactor.toml"
PYTHONPATH=src python3 -m docrefactor scan "$WS/docrefactor.toml"
PYTHONPATH=src python3 -m docrefactor serve "$WS/docrefactor.toml" --prompt-token
```

Introduce un token aleatorio fuerte de 32–256 caracteres ASCII en la solicitud oculta y usa ese mismo token al iniciar sesión. La demo nueva contiene 18 archivos y 8 directorios, con referencias válidas, duplicados hermanos y versiones ficticias. Conserva la colección de auditoría de 19 archivos y la restringida de 20 como perfiles separados de prueba negativa; no elimines documentos de una colección para lograr que pase el ejecutor. El manifiesto de esta demo es una referencia de prueba, no una aprobación.

En Organizar selecciona manualmente dos archivos, con los destinos siguientes; puedes inspeccionar y clasificar antes, pero la revisión que se guarda para esta prueba es manual:

| Origen | Destino dentro de la derivada |
|---|---|
| engineering/project-b/notes.md | empty/notes-project-b.md |
| operations/checklist.md | empty/checklist.md |

Conserva las otras 16 rutas, incluyendo los pares referencia/objetivo, duplicados y versiones. Previsualiza y guarda el borrador bloqueado, comprueba los dos árboles y detén el servidor. No cambies configuración, inventario ni revisión después. Registra la huella independiente inicial de archivos ficticios y conserva el SHA, los code_digests y revision_digest exactos fuera de la recuperación. Sigue las autorizaciones separadas de backup, restore y forward descritas en la guía del operador, usando únicamente el destino fijo y los valores obtenidos en esta sesión. El resultado forward debe ser `verified_forward`. Si hay una negativa, no continúes con el informe ni repitas la ejecución.

Con la aprobación forward original conservada independientemente, puedes verificar el resultado completo:

```bash
PYTHONPATH=src python3 -B scripts/local_mvp_report.py --workspace "$WS" --forward-approval FORWARD
```

Sustituye FORWARD por la aprobación forward exacta, nunca por un valor derivado del journal. Exige estado verified_materialized_collection, 18 archivos, 2 recolocados, 16 sin cambios, 0 omitidos y 0 borrados. La salida identifica todas las correspondencias y los SHA-256 verificados del backup/derivada. Comprueba independientemente que los originales y backup siguen intactos. Conserva las anclas; si quieres revertir, usa el flujo separado de previsualización y confirmación de rollback. Verifica las rutas restauradas y comprueba que el informe deja de certificar una materialización forward tras rollback.

## Evidencias y límites

La evaluación independiente inicial en WSL del SHA 2697013e00ed50b01186384964e20f8f488c23ba verificó forward, informe, integridad de origen y backup y rollback en un segundo fixture sintético, con 17/18 pruebas superadas y ninguna omitida. La negativa de aprobación incorrecta fue correcta, pero la prueba esperaba RuntimeError en lugar del ValueError del verificador de registros. El SHA corregido 7d857459d55e9b684bfdd6ba81c5e53abe974e0c superó las 18 pruebas nativas en WSL, sin fallos ni omisiones, incluido el rollback y rechazo de la aprobación incorrecta en la misma prueba. El PR #154 se integró en 5eba522a88c5c991d1ec54316f4ab388bb2d258b después de superar los 19 trabajos de CI y comparaciones. El mantenedor acepta el límite de dos movimientos y la ejecución exclusiva en Linux/WSL compatible. Los ejecutores y sus cierres de código no cambian. La distribución y la evaluación independiente del MVP completo son el bloque C; no equivale a aceptación humana ni autorización de release.
