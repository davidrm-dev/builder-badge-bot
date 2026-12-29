# Revisión antes de abrirlo al público

Recorrido completo como estudiante y como líder, buscando lo que sobra, lo que falta y lo que no debería
estar. Cada punto dice qué pasa hoy y qué haría. Verificado contra el código al 19 de diciembre de 2026.

**Prioridad:** 🔴 bloquea abrirlo al público · 🟠 arreglar pronto · 🟢 mejora · ✅ ya arreglado (con prueba en `tests/test_public.py`).

Quedan abiertos: cambiar correo o alias, avisar del rebote al estudiante, paginar el panel, los tres IDs de badges sin verificar y poner al día el bot de Telegram.

## Estudiante

| | Qué pasa hoy | Por qué importa | Qué haría |
| --- | --- | --- | --- |
| ✅ | Cualquiera puede inscribirse con el alias de otra persona. Nadie comprueba que el perfil sea suyo. | El líder ve "Valentina Ríos, 21/21" pero el correo es de un extraño, que además recibe el avance de Valentina. Aceptar solicitudes no lo resuelve: el líder no tiene cómo distinguirlo. | Verificar el perfil: pedir que pegue un código corto en su bio de Builder Center y comprobarlo con la API. Primero hay que ver si la API pública devuelve la bio. |
| ✅ | El enlace de confirmación activa la cuenta con solo abrirlo (GET). | Los filtros de seguridad del correo (Outlook Safe Links, los de muchas universidades) abren los enlaces solos: confirman a gente que nunca hizo clic, y el doble opt-in deja de ser real. Es justo lo que SES pregunta. | Que el enlace abra una página con un botón "Confirmar" (POST). |
| ✅ | Si el líder rechaza una solicitud, el estudiante no se entera. La página le dijo "te escribimos apenas lo haga". | Queda esperando para siempre. | Un correo corto y amable al rechazar, o cambiar el texto para no prometer nada. Y que las solicitudes caduquen a los 14 días. |
| ✅ | El texto de privacidad dice que el líder ve "tu nombre y tus badges", pero también ve tu correo (en Solicitudes y en el CSV), y lo ven todos los co-líderes. | Promete menos de lo que muestra. | Decirlo tal cual: "{líder} y sus co-líderes ven tu nombre, tu correo y tus badges…". |
| ✅ | Al darse de baja, sus datos se quedan para siempre y el líder lo sigue viendo como "De baja", con nombre y badges. | Darse de baja debería cortar todo. | Sacarlo del panel y borrarlo a los 30 días, avisándolo en la página de baja. |
| ✅ | "Borrar todo" deja registros sueltos: las felicitaciones (`AWARD#…#<sid>`) quedan en la tabla. | Datos de alguien que pidió que lo borraran. | Borrarlas también en `Store.delete`. |
| ✅ | Cada página carga las fuentes desde Google Fonts. | Le manda la IP de cada estudiante a un tercero, y la página de privacidad dice "nada más". | Servir las fuentes desde la propia Lambda o usar las del sistema. |
| ✅ | Dice "Las badges las confirmamos con AWS". | Suena a que hay un acuerdo con AWS. No lo hay: leemos el perfil público. | "Las leemos de tu perfil público de Builder Center" y un pie: "No es un producto oficial de AWS". |
| ✅ | Promete montos de Student Rewards ($10, $20, voucher) sin fecha ni fuente. | AWS los cambia (ya cambió las badges una vez). | "Según las reglas de Student Rewards a diciembre de 2026", con enlace. Los montos ya viven en `badges.json`. |
| ✅ | El enlace personal viene en cada correo, dura 400 días y permite todo, incluso borrar la cuenta. | Si alguien reenvía un correo, entrega su cuenta. | Pedir confirmación por correo para borrar la cuenta. |
| ✅ | La imagen de cuadritos de la inscripción se anuncia como "9/21" a lectores de pantalla. | Es decorativa y confunde. | `aria-hidden` en esa. |
| 🟢 | No se puede cambiar el correo ni el alias. | Hay que borrarse y volver a pedir entrada. | Cambiar correo con confirmación al nuevo. |
| 🟢 | Si su correo rebota, nunca lo sabe. | Desaparece sin explicación. | Que el líder pueda escribirle por otro medio; el panel ya lo marca. |
| ✅ | La sección de la extensión con el token está siempre a la vista. | Ruido para quien no la usa, y es un dato sensible en pantalla. | Ocultarla detrás de "Configurar la extensión". |

## Líder

| | Qué pasa hoy | Por qué importa | Qué haría |
| --- | --- | --- | --- |
| ✅ | El `group.config.example.json` trae "UPTC", "David" y `lider@tugrupo.org`. Si otro líder despliega sin cambiarlo, su página dice "Líder: David". | Es lo que viste en el demo. Para un proyecto público, el ejemplo tiene que ser neutro. | Ejemplo con "Tu grupo" y "Tu nombre", y que `bbb.py` se niegue a desplegar con `tugrupo.org`. Tu configuración real va en `group.config.json`, que no se sube. |
| ✅ | El formulario de acceso del líder no tiene freno. | Cualquiera puede llenarle la bandeja al líder de enlaces mágicos (y gastar SES). | Máximo un enlace cada 2 minutos por correo. |
| ✅ | El CSV escribe los nombres tal cual vienen de Builder Center. | Un nombre que empiece con `=` se ejecuta como fórmula al abrirlo en Excel (inyección CSV). | Anteponer `'` a celdas que empiecen con `= + - @`. |
| ✅ | Las solicitudes cuentan para el cupo y nunca caducan. | Si se filtra el enlace, alguien puede llenar el cupo con solicitudes falsas. | No contarlas para el cupo (se cuenta al aceptar), con un máximo de pendientes y caducidad. |
| ✅ | No queda registro de quién aceptó, rechazó o felicitó. | Con co-líderes, nadie sabe quién hizo qué. | Un historial corto en el panel (quién, qué, cuándo). |
| ✅ | El líder no puede sacar ni pausar a un estudiante activo. | Si aceptó a alguien por error, no tiene cómo deshacerlo. | Botón "Quitar del grupo". |
| ✅ | El resumen semanal no menciona las solicitudes pendientes, y el aviso sale una sola vez. | Si el líder no lo vio, la gente espera semanas. | "N esperando" en el resumen semanal. |
| ✅ | Cambiar `join_mode`, el nombre del líder o los co-líderes exige volver a desplegar. | Es incómodo, aunque más seguro. | Al menos `join_mode` desde el panel. |
| ✅ | "Aceptaste a 1. Ya les llegó el correo…" | Singular y plural mezclados. | Dos textos. |
| ✅ | El panel siempre sale en el idioma por defecto del grupo. | Un co-líder brasileño lo ve en español. | Selector de idioma. |
| 🟢 | El panel lee la tabla entera en cada carga. | Con 1000 estudiantes va bien; con más, se nota. | Paginar cuando haga falta. |

## Lo que revisé y está bien

- Las rutas `/_dev` (entrar como líder sin correo, ver como cualquier estudiante) solo existen en `scripts/local.py`, que escucha en 127.0.0.1. La Lambda no las tiene y `scripts/` no se empaqueta.
- El demo usa correos `@estudiantes.test`, un dominio reservado que no existe.
- Los nombres se escapan en todas las páginas (hay prueba de XSS), y ninguna página anida formularios.
- El acceso del líder responde igual exista o no el correo, así que no revela quién es líder.
- Los logs guardan el ID del estudiante, no su correo.
- El enlace de invitación viejo deja de funcionar al generar uno nuevo (probado).
- La foto no se puede activar sin dejar ver el avance, también del lado del servidor.

## Fuera de la app

- ✅ **Falta una página pública de privacidad.** `docs/PRIVACIDAD.md` existe, pero no se sirve. Una app pública la necesita, y AWS la pide al aprobar el envío de correos en SES.
- ✅ **Despliegue real:** al 28 de diciembre de 2026 hay un grupo en producción, con el dominio verificado en SES, fuera del sandbox y sin errores en los registros de los últimos tres días.
- ✅ **La extensión acepta `localhost`.** Sirve para probar, pero en la Chrome Web Store un permiso a localhost llama la atención. Conviene separar la versión de desarrollo de la publicada.
- 🟠 **El bot de Telegram tiene el mismo problema de alias en mayúsculas** y no conoce los dos IDs nuevos de badges.
- 🟢 **Faltan por verificar tres IDs de badges:** `poll_4w`, `like_45` y `follow_50`.
