# Notas de instructor: qué está bien, qué cambiaría y qué falta

Lo escribí pensando en los estudiantes que lo van a usar.

## Lo que ya está bien encaminado

- **El problema es real.** Las 21 badges toman más de 90 días y casi todas son rachas. La gente no
  falla por falta de ganas sino por olvido, y un recordatorio a la hora correcta resuelve eso.
- **Email en vez de Telegram para LATAM** es la decisión correcta. Todos tienen correo universitario y
  nadie tiene que instalar nada.
- **Que cada líder lo hospede** reparte el costo: nadie carga con 1000 personas solo.

## Lo que cambié porque AWS cambió las reglas (11 de diciembre de 2026)

1. **Las rachas de comentarios ya no existen.** AWS las retiró, junto con Meaningful Contributor,
   Valued Creator y Conversation Starter, porque premiaban el volumen. Las nuevas son Avid Reader
   (20 artículos), Builder on the Go (app móvil), Poll Participant, 4 semanas de encuestas, y las
   rachas de 45 días de visitas y de likes. El bot de Telegram y la edición email ya usan este catálogo.
2. **Las rachas se cuentan en UTC.** En Bogotá o Lima el día de racha se cierra a las **7 p. m.**; en
   Ciudad de México a las 6 p. m.; en São Paulo a las 9 p. m. Quien entra a las 10 de la noche cree que
   cumplió y pierde la racha. Por eso cada correo dice a qué hora *suya* se le cierra el día, y el
   "último aviso" opcional llega unas 3 horas antes.

## Riesgos que hay que decirles a los estudiantes

- **Inflar actividad puede costar las recompensas.** La FAQ de Builder Center prohíbe
  manipular funciones o contenido, y los perfiles suspendidos pierden lo ganado. Los grupos de
  "yo te doy like y tú me das like" o de cambiar votos de wishes son exactamente lo que AWS acaba de
  limpiar. El coach nunca debe empujar a eso; los textos de las badges ya lo dicen.
- **Sin verificación de estudiante no hay premio.** Student Rewards exige verificar el estatus con
  SheerID y completar el perfil. Marcar "soy estudiante" no basta. Muchos lo descubren en la badge 7.
  Conviene que el líder lo revise en la primera reunión.
- **El voucher es para Cloud Practitioner** y tiene vigencia. Las badges no enseñan para el examen;
  el premio de bienvenida (12 meses de Skill Builder) sí.

## Cambios que recomiendo (en orden de impacto)

1. **"Artículo de la semana" elegido por el líder.** Hoy la tarea diaria "lee un artículo" es
   genérica. Si el líder elige uno por semana desde el panel y el correo lo enlaza, la lectura deja de
   ser un trámite: el grupo lee lo mismo y lo discute en la reunión. Es poco código (un campo más en
   los ajustes del grupo) y convierte una racha en aprendizaje compartido.
2. **Incentivos sobre badges, no sobre rachas autodeclaradas.** Las badges las confirma AWS; los
   check-ins los marca cada quien. Si el premio depende de la racha marcada a mano, alguien la va a
   inflar. El panel permite ambas reglas, pero sugiero usar `min_badges`.
3. **Botón "copiar resumen para WhatsApp" en el panel.** En LATAM el grupo vive en WhatsApp. Mandar
   el coach por WhatsApp Business cuesta por mensaje muchísimo más que SES y exige verificar el
   negocio con Meta, así que no lo automatizaría. Un texto listo para que el líder lo pegue el lunes
   ("12 llegaron a 7 badges, felicitaciones a…") logra casi lo mismo y no cuesta nada.
4. **Plan de estudio para el voucher.** Cuando alguien pasa de 14 badges, el correo podría empezar a
   sugerir módulos de Cloud Practitioner en Skill Builder. Así el voucher llega con la persona lista
   para usarlo.
5. **Modo hospedado para líderes sin AWS.** Lo más difícil para un líder no es el costo ($1-6 al mes)
   sino conseguir un dominio y la aprobación de SES. Si varios grupos no lo logran, valdría la pena que
   tú hospedes una instancia con varios grupos para ellos, y que el auto-hospedaje quede para quien quiera.

## La extensión de Chrome

Tienes razón en que puede sentirse invasiva. La dejé con lo mínimo: solo corre en `builder.aws.com`,
solo envía "visita", "lectura" o "like" del día, y se desconecta con un clic. Aun así:

- Depende de cómo AWS dibuja su página (botones "Me gusta", "Iniciar sesión"). Si cambian la interfaz,
  deja de detectar sin avisar. Es una ayuda, no la fuente de verdad.
- Publicarla en la Chrome Web Store exige política de privacidad y revisión. Para empezar, que el
  líder la reparta como "cargar descomprimida" a quien la pida.
- Mi recomendación: lanzar sin ella, ver si la gente olvida marcar los check-ins, y solo entonces
  ofrecerla.

## Auto-ajustes que ya hace el sistema

- Quien lleva **10 días sin marcar nada** pasa solo de correo diario a semanal, con un aviso y un
  enlace para volver. Menos correos ignorados significa menos quejas de spam y mejor reputación del remitente.
- Rebotes y quejas desactivan al estudiante automáticamente.
- Si la racha marcada ya pasó una meta (por ejemplo, 8 días de visitas) pero AWS todavía no otorga la
  badge, el correo apunta a la siguiente meta en vez de repetir la que ya se cumplió.
- El cupo diario de inscripciones y el cupo total frenan sorpresas de costo o abuso del formulario.

## Lo que no puede saber el bot (y conviene decirlo)

AWS publica las badges ganadas, no el avance interno ("vas 12 de 45 días"). Ese avance solo lo ve cada
estudiante en su propio perfil con la sesión iniciada. Por eso las rachas del coach son las que marca
cada quien (o la extensión). El panel lo dice para que nadie las tome como dato oficial.
