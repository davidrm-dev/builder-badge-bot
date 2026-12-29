# Qué datos se guardan y quién los ve

Cada grupo corre el coach en **la cuenta de AWS de su líder**. No hay una base central: lo que se
guarda de un estudiante vive en la tabla DynamoDB `builder-badge-bot-<slug>` de ese grupo y en ningún
otro lado.

## Lo que se guarda

| Dato | Para qué | ¿Lo ve el líder? |
| --- | --- | --- |
| Correo | Mandar el correo diario | Sí, el líder y sus co-líderes: en Solicitudes y en el CSV (para invitar a actividades del grupo) |
| Alias, nombre y foto de Builder Center | Mostrar el progreso | Nombre sí. Foto solo si el estudiante lo permite |
| Badges ganadas | Contar hacia 7 / 14 / 21 | Sí (ya son públicas en el perfil de Builder Center) |
| Check-ins diarios (visita, lectura, like…) | Calcular rachas | **Solo si el estudiante marca "dejar que mi líder vea mis rachas"** |
| Hora, zona horaria, idioma, frecuencia | Mandar el correo a tiempo | No |
| Si comprobó que el perfil es suyo (código en la bio) | Que nadie se inscriba con el perfil de otra persona | Sí, como "Perfil verificado" |
| Historial del panel (quién aceptó, quitó o felicitó) | Que los co-líderes sepan quién hizo qué | Sí; se borra solo a los 90 días |

Los check-ins caducan solos a los 400 días (TTL de DynamoDB). Un registro que nunca se confirma se
borra a los 3 días. Una solicitud que el líder no responde se borra a los 14 días (y se le avisa). Quien se
da de baja sale del panel del líder enseguida y sus datos se borran a los 30 días. Si el líder rechaza una
solicitud o saca a alguien del grupo, se le avisa por correo y sus datos se borran en ese momento.

## Lo que el estudiante controla

- **Darse de baja en un clic** desde cualquier correo (incluye el botón nativo de Gmail y Yahoo).
- **Pausar** sin perder el progreso.
- **Borrar todos sus datos** desde su panel. Para que un correo reenviado no baste, se confirma con un
  enlace que llega al correo y dura 24 horas. Después es inmediato y no se puede deshacer.
- Cambiar en cualquier momento si comparte rachas y foto.

## Lo que no se hace

- No se piden contraseñas de nadie. El acceso es por enlaces firmados que caducan.
- No se lee nada privado de Builder Center: solo el perfil público (nombre, foto, badges ganadas y la bio, donde se busca el código de verificación).
- No hay analítica, píxeles de rastreo ni conteo de aperturas en los correos.
- Las páginas no cargan nada de terceros (ni fuentes de Google): solo las fotos de perfil, desde Builder Center.
- Este coach lo hace el grupo. No es un producto oficial de AWS.
- No se comparten datos entre grupos ni con quien mantiene este repositorio.

## La extensión de Chrome (opcional)

Corre solo en `builder.aws.com`. Al coach del grupo le envía el nombre de la tarea del día
(`visit`, `read` o `like`) y, una vez al día, cuántos días llevan tus rachas de visitas y de likes en AWS,
con su fecha. El detalle está en [EXTENSION-PRIVACIDAD.md](EXTENSION-PRIVACIDAD.md). No envía URLs, títulos, textos ni datos de otras personas. Se puede
desconectar desde su ventana o generando un código nuevo en el panel (el viejo deja de servir).

## Para el líder

Eres responsable de los datos de tu grupo. Tres cosas prácticas:
1. No subas el CSV a lugares públicos.
2. Si dejas de liderar el grupo, entrega el stack o bórralo (`bbb.py destroy`).
3. Si tu universidad o tu país tienen reglas de datos personales (en Colombia, la Ley 1581 de 2012),
   el aviso de privacidad del formulario es un buen punto de partida, pero revisa si necesitas algo más.
