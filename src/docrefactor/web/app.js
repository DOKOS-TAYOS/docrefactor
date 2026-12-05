"use strict";
const $ = id => document.getElementById(id);
const words = {
  en:{preview:"Local audit preview",language:"Language",login:"Workspace access",tokenhelp:"Enter the access token set when starting the local server.",token:"Access token",enter:"Sign in",safe:"Read-only source · no cloud · no deletion",logout:"Sign out",overview:"Inventory overview",scan:"Run scan",duplicates:"Check sibling equality",explore:"Explore",source:"Source",up:"Up",search:"Search",clear:"Clear",name:"Name",kind:"Type",size:"Bytes",more:"Load more",equality:"Sibling equality evidence",warning:"Equality is not permission to remove anything. ACL and dependencies are not evaluated.",footer:"Development preview. Use only a trusted static copy, never production documents.",files:"Files",folders:"Directories",bytes:"Logical bytes",status:"Coverage",completed:"Complete metadata",partial:"Partial",noScan:"Run a scan to start.",busy:"Analysis running…",confirm:"Read file bytes locally from this trusted static copy? No deletion or cloud transfer is possible.",noGroups:"No equality groups reported.",directory:"Directory",file:"File",link:"Link",unsupported:"Unsupported",unknown:"Not evaluated",restrictions:"Scan restrictions",issues:"Coverage issues",empty:"No items in this view",duplicatePartial:"Partial equality coverage",jobTitle:"Scan checkpoint",pause:"Pause after checkpoint",resume:"Resume scan",cancel:"Cancel scan",lastFinished:"The inventory below is the last finalized scan.",discovered:"Discovered",attempted:"Attempted",pending:"Pending",checkpoints:"Checkpoints",active:"Ready to resume",running:"Scanning",finished:"Finished",cancelled:"Cancelled",cancelConfirm:"Cancel this unfinished scan? Its partial observations will remain unpublished."},
  es:{preview:"Auditoría local preliminar",language:"Idioma",login:"Acceso al espacio",tokenhelp:"Introduce el token de acceso configurado al iniciar el servidor local.",token:"Token de acceso",enter:"Entrar",safe:"Origen de solo lectura · sin nube · sin borrado",logout:"Cerrar sesión",overview:"Resumen del inventario",scan:"Escanear",duplicates:"Comprobar igualdad entre hermanos",explore:"Explorar",source:"Origen",up:"Subir",search:"Buscar",clear:"Limpiar",name:"Nombre",kind:"Tipo",size:"Bytes",more:"Cargar más",equality:"Evidencia de igualdad entre hermanos",warning:"La igualdad no autoriza eliminar archivos. ACL y dependencias no evaluadas.",footer:"Versión preliminar. Utiliza solo una copia estática de confianza, nunca documentos de producción.",files:"Archivos",folders:"Directorios",bytes:"Bytes lógicos",status:"Cobertura",completed:"Metadatos completos",partial:"Parcial",noScan:"Ejecuta un escaneo para empezar.",busy:"Análisis en curso…",confirm:"¿Leer bytes localmente de esta copia estática de confianza? No es posible eliminar ni transferir a la nube.",noGroups:"No se han encontrado grupos de igualdad.",directory:"Directorio",file:"Archivo",link:"Enlace",unsupported:"No compatible",unknown:"No evaluado",restrictions:"Restricciones de escaneo",issues:"Incidencias de cobertura",empty:"No hay elementos en esta vista",duplicatePartial:"Cobertura de igualdad parcial",jobTitle:"Punto de control del escaneo",pause:"Pausar tras el punto de control",resume:"Reanudar escaneo",cancel:"Cancelar escaneo",lastFinished:"El inventario inferior corresponde al último escaneo finalizado.",discovered:"Descubiertos",attempted:"Procesados",pending:"Pendientes",checkpoints:"Puntos de control",active:"Listo para reanudar",running:"Escaneando",finished:"Finalizado",cancelled:"Cancelado",cancelConfirm:"¿Cancelar este escaneo sin finalizar? Sus observaciones parciales no se publicarán."}
};
let lang = "en", csrf = "", parent = ".", term = "", after = null, scanId = null, lastReport = null;
let sessionEpoch = 0, viewEpoch = 0, scopeEpoch = 0;
let policyData=null, proposal=null, previewEpoch=0, compareEpoch=0, compareAfter=null, compareData=null;
let job = null, operation = null, driveRequested = false;
let permissionData=null, permissionEpoch=0, extractionData=null, extractionEpoch=0;
let savedContext=null,savedData=null,savedEpoch=0,dependencyContext=null,dependencyData=null,dependencyEpoch=0;
let versionContext=null,versionData=null,versionEpoch=0,versionComparison=null;
let organizationData=null,organizationEdit=null,organizationHistory=null,organizationEpoch=0,answerData=null;
let formatCapabilities=null,reviewCapabilities=null,reviewEditing=false,reviewHistoryData=null;
Object.assign(words.en,{
  historyTitle:"Inventory history",historyHint:"Compare completed scans of the same scope. Missing paths do not prove physical deletion.",baseScan:"Base scan",targetScan:"Target scan",compare:"Compare",change:"Change",beforeBytes:"Before (bytes)",afterBytes:"After (bytes)",added:"Added",missing:"Missing",metadata_changed:"Metadata changed",noComparison:"No observed metadata changes",policiesTitle:"Operation restrictions",policiesHint:"Deny-only rules. Scan denials hide metadata and block reads; read denials retain metadata. Other operations remain unavailable.",operation:"Operation",ruleKind:"Match",pattern:"Pattern",newRule:"Add denial",op_scan:"Scan",op_read:"Read",op_ai:"AI (unavailable)",op_cloud:"Cloud (unavailable)",op_export:"Export (unavailable)",op_move:"Move (unavailable)",op_rename:"Rename (unavailable)",op_modify:"Modify (unavailable)",op_delete:"Delete (unavailable)",rule_exact:"Exact path",rule_subtree:"Subtree",rule_extension:"Extension",rule_substring:"Name substring",rule_glob:"Glob",allRoots:"All sources",previewRule:"Preview impact",previewHint:"Matches are based on observed metadata, not all possible documents. At most 20 examples are shown.",approvalDigest:"Approval digest",approvalHint:"Approval adds a persistent denial and invalidates the previous inventory. Removal is not available in this preview.",approveRule:"Approve denial",approvalConfirm:"Persist this exact denial? This invalidates the current inventory and requires a new scan.",approvedRescan:"Denial approved. Run a new scan to see the current scope.",managedRevision:"Managed revision",noRules:"No configured denials",examined:"Examined",other:"Other",legacy:"Legacy scan rule"
});
Object.assign(words.es,{
  historyTitle:"Historial de inventarios",historyHint:"Compara escaneos completos del mismo ámbito. Las rutas ausentes no demuestran eliminación física.",baseScan:"Escaneo base",targetScan:"Escaneo objetivo",compare:"Comparar",change:"Cambio",beforeBytes:"Antes (bytes)",afterBytes:"Después (bytes)",added:"Nuevos",missing:"Ausentes",metadata_changed:"Metadatos modificados",noComparison:"No hay cambios de metadatos observados",policiesTitle:"Restricciones por operación",policiesHint:"Reglas de denegación. Las de escaneo ocultan metadatos y bloquean la lectura; las de lectura conservan los metadatos. Las demás operaciones no están disponibles.",operation:"Operación",ruleKind:"Coincidencia",pattern:"Patrón",newRule:"Añadir restricción",op_scan:"Escaneo",op_read:"Lectura",op_ai:"IA (no disponible)",op_cloud:"Nube (no disponible)",op_export:"Exportación (no disponible)",op_move:"Mover (no disponible)",op_rename:"Renombrar (no disponible)",op_modify:"Modificar (no disponible)",op_delete:"Eliminar (no disponible)",rule_exact:"Ruta exacta",rule_subtree:"Subárbol",rule_extension:"Extensión",rule_substring:"Texto en nombre",rule_glob:"Glob",allRoots:"Todos los orígenes",previewRule:"Previsualizar impacto",previewHint:"Las coincidencias se basan en metadatos observados, no en todos los documentos posibles. Se muestran hasta 20 ejemplos.",approvalDigest:"Huella de aprobación",approvalHint:"La aprobación añade una restricción persistente e invalida el inventario anterior. No se permite eliminar reglas en esta versión.",approveRule:"Aprobar restricción",approvalConfirm:"¿Guardar esta restricción exacta? Invalida el inventario actual y exige un nuevo escaneo.",approvedRescan:"Restricción aprobada. Ejecuta un nuevo escaneo para consultar el ámbito vigente.",managedRevision:"Revisión gestionada",noRules:"No hay restricciones configuradas",examined:"Examinados",other:"Otros",legacy:"Regla de escaneo anterior"
});
Object.assign(words.en,{
  inspectPermissions:"Inspect permissions",analysisAction:"Analysis",permissionsTitle:"Native permission observations",permissionsHint:"Current native metadata only. Effective access, share permissions and SACL are not evaluated. This is not authorization.",closeEvidence:"Close",nextEvidencePage:"Next page",permissionsConfirm:"Inspect native permission metadata for this inventory page? Owner and group identifiers may be sensitive.",extractionTitle:"Local text analysis",extractionHint:"Heuristic signals and limited references only. Sensitivity remains unclassified. No egress or removal is authorized.",analyzeText:"Analyze text",extractConfirm:"Read and analyze this selected text file locally? No content is sent or persisted.",referencesTitle:"Reference observations",line:"Line",targetItem:"Target item ID",characters:"Characters",lines:"Lines",email_pattern:"Email patterns",credential_assignment:"Credential assignments",private_key_marker:"Private key markers",observed_target:"Observed target",not_observed:"Not observed",outside_scope:"Outside scope",absolute_or_external_unresolved:"Absolute/external unresolved",anchor_unverified:"Anchor unverified",unsupported_reference_syntax:"Unsupported syntax",restricted_or_unsupported:"Restricted or unsupported",noReferences:"No inline references reported",unclassified:"Unclassified",referenceCoverage:"Reference coverage",truncated:"Truncated",observed:"Observed",not_present:"Not present",not_applicable:"Not applicable",unavailable:"Unavailable",evidencePage:"Current page"
});
Object.assign(words.es,{
  inspectPermissions:"Inspeccionar permisos",analysisAction:"Análisis",permissionsTitle:"Observaciones de permisos nativos",permissionsHint:"Solo metadatos nativos actuales. No se evalúan acceso efectivo, permisos del recurso compartido ni SACL. Esto no es una autorización.",closeEvidence:"Cerrar",nextEvidencePage:"Página siguiente",permissionsConfirm:"¿Inspeccionar los permisos nativos de esta página del inventario? Los identificadores de propietario y grupo pueden ser sensibles.",extractionTitle:"Análisis local de texto",extractionHint:"Solo señales heurísticas y referencias limitadas. La sensibilidad permanece sin clasificar. No se autoriza transferencia ni eliminación.",analyzeText:"Analizar texto",extractConfirm:"¿Leer y analizar localmente este archivo de texto seleccionado? El contenido no se envía ni se almacena.",referencesTitle:"Observaciones de referencias",line:"Línea",targetItem:"ID del elemento destino",characters:"Caracteres",lines:"Líneas",email_pattern:"Patrones de correo",credential_assignment:"Asignaciones de credenciales",private_key_marker:"Marcadores de clave privada",observed_target:"Destino observado",not_observed:"No observado",outside_scope:"Fuera del ámbito",absolute_or_external_unresolved:"Absoluta/externa sin resolver",anchor_unverified:"Ancla sin verificar",unsupported_reference_syntax:"Sintaxis no compatible",restricted_or_unsupported:"Restringido o no compatible",noReferences:"No se han detectado referencias en línea",unclassified:"Sin clasificar",referenceCoverage:"Cobertura de referencias",truncated:"Truncado",observed:"Observado",not_present:"No presente",not_applicable:"No aplicable",unavailable:"No disponible",evidencePage:"Página actual"
});
Object.assign(words.en,{
  savedEvidenceTitle:"Saved document evidence",savedEvidenceHint:"Historical observations, not live verification. Recording reads the file again and stores derived evidence locally, not document text.",savedEvidence:"Saved evidence",recordEvidence:"Record new observation",recordConfirm:"Read this selected document again and persist its derived evidence locally? The new observation supersedes the previous review.",noEvidence:"No observation saved for this scan",observedAt:"Observed at",evidenceDigest:"Evidence digest",reviewLabel:"Human review",reviewEvidence:"Review exact evidence",reviewHint:"S0/S1 are unavailable with limited coverage. A review is bound to the exact observation and verifies the content again. No egress or removal is authorized.",label_S2:"S2 - Indeterminate",label_S3:"S3 - Confidential",label_S4:"S4 - Restricted",reviewConfirm:"Re-read the document and record this sensitivity label against the exact saved observation?",reviewedAt:"Reviewed at",notReviewed:"Awaiting human review",dependenciesTitle:"Observed dependencies",dependenciesAction:"Dependencies",dependenciesHint:"Partial historical observations only. An empty result does not prove that dependencies are absent.",direction:"Direction",incoming:"Incoming",outgoing:"Outgoing",sourceItem:"Source item ID",noEdges:"No observed edges in this page; coverage remains incomplete"
});
Object.assign(words.es,{
  savedEvidenceTitle:"Evidencias documentales guardadas",savedEvidenceHint:"Observaciones históricas, no verificaciones en vivo. Registrar vuelve a leer el archivo y guarda evidencias derivadas localmente, no el texto.",savedEvidence:"Evidencia guardada",recordEvidence:"Registrar observación",recordConfirm:"¿Volver a leer el documento seleccionado y guardar sus evidencias derivadas localmente? La nueva observación sustituye la revisión anterior.",noEvidence:"No hay observaciones guardadas para este escaneo",observedAt:"Observado el",evidenceDigest:"Huella de evidencia",reviewLabel:"Revisión humana",reviewEvidence:"Revisar evidencia exacta",reviewHint:"S0/S1 no están disponibles con cobertura limitada. La revisión se vincula a la observación exacta y verifica de nuevo el contenido. No autoriza transferencia ni eliminación.",label_S2:"S2 - Indeterminado",label_S3:"S3 - Confidencial",label_S4:"S4 - Restringido",reviewConfirm:"¿Volver a leer el documento y registrar esta etiqueta de sensibilidad sobre la observación exacta?",reviewedAt:"Revisado el",notReviewed:"Pendiente de revisión humana",dependenciesTitle:"Dependencias observadas",dependenciesAction:"Dependencias",dependenciesHint:"Solo observaciones históricas parciales. Un resultado vacío no demuestra la ausencia de dependencias.",direction:"Dirección",incoming:"Entrantes",outgoing:"Salientes",sourceItem:"ID del origen",noEdges:"No se observan aristas en esta página; la cobertura sigue incompleta"
});
Object.assign(words.en,{
  versionsTitle:"Candidate version family",versionsAction:"Versions",versionsHint:"Filename hints only, not verified lineage or content. Choose the current version explicitly, even if older. No source changes or archive authorization.",observedModified:"Observed modification time",chooseCurrent:"Choose current version",designateCurrent:"Designate current",versionReviewHint:"The local operator records a metadata-only decision. Owner identity and content are not verified; no other member is retired.",noFamily:"No filename-based family observed",familyMembers:"Candidate members",noDesignation:"No current version designated",currentDesignation:"Designated current",chooseMember:"Select a member",versionConfirm:"Record this exact metadata-only current-version choice? No source file will change and no member will be retired."
});
Object.assign(words.es,{
  versionsTitle:"Familia candidata de versiones",versionsAction:"Versiones",versionsHint:"Solo indicios del nombre, sin verificar linaje ni contenido. Elige explícitamente la versión vigente, aunque sea anterior. No se modifican archivos ni se autoriza el archivado.",observedModified:"Fecha de modificación observada",chooseCurrent:"Elegir versión vigente",designateCurrent:"Designar vigente",versionReviewHint:"El operador local registra una decisión basada en metadatos. No se verifica la identidad del propietario ni el contenido; no se retira ningún otro miembro.",noFamily:"No se observa una familia por nombre",familyMembers:"Miembros candidatos",noDesignation:"No se ha designado versión vigente",currentDesignation:"Versión vigente designada",chooseMember:"Selecciona un miembro",versionConfirm:"¿Registrar esta elección exacta de versión vigente basada en metadatos? No se modificará ningún archivo ni se retirará ningún miembro."
});
Object.assign(words.en,{
  localDocumentAnalysis:"Local document analysis",analyzeDocument:"Analyze document",documentConfirm:"Read and analyze this selected document locally? Extraction may be incomplete. No raw content is sent or persisted.",availableFormats:"Available analysis formats",pdf_platform_unsupported:"PDF requires Linux in this preview",pdf_extra_required:"PDF optional extra not installed",pdf_adapter_version_mismatch:"PDF adapter version mismatch",partial_office_xml:"Partial Office XML coverage",partial_pdf_text:"Partial PDF text coverage",units_seen:"Parts/pages examined",units_with_text:"Parts/pages with text",external_relationships:"External relationships (not resolved)",omitted_parts:"Other parts not inspected",not_evaluated:"Not evaluated",coverageGaps:"Coverage gaps",ocr_images:"OCR and images",annotations_forms:"Annotations and forms",attachments:"Attachments",actions_links:"Actions and links",hidden_layers_metadata:"Hidden layers and metadata",images_ocr:"Images and OCR",unselected_parts:"Unselected package parts",relationships_unresolved:"Unresolved relationships",format_semantics_hidden_content:"Format semantics and hidden content",noReferenceCoverage:"Reference discovery unavailable for this format",partialFormatWarning:"Partial extraction does not establish sensitivity clearance or dependency absence."
});
Object.assign(words.es,{
  localDocumentAnalysis:"Análisis documental local",analyzeDocument:"Analizar documento",documentConfirm:"¿Leer y analizar localmente este documento? La extracción puede ser incompleta. No se envía ni almacena el contenido bruto.",availableFormats:"Formatos de análisis disponibles",pdf_platform_unsupported:"PDF requiere Linux en esta versión",pdf_extra_required:"Extra PDF opcional no instalado",pdf_adapter_version_mismatch:"Versión incorrecta del adaptador PDF",partial_office_xml:"Cobertura parcial de XML de Office",partial_pdf_text:"Cobertura textual parcial de PDF",units_seen:"Partes/páginas examinadas",units_with_text:"Partes/páginas con texto",external_relationships:"Relaciones externas (sin resolver)",omitted_parts:"Otras partes no inspeccionadas",not_evaluated:"No evaluado",coverageGaps:"Límites de cobertura",ocr_images:"OCR e imágenes",annotations_forms:"Anotaciones y formularios",attachments:"Adjuntos",actions_links:"Acciones y enlaces",hidden_layers_metadata:"Capas ocultas y metadatos",images_ocr:"Imágenes y OCR",unselected_parts:"Partes del paquete no seleccionadas",relationships_unresolved:"Relaciones no resueltas",format_semantics_hidden_content:"Semántica del formato y contenido oculto",noReferenceCoverage:"Descubrimiento de referencias no disponible para este formato",partialFormatWarning:"La extracción parcial no demuestra ausencia de sensibilidad ni de dependencias."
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
  organizationTitle:"Organization context",loadContext:"Load context",contextHint:"Local operator declarations for the selected source. Facts are not independently verified; policy notes never change effective policies.",contextKey:"Entry key",contextCategory:"Category",context_fact:"Declared fact",context_preference:"Preference",context_policy_note:"Policy note",context_hypothesis:"Hypothesis",contextStatement:"Statement",contextProvenance:"Provenance",saveContext:"Record revision",newContext:"New entry",withdrawContext:"Withdraw entry",contextHistory:"Revision history",contextEdit:"Edit entry",contextConfirm:"Record this local context revision? This cannot change effective policies or authorize operations.",contextWithdrawConfirm:"Withdraw this entry from current context? Historical revisions remain stored.",contextEmpty:"No active context entries",contextWithdrawn:"Withdrawn",contextScope:"Scope",askTitle:"Model-free query console",askHint:"Use supported commands: summary, extensions, largest files, folders, naming patterns, search: TERM, context. No model or document content read. Results are historical, scoped metadata, not live access verification.",askQuestion:"Question",askSubmit:"Ask",askSummary:"Summary",askExtensions:"Extensions",askLargest:"Largest files",askContext:"Context",askHistorical:"Historical permitted metadata",askContextOnly:"Operator-declared context",askExamined:"Rows examined",askOmitted:"Rows omitted",askTruncated:"Result or row limit reached",askNoResults:"No matching permitted observations",askExtension:"Extension",askCount:"Count",askModelCalls:"Model calls"
});
Object.assign(words.es,{
  organizationTitle:"Contexto empresarial",loadContext:"Cargar contexto",contextHint:"Declaraciones del operador local para el origen seleccionado. Los hechos no están verificados independientemente; las notas de política no cambian las políticas efectivas.",contextKey:"Clave de entrada",contextCategory:"Categoría",context_fact:"Hecho declarado",context_preference:"Preferencia",context_policy_note:"Nota de política",context_hypothesis:"Hipótesis",contextStatement:"Declaración",contextProvenance:"Procedencia",saveContext:"Registrar revisión",newContext:"Nueva entrada",withdrawContext:"Retirar entrada",contextHistory:"Historial de revisiones",contextEdit:"Editar entrada",contextConfirm:"¿Registrar esta revisión del contexto local? No modifica las políticas efectivas ni autoriza operaciones.",contextWithdrawConfirm:"¿Retirar esta entrada del contexto vigente? Las revisiones históricas se conservan.",contextEmpty:"No hay entradas vigentes",contextWithdrawn:"Retirada",contextScope:"Ámbito",askTitle:"Consola de consultas sin modelos",askHint:"Comandos admitidos: resumen, extensiones, archivos más grandes, carpetas, patrones de nombres, buscar: TÉRMINO, contexto. Sin modelos ni lectura del contenido. Resultados de metadatos históricos permitidos, no verificación de acceso en vivo.",askQuestion:"Pregunta",askSubmit:"Consultar",askSummary:"Resumen",askExtensions:"Extensiones",askLargest:"Archivos más grandes",askContext:"Contexto",askHistorical:"Metadatos históricos permitidos",askContextOnly:"Contexto declarado por el operador",askExamined:"Filas examinadas",askOmitted:"Filas omitidas",askTruncated:"Límite de resultados o filas alcanzado",askNoResults:"No hay observaciones permitidas coincidentes",askExtension:"Extensión",askCount:"Cantidad",askModelCalls:"Llamadas a modelos"
});
Object.assign(words.en,{
  interviewTopic:"Guided interview topic",interviewChoose:"Choose a topic",topic_business:"Business",topic_departments:"Departments and units",topic_projects:"Projects",topic_historical_conventions:"Historical conventions",topic_desired_structure:"Desired structure",topic_constraints:"Constraints",topic_goals:"Goals",prompt_business:"What does the organization do, and what business activities does this source support?",prompt_departments:"Which departments or units use this source, and what is their declared responsibility?",prompt_projects:"Which projects or workstreams are represented here?",prompt_historical_conventions:"What might explain existing naming or folder conventions? Keep unverified explanations as hypotheses.",prompt_desired_structure:"What structure or naming convention would you prefer?",prompt_constraints:"What constraints should be considered? This note does not create an effective rule.",prompt_goals:"Which outcomes and priorities matter for the audit?",askFolders:"Folders",askPatterns:"Naming patterns",askFolder:"Top-level folder",askPattern:"Observed pattern",pattern_files_observed:"Files observed",pattern_explicit_version_marker:"Explicit version suffix",pattern_no_extension:"No extension",pattern_whitespace:"Whitespace in name",pattern_underscore:"Underscore in name",pattern_hyphen:"Hyphen in name",pattern_leading_dot:"Leading dot",patternOverlap:"Patterns may overlap; these counts do not infer a taxonomy."
});
Object.assign(words.es,{
  interviewTopic:"Tema de entrevista guiada",interviewChoose:"Elige un tema",topic_business:"Actividad empresarial",topic_departments:"Departamentos y unidades",topic_projects:"Proyectos",topic_historical_conventions:"Convenciones históricas",topic_desired_structure:"Estructura deseada",topic_constraints:"Restricciones",topic_goals:"Objetivos",prompt_business:"¿A qué se dedica la organización y qué actividades respalda este origen?",prompt_departments:"¿Qué departamentos o unidades usan este origen y cuál es su responsabilidad declarada?",prompt_projects:"¿Qué proyectos o líneas de trabajo están representados?",prompt_historical_conventions:"¿Qué podría explicar las convenciones de nombres o carpetas existentes? Conserva las explicaciones no verificadas como hipótesis.",prompt_desired_structure:"¿Qué estructura o convención de nombres prefieres?",prompt_constraints:"¿Qué restricciones conviene tener en cuenta? Esta nota no crea una regla efectiva.",prompt_goals:"¿Qué resultados y prioridades importan en la auditoría?",askFolders:"Carpetas",askPatterns:"Patrones de nombres",askFolder:"Carpeta de primer nivel",askPattern:"Patrón observado",pattern_files_observed:"Archivos observados",pattern_explicit_version_marker:"Sufijo explícito de versión",pattern_no_extension:"Sin extensión",pattern_whitespace:"Espacios en nombre",pattern_underscore:"Guion bajo en nombre",pattern_hyphen:"Guion en nombre",pattern_leading_dot:"Punto inicial",patternOverlap:"Los patrones pueden solaparse; estos recuentos no infieren una taxonomía."
});
const t = key => words[lang][key] || key;
const msg = value => { $("message").textContent = value; };
const make = (tag, text, cls) => {const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node;};
function translate(){document.documentElement.lang=lang;document.querySelectorAll("[data-t]").forEach(node=>{node.textContent=t(node.dataset.t);});$("term").placeholder=t("search");$("term").setAttribute("aria-label",t("search"));if(lastReport)renderReport(lastReport);renderJob();renderPolicies();renderProposal();renderComparisonSummary();renderPermissions();renderExtraction();renderSaved();renderDependencies();renderVersions();renderFormatCapabilities();renderOrganization();renderAnswer();const all=$("policy-root").querySelector("option[value=\"\"]");if(all)all.textContent=t("allRoots");}
async function api(path, body) {
  const epoch=sessionEpoch, scope=scopeEpoch;
  const options = {credentials:"same-origin",cache:"no-store"};
  if(body!==undefined){options.method="POST";options.headers={"Content-Type":"application/json","X-CSRF-Token":csrf};options.body=JSON.stringify(body);}
  const response=await fetch(path,options);
  const data=await response.json();
  if(epoch!==sessionEpoch)throw new Error("session_changed");
  if(scope!==scopeEpoch)throw new Error("scope_changed");
  if(!response.ok){if(response.status===401 && path!=="/api/session"){showLogin();}throw new Error(data.error||data.detail||"request_failed");}
  return data;
}
function showLogin(){
  sessionEpoch++;scopeEpoch++;viewEpoch++;csrf="";lastReport=null;scanId=null;parent=".";term="";after=null;
  job=null;operation=null;driveRequested=false;renderJob();
  $("workspace").hidden=true;$("login").hidden=false;$("token").value="";$("term").value="";
  for(const id of ["root","policy-root","compare-root","compare-base","compare-target","metrics","entries","duplicate-results","policy-rules"])$(id).replaceChildren();
  formatCapabilities=null;reviewCapabilities=null;renderFormatCapabilities();policyData=null;$("policy-revision").textContent="";$("policy-pattern").value="";clearProposal();clearComparison();clearEvidence();
  renderEfficiency(null);$("coverage").textContent="";$("issues").textContent="";$("path").textContent=".";
  $("duplicate-panel").hidden=true;$("more").hidden=true;msg("");
}
function showWorkspace(){ $("workspace").hidden=false;$("login").hidden=true;}
function metric(label,value){const node=make("div","","metric");node.append(make("span",t(label)),make("strong",String(value)));return node;}
function renderEfficiency(data){const node=$("metadata-efficiency");node.hidden=!data?.metadata_efficiency;node.textContent=data?.metadata_efficiency?t("efficiencyHint")+": "+Object.entries(data.metadata_efficiency).map(([k,v])=>t(k)+": "+v.toLocaleString(lang)).join(" · "):"";}
function renderReport(data){renderEfficiency(data);lastReport=data;$("metrics").replaceChildren(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_file_bytes.toLocaleString(lang)),metric("status",t(data.status)));$("coverage").textContent="ACL: "+t("unknown")+" · "+t("unknown")+" (content)";$("issues").textContent=t("issues")+": "+(Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")||"0");}
async function refresh(){
  const epoch=sessionEpoch, scope=scopeEpoch;
  try{
    const data=await api("/api/report");renderReport(data);scanId=data.scan_id;await loadPage(true);
  }catch(error){
    if(epoch!==sessionEpoch||scope!==scopeEpoch)return;
    lastReport=null;scanId=null;viewEpoch++;$("more").hidden=true;clearEvidence();
    renderEfficiency(null);$("metrics").replaceChildren(make("p",t("noScan")));$("entries").replaceChildren();
    $("coverage").textContent="";$("issues").textContent="";msg(error.message);
  }
}
async function setup(){
  const epoch=sessionEpoch;
  operation="setup";renderJob();
  try{
    const data=await api("/api/config");
    formatCapabilities=data.extraction;reviewCapabilities=data.sensitivity_review;renderFormatCapabilities();
    for(const id of ["root","policy-root","compare-root"]){$(""+id).replaceChildren(...data.roots.map(r=>{const option=make("option",String(r.index+1)+": "+r.name);option.value=r.index;return option;}));}
    const all=make("option",t("allRoots"));all.value="";$("policy-root").prepend(all);$("policy-root").value="";
    await refresh();
    await refreshPolicies();await refreshHistory();
    try{await refreshJobs();}catch(error){if(epoch===sessionEpoch)msg(error.message);}
    if(epoch===sessionEpoch)showWorkspace();
  }finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function clearResults(){parent=".";term="";after=null;$("term").value="";$("duplicate-panel").hidden=true;$("duplicate-results").replaceChildren();clearEvidence();}
async function loadPage(reset){
  const view=++viewEpoch;
  if(reset){after=null;$("entries").replaceChildren();}
  $("more").hidden=true;
  const params=new URLSearchParams({root:$("root").value,limit:"100",after:after||""});
  if(scanId)params.set("scan_id",scanId);
  if(term)params.set("term",term);else params.set("parent",parent);
  const data=await api((term?"/api/search":"/api/tree")+"?"+params.toString());
  if(view!==viewEpoch)return;
  scanId=data.scan_id;after=data.next_after;
  $("path").textContent=term?t("search")+": "+term:parent;
  $("up").disabled=Boolean(term)||parent===".";
  $("more").hidden=!after;
  for(const item of data.items){
    const tr=document.createElement("tr"), name=document.createElement("td");
    if(item.kind==="directory"){const button=make("button",item.relative_path);button.type="button";button.addEventListener("click",()=>{parent=item.relative_path;term="";$("term").value="";run(()=>loadPage(true));});name.append(button);}
    else name.textContent=item.relative_path;
    const action=document.createElement("td");
    if(item.kind==="file"&&supportedExtension(item.relative_path)){
      const button=make("button",t(/\.(txt|md|markdown)$/i.test(item.relative_path)?"analyzeText":"analyzeDocument"));button.type="button";button.className="extract-action";
      button.disabled=operation!==null||job?.state==="active";
      button.addEventListener("click",()=>run(()=>extractItem(item,data.scan_id,Number(data.root_index))));
      action.append(button);
      const saved=make("button",t("savedEvidence"));saved.type="button";saved.className="extract-action secondary";
      saved.disabled=operation!==null||job?.state==="active";
      saved.addEventListener("click",()=>run(()=>openSaved(item,data.scan_id,Number(data.root_index))));
      action.append(saved);
    }
    if(item.kind==="file"||item.kind==="directory"){
      const deps=make("button",t("dependenciesAction"));deps.type="button";deps.className="extract-action secondary";
      deps.disabled=operation!==null||job?.state==="active";
      deps.addEventListener("click",()=>run(()=>openDependencies(item,data.scan_id,Number(data.root_index))));
      action.append(deps);
    }
    if(item.kind==="file"){
      const versions=make("button",t("versionsAction"));versions.type="button";versions.className="extract-action secondary";
      versions.disabled=operation!==null||job?.state==="active";
      versions.addEventListener("click",()=>run(()=>openVersions(item,data.scan_id,Number(data.root_index))));
      action.append(versions);
    }
    tr.append(name,make("td",t(item.kind)),make("td",item.size===null?"—":item.size.toLocaleString(lang)),action);$("entries").append(tr);
  }
  if(reset&&!data.items.length){const tr=document.createElement("tr"),td=make("td",t("empty"));td.colSpan=4;tr.append(td);$("entries").append(tr);}
}
function renderDuplicates(data){$("duplicate-panel").hidden=false;const output=$("duplicate-results");output.replaceChildren();if(data.status==="partial")output.append(make("p",t("duplicatePartial")+": "+Object.entries(data.issues).map(([k,v])=>k+": "+v).join(" · ")));if(!data.groups.length)output.append(make("p",t("noGroups")));for(const group of data.groups){const box=make("div","","group");box.append(make("strong",group.parent+" · "+group.size+" "+t("size")));for(const item of group.items)box.append(make("p",item.path));output.append(box);}}
async function run(task){
  const epoch=sessionEpoch;
  try{msg("");await task();}catch(error){if(epoch===sessionEpoch)msg(error.message);}
}
function renderJob(){
  const active=job?.state==="active", busy=operation!==null;
  $("job-panel").hidden=!job;
  $("scan").disabled=busy||active;
  $("context-load").disabled=busy||active;
  $("context-save").disabled=busy||active||!organizationData;
  $("interview-topic").disabled=busy||active||!organizationData;
  $("context-withdraw").disabled=busy||active||!organizationEdit;
  $("context-history-load").disabled=busy||active||!organizationData;
  $("context-history-more").disabled=busy||active||!organizationHistory?.next_after;
  $("ask-submit").disabled=busy||active||!lastReport;
  document.querySelectorAll(".ask-example").forEach(button=>{button.disabled=busy||active||!lastReport;});
  $("duplicates").disabled=busy||active||!lastReport;
  $("permissions").disabled=busy||active||!lastReport;
  $("permissions-more").disabled=busy||active||!permissionData?.next_after;
  document.querySelectorAll(".extract-action").forEach(button=>{button.disabled=busy||active||!lastReport;});
  $("saved-record").disabled=busy||active||!savedContext;
  $("review-submit").disabled=busy||active||!savedData?.observation||(!reviewEditing&&Boolean(savedData?.review));
  $("review-correct").disabled=busy||active||!savedData?.review;
  $("review-history").disabled=busy||active||!savedData?.review;
  $("review-history-more").disabled=busy||active||!reviewHistoryData?.next_after;
  $("review-label").disabled=busy||active;
  document.querySelectorAll("#review-tags select").forEach(select=>{select.disabled=busy||active;});
  $("dependencies-direction").disabled=busy||active||!dependencyContext;
  $("dependencies-more").disabled=busy||active||!dependencyData?.next_after;
  $("version-comparison-select").disabled=busy||active||!versionData?.designation_available;
  $("version-comparison-submit").disabled=busy||active||!versionData?.designation_available||!$("version-comparison-select").value;
  $("versions-select").disabled=busy||active||!versionData?.designation_available;
  $("versions-designate").disabled=busy||active||!versionData?.designation_available||!$("versions-select").value;
  $("policy-preview").disabled=busy||active||!lastReport;
  $("policy-approve").disabled=busy||active||!proposal;
  $("compare").disabled=busy||$("compare-base").options.length<2;
  $("pause").hidden=operation!=="scan";
  $("pause").disabled=!driveRequested;
  $("resume").hidden=!active||busy;
  $("cancel").hidden=!active||busy;
  $("job-progress").textContent=job?[
    t(active&&operation==="scan"&&driveRequested?"running":job.state),
    t("discovered")+": "+job.discovered.toLocaleString(lang),
    t("attempted")+": "+job.attempted.toLocaleString(lang),
    t("pending")+": "+job.pending.toLocaleString(lang),
    t("checkpoints")+": "+job.checkpoints.toLocaleString(lang)
  ].join(" · "):"";
}
async function refreshJobs(){
  const data=await api("/api/jobs");
  job=data.jobs.find(item=>item.state==="active")||data.jobs[0]||null;
  renderJob();
}
async function driveScan(create){
  if(operation!==null)return;
  const epoch=sessionEpoch;
  operation="scan";driveRequested=true;renderJob();
  try{
    if(create){
      job=await api("/api/jobs/start",{});
      renderJob();
    }
    while(epoch===sessionEpoch&&driveRequested&&job?.state==="active"){
      job=await api("/api/jobs/"+encodeURIComponent(job.scan_id)+"/step",{batch_size:100});
      renderJob();
    }
    if(epoch===sessionEpoch&&job?.state==="finished"){
      clearResults();clearProposal();clearComparison();await refresh();await refreshHistory();
    }
  }catch(error){
    if(epoch===sessionEpoch){
      try{await refreshJobs();}catch{}
      throw error;
    }
  }finally{
    if(epoch===sessionEpoch){operation=null;driveRequested=false;renderJob();}
  }
}
async function cancelScan(){
  if(operation!==null||job?.state!=="active"||!window.confirm(t("cancelConfirm")))return;
  const epoch=sessionEpoch;
  operation="cancel";renderJob();
  try{
    job=await api("/api/jobs/"+encodeURIComponent(job.scan_id)+"/cancel",{});
  }finally{
    if(epoch===sessionEpoch){operation=null;renderJob();}
  }
}
async function analysis(task){
  if(operation!==null)return;
  const epoch=sessionEpoch;operation="analysis";renderJob();msg(t("busy"));
  try{await task();if(epoch===sessionEpoch)msg("");}
  finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function supportedExtension(path){
  const name=path.split("/").pop(),dot=name.lastIndexOf(".");
  return dot>0&&Boolean(formatCapabilities?.available_extensions?.includes(name.slice(dot).toLowerCase()));
}
function renderFormatCapabilities(){
  $("format-capabilities").textContent=formatCapabilities?t("availableFormats")+": "+formatCapabilities.available_extensions.join(", ")+(formatCapabilities.pdf_status==="available"?"":" · "+t(formatCapabilities.pdf_status)):"";
}
function renderFormatDetails(id,data){
  const box=$(id);box.replaceChildren();box.hidden=!data?.format_details;
  if(!data?.format_details)return;
  box.append(make("strong",t(data.content_coverage)),make("p",t("partialFormatWarning"),"sub"));
  const grid=make("div","","metrics");
  for(const [key,value] of Object.entries(data.format_details))grid.append(metric(key,value===null?t("not_evaluated"):value));
  box.append(grid,make("p",t("coverageGaps")+": "+data.coverage_gaps.map(t).join(" · "),"sub"));
}
function clearPermissions(){
  permissionEpoch++;permissionData=null;$("permissions-panel").hidden=true;
  $("permissions-summary").textContent="";$("permissions-results").replaceChildren();$("permissions-more").hidden=true;
}
function clearExtraction(){
  extractionEpoch++;extractionData=null;$("extraction-panel").hidden=true;
  $("extraction-name").textContent="";$("extraction-metrics").replaceChildren();
  $("extraction-digest").textContent="";$("extraction-coverage").textContent="";$("extraction-references").replaceChildren();renderFormatDetails("extraction-format-details",null);
}
function clearEvidence(){clearPermissions();clearExtraction();clearSaved();clearDependencies();clearVersions();clearOrganization();}
function renderPermissions(){
  if(!permissionData)return;
  $("permissions-panel").hidden=false;
  $("permissions-summary").textContent=t("evidencePage")+": "+permissionData.items.length+" · "+t(permissionData.status)+" · "+permissionData.observed_at;
  const nodes=permissionData.items.map(item=>{
    const node=make("div","","group"),obs=item.observation;
    node.append(make("strong",item.path+" · "+t(obs.status)));
    // Native representations and identifiers are data, never HTML.
    node.append(make("pre",JSON.stringify(obs,null,2),"native-evidence"));
    return node;
  });
  $("permissions-results").replaceChildren(...nodes);
  $("permissions-more").hidden=!permissionData.next_after;
}
async function inspectPermissions(next){
  if(operation!==null||job?.state==="active"||!scanId||!window.confirm(t("permissionsConfirm")))return;
  const cursor=next?permissionData?.next_after:"";
  if(next&&!cursor)return;
  const snapshot=next?permissionData.scan_id:scanId, root=Number($("root").value);
  clearPermissions();const epoch=permissionEpoch;
  await analysis(async()=>{
    const result=await api("/api/permissions",{confirmed:true,root,scan_id:snapshot,after:cursor||"",limit:20});
    if(epoch!==permissionEpoch||root!==Number($("root").value))return;
    permissionData=result;renderPermissions();
  });
}
function renderExtraction(){
  if(!extractionData)return;
  const {item,data}=extractionData;
  $("extraction-panel").hidden=false;$("extraction-name").textContent=item.relative_path+" · "+data.adapter;
  $("extraction-metrics").replaceChildren(metric("bytes",data.bytes),metric("characters",data.characters),metric("lines",data.lines),
    ...Object.entries(data.signals).map(([key,value])=>metric(key,value)));
  $("extraction-digest").textContent="SHA-256: "+data.sha256;
  $("extraction-coverage").textContent=t("unclassified")+" · "+t("referenceCoverage")+": "+t(data.reference_coverage)+(data.references_truncated?" · "+t("truncated"):"");
  renderFormatDetails("extraction-format-details",data);
  const rows=data.references.map(ref=>{
    const row=document.createElement("tr");row.append(make("td",String(ref.line)),make("td",t(ref.status)),make("td",ref.target_item_id||"—"));return row;
  });
  if(!rows.length){const row=document.createElement("tr"),td=make("td",t(data.reference_coverage==="not_evaluated"?"noReferenceCoverage":"noReferences"));td.colSpan=3;row.append(td);rows.push(row);}
  $("extraction-references").replaceChildren(...rows);
}
async function extractItem(item,snapshot,root){
  if(operation!==null||job?.state==="active"||!window.confirm(t(/\.(txt|md|markdown)$/i.test(item.relative_path)?"extractConfirm":"documentConfirm")))return;
  clearExtraction();const epoch=extractionEpoch;
  await analysis(async()=>{
    const data=await api("/api/extract",{confirmed:true,item_id:item.item_id,root,scan_id:snapshot});
    if(epoch!==extractionEpoch||root!==Number($("root").value))return;
    extractionData={item,data};renderExtraction();
  });
}
$("permissions").addEventListener("click",()=>run(()=>inspectPermissions(false)));
$("permissions-more").addEventListener("click",()=>run(()=>inspectPermissions(true)));
$("permissions-close").addEventListener("click",clearPermissions);
$("extraction-close").addEventListener("click",clearExtraction);
function clearReviewHistory(){
  reviewHistoryData=null;$("review-history-panel").hidden=true;$("review-history-items").replaceChildren();$("review-history-more").hidden=true;
}
function resetReviewEditor(review){
  reviewEditing=false;$("review-label").value=review?.label||"S2";
  $("review-tags").replaceChildren();
  for(const code of reviewCapabilities?.tag_codes||[]){
    const label=document.createElement("label"),title=make("span",t("tag_"+code)),select=document.createElement("select");
    title.dataset.t="tag_"+code;select.id="review-tag-"+code;select.dataset.code=code;
    for(const state of ["unknown",...(reviewCapabilities?.tag_states||[])]){
      const option=make("option",t("tag_"+state));option.value=state;option.dataset.t="tag_"+state;select.append(option);
    }
    select.value=review?.tags?.[code]||"unknown";label.append(title,select);$("review-tags").append(label);
  }
}
function tagSummary(review){
  const tags=Object.entries(review?.tags||{});
  return tags.length?tags.map(([code,state])=>t("tag_"+code)+": "+t("tag_"+state)).join(" · "):t("noPositiveTags");
}
function clearSaved(){
  savedEpoch++;savedContext=null;savedData=null;$("saved-evidence-panel").hidden=true;
  $("saved-name").textContent="";$("saved-status").textContent="";$("saved-observation").hidden=true;
  $("saved-metrics").replaceChildren();$("saved-content-hash").textContent="";$("saved-digest").textContent="";renderFormatDetails("saved-format-details",null);
  $("saved-review").textContent="";$("review-tags-summary").textContent="";$("review-form").hidden=true;
  $("review-correct").hidden=true;$("review-history").hidden=true;$("review-cancel").hidden=true;
  reviewEditing=false;$("review-label").value="S2";$("review-tags").replaceChildren();clearReviewHistory();
}
function renderReviewHistory(){
  if(!reviewHistoryData)return;
  $("review-history-panel").hidden=false;
  const nodes=reviewHistoryData.items.map(review=>{
    const node=make("div","","group");
    node.append(make("strong",t("reviewRevision")+" "+review.review_id+" · "+t("label_"+review.label)),make("p",review.reviewed_at+" · "+tagSummary(review),"sub"));
    return node;
  });
  $("review-history-items").replaceChildren(...(nodes.length?nodes:[make("p",t("noReviewHistory"))]));
  $("review-history-more").hidden=!reviewHistoryData.next_after;
}
function renderSaved(){
  if(!savedContext||!savedData)return;
  $("saved-evidence-panel").hidden=false;$("saved-name").textContent=savedContext.item.relative_path;
  const obs=savedData.observation;
  $("saved-observation").hidden=!obs;
  $("saved-status").textContent=obs?t("observedAt")+": "+obs.observed_at:t("noEvidence");
  if(!obs)return;
  $("saved-metrics").replaceChildren(metric("bytes",obs.bytes),metric("characters",obs.characters),metric("lines",obs.lines),
    ...Object.entries(obs.signals).map(([key,value])=>metric(key,value)));
  renderFormatDetails("saved-format-details",obs);
  $("saved-content-hash").textContent="SHA-256: "+obs.sha256;
  $("saved-digest").textContent=t("evidenceDigest")+": "+savedData.evidence_digest;
  const review=savedData.review;
  $("saved-review").textContent=review?t("label_"+review.label)+" · "+t("reviewedAt")+": "+review.reviewed_at:t("notReviewed");
  $("review-tags-summary").textContent=review?tagSummary(review):"";
  $("review-form").hidden=Boolean(review)&&!reviewEditing;
  $("review-correct").hidden=!review||reviewEditing;
  $("review-history").hidden=!review;
  $("review-cancel").hidden=!reviewEditing;
  $("review-submit").textContent=t(reviewEditing?"saveCorrection":"reviewEvidence");
  renderReviewHistory();renderJob();
}
function evidenceParams(ctx){
  return new URLSearchParams({item_id:ctx.item.item_id,scan_id:ctx.snapshot,root:String(ctx.root)});
}
function evidenceBody(ctx){
  return {confirmed:true,item_id:ctx.item.item_id,scan_id:ctx.snapshot,root:ctx.root};
}
async function openSaved(item,snapshot,root){
  if(operation!==null||job?.state==="active")return;
  clearSaved();const stamp=savedEpoch;
  const ctx={item,snapshot,root};
  await analysis(async()=>{
    const result=await api("/api/evidence?"+evidenceParams(ctx));
    if(stamp!==savedEpoch||root!==Number($("root").value))return;
    savedContext=ctx;savedData=result;resetReviewEditor(result.review);renderSaved();
  });
}
async function recordSaved(){
  if(operation!==null||job?.state==="active"||!savedContext||!window.confirm(t("recordConfirm")))return;
  const ctx=savedContext,stamp=++savedEpoch;
  savedData=null;$("saved-observation").hidden=true;$("saved-status").textContent="";
  $("saved-metrics").replaceChildren();$("saved-content-hash").textContent="";$("saved-digest").textContent="";$("saved-review").textContent="";$("review-tags-summary").textContent="";
  renderFormatDetails("saved-format-details",null);resetReviewEditor(null);clearReviewHistory();clearDependencies();
  await analysis(async()=>{
    const result=await api("/api/evidence/record",evidenceBody(ctx));
    if(stamp!==savedEpoch||ctx.root!==Number($("root").value))return;
    savedData=result;resetReviewEditor(result.review);renderSaved();
  });
}
async function reviewSaved(){
  if(operation!==null||job?.state==="active"||!savedContext||!savedData?.observation||(!reviewEditing&&savedData.review)||!window.confirm(t(reviewEditing?"correctionConfirm":"reviewConfirm")))return;
  const ctx=savedContext,stamp=savedEpoch,tags={};
  for(const select of document.querySelectorAll("#review-tags select")){
    if(select.value!=="unknown")tags[select.dataset.code]=select.value;
  }
  const body={...evidenceBody(ctx),evidence_digest:savedData.evidence_digest,label:$("review-label").value,tags};
  if(reviewEditing)body.previous_review_id=savedData.review.review_id;
  await analysis(async()=>{
    const result=await api("/api/evidence/review",body);
    if(stamp!==savedEpoch||ctx.root!==Number($("root").value))return;
    savedData=result;resetReviewEditor(result.review);clearReviewHistory();renderSaved();
  });
}
function editReview(){
  if(operation!==null||job?.state==="active"||!savedData?.review)return;
  resetReviewEditor(savedData.review);reviewEditing=true;renderSaved();
}
function cancelReview(){
  if(operation!==null)return;
  resetReviewEditor(savedData?.review);renderSaved();
}
async function loadReviewHistory(next){
  if(operation!==null||job?.state==="active"||!savedContext||!savedData?.review)return;
  const ctx=savedContext,stamp=savedEpoch,cursor=next?reviewHistoryData?.next_after:0;
  if(next&&!cursor)return;
  const params=evidenceParams(ctx);params.set("evidence_digest",savedData.evidence_digest);
  params.set("after",String(cursor));params.set("limit","20");
  clearReviewHistory();
  await analysis(async()=>{
    const result=await api("/api/evidence/reviews?"+params);
    if(stamp!==savedEpoch||ctx.root!==Number($("root").value))return;
    reviewHistoryData=result;renderReviewHistory();
  });
}
function clearDependencies(){
  dependencyEpoch++;dependencyContext=null;dependencyData=null;
  $("dependencies-panel").hidden=true;$("dependencies-name").textContent="";
  $("dependencies-entries").replaceChildren();$("dependencies-more").hidden=true;$("dependencies-direction").value="incoming";
}
function renderDependencies(){
  if(!dependencyContext||!dependencyData)return;
  $("dependencies-panel").hidden=false;$("dependencies-name").textContent=dependencyContext.item.relative_path;
  const rows=dependencyData.items.map(ref=>{
    const row=document.createElement("tr");row.append(make("td",ref.source_item_id),make("td",String(ref.line)),make("td",t(ref.status)),make("td",ref.target_item_id||"—"));return row;
  });
  if(!rows.length){const row=document.createElement("tr"),td=make("td",t("noEdges"));td.colSpan=4;row.append(td);rows.push(row);}
  $("dependencies-entries").replaceChildren(...rows);$("dependencies-more").hidden=!dependencyData.next_after;
}
async function openDependencies(item,snapshot,root){
  if(operation!==null||job?.state==="active")return;
  clearDependencies();dependencyContext={item,snapshot,root};await loadDependencies(false);
}
async function loadDependencies(next){
  if(operation!==null||!dependencyContext)return;
  const ctx=dependencyContext,stamp=++dependencyEpoch;
  const cursor=next?dependencyData?.next_after:0;
  if(next&&!cursor)return;
  dependencyData=null;$("dependencies-entries").replaceChildren();$("dependencies-more").hidden=true;
  const params=evidenceParams(ctx);params.set("direction",$("dependencies-direction").value);params.set("after",String(cursor));params.set("limit","50");
  await analysis(async()=>{
    const result=await api("/api/dependencies?"+params);
    if(stamp!==dependencyEpoch||ctx.root!==Number($("root").value))return;
    dependencyData=result;renderDependencies();
  });
}
$("saved-close").addEventListener("click",clearSaved);
$("saved-record").addEventListener("click",()=>run(recordSaved));
$("review-form").addEventListener("submit",event=>{event.preventDefault();run(reviewSaved);});
$("review-correct").addEventListener("click",editReview);
$("review-cancel").addEventListener("click",cancelReview);
$("review-history").addEventListener("click",()=>run(()=>loadReviewHistory(false)));
$("review-history-more").addEventListener("click",()=>run(()=>loadReviewHistory(true)));
$("dependencies-close").addEventListener("click",clearDependencies);
$("dependencies-direction").addEventListener("change",()=>run(()=>loadDependencies(false)));
$("dependencies-more").addEventListener("click",()=>run(()=>loadDependencies(true)));
function clearVersionComparison(){versionComparison=null;renderVersionComparison();}
function renderVersionComparison(){
  $("version-comparison-result").hidden=!versionComparison;$("version-comparison-metrics").replaceChildren();$("version-comparison-hashes").replaceChildren();
  if(!versionComparison)return;
  const sim=versionComparison.lexical_similarity;
  const score=sim.status==="observed"&&sim.union>0?((sim.intersection/sim.union)*100).toLocaleString(lang,{maximumFractionDigits:1})+"%":t(sim.status);
  $("version-comparison-metrics").append(metric("byteEquality",t(versionComparison.byte_equality?"byteEqual":"byteDifferent")),metric("lexicalSimilarity",score),metric("bytesRead",versionComparison.bytes_read));
  for(const member of versionComparison.members){const path=versionData?.members.find(m=>m.item_id===member.item_id)?.path||member.item_id;$("version-comparison-hashes").append(make("p",path+" · SHA-256: "+member.sha256,"path"));}
}
function clearVersions(){
  clearVersionComparison();$("version-comparison-form").hidden=true;$("version-comparison-select").replaceChildren();
  versionEpoch++;versionContext=null;versionData=null;$("versions-panel").hidden=true;
  $("versions-name").textContent="";$("versions-status").textContent="";$("versions-entries").replaceChildren();
  $("versions-current").textContent="";$("versions-digest").textContent="";$("versions-form").hidden=true;
  $("versions-select").replaceChildren();
}
function renderVersions(){
  if(!versionContext||!versionData)return;
  $("versions-panel").hidden=false;$("versions-name").textContent=versionContext.item.relative_path;
  $("versions-status").textContent=t(versionData.status)+" · "+(versionData.candidate_found?t("familyMembers")+": "+versionData.members.length:t("noFamily"));
  const rows=versionData.members.map(member=>{
    const row=document.createElement("tr"),rev=member.metadata_revision;
    const date=new Date(rev.mtime_ns/1000000);
    row.append(make("td",member.path),make("td",String(rev.size)),make("td",Number.isNaN(date.getTime())?"—":date.toLocaleString(lang)));return row;
  });
  $("versions-entries").replaceChildren(...rows);
  const selected=versionData.members.find(member=>member.item_id===versionData.designation?.selected_item_id);
  $("versions-current").textContent=selected?t("currentDesignation")+": "+selected.path:t("noDesignation");
  $("versions-digest").textContent=t("approvalDigest")+": "+versionData.approval_digest;
  $("versions-form").hidden=!versionData.designation_available;
  $("version-comparison-form").hidden=!versionData.designation_available;
  const other=$("version-comparison-select"),previousOther=other.value,placeholderOther=make("option",t("chooseMember"));placeholderOther.value="";
  other.replaceChildren(placeholderOther,...versionData.members.filter(m=>m.item_id!==versionContext.item.item_id).map(member=>{const option=make("option",member.path);option.value=member.item_id;return option;}));
  if(versionData.members.some(m=>m.item_id===previousOther&&m.item_id!==versionContext.item.item_id))other.value=previousOther;
  renderVersionComparison();
  const previous=$("versions-select").value,placeholder=make("option",t("chooseMember"));placeholder.value="";
  $("versions-select").replaceChildren(placeholder,...versionData.members.map(member=>{const option=make("option",member.path);option.value=member.item_id;return option;}));
  $("versions-select").value=versionData.members.some(member=>member.item_id===previous)?previous:"";
  renderJob();
}
async function openVersions(item,snapshot,root){
  if(operation!==null||job?.state==="active")return;
  clearVersions();const ctx={item,snapshot,root},stamp=versionEpoch;
  await analysis(async()=>{
    const result=await api("/api/versions?"+evidenceParams(ctx));
    if(stamp!==versionEpoch||root!==Number($("root").value))return;
    versionContext=ctx;versionData=result;renderVersions();
  });
}
async function designateVersion(){
  if(operation!==null||job?.state==="active"||!versionContext||!versionData?.designation_available||!$("versions-select").value||!window.confirm(t("versionConfirm")))return;
  const ctx=versionContext,stamp=versionEpoch;
  const body={...evidenceBody(ctx),selected_item_id:$("versions-select").value,approval_digest:versionData.approval_digest};
  await analysis(async()=>{
    const result=await api("/api/versions/designate",body);
    if(stamp!==versionEpoch||ctx.root!==Number($("root").value))return;
    versionData=result;$("versions-select").value="";renderVersions();
  });
}
async function compareVersionContent(){
  if(operation!==null||job?.state==="active"||!versionContext||!versionData?.designation_available||!$("version-comparison-select").value||!window.confirm(t("versionComparisonConfirm")))return;
  const ctx=versionContext,stamp=versionEpoch,other=$("version-comparison-select").value;
  clearVersionComparison();
  const body={...evidenceBody(ctx),other_item_id:other,family_digest:versionData.family_digest};
  await analysis(async()=>{
    const result=await api("/api/versions/compare",body);
    if(stamp!==versionEpoch||ctx.root!==Number($("root").value)||other!==$("version-comparison-select").value)return;
    versionComparison=result;renderVersionComparison();
  });
}
$("version-comparison-select").addEventListener("change",()=>{clearVersionComparison();renderJob();});
$("version-comparison-form").addEventListener("submit",event=>{event.preventDefault();run(compareVersionContent);});
$("versions-close").addEventListener("click",clearVersions);
$("versions-select").addEventListener("change",renderJob);
$("versions-form").addEventListener("submit",event=>{event.preventDefault();run(designateVersion);});
function resetOrganizationEditor(){
  organizationEdit=null;$("context-key").value="";$("context-key").readOnly=false;
  $("context-category").value="fact";$("context-category").disabled=false;
  $("context-statement").value="";$("context-provenance").value="";$("context-withdraw").hidden=true;
  $("interview-topic").value="";$("interview-prompt").textContent="";
}
function clearOrganization(){
  organizationEpoch++;organizationData=null;organizationHistory=null;answerData=null;
  $("context-panel").hidden=true;$("context-scope").textContent="";$("context-entries").replaceChildren();
  $("interview-topic").replaceChildren();$("interview-prompt").textContent="";
  $("context-history-key").value="";$("context-history-results").replaceChildren();$("context-history-more").hidden=true;
  resetOrganizationEditor();$("ask-question").value="";renderAnswer();
}
function contextCard(entry,editable=false){
  const node=make("div","","group");
  node.append(make("strong",entry.entry_key+" · "+t("context_"+entry.category)+(entry.withdrawn?" · "+t("contextWithdrawn"):"")),
    make("p",entry.statement,"context-text"),make("p",t("contextProvenance")+": "+entry.provenance+" · #"+entry.id+" · "+entry.recorded_at,"sub"));
  if(editable){
    const button=make("button",t("contextEdit"));button.type="button";button.className="secondary";
    button.addEventListener("click",()=>editOrganization(entry));node.append(button);
  }
  return node;
}
function editOrganization(entry){
  if(operation!==null||job?.state==="active")return;
  organizationEdit=entry;$("context-key").value=entry.entry_key;$("context-key").readOnly=true;
  $("context-category").value=entry.category;$("context-category").disabled=true;
  $("context-statement").value=entry.statement;$("context-provenance").value=entry.provenance;
  $("context-withdraw").hidden=entry.withdrawn;renderJob();
}
function renderOrganization(){
  if(!organizationData)return;
  $("context-panel").hidden=false;$("context-scope").textContent=t("contextScope")+": "+organizationData.scope_digest;
  renderInterview();
  $("context-entries").replaceChildren(...(organizationData.entries.length?organizationData.entries.map(e=>contextCard(e,true)):[make("p",t("contextEmpty"))]));
  $("context-history-results").replaceChildren(...(organizationHistory?.entries||[]).map(e=>contextCard(e,true)));
  $("context-history-more").hidden=!organizationHistory?.next_after;
}
function renderInterview(){
  const select=$("interview-topic"),previous=select.value,placeholder=make("option",t("interviewChoose"));placeholder.value="";
  select.replaceChildren(placeholder,...organizationData.interview_topics.map(topic=>{const option=make("option",t("topic_"+topic.key));option.value=topic.key;return option;}));
  select.value=organizationData.interview_topics.some(topic=>topic.key===previous)?previous:"";
  $("interview-prompt").textContent=select.value?t("prompt_"+select.value):"";
}
function chooseInterview(){
  if(operation!==null||!organizationData)return;
  const topic=organizationData.interview_topics.find(item=>item.key===$("interview-topic").value);
  if(!topic){resetOrganizationEditor();renderJob();return;}
  const existing=organizationData.entries.find(item=>item.entry_key===topic.key);
  resetOrganizationEditor();
  if(existing)editOrganization(existing);
  else{$("context-key").value=topic.key;$("context-category").value=topic.category;}
  $("interview-topic").value=topic.key;$("interview-prompt").textContent=t("prompt_"+topic.key);
}
$("interview-topic").addEventListener("change",chooseInterview);
async function loadOrganization(){
  if(operation!==null||job?.state==="active")return;
  const root=Number($("root").value),stamp=++organizationEpoch;
  organizationData=null;organizationHistory=null;resetOrganizationEditor();
  $("context-panel").hidden=true;$("context-entries").replaceChildren();$("context-history-results").replaceChildren();
  $("context-history-key").value="";$("context-scope").textContent="";
  await analysis(async()=>{
    const result=await api("/api/context?root="+root);
    if(stamp!==organizationEpoch||root!==Number($("root").value))return;
    organizationData=result;renderOrganization();
  });
}
async function saveOrganization(withdrawn=false){
  if(operation!==null||job?.state==="active"||!organizationData)return;
  if(withdrawn&&!organizationEdit)return;
  if(!$("context-provenance").value.trim()||(!withdrawn&&!$("context-statement").value.trim()))return;
  if(!window.confirm(t(withdrawn?"contextWithdrawConfirm":"contextConfirm")))return;
  const root=Number($("root").value),stamp=organizationEpoch;
  const data={root,key:$("context-key").value,category:$("context-category").value,statement:withdrawn?"":$("context-statement").value,
    provenance:$("context-provenance").value,expected_scope:organizationData.scope_digest,previous_id:organizationEdit?.id||null,withdrawn,confirmed:true};
  await analysis(async()=>{
    await api("/api/context/revise",data);
    const result=await api("/api/context?root="+root);
    if(stamp!==organizationEpoch||root!==Number($("root").value))return;
    organizationData=result;organizationHistory=null;answerData=null;renderAnswer();resetOrganizationEditor();renderOrganization();
  });
}
async function loadOrganizationHistory(next){
  if(operation!==null||job?.state==="active"||!organizationData)return;
  const root=Number($("root").value),stamp=organizationEpoch,key=$("context-history-key").value;
  const cursor=next&&organizationHistory?.key===key?organizationHistory.next_after:0;
  if(next&&!cursor)return;
  const params=new URLSearchParams({root:String(root),key,after:String(cursor),limit:"20"});
  await analysis(async()=>{
    const result=await api("/api/context/history?"+params);
    if(stamp!==organizationEpoch||root!==Number($("root").value)||key!==$("context-history-key").value)return;
    organizationHistory={...result,key};renderOrganization();
  });
}
function renderAnswer(){
  $("ask-answer").hidden=!answerData;$("ask-status").textContent="";$("ask-metrics").replaceChildren();$("ask-results").replaceChildren();
  if(!answerData)return;
  const data=answerData;
  $("ask-status").textContent=t(data.context_only?"askContextOnly":"askHistorical")+" · "+t(data.status)+(data.row_limit_hit||data.results_truncated?" · "+t("askTruncated"):"");
  $("ask-metrics").append(metric("askModelCalls",data.model_calls));
  if(data.context_only){
    $("ask-results").replaceChildren(...(data.entries.length?data.entries.map(e=>contextCard(e)):[make("p",t("contextEmpty"))]));return;
  }
  $("ask-metrics").append(metric("files",data.counts.file||0),metric("folders",data.counts.directory||0),metric("bytes",data.logical_bytes.toLocaleString(lang)),metric("askExamined",data.examined),metric("askOmitted",data.omitted));
  if(!data.items)return;
  if(!data.items.length){$("ask-results").append(make("p",t("askNoResults")));return;}
  const table=document.createElement("table"),head=document.createElement("thead"),header=document.createElement("tr"),body=document.createElement("tbody");
  const headers={extensions:["askExtension","askCount"],folders:["askFolder","askCount","size"],patterns:["askPattern","askCount"]};
  for(const key of headers[data.intent]||["name","kind","size"])header.append(make("th",t(key)));
  head.append(header);table.append(head,body);
  for(const item of data.items){
    const row=document.createElement("tr"),values=data.intent==="extensions"?[item.extension,item.count]:data.intent==="folders"?[item.folder,item.count,item.bytes]:data.intent==="patterns"?[t("pattern_"+item.pattern),item.count]:[item.relative_path,t(item.kind),item.size??"—"];
    for(const value of values)row.append(make("td",String(value)));
    body.append(row);
  }
  $("ask-results").append(table);
  if(data.patterns_overlap)$("ask-results").append(make("p",t("patternOverlap"),"sub"));
}
async function askInventory(){
  if(operation!==null||job?.state==="active"||!scanId)return;
  const root=Number($("root").value),stamp=organizationEpoch,snapshot=scanId,question=$("ask-question").value;
  answerData=null;renderAnswer();
  await analysis(async()=>{
    const result=await api("/api/ask",{root,scan_id:snapshot,question});
    if(stamp!==organizationEpoch||snapshot!==scanId||root!==Number($("root").value))return;
    answerData=result;renderAnswer();
  });
}
$("context-load").addEventListener("click",()=>run(loadOrganization));
$("context-form").addEventListener("submit",event=>{event.preventDefault();run(()=>saveOrganization(false));});
$("context-reset").addEventListener("click",()=>{if(operation===null){resetOrganizationEditor();renderJob();}});
$("context-withdraw").addEventListener("click",()=>run(()=>saveOrganization(true)));
$("context-history-form").addEventListener("submit",event=>{event.preventDefault();run(()=>loadOrganizationHistory(false));});
$("context-history-more").addEventListener("click",()=>run(()=>loadOrganizationHistory(true)));
$("ask-form").addEventListener("submit",event=>{event.preventDefault();run(askInventory);});
document.querySelectorAll(".ask-example").forEach(button=>button.addEventListener("click",()=>{$("ask-question").value=button.dataset.query;run(askInventory);}));
function clearProposal(){
  previewEpoch++;proposal=null;
  $("policy-impact").hidden=true;$("policy-counts").textContent="";
  $("policy-examples").replaceChildren();$("policy-digest").textContent="";
  $("policy-approve").disabled=true;
}
function renderPolicies(){
  if(!policyData)return;
  $("policy-revision").textContent=t("managedRevision")+": "+policyData.managed_revision;
  const rows=[];
  const rootName=index=>index===null||index===undefined?t("allRoots"):
    ($("policy-root").querySelector('option[value="'+String(index)+'"]')?.textContent||String(index+1));
  for(const rule of policyData.legacy_scan_rules){
    const tr=document.createElement("tr");tr.append(make("td",t("legacy")),make("td",t("allRoots")),make("td",t("rule_"+rule.kind)),make("td",rule.pattern));rows.push(tr);
  }
  for(const rule of policyData.deny_rules){
    const tr=document.createElement("tr");tr.append(make("td",t("op_"+rule.operation)),make("td",rootName(rule.root_index)),make("td",t("rule_"+rule.kind)),make("td",rule.pattern));rows.push(tr);
  }
  if(!rows.length){const tr=document.createElement("tr"),td=make("td",t("noRules"));td.colSpan=4;tr.append(td);rows.push(tr);}
  $("policy-rules").replaceChildren(...rows);
}
async function refreshPolicies(){policyData=await api("/api/policies");renderPolicies();}
function renderProposal(){
  if(!proposal)return;
  $("policy-impact").hidden=false;
  $("policy-counts").textContent=[
    t(proposal.status),t("examined")+": "+proposal.examined,
    t("files")+": "+proposal.counts.files,t("folders")+": "+proposal.counts.directories,
    t("other")+": "+proposal.counts.other
  ].join(" · ");
  $("policy-examples").replaceChildren(...proposal.examples.map(item=>make("li",String(item.root_index+1)+": "+item.path)));
  $("policy-digest").textContent=proposal.approval_digest;
}
async function previewPolicy(){
  if(operation!==null||job?.state==="active")return;
  clearProposal();const stamp=previewEpoch;
  const body={operation:$("policy-operation").value,kind:$("policy-kind").value,pattern:$("policy-pattern").value};
  if($("policy-root").value!=="")body.root_index=Number($("policy-root").value);
  const result=await api("/api/policies/preview",body);
  if(stamp!==previewEpoch)return;
  proposal=result;renderProposal();renderJob();
}
async function approvePolicy(){
  if(operation!==null||!proposal||job?.state==="active"||!window.confirm(t("approvalConfirm")))return;
  const accepted=proposal, epoch=sessionEpoch;
  operation="policy";renderJob();
  try{
    await api("/api/policies/approve",{...accepted.rule,approval_digest:accepted.approval_digest,confirmed:true});
    scopeEpoch++;viewEpoch++;lastReport=null;scanId=null;job=null;
    clearResults();clearProposal();clearComparison();
    $("metrics").replaceChildren();renderEfficiency(null);$("entries").replaceChildren();
    $("coverage").textContent="";$("issues").textContent="";$("path").textContent=".";
    $("more").hidden=true;$("policy-pattern").value="";
    $("compare-base").replaceChildren();$("compare-target").replaceChildren();
    await refreshPolicies();await refreshJobs();await refresh();await refreshHistory();
    msg(t("approvedRescan"));
  }finally{if(epoch===sessionEpoch){operation=null;renderJob();}}
}
function clearComparison(){
  compareEpoch++;compareAfter=null;compareData=null;
  $("compare-results").hidden=true;$("compare-counts").replaceChildren();$("compare-entries").replaceChildren();$("compare-more").hidden=true;
}
async function refreshHistory(){
  clearComparison();
  const base=$("compare-base"),target=$("compare-target");
  base.replaceChildren();target.replaceChildren();
  if(!lastReport){renderJob();return;}
  const data=await api("/api/history");
  for(const scan of data.scans.filter(item=>item.status==="completed")){
    for(const select of [base,target]){
      const option=make("option",scan.started_at+" · "+scan.scan_id.slice(0,8));
      option.value=scan.scan_id;select.append(option);
    }
  }
  if(base.options.length>1)base.selectedIndex=1;
  renderJob();
}
function renderComparisonSummary(){
  if(!compareData)return;
  $("compare-counts").replaceChildren(...["added","missing","metadata_changed"].map(key=>metric(key,compareData.counts[key])));
}
async function loadComparison(reset){
  if(reset)clearComparison();
  const stamp=++compareEpoch;
  const params=new URLSearchParams({base_id:$("compare-base").value,target_id:$("compare-target").value,root:$("compare-root").value,limit:"100",after:compareAfter||""});
  $("compare-more").hidden=true;
  const data=await api("/api/compare?"+params.toString());
  if(stamp!==compareEpoch)return;
  compareData=data;compareAfter=data.next_after;
  $("compare-results").hidden=false;renderComparisonSummary();
  for(const item of data.items){
    const tr=document.createElement("tr");
    tr.append(make("td",item.relative_path),make("td",t(item.change)),make("td",item.old_size===null?"—":String(item.old_size)),make("td",item.new_size===null?"—":String(item.new_size)));
    $("compare-entries").append(tr);
  }
  if(reset&&!data.items.length){const tr=document.createElement("tr"),td=make("td",t("noComparison"));td.colSpan=4;tr.append(td);$("compare-entries").append(tr);}
  $("compare-more").hidden=!compareAfter;
}
$("policy-form").addEventListener("submit",event=>{event.preventDefault();run(previewPolicy);});
$("policy-form").addEventListener("input",clearProposal);
$("policy-approve").addEventListener("click",()=>run(approvePolicy));
$("compare-form").addEventListener("submit",event=>{event.preventDefault();run(()=>loadComparison(true));});
$("compare-form").addEventListener("change",clearComparison);
$("compare-more").addEventListener("click",()=>run(()=>loadComparison(false)));
$("lang").addEventListener("change",()=>{lang=$("lang").value;translate();if(scanId&&!$("workspace").hidden)run(()=>loadPage(true));});
$("login-form").addEventListener("submit",event=>{event.preventDefault();run(async()=>{const token=$("token").value;$("token").value="";csrf=(await api("/api/session",{token})).csrf;await setup();});});
$("logout").addEventListener("click",()=>run(async()=>{await api("/api/logout",{});showLogin();}));
$("scan").addEventListener("click",()=>run(()=>driveScan(true)));
$("resume").addEventListener("click",()=>run(()=>driveScan(false)));
$("pause").addEventListener("click",()=>{driveRequested=false;renderJob();});
$("cancel").addEventListener("click",()=>run(cancelScan));
$("duplicates").addEventListener("click",()=>{if(window.confirm(t("confirm")))run(()=>analysis(async()=>renderDuplicates(await api("/api/duplicates",{confirmed:true}))));});
$("root").addEventListener("change",()=>{clearResults();run(()=>loadPage(true));});
$("up").addEventListener("click",()=>{parent=parent.includes("/")?parent.slice(0,parent.lastIndexOf("/")):".";run(()=>loadPage(true));});
$("search-form").addEventListener("submit",event=>{event.preventDefault();term=$("term").value.trim();run(()=>loadPage(true));});
$("clear").addEventListener("click",()=>{term="";$("term").value="";run(()=>loadPage(true));});
$("more").addEventListener("click",()=>run(()=>loadPage(false)));
translate();
(async()=>{try{csrf=(await api("/api/session")).csrf;await setup();}catch{showLogin();}})();
