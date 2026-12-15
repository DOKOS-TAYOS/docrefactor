const words = {
  en:{preview:"Local audit preview",language:"Language",login:"Workspace access",tokenhelp:"Enter the access token set when starting the local server.",token:"Access token",enter:"Sign in",safe:"Read-only source · no cloud · no deletion",logout:"Sign out",overview:"Inventory overview",scan:"Run scan",duplicates:"Check sibling equality",explore:"Explore",source:"Source",up:"Up",search:"Search",clear:"Clear",name:"Name",kind:"Type",size:"Bytes",more:"Load more",equality:"Sibling equality evidence",warning:"Equality is not permission to remove anything. ACL and dependencies are not evaluated.",footer:"Development preview. Use only a trusted static copy, never production documents.",files:"Files",folders:"Directories",bytes:"Logical bytes",status:"Coverage",completed:"Complete metadata",partial:"Partial",noScan:"Run a scan to start.",busy:"Analysis running…",confirm:"Read file bytes locally from this trusted static copy? No deletion or cloud transfer is possible.",noGroups:"No equality groups reported.",directory:"Directory",file:"File",link:"Link",unsupported:"Unsupported",unknown:"Not evaluated",restrictions:"Scan restrictions",issues:"Coverage issues",empty:"No items in this view",duplicatePartial:"Partial equality coverage",jobTitle:"Scan checkpoint",pause:"Pause after checkpoint",resume:"Resume scan",cancel:"Cancel scan",lastFinished:"The metrics below belong to the last finalized inventory, not the scan checkpoint above.",discovered:"Discovered",attempted:"Attempted",pending:"Pending",checkpoints:"Checkpoints",active:"Ready to resume",running:"Scanning",finished:"Finished",cancelled:"Cancelled",cancelConfirm:"Cancel this unfinished scan? Its partial observations will remain unpublished."},
  es:{preview:"Auditoría local preliminar",language:"Idioma",login:"Acceso al espacio",tokenhelp:"Introduce el token de acceso configurado al iniciar el servidor local.",token:"Token de acceso",enter:"Entrar",safe:"Origen de solo lectura · sin nube · sin borrado",logout:"Cerrar sesión",overview:"Resumen del inventario",scan:"Escanear",duplicates:"Comprobar igualdad entre hermanos",explore:"Explorar",source:"Origen",up:"Subir",search:"Buscar",clear:"Limpiar",name:"Nombre",kind:"Tipo",size:"Bytes",more:"Cargar más",equality:"Evidencia de igualdad entre hermanos",warning:"La igualdad no autoriza eliminar archivos. ACL y dependencias no evaluadas.",footer:"Versión preliminar. Utiliza solo una copia estática de confianza, nunca documentos de producción.",files:"Archivos",folders:"Directorios",bytes:"Bytes lógicos",status:"Cobertura",completed:"Metadatos completos",partial:"Parcial",noScan:"Ejecuta un escaneo para empezar.",busy:"Análisis en curso…",confirm:"¿Leer bytes localmente de esta copia estática de confianza? No es posible eliminar ni transferir a la nube.",noGroups:"No se han encontrado grupos de igualdad.",directory:"Directorio",file:"Archivo",link:"Enlace",unsupported:"No compatible",unknown:"No evaluado",restrictions:"Restricciones de escaneo",issues:"Incidencias de cobertura",empty:"No hay elementos en esta vista",duplicatePartial:"Cobertura de igualdad parcial",jobTitle:"Punto de control del escaneo",pause:"Pausar tras el punto de control",resume:"Reanudar escaneo",cancel:"Cancelar escaneo",lastFinished:"Las métricas inferiores corresponden al último inventario finalizado, no al punto de control anterior.",discovered:"Descubiertos",attempted:"Procesados",pending:"Pendientes",checkpoints:"Puntos de control",active:"Listo para reanudar",running:"Escaneando",finished:"Finalizado",cancelled:"Cancelado",cancelConfirm:"¿Cancelar este escaneo sin finalizar? Sus observaciones parciales no se publicarán."}
};
Object.assign(words.en,{
  historyTitle:"Inventory history",historyHint:"Compare completed scans of the same scope. Missing paths do not prove physical deletion.",baseScan:"Base scan",targetScan:"Target scan",compare:"Compare",change:"Change",beforeBytes:"Before (bytes)",afterBytes:"After (bytes)",added:"Added",missing:"Missing",metadata_changed:"Metadata changed",noComparison:"No observed metadata changes",policiesTitle:"Operation restrictions",policiesHint:"Deny-only rules. Scan denials hide metadata and block reads; read denials retain metadata. Other operations remain unavailable.",operation:"Operation",ruleKind:"Match",pattern:"Pattern",newRule:"Add denial",op_scan:"Scan",op_read:"Read",op_ai:"AI (unavailable)",op_cloud:"Cloud (unavailable)",op_export:"Export (unavailable)",op_move:"Move (unavailable)",op_rename:"Rename (unavailable)",op_modify:"Modify (unavailable)",op_delete:"Delete (unavailable)",rule_exact:"Exact path",rule_subtree:"Subtree",rule_extension:"Extension",rule_substring:"Name substring",rule_glob:"Glob",rule_regex:"Bounded regex",rule_metadata:"File size (bytes)",sizeRuleHint:"File size syntax: size>=1048576 or size<=1024. Unknown size denies access.",allRoots:"All sources",previewRule:"Preview impact",previewHint:"Matches are based on observed metadata, not all possible documents. At most 20 examples are shown.",approvalDigest:"Approval digest",approvalHint:"Approval adds a persistent denial and invalidates the previous inventory. Removal is not available in this preview.",approveRule:"Approve denial",approvalConfirm:"Persist this exact denial? This invalidates the current inventory and requires a new scan.",approvedRescan:"Denial approved. Run a new scan to see the current scope.",managedRevision:"Managed revision",noRules:"No configured denials",examined:"Examined",other:"Other",legacy:"Legacy scan rule"
});
Object.assign(words.es,{
  historyTitle:"Historial de inventarios",historyHint:"Compara escaneos completos del mismo ámbito. Las rutas ausentes no demuestran eliminación física.",baseScan:"Escaneo base",targetScan:"Escaneo objetivo",compare:"Comparar",change:"Cambio",beforeBytes:"Antes (bytes)",afterBytes:"Después (bytes)",added:"Nuevos",missing:"Ausentes",metadata_changed:"Metadatos modificados",noComparison:"No hay cambios de metadatos observados",policiesTitle:"Restricciones por operación",policiesHint:"Reglas de denegación. Las de escaneo ocultan metadatos y bloquean la lectura; las de lectura conservan los metadatos. Las demás operaciones no están disponibles.",operation:"Operación",ruleKind:"Coincidencia",pattern:"Patrón",newRule:"Añadir restricción",op_scan:"Escaneo",op_read:"Lectura",op_ai:"IA (no disponible)",op_cloud:"Nube (no disponible)",op_export:"Exportación (no disponible)",op_move:"Mover (no disponible)",op_rename:"Renombrar (no disponible)",op_modify:"Modificar (no disponible)",op_delete:"Eliminar (no disponible)",rule_exact:"Ruta exacta",rule_subtree:"Subárbol",rule_extension:"Extensión",rule_substring:"Texto en nombre",rule_glob:"Glob",rule_regex:"Regex acotada",rule_metadata:"Tamaño del archivo (bytes)",sizeRuleHint:"Sintaxis: size>=1048576 o size<=1024. Un tamaño desconocido deniega el acceso.",allRoots:"Todos los orígenes",previewRule:"Previsualizar impacto",previewHint:"Las coincidencias se basan en metadatos observados, no en todos los documentos posibles. Se muestran hasta 20 ejemplos.",approvalDigest:"Huella de aprobación",approvalHint:"La aprobación añade una restricción persistente e invalida el inventario anterior. No se permite eliminar reglas en esta versión.",approveRule:"Aprobar restricción",approvalConfirm:"¿Guardar esta restricción exacta? Invalida el inventario actual y exige un nuevo escaneo.",approvedRescan:"Restricción aprobada. Ejecuta un nuevo escaneo para consultar el ámbito vigente.",managedRevision:"Revisión gestionada",noRules:"No hay restricciones configuradas",examined:"Examinados",other:"Otros",legacy:"Regla de escaneo anterior"
});
Object.assign(words.en,{
  inspectPermissions:"Inspect permissions",analysisAction:"Analysis",permissionsTitle:"Native permission observations",permissionsHint:"Current native metadata only. Effective access, share permissions and SACL are not evaluated. This is not authorization.",closeEvidence:"Close",nextEvidencePage:"Next page",permissionsConfirm:"Inspect native permission metadata for this inventory page? Owner and group identifiers may be sensitive.",extractionTitle:"Local text analysis",extractionHint:"Heuristic signals and limited references only. Sensitivity remains unclassified. No egress or removal is authorized.",analyzeText:"Analyze text",extractConfirm:"Read and analyze this selected text file locally? No content is sent or persisted.",referencesTitle:"Reference observations",line:"Line",targetItem:"Target item ID",characters:"Characters",lines:"Lines",email_pattern:"Email patterns",credential_assignment:"Credential assignments",private_key_marker:"Private key markers",observed_target:"Observed target",not_observed:"Not observed",outside_scope:"Outside scope",absolute_or_external_unresolved:"Absolute/external unresolved",anchor_unverified:"Anchor unverified",unsupported_reference_syntax:"Unsupported syntax",restricted_or_unsupported:"Restricted or unsupported",noReferences:"No inline references reported",unclassified:"Unclassified",referenceCoverage:"Reference coverage",truncated:"Truncated",observed:"Observed",not_present:"Not present",not_applicable:"Not applicable",unavailable:"Unavailable",evidencePage:"Current page"
});
Object.assign(words.es,{
  inspectPermissions:"Inspeccionar permisos",analysisAction:"Análisis",permissionsTitle:"Observaciones de permisos nativos",permissionsHint:"Solo metadatos nativos actuales. No se evalúan acceso efectivo, permisos del recurso compartido ni SACL. Esto no es una autorización.",closeEvidence:"Cerrar",nextEvidencePage:"Página siguiente",permissionsConfirm:"¿Inspeccionar los permisos nativos de esta página del inventario? Los identificadores de propietario y grupo pueden ser sensibles.",extractionTitle:"Análisis local de texto",extractionHint:"Solo señales heurísticas y referencias limitadas. La sensibilidad permanece sin clasificar. No se autoriza transferencia ni eliminación.",analyzeText:"Analizar texto",extractConfirm:"¿Leer y analizar localmente este archivo de texto seleccionado? El contenido no se envía ni se almacena.",referencesTitle:"Observaciones de referencias",line:"Línea",targetItem:"ID del elemento destino",characters:"Caracteres",lines:"Líneas",email_pattern:"Patrones de correo",credential_assignment:"Asignaciones de credenciales",private_key_marker:"Marcadores de clave privada",observed_target:"Destino observado",not_observed:"No observado",outside_scope:"Fuera del ámbito",absolute_or_external_unresolved:"Absoluta/externa sin resolver",anchor_unverified:"Ancla sin verificar",unsupported_reference_syntax:"Sintaxis no compatible",restricted_or_unsupported:"Restringido o no compatible",noReferences:"No se han detectado referencias en línea",unclassified:"Sin clasificar",referenceCoverage:"Cobertura de referencias",truncated:"Truncado",observed:"Observado",not_present:"No presente",not_applicable:"No aplicable",unavailable:"No disponible",evidencePage:"Página actual"
});
Object.assign(words.en,{
  savedEvidenceTitle:"Saved document evidence",savedEvidenceHint:"Historical observations, not live verification. Recording reads the file again and stores derived evidence locally, not document text.",savedEvidence:"Saved evidence",recordEvidence:"Record new observation",recordConfirm:"Read this selected document again and persist its derived evidence locally? The new observation supersedes the previous review.",noEvidence:"No observation saved for this scan",observedAt:"Observed at",evidenceDigest:"Evidence digest",reviewLabel:"Recorded sensitivity status",reviewEvidence:"Record sensitivity status",reviewHint:"S0/S1 are unavailable with limited coverage. S2 means indeterminate. A recorded label is bound to the exact observation; it does not document what content was assessed. No egress or removal is authorized.",label_S2:"S2 - Indeterminate",label_S3:"S3 - Confidential",label_S4:"S4 - Restricted",reviewConfirm:"Re-read the document and record this sensitivity label against the exact saved observation?",reviewedAt:"Status recorded at",notReviewed:"No sensitivity status recorded",dependenciesTitle:"Observed dependencies",dependenciesAction:"Dependencies",dependenciesHint:"Partial historical observations only. An empty result does not prove that dependencies are absent.",direction:"Direction",incoming:"Incoming",outgoing:"Outgoing",sourceItem:"Source item ID",noEdges:"No observed edges in this page; coverage remains incomplete"
});
Object.assign(words.es,{
  savedEvidenceTitle:"Evidencias documentales guardadas",savedEvidenceHint:"Observaciones históricas, no verificaciones en vivo. Registrar vuelve a leer el archivo y guarda evidencias derivadas localmente, no el texto.",savedEvidence:"Evidencia guardada",recordEvidence:"Registrar observación",recordConfirm:"¿Volver a leer el documento seleccionado y guardar sus evidencias derivadas localmente? La nueva observación sustituye la revisión anterior.",noEvidence:"No hay observaciones guardadas para este escaneo",observedAt:"Observado el",evidenceDigest:"Huella de evidencia",reviewLabel:"Estado de sensibilidad registrado",reviewEvidence:"Registrar estado de sensibilidad",reviewHint:"S0/S1 no están disponibles con cobertura limitada. S2 significa indeterminado. Una etiqueta registrada se vincula a la observación exacta, pero no documenta qué contenido se valoró. No autoriza transferencia ni eliminación.",label_S2:"S2 - Indeterminado",label_S3:"S3 - Confidencial",label_S4:"S4 - Restringido",reviewConfirm:"¿Volver a leer el documento y registrar esta etiqueta de sensibilidad sobre la observación exacta?",reviewedAt:"Estado registrado el",notReviewed:"Sin estado de sensibilidad registrado",dependenciesTitle:"Dependencias observadas",dependenciesAction:"Dependencias",dependenciesHint:"Solo observaciones históricas parciales. Un resultado vacío no demuestra la ausencia de dependencias.",direction:"Dirección",incoming:"Entrantes",outgoing:"Salientes",sourceItem:"ID del origen",noEdges:"No se observan aristas en esta página; la cobertura sigue incompleta"
});
Object.assign(words.en,{
  versionsTitle:"Candidate version family",versionsAction:"Versions",versionsHint:"Filename hints only, not verified lineage or content. Choose the current version explicitly, even if older. No source changes or archive authorization.",observedModified:"Observed modification time",chooseCurrent:"Choose current version",designateCurrent:"Designate current",versionReviewHint:"The local operator records a metadata-only decision. Owner identity and content are not verified; no other member is retired.",noFamily:"No filename-based family observed",familyMembers:"Candidate members",noDesignation:"No current version designated",currentDesignation:"Designated current",chooseMember:"Select a member",versionConfirm:"Record this exact metadata-only current-version choice? No source file will change and no member will be retired."
});
Object.assign(words.es,{
  versionsTitle:"Familia candidata de versiones",versionsAction:"Versiones",versionsHint:"Solo indicios del nombre, sin verificar linaje ni contenido. Elige explícitamente la versión vigente, aunque sea anterior. No se modifican archivos ni se autoriza el archivado.",observedModified:"Fecha de modificación observada",chooseCurrent:"Elegir versión vigente",designateCurrent:"Designar vigente",versionReviewHint:"El operador local registra una decisión basada en metadatos. No se verifica la identidad del propietario ni el contenido; no se retira ningún otro miembro.",noFamily:"No se observa una familia por nombre",familyMembers:"Miembros candidatos",noDesignation:"No se ha designado versión vigente",currentDesignation:"Versión vigente designada",chooseMember:"Selecciona un miembro",versionConfirm:"¿Registrar esta elección exacta de versión vigente basada en metadatos? No se modificará ningún archivo ni se retirará ningún miembro."
});
Object.assign(words.en,{
  localDocumentAnalysis:"Local document analysis",analyzeDocument:"Analyze document",documentConfirm:"Read and analyze this selected document locally? Extraction may be incomplete. No raw content is sent or persisted.",availableFormats:"Available analysis formats",pdf_platform_unsupported:"PDF requires Linux in this preview",pdf_extra_required:"PDF optional extra not installed",pdf_adapter_version_mismatch:"PDF adapter version mismatch",partial_office_xml:"Partial Office XML coverage",partial_pdf_text:"Partial PDF text coverage",units_seen:"Parts/pages examined",units_with_text:"Parts/pages with text",external_relationships:"External relationship declarations",omitted_parts:"Other parts not inspected",not_evaluated:"Not evaluated",coverageGaps:"Coverage gaps",ocr_images:"OCR and images",annotations_forms:"Annotations and forms",attachments:"Attachments",actions_links:"Actions and links",hidden_layers_metadata:"Hidden layers and metadata",images_ocr:"Images and OCR",unselected_parts:"Unselected package parts",relationships_unresolved:"Unresolved relationships",format_semantics_hidden_content:"Format semantics and hidden content",noReferenceCoverage:"Reference discovery unavailable for this format",partialFormatWarning:"Partial extraction does not establish sensitivity clearance or dependency absence."
});
Object.assign(words.es,{
  localDocumentAnalysis:"Análisis documental local",analyzeDocument:"Analizar documento",documentConfirm:"¿Leer y analizar localmente este documento? La extracción puede ser incompleta. No se envía ni almacena el contenido bruto.",availableFormats:"Formatos de análisis disponibles",pdf_platform_unsupported:"PDF requiere Linux en esta versión",pdf_extra_required:"Extra PDF opcional no instalado",pdf_adapter_version_mismatch:"Versión incorrecta del adaptador PDF",partial_office_xml:"Cobertura parcial de XML de Office",partial_pdf_text:"Cobertura textual parcial de PDF",units_seen:"Partes/páginas examinadas",units_with_text:"Partes/páginas con texto",external_relationships:"Declaraciones de relaciones externas",omitted_parts:"Otras partes no inspeccionadas",not_evaluated:"No evaluado",coverageGaps:"Límites de cobertura",ocr_images:"OCR e imágenes",annotations_forms:"Anotaciones y formularios",attachments:"Adjuntos",actions_links:"Acciones y enlaces",hidden_layers_metadata:"Capas ocultas y metadatos",images_ocr:"Imágenes y OCR",unselected_parts:"Partes del paquete no seleccionadas",relationships_unresolved:"Relaciones no resueltas",format_semantics_hidden_content:"Semántica del formato y contenido oculto",noReferenceCoverage:"Descubrimiento de referencias no disponible para este formato",partialFormatWarning:"La extracción parcial no demuestra ausencia de sensibilidad ni de dependencias."
});
Object.assign(words.en,{
  correctReview:"Correct review",reviewHistory:"Review history",orthogonalTags:"Independent review tags",tagsHint:"Unlisted tags remain unknown, not absent or cleared. Findings are not permissions or rights grants.",cancelReview:"Cancel correction",saveCorrection:"Save corrected review",correctionConfirm:"Re-read the document and append this corrected review? Earlier reviews are retained; no authorization is granted.",tag_unknown:"Unknown",tag_present:"Present (operator finding)",tag_suspected:"Suspected",tag_personal_data:"Personal data",tag_special_category_data:"Special-category personal data",tag_commercial_confidentiality:"Commercial confidentiality",tag_technical_confidentiality:"Technical confidentiality",tag_credentials:"Credentials",tag_security:"Security",tag_contractual_restriction:"Contractual restriction",tag_intellectual_property:"Intellectual property",tag_third_party_rights:"Third-party rights",tag_lifecycle_issue:"Lifecycle issue",tag_quality_issue:"Quality issue",reviewRevision:"Review revision",noReviewHistory:"No review revisions",noPositiveTags:"All independent tags unknown"
});
Object.assign(words.es,{
  correctReview:"Corregir revisión",reviewHistory:"Historial de revisiones",orthogonalTags:"Etiquetas de revisión independientes",tagsHint:"Las etiquetas no indicadas permanecen desconocidas, no ausentes ni autorizadas. Las observaciones no conceden permisos ni derechos.",cancelReview:"Cancelar corrección",saveCorrection:"Guardar revisión corregida",correctionConfirm:"¿Volver a leer el documento y añadir esta revisión corregida? Se conservan las anteriores y no se concede autorización.",tag_unknown:"Desconocido",tag_present:"Presente (observación del operador)",tag_suspected:"Sospechado",tag_personal_data:"Datos personales",tag_special_category_data:"Datos personales de categoría especial",tag_commercial_confidentiality:"Confidencialidad comercial",tag_technical_confidentiality:"Confidencialidad técnica",tag_credentials:"Credenciales",tag_security:"Seguridad",tag_contractual_restriction:"Restricción contractual",tag_intellectual_property:"Propiedad intelectual",tag_third_party_rights:"Derechos de terceros",tag_lifecycle_issue:"Incidencia del ciclo de vida",tag_quality_issue:"Incidencia de calidad",reviewRevision:"Revisión número",noReviewHistory:"No hay revisiones",noPositiveTags:"Todas las etiquetas independientes son desconocidas"
});
Object.assign(words.en,{
  compareMember:"Compare with selected candidate",compareVersionContent:"Compare content",versionComparisonHint:"Fresh pair evidence, not proof of lineage or semantic similarity. No current version, archive or removal is authorized by this comparison.",versionComparisonConfirm:"Read these two candidate files locally to compare their bytes and limited text features? No source changes or raw text storage.",byteEquality:"Byte equality",byteEqual:"Equal",byteDifferent:"Different",lexicalSimilarity:"Lexical similarity (word trigrams)",insufficient_text_tokens:"Insufficient text tokens",unsupported_text_encoding:"Unsupported text encoding",unsupported_control_characters:"Unsupported control characters",text_token_limit:"Text token limit",unsupported_format:"Unsupported format",bytesRead:"Bytes read",ancestor_validations:"Ancestor chain checks",ancestor_cache_hits:"Reused chains",ancestor_revalidations:"End-of-checkpoint rechecks",fallback_checkpoints:"Retried checkpoints",efficiencyHint:"Metadata traversal counters, not a measured speedup"
});
Object.assign(words.es,{
  compareMember:"Comparar con candidato seleccionado",compareVersionContent:"Comparar contenido",versionComparisonHint:"Evidencia reciente del par, no prueba de linaje ni similitud semántica. Esta comparación no autoriza designación, archivado ni eliminación.",versionComparisonConfirm:"¿Leer localmente estos dos candidatos para comparar sus bytes y características textuales limitadas? No se modifican archivos ni se almacena texto bruto.",byteEquality:"Igualdad de bytes",byteEqual:"Iguales",byteDifferent:"Diferentes",lexicalSimilarity:"Similitud léxica (trigramas de palabras)",insufficient_text_tokens:"Cantidad de palabras insuficiente",unsupported_text_encoding:"Codificación no compatible",unsupported_control_characters:"Caracteres de control no compatibles",text_token_limit:"Límite de palabras",unsupported_format:"Formato no compatible",bytesRead:"Bytes leídos",ancestor_validations:"Comprobaciones de cadenas de ancestros",ancestor_cache_hits:"Cadenas reutilizadas",ancestor_revalidations:"Revalidaciones del checkpoint",fallback_checkpoints:"Checkpoints repetidos",efficiencyHint:"Contadores de recorrido, no medición de aceleración"
});
Object.assign(words.en,{
  organizationTitle:"Organization context",loadContext:"Load context",contextHint:"Local operator declarations for the selected source. Facts are not independently verified; policy notes never change effective policies.",contextKey:"Entry key",contextCategory:"Category",context_fact:"Declared fact",context_preference:"Preference",context_policy_note:"Policy note",context_hypothesis:"Hypothesis",contextStatement:"Statement",contextProvenance:"Provenance",saveContext:"Record revision",newContext:"New entry",withdrawContext:"Withdraw entry",contextHistory:"Revision history",contextEdit:"Edit entry",contextConfirm:"Record this local context revision? This cannot change effective policies or authorize operations.",contextWithdrawConfirm:"Withdraw this entry from current context? Historical revisions remain stored.",contextEmpty:"No active context entries",contextWithdrawn:"Withdrawn",contextScope:"Scope",askTitle:"Model-free query console",askHint:"Use supported commands or listed questions: summary, extensions, largest files, folders, naming patterns, search: TERM, files with extension: .txt, files in category: records, unclassified files, classification suggestions, reference classification suggestions, review coverage, explain evidence: RELATIVE/PATH, context. Category queries require a current approved taxonomy. No model or document content read. Results are historical, scoped metadata, not live access verification.",askQuestion:"Question",askSubmit:"Ask",askSummary:"Summary",askExtensions:"Extensions",askLargest:"Largest files",askContext:"Context",askHistorical:"Historical permitted metadata",askContextOnly:"Operator-declared context",askExamined:"Rows examined",askOmitted:"Rows omitted",askTruncated:"Result or row limit reached",askNoResults:"No matching permitted observations",askExtension:"Extension",askCount:"Count",askModelCalls:"Model calls",askCoverage:"Document coverage",askCoveragePermitted:"Permitted examined files",askCoverageNotObserved:"Not observed",askCoverageCompleted:"Completed observations",askCoveragePartial:"Partial observations",askCoverageAwaiting:"No status recorded",askCoverageReviewed:"Documents with recorded sensitivity status",askCoverageHint:"Historical coverage only. Not observed, completed and partial partition the permitted examined files; awaiting review and reviewed partition the observed files. A completed observation or recorded status is not clearance. S2 is indeterminate and does not document what content was assessed."
});
Object.assign(words.es,{
  organizationTitle:"Contexto empresarial",loadContext:"Cargar contexto",contextHint:"Declaraciones del operador local para el origen seleccionado. Los hechos no están verificados independientemente; las notas de política no cambian las políticas efectivas.",contextKey:"Clave de entrada",contextCategory:"Categoría",context_fact:"Hecho declarado",context_preference:"Preferencia",context_policy_note:"Nota de política",context_hypothesis:"Hipótesis",contextStatement:"Declaración",contextProvenance:"Procedencia",saveContext:"Registrar revisión",newContext:"Nueva entrada",withdrawContext:"Retirar entrada",contextHistory:"Historial de revisiones",contextEdit:"Editar entrada",contextConfirm:"¿Registrar esta revisión del contexto local? No modifica las políticas efectivas ni autoriza operaciones.",contextWithdrawConfirm:"¿Retirar esta entrada del contexto vigente? Las revisiones históricas se conservan.",contextEmpty:"No hay entradas vigentes",contextWithdrawn:"Retirada",contextScope:"Ámbito",askTitle:"Consola de consultas sin modelos",askHint:"Comandos y preguntas admitidos: resumen, extensiones, archivos más grandes, carpetas, patrones de nombres, buscar: TÉRMINO, archivos con extensión: .txt, archivos de categoría: records, archivos sin clasificar, sugerencias de clasificación, sugerencias por referencias, cobertura documental, explicar evidencia: RUTA/RELATIVA, contexto. Las consultas por categoría requieren una taxonomía aprobada vigente. Sin modelos ni lectura del contenido. Resultados de metadatos históricos permitidos, no verificación de acceso en vivo.",askQuestion:"Pregunta",askSubmit:"Consultar",askSummary:"Resumen",askExtensions:"Extensiones",askLargest:"Archivos más grandes",askContext:"Contexto",askHistorical:"Metadatos históricos permitidos",askContextOnly:"Contexto declarado por el operador",askExamined:"Filas examinadas",askOmitted:"Filas omitidas",askTruncated:"Límite de resultados o filas alcanzado",askNoResults:"No hay observaciones permitidas coincidentes",askExtension:"Extensión",askCount:"Cantidad",askModelCalls:"Llamadas a modelos",askCoverage:"Cobertura documental",askCoveragePermitted:"Archivos examinados permitidos",askCoverageNotObserved:"Sin observación",askCoverageCompleted:"Observaciones completadas",askCoveragePartial:"Observaciones parciales",askCoverageAwaiting:"Sin estado registrado",askCoverageReviewed:"Documentos con estado de sensibilidad registrado",askCoverageHint:"Solo cobertura histórica. Sin observación, completadas y parciales dividen los archivos examinados permitidos; pendientes de revisión y revisados dividen los observados. Una observación completada o un estado registrado no acredita autorización ni ausencia de riesgos. S2 es indeterminado y no documenta qué contenido se valoró."
});
Object.assign(words.en,{
  interviewTopic:"Guided interview topic",interviewChoose:"Choose a topic",topic_business:"Business",topic_departments:"Departments and units",topic_projects:"Projects",topic_historical_conventions:"Historical conventions",topic_desired_structure:"Desired structure",topic_constraints:"Constraints",topic_goals:"Goals",prompt_business:"What does the organization do, and what business activities does this source support?",prompt_departments:"Which departments or units use this source, and what is their declared responsibility?",prompt_projects:"Which projects or workstreams are represented here?",prompt_historical_conventions:"What might explain existing naming or folder conventions? Keep unverified explanations as hypotheses.",prompt_desired_structure:"What structure or naming convention would you prefer?",prompt_constraints:"What constraints should be considered? This note does not create an effective rule.",prompt_goals:"Which outcomes and priorities matter for the audit?",askFolders:"Folders",askPatterns:"Naming patterns",askFolder:"Top-level folder",askPattern:"Observed pattern",pattern_files_observed:"Files observed",pattern_explicit_version_marker:"Explicit version suffix",pattern_no_extension:"No extension",pattern_whitespace:"Whitespace in name",pattern_underscore:"Underscore in name",pattern_hyphen:"Hyphen in name",pattern_leading_dot:"Leading dot",patternOverlap:"Patterns may overlap; these counts do not infer a taxonomy."
});
Object.assign(words.es,{
  interviewTopic:"Tema de entrevista guiada",interviewChoose:"Elige un tema",topic_business:"Actividad empresarial",topic_departments:"Departamentos y unidades",topic_projects:"Proyectos",topic_historical_conventions:"Convenciones históricas",topic_desired_structure:"Estructura deseada",topic_constraints:"Restricciones",topic_goals:"Objetivos",prompt_business:"¿A qué se dedica la organización y qué actividades respalda este origen?",prompt_departments:"¿Qué departamentos o unidades usan este origen y cuál es su responsabilidad declarada?",prompt_projects:"¿Qué proyectos o líneas de trabajo están representados?",prompt_historical_conventions:"¿Qué podría explicar las convenciones de nombres o carpetas existentes? Conserva las explicaciones no verificadas como hipótesis.",prompt_desired_structure:"¿Qué estructura o convención de nombres prefieres?",prompt_constraints:"¿Qué restricciones conviene tener en cuenta? Esta nota no crea una regla efectiva.",prompt_goals:"¿Qué resultados y prioridades importan en la auditoría?",askFolders:"Carpetas",askPatterns:"Patrones de nombres",askFolder:"Carpeta de primer nivel",askPattern:"Patrón observado",pattern_files_observed:"Archivos observados",pattern_explicit_version_marker:"Sufijo explícito de versión",pattern_no_extension:"Sin extensión",pattern_whitespace:"Espacios en nombre",pattern_underscore:"Guion bajo en nombre",pattern_hyphen:"Guion en nombre",pattern_leading_dot:"Punto inicial",patternOverlap:"Los patrones pueden solaparse; estos recuentos no infieren una taxonomía."
});

Object.assign(words.en,{stalePolicyReload:"The policy preview is no longer current. Sign in again or reload to refresh the workspace."});
Object.assign(words.es,{stalePolicyReload:"La propuesta de política ya no está vigente. Inicia sesión de nuevo o recarga para actualizar el espacio de trabajo."});
Object.assign(words.en,{jobEvents:"Load job events",event:"Event",elapsedMs:"Elapsed (ms)",fallback:"Fallback",event_started:"Started",event_checkpoint:"Checkpoint",event_finished:"Finished",event_cancelled:"Cancelled",eventFullWindow:"Retained event history includes start",eventPartialWindow:"Incomplete retained event history",loadSourceStatus:"Check source identity",loadIssues:"Load directory issues",sourceIdentity:"Source identity",identityCaution:"Effective access, read-only mount and continuity are unverified.",matches_observation:"Matches recorded observation",identity_changed:"Identity changed",no_baseline_identity:"No baseline identity",identity_unavailable:"Identity unavailable",root_unavailable:"Root unavailable",redactedPath:"Restricted path (hidden)",issueCategory:"Issue",noRecordedIssues:"No recorded issues in this directory.",yes:"Yes",no:"No"});
Object.assign(words.es,{jobEvents:"Cargar eventos del escaneo",event:"Evento",elapsedMs:"Tiempo (ms)",fallback:"Repetición conservadora",event_started:"Inicio",event_checkpoint:"Checkpoint",event_finished:"Finalización",event_cancelled:"Cancelación",eventFullWindow:"El historial conservado incluye el inicio",eventPartialWindow:"Historial conservado incompleto",loadSourceStatus:"Comprobar identidad del origen",loadIssues:"Cargar incidencias del directorio",sourceIdentity:"Identidad del origen",identityCaution:"No se verifican acceso efectivo, montaje de solo lectura ni continuidad.",matches_observation:"Coincide con la observación registrada",identity_changed:"Identidad modificada",no_baseline_identity:"Sin identidad de referencia",identity_unavailable:"Identidad no disponible",root_unavailable:"Origen no disponible",redactedPath:"Ruta restringida (oculta)",issueCategory:"Incidencia",noRecordedIssues:"No hay incidencias registradas en este directorio.",yes:"Sí",no:"No"});
Object.assign(words.en,{loadScopedReport:"Load directory report",scopedReportHint:"Historical subtree totals include the selected directory; status describes the whole inventory. ACL and content not scanned. In search mode, totals cover the selected source.",issueCategoryFilter:"Issue category (optional code)"});
Object.assign(words.es,{loadScopedReport:"Cargar informe del directorio",scopedReportHint:"Los totales históricos incluyen el directorio seleccionado; el estado corresponde a todo el inventario. ACL y contenido no inspeccionados. En modo búsqueda, los totales abarcan el origen seleccionado.",issueCategoryFilter:"Categoría de incidencia (código opcional)"});
Object.assign(words.en,{loadChangeStatus:"Check refresh strategy",fullScanRequired:"Full scan required",resumeOrCancel:"Resume or cancel the active scan",noTrustedJournal:"No trusted change journal",hintsAvailable:"Targeted hints may be inspected; partial only",hintsUnavailable:"Targeted hints unavailable"});
Object.assign(words.es,{loadChangeStatus:"Comprobar estrategia de actualización",fullScanRequired:"Se requiere un escaneo completo",resumeOrCancel:"Reanudar o cancelar el escaneo activo",noTrustedJournal:"No hay journal de cambios fiable",hintsAvailable:"Se pueden inspeccionar indicios de cambio; solo cobertura parcial",hintsUnavailable:"Indicios de cambio no disponibles"});
Object.assign(words.en,{
batchTitle:"Extraction batches",batchHint:"Select files from the current source. Preview does not read contents. Each confirmed step reads one approved file and records historical evidence. No automatic processing or clearance.",
batchAdd:"Add to batch",batchRemove:"Remove from batch",batchSelected:"Selected",clearBatchSelection:"Clear selection",batchPreview:"Preview batch",batchStart:"Approve exact batch",batchApprovedBytes:"Approved bytes",batchLoad:"Load saved batches",batchSaved:"Saved batch",batchStatusLoad:"Load batch status",batchStep:"Process next approved file",batchCancel:"Cancel batch",batchOrdinal:"Item",batchStale:"Historical scan; resume blocked",batch_pending:"Pending",batch_completed:"Completed",batch_partial:"Partial",batch_rejected:"Rejected",batchApprovalConfirm:"Approve the exact ordered selection and digest?",batchStepConfirm:"Read the next approved file and record its derived evidence?",batchCancelConfirm:"Cancel without processing the remaining files?",graphCoverageTitle:"Reference graph coverage",graphCoverageHint:"Counts describe a bounded historical observation, not a complete graph. Missing edges do not prove absence of dependencies.",graphCoverageLoad:"Load graph coverage",graphExamined:"Examined files",graphAllObserved:"All observed files examined",graphLimit:"File limit reached",graph_read_denied:"Read denied",graph_not_observed:"Not observed",graph_reference_not_evaluated:"References not evaluated",graph_limited_reference_observed:"Limited reference observation",graph_reference_truncated:"References truncated",graphEdges:"Recorded edges",readyTitle:"Extraction readiness",readyHint:"Historical metadata candidates only. No file read, live permission check or batch approval. Denied files are counted separately without formats.",readyLoad:"Load extraction readiness",readyFormat:"Format",readyCandidate:"Candidates",readyBlocked:"Blocked (excluding read denials)",readyOther:"Other / unsupported",ready_unsupported_extraction_item:"Unsupported item identity",ready_unsupported_extraction_format:"Unsupported format",ready_unsupported_extraction_isolation_profile:"Isolation profile excludes format",ready_text_isolation_platform_unsupported:"Isolation unavailable on this platform",ready_pdf_platform_unsupported:"PDF unavailable on this platform",ready_pdf_extra_required:"Optional PDF dependency required",ready_pdf_adapter_version_mismatch:"PDF adapter version mismatch",ready_file_size_limit:"File size limit"
});
Object.assign(words.es,{
batchTitle:"Lotes de extracción",batchHint:"Selecciona archivos del origen actual. La vista previa no lee contenido. Cada paso confirmado lee un archivo aprobado y registra evidencia histórica. Sin procesamiento automático ni autorización de uso.",
batchAdd:"Añadir al lote",batchRemove:"Quitar del lote",batchSelected:"Seleccionados",clearBatchSelection:"Limpiar selección",batchPreview:"Previsualizar lote",batchStart:"Aprobar lote exacto",batchApprovedBytes:"Bytes aprobados",batchLoad:"Cargar lotes guardados",batchSaved:"Lote guardado",batchStatusLoad:"Cargar estado del lote",batchStep:"Procesar siguiente archivo aprobado",batchCancel:"Cancelar lote",batchOrdinal:"Elemento",batchStale:"Inventario histórico; reanudación bloqueada",batch_pending:"Pendiente",batch_completed:"Completado",batch_partial:"Parcial",batch_rejected:"Rechazado",batchApprovalConfirm:"¿Aprobar la selección ordenada exacta y su digest?",batchStepConfirm:"¿Leer el siguiente archivo aprobado y registrar su evidencia derivada?",batchCancelConfirm:"¿Cancelar sin procesar los archivos restantes?",graphCoverageTitle:"Cobertura del grafo de referencias",graphCoverageHint:"Los recuentos describen una observación histórica acotada, no un grafo completo. La falta de aristas no demuestra ausencia de dependencias.",graphCoverageLoad:"Cargar cobertura del grafo",graphExamined:"Archivos examinados",graphAllObserved:"Todos los archivos observados examinados",graphLimit:"Límite de archivos alcanzado",graph_read_denied:"Lectura denegada",graph_not_observed:"Sin observación",graph_reference_not_evaluated:"Referencias no evaluadas",graph_limited_reference_observed:"Observación limitada de referencias",graph_reference_truncated:"Referencias truncadas",graphEdges:"Aristas registradas",readyTitle:"Preparación de extracción",readyHint:"Solo candidatos según metadatos históricos. No se leen archivos, comprueban permisos efectivos ni aprueban lotes. Los archivos denegados se cuentan aparte, sin formatos.",readyLoad:"Cargar preparación de extracción",readyFormat:"Formato",readyCandidate:"Candidatos",readyBlocked:"Bloqueados (sin lecturas denegadas)",readyOther:"Otros / no compatibles",ready_unsupported_extraction_item:"Identidad de elemento no compatible",ready_unsupported_extraction_format:"Formato no compatible",ready_unsupported_extraction_isolation_profile:"El perfil de aislamiento excluye el formato",ready_text_isolation_platform_unsupported:"Aislamiento no disponible en esta plataforma",ready_pdf_platform_unsupported:"PDF no disponible en esta plataforma",ready_pdf_extra_required:"Se requiere la dependencia PDF opcional",ready_pdf_adapter_version_mismatch:"Versión incorrecta del adaptador PDF",ready_file_size_limit:"Límite de tamaño del archivo"
});
Object.assign(words.en,{
  taxonomyTitle:"Taxonomy revisions",taxonomyLoad:"Load taxonomy",taxonomyHint:"Historical metadata and operator preferences only. No classification of content, placement or write authorization.",
  taxonomyRules:"Rules (one extension=category per line, up to 16)",taxonomyNaming:"Naming preferences (not applied)",taxonomyPreview:"Preview revision",taxonomyWithdraw:"Preview withdrawal",taxonomyApprove:"Approve exact revision",
  taxonomyConfirm:"Record the exact displayed revision? No permission to move, rename or write files.",taxonomyWithdrawal:"Withdrawal proposal; prior revisions remain stored.",taxonomyCategory:"Category",
  taxonomy_not_configured:"No approved taxonomy",taxonomy_current_historical:"Approved historical revision",taxonomy_stale_scan:"Stale revision: review against the new inventory",taxonomy_withdrawn:"Withdrawn",
  naming_lowercase_ascii:"Lowercase ASCII",naming_no_whitespace:"No whitespace",naming_no_leading_dot:"No leading dot",naming_underscore_separator:"Underscore separator",naming_hyphen_separator:"Hyphen separator"
});
Object.assign(words.es,{
  taxonomyTitle:"Revisiones de taxonomía",taxonomyLoad:"Cargar taxonomía",taxonomyHint:"Solo metadatos históricos y preferencias del operador. No clasifica contenido ni autoriza ubicación o escritura.",
  taxonomyRules:"Reglas (una extensión=categoría por línea, hasta 16)",taxonomyNaming:"Preferencias de nomenclatura (no aplicadas)",taxonomyPreview:"Previsualizar revisión",taxonomyWithdraw:"Previsualizar retirada",taxonomyApprove:"Aprobar revisión exacta",
  taxonomyConfirm:"¿Registrar la revisión exacta mostrada? No autoriza mover, renombrar ni escribir archivos.",taxonomyWithdrawal:"Propuesta de retirada; se conservan las revisiones anteriores.",taxonomyCategory:"Categoría",
  taxonomy_not_configured:"No hay taxonomía aprobada",taxonomy_current_historical:"Revisión histórica aprobada",taxonomy_stale_scan:"Revisión obsoleta: revisar con el nuevo inventario",taxonomy_withdrawn:"Retirada",
  naming_lowercase_ascii:"Minúsculas ASCII",naming_no_whitespace:"Sin espacios en blanco",naming_no_leading_dot:"Sin punto inicial",naming_underscore_separator:"Separador de guion bajo",naming_hyphen_separator:"Separador de guion"
});
Object.assign(words.en,{
  namingAssessmentTitle:"Approved naming assessment",namingAssessmentLoad:"Assess approved preferences",
  namingAssessmentHint:"Evaluates the saved revision, not the editor draft. Historical metadata only; no filename suggestions or authorization.",
  namingFilesAssessed:"Files assessed",namingMatchingAll:"Matching all",namingViolatingAny:"Violating any",
  namingMatching:"Matching",namingViolating:"Violating",namingAbstained:"Not assessed",
  naming_reason_not_configured:"No approved taxonomy",naming_reason_withdrawn:"Revision withdrawn",
  naming_reason_stale_scan:"Stale revision: review against the new inventory",naming_reason_no_naming_patterns:"No approved naming preferences",
  naming_reason_unsupported_revision_version:"Unsupported revision version",
  namingCoverage:"Counts may overlap. Omitted entries are not assessed; even complete metadata is not proof of compliance or live access.",
  namingNoFiles:"No permitted files assessed"
});
Object.assign(words.es,{
  namingAssessmentTitle:"Evaluación de nomenclatura aprobada",namingAssessmentLoad:"Evaluar preferencias aprobadas",
  namingAssessmentHint:"Evalúa la revisión guardada, no el borrador del editor. Solo metadatos históricos; sin sugerencias de nombres ni autorizaciones.",
  namingFilesAssessed:"Archivos evaluados",namingMatchingAll:"Cumplen todas",namingViolatingAny:"Incumplen alguna",
  namingMatching:"Cumplen",namingViolating:"Incumplen",namingAbstained:"Sin evaluación",
  naming_reason_not_configured:"No hay taxonomía aprobada",naming_reason_withdrawn:"Revisión retirada",
  naming_reason_stale_scan:"Revisión obsoleta: revisar con el nuevo inventario",naming_reason_no_naming_patterns:"Sin preferencias de nomenclatura aprobadas",
  naming_reason_unsupported_revision_version:"Versión de revisión no compatible",
  namingCoverage:"Los recuentos pueden solaparse. Las entradas omitidas no se evalúan; ni siquiera los metadatos completos prueban el cumplimiento o el acceso en vivo.",
  namingNoFiles:"No se han evaluado archivos permitidos"
});
Object.assign(words.en,{
  contextReentryPreview:"Preview manual re-entry",contextReentryTitle:"Exact re-entry proposal",
  contextReentryHint:"After a scope change, enter a declaration manually. No prior-scope content is retrieved. Re-entry requires a new key in this scope and source.",
  contextReentryApprove:"Approve exact re-entry",
  contextReentryConfirm:"Record the exact displayed declaration in this source and scope? It does not import history, verify facts or grant permission."
});
Object.assign(words.es,{
  contextReentryPreview:"Previsualizar reintroducción manual",contextReentryTitle:"Propuesta exacta de reintroducción",
  contextReentryHint:"Tras un cambio de ámbito, introduce manualmente la declaración. No se recupera contenido del ámbito anterior. La reintroducción requiere una clave nueva en este ámbito y origen.",
  contextReentryApprove:"Aprobar reintroducción exacta",
  contextReentryConfirm:"¿Registrar la declaración exacta mostrada en este origen y ámbito? No importa historial, verifica hechos ni concede permisos."
});
Object.assign(words.en,{
  structuredFormat:"Presentation",structuredRaw:"Default",structuredTable:"Table",structuredChart:"Bar chart",
  structuredGraph:"Grouping graph",structuredMarkdown:"Markdown summary",structuredValue:"Value",
  structuredAbstained:"Presentation unavailable",structured_unsupported_intent_format:"This query does not support the selected format",
  structured_presentation_limit:"Presentation size limit reached",structuredChartScale:"Count scale",structuredEntries:"entries",
  structuredSelectedSource:"Selected source",structuredGraphHint:"Observed top-level file groupings only; not dependencies or suggested placements.",
  structuredMarkdownHint:"Fixed English summary template (literal Markdown).",
  structuredCoverage:"Historical permitted metadata only. Omitted entries and limited coverage are not proof of completeness or live access."
});
Object.assign(words.es,{
  structuredFormat:"Presentación",structuredRaw:"Predeterminada",structuredTable:"Tabla",structuredChart:"Gráfico de barras",
  structuredGraph:"Grafo de agrupación",structuredMarkdown:"Resumen Markdown",structuredValue:"Valor",
  structuredAbstained:"Presentación no disponible",structured_unsupported_intent_format:"Esta consulta no admite el formato seleccionado",
  structured_presentation_limit:"Límite de tamaño de presentación alcanzado",structuredChartScale:"Escala de recuentos",structuredEntries:"entradas",
  structuredSelectedSource:"Origen seleccionado",structuredGraphHint:"Solo agrupaciones observadas de archivos en el primer nivel; no dependencias ni ubicaciones propuestas.",
  structuredMarkdownHint:"Plantilla fija de resumen en inglés (Markdown literal).",
  structuredCoverage:"Solo metadatos históricos permitidos. Las omisiones y la cobertura limitada no prueban exhaustividad ni acceso en vivo."
});
Object.assign(words.en,{
  planTitle:"Reorganization draft",planLoad:"Load plan",planHint:"Historical candidates only. Compare affected files, optionally edit individual destination directories and filenames without changing their extension, keep files in place, and save an immutable blocked draft. Preview again after editing; displayed paths and blockers are from the last preview. No operation is approved or executable.",
  planTargets:"Category=existing directory (one per line)",planPreview:"Preview draft",planSave:"Save exact blocked draft",
  planChooseVersionKeep:"Use designated version",planChooseDuplicateKeep:"Keep selected duplicate",planClearArchival:"Clear archival selection",
  planArchivalHint:"Select a retained file first. For versions, use an existing human designation. For duplicates, equality is checked only after explicit read consent. Changing the retained choice clears proposed moves.",
  planVersionDesignationNeeded:"Select the currently designated member of a complete historical version family. Record a human designation in the version panel first.",
  planDuplicatePending:"Retained duplicate candidate · equality not yet checked",
  planDuplicateRetirement:"Duplicate archival draft · keep (historical byte comparison)",
  planDuplicateReadConfirm:"Read and compare the selected files again (up to 64 MiB total)? This does not authorize any move or removal.",
  planVersionRetirement:"Version retirement draft · keep (historical designation)",
  planManualModeInfo:"Manual plan · no taxonomy required",planMode:"Planning mode",planModeTaxonomy:"By category",planModeManual:"Select individual files",
  planManualChoose:"Choose a file",planManualFile:"File",planManualFilename:"Destination filename",planManualNext:"Next results",
  planManualHint:"Search the historical inventory, choose a file, then choose its existing destination folder and filename.",
  planManualAdd:"Add or update move",planManualEdit:"Edit move",planManualNoFiles:"No files in this page of results.",
  planCategories:"Approved categories",planSelected:"Proposed moves",planExcluded:"Kept in place",planActionable:"Executable moves",
  planDestination:"Optional existing destination directory",planRename:"Optional new filename",planKeep:"Keep in place",planBefore:"Current location",planAfter:"Proposed location",planBlockers:"Blockers",planKept:"Unchanged",
  plan_not_configured:"No saved draft",plan_stale:"Saved draft is stale; preview again",plan_current_blocked:"Saved blocked draft",plan_preview:"Unsaved blocked preview",plan_edited:"Edited; preview again",
  planConfirm:"Save this exact blocked draft? This does not approve any move or authorize execution.",
  plan_effective_rights_unknown:"Effective rights unknown",plan_dependency_coverage_unknown:"Dependency coverage unknown",
  plan_recovery_unverified:"Recovery unverified",plan_live_state_unverified:"Live state unverified",plan_operation_unsupported:"Operation unsupported",
  plan_explicit_operation_denial:"Explicit operation denial",plan_link_identity_unverified:"Link identity unverified",
  plan_ambiguous_source_spelling:"Ambiguous source spelling",plan_observed_target_collision:"Observed target collision",
  plan_candidate_target_collision:"Competing destination"
});
Object.assign(words.es,{
  planTitle:"Borrador de reorganización",planLoad:"Cargar plan",planHint:"Solo candidatos históricos. Compara los archivos afectados, edita opcionalmente los directorios de destino y los nombres individuales sin cambiar la extensión, conserva archivos en su ubicación y guarda un borrador inmutable bloqueado. Previsualiza de nuevo tras editar; las rutas y bloqueos visibles corresponden a la última previsualización. Ninguna operación está aprobada ni es ejecutable.",
  planTargets:"Categoría=directorio existente (uno por línea)",planPreview:"Previsualizar borrador",planSave:"Guardar borrador exacto bloqueado",
  planChooseVersionKeep:"Usar versión designada",planChooseDuplicateKeep:"Conservar duplicado seleccionado",planClearArchival:"Limpiar selección de archivo",
  planArchivalHint:"Selecciona primero el archivo que conservar. Para versiones, usa una designación humana existente. Para duplicados, la igualdad solo se comprueba tras consentir la lectura. Cambiar el archivo conservado limpia los movimientos propuestos.",
  planVersionDesignationNeeded:"Selecciona la versión designada de una familia histórica completa. Registra primero una designación humana en el panel de versiones.",
  planDuplicatePending:"Candidato a conservar · igualdad aún sin comprobar",
  planDuplicateRetirement:"Borrador de archivo de duplicados · conservar (comparación histórica de bytes)",
  planDuplicateReadConfirm:"¿Leer y comparar otra vez los archivos seleccionados (hasta 64 MiB en total)? Esto no autoriza movimientos ni eliminaciones.",
  planVersionRetirement:"Borrador de archivo de versiones · conservar (designación histórica)",
  planManualModeInfo:"Plan manual · no requiere taxonomía",planMode:"Modo de planificación",planModeTaxonomy:"Por categorías",planModeManual:"Seleccionar archivos individuales",
  planManualChoose:"Elegir archivo",planManualFile:"Archivo",planManualFilename:"Nombre de destino",planManualNext:"Siguientes resultados",
  planManualHint:"Busca en el inventario histórico, elige un archivo y después su carpeta existente y su nombre de destino.",
  planManualAdd:"Añadir o actualizar movimiento",planManualEdit:"Editar movimiento",planManualNoFiles:"No hay archivos en esta página de resultados.",
  planCategories:"Categorías aprobadas",planSelected:"Movimientos propuestos",planExcluded:"Conservados",planActionable:"Movimientos ejecutables",
  planDestination:"Directorio de destino existente opcional",planRename:"Nuevo nombre opcional",planKeep:"Conservar ubicación",planBefore:"Ubicación actual",planAfter:"Ubicación propuesta",planBlockers:"Bloqueos",planKept:"Sin cambios",
  plan_not_configured:"Sin borrador guardado",plan_stale:"Borrador obsoleto; previsualiza de nuevo",plan_current_blocked:"Borrador bloqueado guardado",plan_preview:"Previsualización bloqueada sin guardar",plan_edited:"Editado; previsualiza de nuevo",
  planConfirm:"¿Guardar este borrador bloqueado exacto? No aprueba ningún movimiento ni autoriza la ejecución.",
  plan_effective_rights_unknown:"Permisos efectivos desconocidos",plan_dependency_coverage_unknown:"Cobertura de dependencias desconocida",
  plan_recovery_unverified:"Recuperación sin verificar",plan_live_state_unverified:"Estado en vivo sin verificar",plan_operation_unsupported:"Operación no admitida",
  plan_explicit_operation_denial:"Denegación explícita de operación",plan_link_identity_unverified:"Identidad de enlace sin verificar",
  plan_ambiguous_source_spelling:"Nombre de origen ambiguo",plan_observed_target_collision:"Colisión de destino observada",
  plan_candidate_target_collision:"Destino en conflicto"
});
Object.assign(words.en,{
  planTreeOpen:"Compare saved trees",planTreeHint:"Paired historical trees, including unchanged entries and conflicts. The proposed tree is hypothetical.",
  planTreeUp:"Parent / clear search",planTreePrev:"Previous",planTreeNext:"Next",planItems:"entries",planMoved:"Proposed move",planCollision:"Historical collision",
  planInspect:"Inspect live metadata",planInspectConfirm:"Check current file metadata and destination observations for this exact saved draft? No content read or source change.",
  planPreflightCaution:"Metadata and limited native process access observations only (Windows DACL or Linux access). Effective move rights, dependency coverage, storage and recovery remain unverified. No move is executable.",
  planSourceCheck:"Source observation",planTargetCheck:"Destination observation",plan_check_matches_observation:"Matches historical metadata",
  plan_check_revision_changed:"Revision changed",plan_check_unavailable_or_changed:"Unavailable or changed",plan_check_not_observed:"Not observed at exact path",
  plan_check_occupied:"Occupied",plan_check_unverified:"Unverified",
  planProcessAccess:"Process access (not move authority)",planSourceRead:"Read source",planSourceParent:"Write/search source directory",planTargetParent:"Write/search target directory",planStickyParent:"Sticky directory: move semantics unresolved",
  planSourceDelete:"DELETE on source",planSourceDeleteChild:"DELETE_CHILD on source directory",planSourceTraverse:"Traverse source directory",planTargetAddFile:"ADD_FILE on destination directory",planTargetTraverse:"Traverse destination directory",
  plan_access_observed:"Observed",plan_access_observed_allowed:"Access observed",plan_access_not_confirmed:"Not confirmed",plan_access_unsupported:"Unsupported platform",plan_access_privileged_process:"Privileged process; not evaluated",plan_access_restricted:"Restricted parent",plan_access_unavailable_or_changed:"Unavailable or changed",plan_access_not_evaluated:"Not evaluated",
  planDependencyImpact:"Historical reference impact",plan_dep_partial:"Partial historical edges only",plan_dep_limit:"Observation limit reached",plan_dep_unavailable:"Unavailable",plan_dep_not_evaluated:"Not evaluated",
  planIncomingEdges:"Incoming resolved edges",planIncomingChanges:"Incoming relation changes",planOutgoingEdges:"Outgoing resolved edges",planOutgoingChanges:"Outgoing relation changes",planUnresolvedEdges:"Outgoing unresolved edges",planNoOutgoingObservation:"No saved outgoing observation"
});
Object.assign(words.es,{
  planTreeOpen:"Comparar árboles guardados",planTreeHint:"Árboles históricos sincronizados, incluidos elementos sin cambios y conflictos. El árbol propuesto es hipotético.",
  planTreeUp:"Directorio padre / limpiar búsqueda",planTreePrev:"Anterior",planTreeNext:"Siguiente",planItems:"entradas",planMoved:"Movimiento propuesto",planCollision:"Colisión histórica",
  planInspect:"Inspeccionar metadatos en vivo",planInspectConfirm:"¿Comprobar metadatos actuales y destinos para este borrador exacto? Sin leer contenido ni modificar el origen.",
  planPreflightCaution:"Solo observaciones de metadatos y acceso nativo limitado del proceso (DACL de Windows o acceso en Linux). Los permisos efectivos de movimiento, dependencias, almacenamiento y recuperación siguen sin verificarse. Ningún movimiento es ejecutable.",
  planSourceCheck:"Observación del origen",planTargetCheck:"Observación del destino",plan_check_matches_observation:"Coincide con los metadatos históricos",
  plan_check_revision_changed:"Revisión modificada",plan_check_unavailable_or_changed:"No disponible o modificado",plan_check_not_observed:"No observado en la ruta exacta",
  plan_check_occupied:"Ocupado",plan_check_unverified:"Sin verificar",
  planProcessAccess:"Acceso del proceso (no autoriza mover)",planSourceRead:"Lectura del origen",planSourceParent:"Escritura/búsqueda en directorio de origen",planTargetParent:"Escritura/búsqueda en directorio de destino",planStickyParent:"Directorio sticky: semántica de movimiento sin resolver",
  planSourceDelete:"DELETE en origen",planSourceDeleteChild:"DELETE_CHILD en directorio de origen",planSourceTraverse:"Recorrido del directorio de origen",planTargetAddFile:"ADD_FILE en directorio de destino",planTargetTraverse:"Recorrido del directorio de destino",
  plan_access_observed:"Observado",plan_access_observed_allowed:"Acceso observado",plan_access_not_confirmed:"Sin confirmar",plan_access_unsupported:"Plataforma no compatible",plan_access_privileged_process:"Proceso privilegiado; sin evaluar",plan_access_restricted:"Directorio padre restringido",plan_access_unavailable_or_changed:"No disponible o modificado",plan_access_not_evaluated:"Sin evaluar",
  planDependencyImpact:"Impacto en referencias históricas",plan_dep_partial:"Solo referencias históricas parciales",plan_dep_limit:"Límite de observación alcanzado",plan_dep_unavailable:"No disponible",plan_dep_not_evaluated:"Sin evaluar",
  planIncomingEdges:"Referencias entrantes resueltas",planIncomingChanges:"Relaciones entrantes modificadas",planOutgoingEdges:"Referencias salientes resueltas",planOutgoingChanges:"Relaciones salientes modificadas",planUnresolvedEdges:"Referencias salientes sin resolver",planNoOutgoingObservation:"Sin observación saliente guardada"
});
words.en.workspaceSections="Workspace sections";
words.es.workspaceSections="Secciones del espacio de trabajo";
Object.assign(words.en,{
  allSections:"All sections",mapVisual:"Visual map",mapList:"File list",mapInspector:"Document inspector",
  mapChoose:"Select a folder or document in the map.",mapSmaller:"Smaller",mapLarger:"Larger",mapReset:"Reset size",
  mapHint:"Expand folders and select a document to inspect. Connectors are containment only; colors distinguish branches, not risk. Historical inventory, not live coverage.",
  mapCards:"cards",mapLimit:"Card limit reached. Collapse a branch to expand another.",mapUnavailable:"This branch could not be loaded. Use Load more to retry.",
  mapSearchResults:"Search results (not a hierarchy)",mapFolder:"Current folder",mapOpenFolder:"Open folder",
  mapDiagnostics:"Source and directory diagnostics"
});
Object.assign(words.es,{
  allSections:"Todas las secciones",mapVisual:"Mapa visual",mapList:"Lista de archivos",mapInspector:"Inspector documental",
  mapChoose:"Selecciona una carpeta o documento en el mapa.",mapSmaller:"Reducir",mapLarger:"Ampliar",mapReset:"Restablecer tamaño",
  mapHint:"Despliega carpetas y selecciona un documento para inspeccionarlo. Los conectores solo indican pertenencia; los colores distinguen ramas, no riesgos. Inventario histórico, no cobertura en vivo.",
  mapCards:"tarjetas",mapLimit:"Límite de tarjetas alcanzado. Contrae una rama para ampliar otra.",mapUnavailable:"No se pudo cargar esta rama. Usa Cargar más para reintentar.",
  mapSearchResults:"Resultados de búsqueda (sin jerarquía)",mapFolder:"Carpeta actual",mapOpenFolder:"Abrir carpeta",
  mapDiagnostics:"Diagnóstico de origen y directorio"
});
Object.assign(words.en,{
  planMapHint:"Both sides show the same folder or search page. Select a document to compare its identity and recorded proposal. A missing counterpart on this page is not a deletion.",
  planMapChoose:"Select a document in either map.",planShowBefore:"Show current folder",planShowAfter:"Show proposed folder",
  planOnPage:"Visible on this page",planOffPage:"Not visible on this page",planUnchanged:"Unchanged location",planMapBlocked:"No operation authorized"
});
Object.assign(words.es,{
  planMapHint:"Ambos lados muestran la misma carpeta o página de búsqueda. Selecciona un documento para comparar su identidad y propuesta guardada. Si su equivalente no aparece en esta página, no implica eliminación.",
  planMapChoose:"Selecciona un documento en cualquiera de los mapas.",planShowBefore:"Mostrar carpeta actual",planShowAfter:"Mostrar carpeta propuesta",
  planOnPage:"Visible en esta página",planOffPage:"No visible en esta página",planUnchanged:"Ubicación sin cambios",planMapBlocked:"Ninguna operación autorizada"
});
Object.assign(words.en,{
  auditView:"Audit",auditScopedTitle:"Audit selected source or folder",
  auditScopeHint:"Select a source above or open a folder in Explore. The summary above covers the entire inventory; the audit below uses the selected folder.",
  auditIssueTitle:"Recorded coverage issues",auditIssueHint:"Select a category to load its historical records. Bars compare recorded counts, not severity or complete coverage.",
  auditFilterCategory:"Filter recorded issues"
});
Object.assign(words.es,{
  auditView:"Auditoría",auditScopedTitle:"Auditar origen o carpeta seleccionados",
  auditScopeHint:"Selecciona un origen arriba o abre una carpeta en Explorar. El resumen superior abarca todo el inventario; la auditoría inferior utiliza la carpeta seleccionada.",
  auditIssueTitle:"Incidencias de cobertura registradas",auditIssueHint:"Selecciona una categoría para cargar sus registros históricos. Las barras comparan recuentos registrados, no gravedad ni cobertura completa.",
  auditFilterCategory:"Filtrar incidencias registradas"
});
Object.assign(words.en,{
  dependencyGraph:"Reference map",dependencyTable:"Reference table",dependencyGraphHint:"Direct observed references on this page only. Arrows indicate reference direction, not folder containment. Unresolved references do not create document nodes.",
  dependencySelected:"Selected connection",dependencyPageEdges:"reference observations",dependencyNeighbors:"connected documents",dependencyMorePages:"More pages available",
  dependencyUnresolved:"Unresolved references on this page",dependencyFocus:"Selected document",dependencyPathUnavailable:"Inventory label unavailable",dependencyFragment:"Fragment unverified"
});
Object.assign(words.es,{
  dependencyGraph:"Mapa de referencias",dependencyTable:"Tabla de referencias",dependencyGraphHint:"Solo referencias directas observadas en esta página. Las flechas indican la dirección de la referencia, no pertenencia a carpetas. Las referencias sin resolver no crean nodos documentales.",
  dependencySelected:"Conexión seleccionada",dependencyPageEdges:"observaciones de referencia",dependencyNeighbors:"documentos conectados",dependencyMorePages:"Hay más páginas",
  dependencyUnresolved:"Referencias sin resolver en esta página",dependencyFocus:"Documento seleccionado",dependencyPathUnavailable:"Etiqueta de inventario no disponible",dependencyFragment:"Fragmento sin verificar"
});
Object.assign(words.en,{
  askLocalMode:"Local · no model",askRecent:"Recent questions",askNew:"New conversation",askHistoryHint:"Last five completed queries in memory only. Questions are independent.",askHistoryEmpty:"No completed queries",askWelcome:"Explore your inventory",askWelcomeHint:"Choose a suggested question or enter a supported command below.",askResponse:"Inventory response",askSuggested:"Suggested questions"
});
Object.assign(words.es,{
  askLocalMode:"Local · sin modelo",askRecent:"Preguntas recientes",askNew:"Nueva conversación",askHistoryHint:"Últimas cinco consultas completadas, solo en memoria. Las preguntas son independientes.",askHistoryEmpty:"No hay consultas completadas",askWelcome:"Explora tu inventario",askWelcomeHint:"Selecciona una pregunta sugerida o introduce un comando compatible abajo.",askResponse:"Respuesta del inventario",askSuggested:"Preguntas sugeridas"
});
Object.assign(words.en,{
  inspectorWidth:"Inspector width",inspectorReset:"Reset width",mapExpand:"Expand map",mapRestore:"Restore side-by-side",
  inspectorSize_narrow:"Narrow",inspectorSize_compact:"Compact",inspectorSize_normal:"Standard",inspectorSize_wide:"Wide",inspectorSize_widest:"Extra wide"
});
Object.assign(words.es,{
  inspectorWidth:"Anchura del inspector",inspectorReset:"Restablecer anchura",mapExpand:"Ampliar mapa",mapRestore:"Restaurar vista lateral",
  inspectorSize_narrow:"Estrecho",inspectorSize_compact:"Compacto",inspectorSize_normal:"Estándar",inspectorSize_wide:"Ancho",inspectorSize_widest:"Muy ancho"
});
Object.assign(words.en,{
  mapZoom:"Map zoom",mapNavigationHint:"Drag the background to pan, or use scrollbars and keyboard scrolling. Ctrl + wheel changes map zoom."
});
Object.assign(words.es,{
  mapZoom:"Zoom del mapa",mapNavigationHint:"Arrastra el fondo para desplazarte, o usa las barras y el teclado. Ctrl + rueda cambia el zoom del mapa."
});
Object.assign(words.en,{themeLabel:"Theme",themeLight:"Light",themeDark:"Dark"});
Object.assign(words.es,{themeLabel:"Tema",themeLight:"Claro",themeDark:"Oscuro"});
Object.assign(words.en,{
  batchChooseHint:"Choose files in Explore, then return here to preview and approve the batch.",batchChooseFiles:"Choose files in Explorer",
  contextStartHint:"Load context to record what your organization does and how its documents should be organized.",
  taxonomyStartHint:"Load taxonomy to define categories and naming preferences before drafting a plan.",
  planStartHint:"Load the plan to assign categories to folders, preview changes and compare structures."
});
Object.assign(words.es,{
  batchChooseHint:"Selecciona archivos en Explorar y vuelve aquí para previsualizar y aprobar el lote.",batchChooseFiles:"Elegir archivos en Explorar",
  contextStartHint:"Carga el contexto para registrar la actividad de tu organización y cómo deben organizarse sus documentos.",
  taxonomyStartHint:"Carga la taxonomía para definir categorías y preferencias de nombres antes de preparar un borrador.",
  planStartHint:"Carga el borrador para asignar categorías a carpetas, previsualizar cambios y comparar estructuras."
});
Object.assign(words.en,{
  planOutgoingCoverage:"Outgoing reference coverage",plan_coverage_not_observed:"No saved observation",
  plan_coverage_reference_not_evaluated:"References not evaluated",plan_coverage_reference_truncated:"Limited references, truncated",
  plan_coverage_limited_reference_observed:"Limited reference observation, not complete"
});
Object.assign(words.es,{
  planOutgoingCoverage:"Cobertura de referencias salientes",plan_coverage_not_observed:"Sin observación guardada",
  plan_coverage_reference_not_evaluated:"Referencias no evaluadas",plan_coverage_reference_truncated:"Referencias limitadas, truncadas",
  plan_coverage_limited_reference_observed:"Observación limitada de referencias, no completa"
});
Object.assign(words.en,{
  planPortableTarget:"Portable name check",plan_portable_not_observed:"No equivalent sibling observed",
  plan_portable_equivalent_name:"Equivalent name observed",plan_portable_occupied:"Exact path occupied",
  plan_portable_restricted:"Not checked under restrictions",plan_portable_limit:"Observation limit reached",
  plan_portable_unavailable_or_changed:"Unavailable or changed",plan_portable_not_evaluated:"Not evaluated"
});
Object.assign(words.es,{
  planPortableTarget:"Comprobación de nombre portable",plan_portable_not_observed:"Sin nombre equivalente observado",
  plan_portable_equivalent_name:"Nombre equivalente observado",plan_portable_occupied:"Ruta exacta ocupada",
  plan_portable_restricted:"Sin comprobar por restricciones",plan_portable_limit:"Límite de observación alcanzado",
  plan_portable_unavailable_or_changed:"No disponible o modificado",plan_portable_not_evaluated:"No evaluado"
});
Object.assign(words.en,{
  planMoveGraph:"Historical move constraints (not executable)",planGraphEdges:"Prerequisites",planGraphConflicts:"Structural conflicts",
  planGraphCycleItems:"Items in cycles",planGraphLayer:"Hypothetical layer",plan_graph_empty:"No selected moves",
  plan_graph_limit:"Limit reached",plan_graph_invalid:"Invalid graph",plan_graph_structural_conflict:"No order due to conflicts",
  plan_graph_cycle:"No order due to cycles",plan_graph_hypothetical_order:"Hypothetical layers only"
});
Object.assign(words.es,{
  planMoveGraph:"Restricciones históricas de movimiento (no ejecutables)",planGraphEdges:"Precedencias",planGraphConflicts:"Conflictos estructurales",
  planGraphCycleItems:"Elementos en ciclos",planGraphLayer:"Nivel hipotético",plan_graph_empty:"Sin movimientos seleccionados",
  plan_graph_limit:"Límite alcanzado",plan_graph_invalid:"Grafo inválido",plan_graph_structural_conflict:"Sin orden por conflictos",
  plan_graph_cycle:"Sin orden por ciclos",plan_graph_hypothetical_order:"Solo niveles hipotéticos"
});
Object.assign(words.en,{askMatched:"Matching observed files"});
Object.assign(words.es,{askMatched:"Archivos observados coincidentes"});
Object.assign(words.en,{askTaxonomyRevision:"Historical taxonomy revision",askCategory:"Category"});
Object.assign(words.es,{askTaxonomyRevision:"Revisión histórica de taxonomía",askCategory:"Categoría"});
Object.assign(words.en,{
  askSuggestedCategory:"Suggested category",askSupportingFamilies:"Supporting lexical families",askSuggestionReason:"Reason",
  askSuggestionCaution:"Unapproved folder-based suggestions only",
  suggestion_partial_coverage:"Abstained: partial coverage",suggestion_mixed_categories:"Abstained: mixed categories",
  suggestion_insufficient_support:"Abstained: insufficient support",suggestion_unanimous_folder_heuristic:"Unanimous observed folder heuristic"
});
Object.assign(words.es,{
  askSuggestedCategory:"Categoría sugerida",askSupportingFamilies:"Familias léxicas de apoyo",askSuggestionReason:"Motivo",
  askSuggestionCaution:"Solo sugerencias por carpeta, sin aprobar",
  suggestion_partial_coverage:"Abstención: cobertura parcial",suggestion_mixed_categories:"Abstención: categorías mixtas",
  suggestion_insufficient_support:"Abstención: apoyo insuficiente",suggestion_unanimous_folder_heuristic:"Heurística de carpeta observada unánime"
});
Object.assign(words.en,{
  askReferenceSuggestionCaution:"Unapproved historical reference suggestions only",
  suggestion_reference_not_observed:"Abstained: no saved reference observation",
  suggestion_reference_unavailable:"Abstained: incomplete or unavailable reference evidence",
  suggestion_reference_folder_conflict:"Abstained: reference and folder disagreement",
  suggestion_unanimous_reference_heuristic:"Unanimous observed reference heuristic"
});
Object.assign(words.es,{
  askReferenceSuggestionCaution:"Solo sugerencias por referencias históricas, sin aprobar",
  suggestion_reference_not_observed:"Abstención: sin observación guardada de referencias",
  suggestion_reference_unavailable:"Abstención: evidencia de referencias incompleta o no disponible",
  suggestion_reference_folder_conflict:"Abstención: discrepancia entre referencias y carpeta",
  suggestion_unanimous_reference_heuristic:"Heurística de referencias observadas unánime"
});
Object.assign(words.en,{
  askReviewTitle:"Classification review",askReviewHint:"Requires a current approved taxonomy. Suggestions are not approved categories.",
  askUnclassified:"Unclassified files",askFolderSuggestions:"Suggestions by folder",askReferenceSuggestions:"Suggestions by references"
});
Object.assign(words.es,{
  askReviewTitle:"Revisión de clasificación",askReviewHint:"Requiere una taxonomía aprobada vigente. Las sugerencias no son categorías aprobadas.",
  askUnclassified:"Archivos sin clasificar",askFolderSuggestions:"Sugerencias por carpeta",askReferenceSuggestions:"Sugerencias por referencias"
});
Object.assign(words.en,{
  planRemainingChecks:"Conditions still unverified",planHistoricalBytes:"Historical selected bytes",
  planGateIdentity:"Live identity",planGateRights:"Effective move rights",planGateDependencies:"Complete dependencies",
  planGateStorage:"Storage capacity",planGateRecovery:"Verified recovery",planGateDryRun:"Complete dry run",
  plan_live_source_unverified:"Live source unverified",plan_live_target_unverified:"Live target unverified",
  plan_portable_target_equivalent_name:"Equivalent destination name observed",plan_portable_target_occupied:"Destination occupied",
  plan_portable_target_restricted:"Portable check restricted",plan_portable_target_limit:"Portable check limit reached",
  plan_portable_target_unavailable_or_changed:"Portable check unavailable or changed",
  plan_historical_outgoing_not_observed:"No saved outgoing reference observation",
  plan_historical_outgoing_reference_not_evaluated:"Outgoing references not evaluated",
  plan_historical_outgoing_reference_truncated:"Outgoing references truncated",
  plan_historical_reference_relation_changed:"Historical reference relation changed",
  plan_historical_outgoing_reference_unresolved:"Unresolved outgoing reference"
});
Object.assign(words.es,{
  planRemainingChecks:"Condiciones aún sin verificar",planHistoricalBytes:"Bytes históricos seleccionados",
  planGateIdentity:"Identidad en vivo",planGateRights:"Permisos efectivos de movimiento",planGateDependencies:"Dependencias completas",
  planGateStorage:"Capacidad de almacenamiento",planGateRecovery:"Recuperación verificada",planGateDryRun:"Simulación completa",
  plan_live_source_unverified:"Origen en vivo sin verificar",plan_live_target_unverified:"Destino en vivo sin verificar",
  plan_portable_target_equivalent_name:"Nombre de destino equivalente observado",plan_portable_target_occupied:"Destino ocupado",
  plan_portable_target_restricted:"Comprobación de nombre restringida",plan_portable_target_limit:"Límite de comprobación alcanzado",
  plan_portable_target_unavailable_or_changed:"Comprobación no disponible o modificada",
  plan_historical_outgoing_not_observed:"Sin observación guardada de referencias salientes",
  plan_historical_outgoing_reference_not_evaluated:"Referencias salientes no evaluadas",
  plan_historical_outgoing_reference_truncated:"Referencias salientes truncadas",
  plan_historical_reference_relation_changed:"Relación de referencia histórica modificada",
  plan_historical_outgoing_reference_unresolved:"Referencia saliente sin resolver"
});
Object.assign(words.en,{staleContextRevision:"The context revision has changed. Load context again and review the current revision before retrying."});
Object.assign(words.es,{staleContextRevision:"La revisión del contexto ha cambiado. Carga de nuevo el contexto y revisa la versión vigente antes de reintentar."});
Object.assign(words.en,{error_unknown_explanation_document:"That document is unavailable in the current permitted inventory.",error_unsupported_question_use_listed_commands:"That question is not supported. Use one of the listed commands or questions."});
Object.assign(words.es,{error_unknown_explanation_document:"Ese documento no está disponible en el inventario permitido actual.",error_unsupported_question_use_listed_commands:"Esa consulta no está disponible. Usa uno de los comandos o preguntas indicados."});
export function translateKey(language, key) {
  return words[language]?.[key] || key;
}
export function translateError(language, error) {
  return words[language]?.[`error_${error}`] || error;
}

// Operator workflow labels and guided editors.
Object.assign(words.en,{
  "workflowClassify": "Classify",
  "workflowPlan": "Organize",
  "workflowAsk": "Ask",
  "workflowNext": "Workflow",
  "workflowExploreHint": "Explore documents and review their evidence.",
  "workflowClassifyHint": "Define and approve file categories.",
  "workflowPlanHint": "Choose folders, preview changes, and review the blocked draft.",
  "continueClassify": "Next: classify files",
  "continuePlan": "Next: choose destination folders",
  "mapOutline": "File tree",
  "mapHelp": "Map help",
  "workflowRules": "Classification rules",
  "workflowExtension": "Extension",
  "workflowCategory": "Category",
  "workflowAddRule": "Add rule",
  "workflowAdvanced": "Advanced text editor",
  "workflowRemove": "Remove",
  "workflowNoPairs": "No rules or assignments yet",
  "workflowInvalidRule": "Enter a valid extension and category.",
  "workflowPreviewRule": "Rule added. Preview before approval.",
  "workflowDestinations": "Destination folders",
  "workflowFolder": "Folder",
  "workflowAssign": "Assign folder",
  "workflowChooseCategory": "Choose a category",
  "workflowChooseFolder": "Choose a folder",
  "workflowInvalidTarget": "Choose a category and folder, then assign it.",
  "workflowPreviewTarget": "Folder assigned. Preview the draft.",
  "workflowDetails": "How it works",
  "workflowTechnical": "Technical details",
  "workflowBlocked": "Draft only. No file moves are authorized."
});
Object.assign(words.es,{
  "workflowClassify": "Clasificar",
  "workflowPlan": "Organizar",
  "workflowAsk": "Consultar",
  "workflowNext": "Flujo de trabajo",
  "workflowExploreHint": "Explora documentos y revisa sus evidencias.",
  "workflowClassifyHint": "Define y aprueba las categorías de archivos.",
  "workflowPlanHint": "Elige carpetas, previsualiza cambios y revisa el borrador bloqueado.",
  "continueClassify": "Siguiente: clasificar archivos",
  "continuePlan": "Siguiente: elegir carpetas de destino",
  "mapOutline": "Árbol de archivos",
  "mapHelp": "Ayuda del mapa",
  "workflowRules": "Reglas de clasificación",
  "workflowExtension": "Extensión",
  "workflowCategory": "Categoría",
  "workflowAddRule": "Añadir regla",
  "workflowAdvanced": "Editor de texto avanzado",
  "workflowRemove": "Quitar",
  "workflowNoPairs": "Todavía no hay reglas ni asignaciones",
  "workflowInvalidRule": "Introduce una extensión y categoría válidas.",
  "workflowPreviewRule": "Regla añadida. Previsualiza antes de aprobar.",
  "workflowDestinations": "Carpetas de destino",
  "workflowFolder": "Carpeta",
  "workflowAssign": "Asignar carpeta",
  "workflowChooseCategory": "Elige una categoría",
  "workflowChooseFolder": "Elige una carpeta",
  "workflowInvalidTarget": "Elige una categoría y carpeta y pulsa Asignar.",
  "workflowPreviewTarget": "Carpeta asignada. Previsualiza el borrador.",
  "workflowDetails": "Cómo funciona",
  "workflowTechnical": "Detalles técnicos",
  "workflowBlocked": "Solo borrador. No se autoriza mover archivos."
});
Object.assign(words.en,{workflowNextFolders:"Next folders",workflowEvidence:"Save or review evidence"});
Object.assign(words.es,{workflowNextFolders:"Siguientes carpetas",workflowEvidence:"Guardar o revisar evidencia"});

Object.assign(words.en,{planOutlineHint:"Expand folders independently. Select a file to highlight its counterpart when visible. Proposed paths are hypothetical; a missing counterpart is not a deletion.",planOutlineLimit:"Tree display limit reached. Collapse a branch or use search."});
Object.assign(words.es,{planOutlineHint:"Despliega las carpetas de cada árbol por separado. Selecciona un archivo para resaltar su equivalente si está visible. Las rutas propuestas son hipotéticas; la ausencia de un equivalente no implica eliminación.",planOutlineLimit:"Límite de visualización alcanzado. Contrae una rama o utiliza la búsqueda."});

// Compact controls and local operator guide.
Object.assign(words.en,{
  "themeToDark": "Switch to dark theme",
  "themeToLight": "Switch to light theme",
  "tableView": "Table view (advanced)",
  "splitterHelp": "Drag to resize the inspector. Left/right arrows also resize; Enter or double-click resets.",
  "treeDir": "folder",
  "treeFile": "file",
  "treeDirs": "folders",
  "treeFiles": "files",
  "treeDepth": "depth",
  "treeUnknownTotals": "Recorded totals unavailable",
  "treeRecordedTotals": "Recorded descendants in this inventory, not live coverage",
  "treeBoundedTotals": "Lower bounds: summary limit or unknown size",
  "guideTitle": "Guide",
  "guideSafety": "Local audit only. Use a trusted static copy or the fictional demo. No moves, deletion, cloud requests or model inference are authorized. Historical results are not live access verification.",
  "guideStartTitle": "1. Start",
  "guideStartBody": "Sign in with the token from your private terminal, select an authorized source, and run a scan. The inventory records metadata, not content or effective permissions. If a scan is incomplete, investigate the recorded issues in Audit.",
  "guideExploreTitle": "2. Explore",
  "guideExploreBody": "Expand a folder in the tree to browse its descendants; hover over an item for its source-relative path and recorded totals. Folder totals exclude the folder itself; depth counts levels below it. A ≥ value is a lower bound. Select a file to open the inspector. Switch to the visual map for containment, or use search to find a path. Drag the divider to resize the inspector.",
  "guideEvidenceTitle": "3. Inspect and record",
  "guideEvidenceBody": "Select a supported file, then Analyze text/document. Confirm the local read. Save or review evidence and explicitly record an observation if needed. Dependencies and versions are historical and incomplete; absence of edges is not proof of no dependencies. Inspect permissions for limited native observations, not move authority.",
  "guideClassifyTitle": "4. Classify",
  "guideClassifyBody": "Open Classify, enter an extension and category, add the rule, preview and approve the exact revision. For the fictional demo use .md and records. Continue to Organize. The taxonomy is a human-approved metadata rule, not content classification.",
  "guideOrganizeTitle": "5. Organize",
  "guideOrganizeBody": "Select a category and an existing destination folder and assign it. In the demo assign records to empty. Preview, optionally edit the filename (notes-reviewed.md in the demo), keep any file in place, preview again and save the exact blocked draft. Saving does not authorize a move.",
  "guideCompareTitle": "6. Compare",
  "guideCompareBody": "Open Compare saved trees. Expand the current engineering/project-a and proposed empty folders independently in the demo. Select the corresponding file to highlight its identity on both sides. The proposed tree is hypothetical. Inspect live metadata only after confirmation; verify that no operation is executable.",
  "guideAskTitle": "7. Ask",
  "guideAskBody": "Use a suggested local question such as Summary, Extensions or Folders, or enter a supported command. Select a table, chart or other available presentation when helpful. No language model or document content is used by this console.",
  "guideAuditTitle": "Audit and history",
  "guideAuditBody": "Audit contains inventory status, recorded coverage issues, source identity and folder diagnostics. Inventory history compares historical scans; sibling equality is evidence, not permission to remove anything.",
  "guideAdvancedTitle": "Additional tools",
  "guideAdvancedBody": "Extraction batches process explicitly selected and approved files one at a time. Organization context stores reviewed business preferences. Operation restrictions are deny-only; preview their effects before approval. Advanced text editors remain available for exact rules and mappings.",
  "guideFinishTitle": "Finish the fictional evaluation",
  "guideFinishBody": "Try keyboard navigation and both languages/themes. Sign out and stop the server with Ctrl+C. From the same checkout run python -m scripts.l1_demo_check --expect HUELLA with the initial fingerprint. Require verified and before_after_match true. Report incomplete steps and usability problems; this does not certify native ACL or absence of transient writes."
});
Object.assign(words.es,{
  "themeToDark": "Cambiar a tema oscuro",
  "themeToLight": "Cambiar a tema claro",
  "tableView": "Vista de tabla (avanzada)",
  "splitterHelp": "Arrastra para cambiar el ancho del inspector. Las flechas también lo ajustan; Intro o doble clic restablece.",
  "treeDir": "carpeta",
  "treeFile": "archivo",
  "treeDirs": "carpetas",
  "treeFiles": "archivos",
  "treeDepth": "prof.",
  "treeUnknownTotals": "Totales registrados no disponibles",
  "treeRecordedTotals": "Descendientes registrados en este inventario, no cobertura en vivo",
  "treeBoundedTotals": "Cotas inferiores: límite de resumen o tamaño desconocido",
  "guideTitle": "Guía",
  "guideSafety": "Solo auditoría local. Usa una copia estática de confianza o la demo ficticia. No se autorizan movimientos, borrado, peticiones a la nube ni inferencia. Los resultados históricos no verifican el acceso actual.",
  "guideStartTitle": "1. Empezar",
  "guideStartBody": "Inicia sesión con el token de tu terminal privada, selecciona un origen autorizado y escanea. El inventario registra metadatos, no contenido ni permisos efectivos. Si el escaneo es incompleto, consulta las incidencias en Auditoría.",
  "guideExploreTitle": "2. Explorar",
  "guideExploreBody": "Despliega una carpeta para ver sus descendientes; pasa el ratón sobre un elemento para consultar su ruta relativa al origen y totales registrados. Los totales excluyen la carpeta misma; la profundidad cuenta niveles inferiores. Un valor ≥ es una cota inferior. Selecciona un archivo para abrir el inspector. Cambia al mapa visual para ver la jerarquía o usa la búsqueda. Arrastra el divisor para ajustar el inspector.",
  "guideEvidenceTitle": "3. Inspeccionar y registrar",
  "guideEvidenceBody": "Selecciona un archivo compatible y pulsa Analizar texto/documento. Confirma la lectura local. Guarda o revisa evidencia y registra expresamente una observación si hace falta. Dependencias y versiones son históricas e incompletas; la ausencia de relaciones no prueba que no existan. Inspeccionar permisos ofrece observaciones nativas limitadas, no autorización para mover.",
  "guideClassifyTitle": "4. Clasificar",
  "guideClassifyBody": "Abre Clasificar, introduce extensión y categoría, añade la regla, previsualiza y aprueba la revisión exacta. En la demo usa .md y records. Continúa a Organizar. La taxonomía es una regla de metadatos aprobada por el operador, no clasificación del contenido.",
  "guideOrganizeTitle": "5. Organizar",
  "guideOrganizeBody": "Elige una categoría y una carpeta de destino existente y asigna la carpeta. En la demo asigna records a empty. Previsualiza, cambia opcionalmente el nombre (notes-reviewed.md en la demo), conserva archivos en su lugar si procede, vuelve a previsualizar y guarda el borrador exacto bloqueado. Guardar no autoriza mover.",
  "guideCompareTitle": "6. Comparar",
  "guideCompareBody": "Abre Comparar árboles guardados. En la demo despliega engineering/project-a en el actual y empty en el propuesto. Selecciona un archivo para resaltar su identidad en ambos. El árbol propuesto es hipotético. Inspecciona los metadatos en vivo solo tras confirmar; comprueba que no hay operaciones ejecutables.",
  "guideAskTitle": "7. Consultar",
  "guideAskBody": "Usa una pregunta local sugerida como Resumen, Extensiones o Carpetas, o introduce un comando compatible. Elige tabla, gráfico u otra presentación cuando aporte valor. La consola no utiliza modelos ni lee el contenido documental.",
  "guideAuditTitle": "Auditoría e historial",
  "guideAuditBody": "Auditoría contiene estado del inventario, incidencias, identidad del origen y diagnósticos de carpeta. El historial compara escaneos históricos; la igualdad entre archivos hermanos es evidencia, no permiso de borrado.",
  "guideAdvancedTitle": "Herramientas adicionales",
  "guideAdvancedBody": "Los lotes de extracción procesan uno a uno los archivos seleccionados y aprobados. El contexto empresarial recoge preferencias revisadas. Las restricciones solo deniegan operaciones; previsualiza el efecto antes de aprobar. Los editores avanzados permiten editar reglas y asignaciones exactas.",
  "guideFinishTitle": "Terminar la evaluación ficticia",
  "guideFinishBody": "Prueba la navegación por teclado, ambos idiomas y temas. Cierra sesión y detén el servidor con Ctrl+C. En el mismo checkout ejecuta python -m scripts.l1_demo_check --expect HUELLA con la huella inicial. Exige verified y before_after_match true. Informa de pasos incompletos y problemas de uso; no certifica ACL nativas ni ausencia de escrituras transitorias."
});

Object.assign(words.en,{
  "planNextClassify": "First approve a file classification in Classify.",
  "planNextAssign": "1. Assign categories to folders, then preview the draft.",
  "planNextPreview": "The settings changed. Preview again before saving; the previous paths are not updated yet.",
  "planNextReview": "2. Review the proposed paths below, adjust names or keep files in place. Preview any edits, then save.",
  "planNextCompare": "3. Compare the saved trees or check current metadata. No file has been moved.",
  "planReviewTitle": "Review proposed changes",
  "planReviewExplain": "Each row shows one proposed relocation. Keep in place excludes it; changing a filename requires a new preview. Saving records a draft only.",
  "planProposalOnly": "Proposal only · blocked",
  "planCompareTitle": "Compare current and proposed structures",
  "planCompareExplain": "Left: the recorded inventory. Right: how the same files would be arranged if the draft were applied. Select a file to compare its two paths. Nothing has moved.",
  "planRecordedTree": "Recorded inventory",
  "planHypotheticalTree": "Simulated result · no changes made",
  "planInspectBlockedTitle": "No moves can be executed",
  "planInspectBlockedExplain": "This check observes current paths and limited metadata. It does not confirm that the proposed moves are safe or permitted. The conditions below must still be verified."
});
Object.assign(words.es,{
  "planNextClassify": "Primero aprueba una clasificación de archivos en Clasificar.",
  "planNextAssign": "1. Asigna categorías a carpetas y previsualiza el borrador.",
  "planNextPreview": "La configuración ha cambiado. Previsualiza de nuevo antes de guardar; las rutas anteriores aún no se han actualizado.",
  "planNextReview": "2. Revisa las rutas propuestas, ajusta nombres o conserva archivos en su lugar. Previsualiza los cambios y guarda.",
  "planNextCompare": "3. Compara los árboles guardados o comprueba los metadatos actuales. No se ha movido ningún archivo.",
  "planReviewTitle": "Revisar cambios propuestos",
  "planReviewExplain": "Cada fila representa un traslado propuesto. Conservar ubicación lo excluye; cambiar el nombre requiere otra previsualización. Guardar solo registra un borrador.",
  "planProposalOnly": "Solo propuesta · bloqueada",
  "planCompareTitle": "Comparar estructuras actual y propuesta",
  "planCompareExplain": "Izquierda: inventario registrado. Derecha: cómo quedarían los mismos archivos si se aplicase el borrador. Selecciona un archivo para comparar sus dos rutas. No se ha movido nada.",
  "planRecordedTree": "Inventario registrado",
  "planHypotheticalTree": "Resultado simulado · sin cambios reales",
  "planInspectBlockedTitle": "No se puede ejecutar ningún traslado",
  "planInspectBlockedExplain": "Esta comprobación observa rutas y metadatos actuales de forma limitada. No confirma que los movimientos propuestos sean seguros ni estén permitidos. Aún hay que verificar las condiciones de abajo."
});
Object.assign(words.en,{planMapChoose:"Select a file in either tree to compare its paths.",planOutlineHint:"Expand either tree independently. The counts at the top refer to the current level or search results, not the whole tree. Selecting a file highlights its counterpart if visible. A missing counterpart on this page is not deletion."});
Object.assign(words.es,{planMapChoose:"Selecciona un archivo en cualquiera de los árboles para comparar sus rutas.",planOutlineHint:"Despliega cada árbol por separado. Los recuentos superiores corresponden al nivel actual o a la búsqueda, no al árbol completo. Al seleccionar un archivo se resalta su equivalente si está visible. Que no aparezca en esta página no significa que se elimine."});

Object.assign(words.en,{limited_office_external_relationships:"Limited Office external relationship observation",documentRelationship:"Document relationship",noOfficeRelationships:"No supported external relationship declarations observed; coverage remains incomplete"});
Object.assign(words.es,{limited_office_external_relationships:"Observación limitada de relaciones externas de Office",documentRelationship:"Relación del documento",noOfficeRelationships:"No se han observado declaraciones de relaciones externas compatibles; la cobertura sigue siendo incompleta"});

Object.assign(words.en,{limited_pdf_remote_links:"Limited PDF remote-link observation",noPdfRemoteLinks:"No supported PDF remote-link declarations observed; coverage remains incomplete"});
Object.assign(words.es,{limited_pdf_remote_links:"Observación limitada de enlaces remotos PDF",noPdfRemoteLinks:"No se han observado declaraciones de enlaces remotos PDF compatibles; la cobertura sigue siendo incompleta"});

Object.assign(words.en,{
  planRetirementImpact:"Archival reference impact",planRetirementKept:"Retained document",
  planRetirementCaution:"Historical edges retain their original target identity. Equality or version designation does not redirect references. Missing edges do not prove absence; archival remains blocked.",
  planRetirementObserved:"Candidates with bounded observations",planRetirementIncomplete:"Aggregate counts unavailable: one or more candidates could not be evaluated.",
  plan_archive_incoming_from_retained:"Incoming from retained document",plan_archive_incoming_from_selected:"Incoming from selected archival documents (including self)",
  plan_archive_incoming_from_other:"Incoming from other documents",plan_archive_incoming_from_unmoved_changed:"Changed incoming relations from unmoved documents",
  plan_archive_outgoing_to_retained:"Outgoing to retained document",plan_archive_outgoing_to_retained_changed:"Changed outgoing relations to retained document"
});
Object.assign(words.es,{
  planRetirementImpact:"Impacto del archivo en referencias",planRetirementKept:"Documento conservado",
  planRetirementCaution:"Las referencias históricas conservan la identidad de su destino original. La igualdad o designación de versión no redirige referencias. La falta de aristas no demuestra ausencia; el archivo sigue bloqueado.",
  planRetirementObserved:"Candidatos con observaciones acotadas",planRetirementIncomplete:"Recuentos agregados no disponibles: no se pudo evaluar uno o más candidatos.",
  plan_archive_incoming_from_retained:"Entrantes desde el documento conservado",plan_archive_incoming_from_selected:"Entrantes desde documentos seleccionados para archivar (incluido el propio)",
  plan_archive_incoming_from_other:"Entrantes desde otros documentos",plan_archive_incoming_from_unmoved_changed:"Relaciones entrantes modificadas desde documentos no movidos",
  plan_archive_outgoing_to_retained:"Salientes hacia el documento conservado",plan_archive_outgoing_to_retained_changed:"Relaciones salientes modificadas hacia el documento conservado"
});

Object.assign(words.en,{
  planHandoffTitle:"Continue in a trusted Linux terminal",planHandoffDigest:"Saved revision digest",
  planHandoffCaution:"This is the last loaded or saved blocked draft, not execution approval or proof of native eligibility. The browser does not move files. Recheck the current revision in the terminal.",
  planHandoffManual:"Manual draft",planHandoffDuplicate:"Duplicate archival draft",planHandoffVersion:"Version archival draft",
  planHandoffLimit:"The experimental profile requires one or two selected moves, no exclusions and a single private copy root. This draft is outside at least one of those bounds.",
  planHandoffStep1:"Use a fresh fictional private copy and the exact compatible checkout. Record its code fingerprints and this revision digest independently.",
  planHandoffStep2:"Preview and separately confirm backup, then restore. Retain the verified anchors independently.",
  planHandoffStep3:"Review the standalone restored-copy scope and preview the forward operation. Preserve the approval digest before any separate confirmation.",
  planHandoffStep4:"Use recovery status and a fresh inverse preview if needed. Never retry forward blindly or delete incomplete records.",
  planHandoffGuide:"Follow the current operator guide (docs/OPERATOR_GUIDE_ES.md, M1 journey) for the commands and limits. Native Windows execution is unavailable. No action is started here."
});
Object.assign(words.es,{
  planHandoffTitle:"Continuar en una terminal Linux de confianza",planHandoffDigest:"Digest de la revisión guardada",
  planHandoffCaution:"Este es el último borrador bloqueado cargado o guardado, no una aprobación de ejecución ni una prueba de admisión nativa. El navegador no mueve archivos. Recomprueba la revisión vigente en la terminal.",
  planHandoffManual:"Borrador manual",planHandoffDuplicate:"Borrador de archivo de duplicados",planHandoffVersion:"Borrador de archivo de versiones",
  planHandoffLimit:"El perfil experimental exige uno o dos movimientos seleccionados, sin exclusiones y una única raíz de copia privada. Este borrador incumple al menos uno de esos límites.",
  planHandoffStep1:"Usa una copia privada ficticia nueva y el checkout compatible exacto. Conserva sus huellas de código y este digest de revisión de forma independiente.",
  planHandoffStep2:"Previsualiza y confirma por separado el backup y después la restauración. Conserva las anclas verificadas de forma independiente.",
  planHandoffStep3:"Revisa el alcance de la derivada independiente y previsualiza la operación forward. Conserva su digest de aprobación antes de cualquier confirmación separada.",
  planHandoffStep4:"Consulta el estado de recuperación y una nueva previsualización inversa si es necesario. Nunca repitas forward a ciegas ni borres registros incompletos.",
  planHandoffGuide:"Sigue la guía de operación vigente (docs/OPERATOR_GUIDE_ES.md, recorrido M1) para los comandos y límites. No se admite ejecución nativa en Windows. Aquí no se inicia ninguna acción."
});

Object.assign(words.en,{
  reviewQueueTitle:"Document review queue",reviewQueueFilter:"Recorded sensitivity status",reviewQueueLoad:"Load review queue",
  reviewQueueHint:"Last loaded historical evidence for the current inventory, not live verification. Read and AI-denied files are counted without names. S2 records an indeterminate status; the label does not document what content was assessed. An unobserved document or unlisted tag remains unknown, not cleared. No source content is read by this query.",
  review_queue_all:"All visible files",review_queue_read_or_ai_denied:"Read or AI denied",review_queue_not_observed:"Not observed",review_queue_extraction_candidate:"Candidates without evidence or prior rejection",reviewQueueReady:"New candidates",reviewQueueBlocked:"Metadata blocked",reviewQueuePreviouslyRejected:"Previously rejected",reviewQueuePriorRejectedHint:"Previously rejected in this inventory; check the saved batch before retrying. ",reviewQueueSelectCandidates:"Select displayed candidates",reviewQueueSelectHint:"Use the candidate filter and an empty selection. Select only displayed rows within 96 items and 32 MiB; narrow the folder or select manually if needed. Preview and exact approval remain required.",review_queue_awaiting_review:"No status recorded",review_queue_S2:"S2 - Indeterminate (recorded)",review_queue_S3:"S3 - Confidential (recorded)",review_queue_S4:"S4 - Restricted (recorded)",
  reviewTagSummary:"Positive findings by tag",reviewTagReviewed:"Documents with a recorded sensitivity status",reviewTagDocuments:"Documents with positive tags",reviewTagSummaryHint:"Counts cover permitted examined files in the selected folder, before result filters and result limit. One document can have multiple tags. Zero means no recorded finding, not absence of risk.",
  reviewQueueTag:"Positive review tag",reviewQueueTagState:"Tag finding",reviewQueueAnyTag:"No tag filter",reviewQueueAnyTagState:"Any positive finding",
  reviewQueueFolder:"Folder",reviewQueueFolderHint:"Use a recorded relative folder path, or . for the entire source. Limits and counts apply to the selected folder and its descendants.",
  reviewQueuePath:"Document",review_queue_partial_observation:"Partial extraction observations",reviewCoverageSummary:"Extraction coverage by format",reviewCoverageHint:"Counts cover permitted examined files before result filters and limits. Completed means the bounded extractor finished, not that sensitivity or dependencies are cleared.",reviewCoverageGapsHint:"Counts of partial observations declaring each gap; gaps may overlap. No recorded gap is not proof of complete coverage.",reviewCoverageUnknown:"Partial observations without recognized gap details",reviewQueueCoverage:"Observation",reviewQueueShown:"Matching results shown",reviewQueueResultLimit:"Result limit reached; narrow the filter",reviewQueueUnknown:"Unknown"
});
Object.assign(words.es,{
  reviewQueueTitle:"Cola de revisión documental",reviewQueueFilter:"Estado de sensibilidad registrado",reviewQueueLoad:"Cargar cola de revisión",
  reviewQueueHint:"Últimas evidencias históricas cargadas del inventario vigente, no verificación en vivo. Los archivos con lectura o IA denegada se cuentan sin mostrar sus nombres. S2 registra un estado indeterminado; la etiqueta no documenta qué contenido se valoró. Sin observación o etiqueta no indicada significa desconocido, no autorizado. Esta consulta no lee el contenido de los archivos.",
  review_queue_all:"Todos los archivos visibles",review_queue_read_or_ai_denied:"Lectura o IA denegada",review_queue_not_observed:"Sin observación",review_queue_extraction_candidate:"Candidatos sin evidencia ni rechazo previo",reviewQueueReady:"Nuevos candidatos",reviewQueueBlocked:"Bloqueados por metadatos",reviewQueuePreviouslyRejected:"Rechazados anteriormente",reviewQueuePriorRejectedHint:"Rechazado antes en este inventario; revisa el lote guardado antes de reintentar. ",reviewQueueSelectCandidates:"Seleccionar candidatos mostrados",reviewQueueSelectHint:"Usa el filtro de candidatos y una selección vacía. Selecciona solo las filas mostradas, hasta 96 elementos y 32 MiB; acota la carpeta o selecciona manualmente si es necesario. Se mantiene la previsualización y aprobación exacta.",review_queue_awaiting_review:"Sin estado registrado",review_queue_S2:"S2 - Indeterminado (registrado)",review_queue_S3:"S3 - Confidencial (registrado)",review_queue_S4:"S4 - Restringido (registrado)",
  reviewTagSummary:"Hallazgos positivos por etiqueta",reviewTagReviewed:"Documentos con estado de sensibilidad registrado",reviewTagDocuments:"Documentos con etiquetas positivas",reviewTagSummaryHint:"Recuentos de archivos permitidos examinados en la carpeta elegida, antes de los filtros y del límite de resultados. Un documento puede tener varias etiquetas. Cero significa que no hay hallazgos registrados, no ausencia de riesgo.",
  reviewQueueTag:"Etiqueta de revisión positiva",reviewQueueTagState:"Observación de etiqueta",reviewQueueAnyTag:"Sin filtro de etiqueta",reviewQueueAnyTagState:"Cualquier observación positiva",
  reviewQueueFolder:"Carpeta",reviewQueueFolderHint:"Usa una ruta de carpeta relativa registrada, o . para todo el origen. Los límites y recuentos se aplican a la carpeta elegida y sus descendientes.",
  reviewQueuePath:"Documento",review_queue_partial_observation:"Observaciones de extracción parcial",reviewCoverageSummary:"Cobertura de extracción por formato",reviewCoverageHint:"Recuentos de archivos permitidos examinados antes de los filtros y límites de resultados. Completado significa que terminó el extractor acotado, no que se hayan descartado sensibilidad o dependencias.",reviewCoverageGapsHint:"Recuentos de observaciones parciales que declaran cada límite; pueden solaparse. La ausencia de límites registrados no demuestra cobertura completa.",reviewCoverageUnknown:"Observaciones parciales sin detalles de cobertura reconocidos",reviewQueueCoverage:"Observación",reviewQueueShown:"Coincidencias mostradas",reviewQueueResultLimit:"Límite de resultados alcanzado; acota el filtro",reviewQueueUnknown:"Desconocido"
});
Object.assign(words.en,{
  coverageContent:"content",inventoryLoading:"Loading recorded inventory…",
  inventorySearchScope:"Search matches names and relative paths in the selected source, not document contents."
});
Object.assign(words.es,{
  coverageContent:"contenido",inventoryLoading:"Cargando inventario registrado…",
  inventorySearchScope:"La búsqueda compara nombres y rutas relativas del origen seleccionado, no el contenido de los documentos."
});

Object.assign(words.en,{
  askEvidenceItem:"Inventory item ID",askEvidenceId:"Evidence ID",askEvidenceDigest:"Evidence revision digest",
  askEvidenceObservation:"Observation status",askEvidenceReviewId:"Review revision ID",askEvidenceReview:"Recorded review",
  askEvidenceGaps:"Recorded coverage gaps",askEvidenceHint:"Historical evidence only; not live access, complete coverage or clearance. Unknown or absent observations are not negative findings. Use explain evidence: RELATIVE/PATH (exact path)."
});
Object.assign(words.es,{
  askEvidenceItem:"ID de inventario",askEvidenceId:"ID de evidencia",askEvidenceDigest:"Huella de revisión de evidencia",
  askEvidenceObservation:"Estado de observación",askEvidenceReviewId:"ID de revisión",askEvidenceReview:"Revisión registrada",
  askEvidenceGaps:"Limitaciones de cobertura registradas",askEvidenceHint:"Solo evidencia histórica; no acredita acceso actual, cobertura completa ni autorización. La ausencia de observación no es un resultado negativo. Usa explicar evidencia: RUTA/RELATIVA (ruta exacta)."
});

Object.assign(words.en,{
  planQualityTitle:"Historical reference review priorities",
  planQualityHint:"Each selected operation is counted once: observed relation change first, then unresolved outgoing references, then incomplete observation, otherwise no change observed in limited evidence. Even the last group remains blocked; this is not dependency clearance or an execution schedule.",
  planQuality_changed:"Observed reference relation change",planQuality_unresolved:"Unresolved outgoing reference (no observed change)",
  planQuality_incomplete:"Incomplete or unavailable observation",planQuality_limited_no_change:"No change observed in limited evidence"
});
Object.assign(words.es,{
  planQualityTitle:"Prioridades de revisión de referencias históricas",
  planQualityHint:"Cada operación seleccionada cuenta una vez: primero cambios de relación observados, luego referencias salientes sin resolver, después observación incompleta y, por último, ningún cambio observado en evidencia limitada. Todas siguen bloqueadas; no acredita dependencias completas ni es un orden de ejecución.",
  planQuality_changed:"Cambio de relación de referencia observado",planQuality_unresolved:"Referencia saliente sin resolver (sin cambio observado)",
  planQuality_incomplete:"Observación incompleta o no disponible",planQuality_limited_no_change:"Ningún cambio observado en evidencia limitada"
});
