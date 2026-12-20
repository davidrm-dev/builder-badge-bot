# Qué datos se guardan y quién los ve

Cada grupo corre el coach en **la cuenta de AWS de su líder**. No hay una base central: lo que se
guarda de un estudiante vive en la tabla DynamoDB `builder-badge-bot-<slug>` de ese grupo y en ningún
otro lado.

## Lo que se guarda

| Dato | Para qué | ¿Lo ve el líder? |
| --- | --- | --- |
| Correo | Mandar el correo diario | Sí, en el CSV (para invitar a actividades del grupo) |
| Alias, nombre y foto de Builder Center | Mostrar el progreso | Nombre sí. Foto solo si el estudiante lo permite |
| Badges ganadas | Contar hacia 7 / 14 / 21 | Sí (ya son públicas en el perfil de Builder Center) |
| Check-ins diarios (visita, lectura, like…) | Calcular rachas | **Solo si el estudiante marca "dejar que mi líder vea mis rachas"** |
| Hora, zona horaria, idioma, frecuencia | Mandar el correo a tiempo | No |

Los check-ins caducan solos a los 400 días (TTL de DynamoDB). Un registro que nunca se confirma se
borra a los 3 días.

## Lo que el estudiante controla

- **Darse de baja en un clic** desde cualquier correo (incluye el botón nativo de Gmail y Yahoo).
- **Pausar** sin perder el progreso.
- **Borrar todos sus datos** desde su panel. Es inmediato y no se puede deshacer.
- Cambiar en cualquier momento si comparte rachas y foto.

## Lo que no se hace

- No se piden contraseñas de nadie. El acceso es por enlaces firmados que caducan.
- No se lee nada privado de Builder Center: solo la API pública que muestra badges ganadas.
- No hay analítica, píxeles de rastreo ni conteo de aperturas en los correos.
- No se comparten datos entre grupos ni con quien mantiene este repositorio.

## La extensión de Chrome (opcional)

Corre solo en `builder.aws.com`. Lo único que envía al coach del grupo es el nombre de la tarea del
día (`visit`, `read` o `like`). No envía URLs, títulos, textos ni datos de otras personas. Se puede
desconectar desde su ventana o generando un código nuevo en el panel (el viejo deja de servir).

## Para el líder

Eres responsable de los datos de tu grupo. Tres cosas prácticas:
1. No subas el CSV a lugares públicos.
2. Si dejas de liderar el grupo, entrega el stack o bórralo (`bbb.py destroy`).
3. Si tu universidad o tu país tienen reglas de datos personales (en Colombia, la Ley 1581 de 2012),
   el aviso de privacidad del formulario es un buen punto de partida, pero revisa si necesitas algo más.
