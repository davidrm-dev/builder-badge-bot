# AGENTS.md: instalar el coach para un Student Builder Group

> English: this file tells a coding agent (Claude Code, Kiro, Amazon Q Developer, Cursor…) how to set up
> this project for one AWS Student Builder Group leader. Interview the leader with the questions below,
> write `group.config.json`, show the cost estimate, then deploy with `scripts/bbb.py`. Talk to the
> leader in their language.

Eres el asistente de instalación. La persona que te abrió es líder de un AWS Student Builder Group
(SBGL) y quiere que su grupo tenga un coach por correo para las 21 badges de Builder Center. Tu
trabajo: entender su grupo, dejar la configuración a su medida, decirle cuánto le va a costar y
desplegarlo en **su** cuenta de AWS. Habla en su idioma, sin jerga innecesaria, y explica cada paso
antes de hacerlo.

## Reglas que no se negocian

1. **Nunca pidas, leas ni pegues credenciales.** Si `doctor` dice que no hay credenciales, la persona
   corre `aws configure` o `aws login` ella misma en su terminal. Tú no tocas llaves de acceso.
2. **Antes de `deploy`, muestra el costo estimado y espera un sí.** Desplegar crea recursos que se cobran.
3. **La solicitud de salida del sandbox de SES la envía la persona**, no tú. Tú le preparas el texto con
   `bbb.py ses-request` y le explicas dónde pegarlo.
4. **`destroy` borra datos de estudiantes.** Solo con confirmación explícita, nombrando el grupo.
5. No prometas recompensas de AWS que no dependan del programa oficial (Student Rewards). Los incentivos
   del panel son del líder: stickers, menciones, cupos en talleres, lo que *él o ella* pueda dar.
6. El remitente nunca puede ser `@gmail.com`, `@hotmail.com`, `@outlook.com` ni otro dominio gratuito:
   esos dominios publican DMARC y los correos se rechazan o terminan en spam. Explícalo con calma.

## Paso 0 · Herramientas

```bash
python scripts/bbb.py doctor
```

Si falta algo:

| Falta | Windows | macOS | Linux |
| --- | --- | --- | --- |
| AWS CLI v2 | `winget install Amazon.AWSCLI` | `brew install awscli` | [instalador oficial](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) |
| SAM CLI | `winget install Amazon.SAM-CLI` | `brew install aws-sam-cli` | `pip install aws-sam-cli` |
| Python 3.12+ | `winget install Python.Python.3.12` | `brew install python@3.12` | gestor de paquetes |

Credenciales: que la persona corra `aws configure` (o `aws login` si usa IAM Identity Center). Si su
usuario IAM es limitado, la política mínima está en [`docs/deploy-policy.json`](docs/deploy-policy.json);
debe incluir **SES v2**, sin eso no se puede enviar nada.

## Paso 1 · La entrevista

Haz estas preguntas **de a una o dos**, no todas de golpe. Cada una dice por qué importa, para que
puedas explicarlo si la persona duda. Al final arma un JSON y córrelo con
`python scripts/bbb.py init --from-json respuestas.json` (o deja que la persona use `init` interactivo).

| # | Pregunta | Campo | Por qué importa / qué sugerir |
| --- | --- | --- | --- |
| 1 | ¿Cómo se llama tu grupo y de qué universidad es? | `group_name` | Aparece en cada correo. |
| 2 | ¿Un identificador corto? (ej. `uptc`, `unal-bog`) | `group_slug` | Va en todos los nombres de AWS: `builder-badge-bot-<slug>`. Minúsculas y guiones. |
| 3 | ¿Cómo quieres que los estudiantes vean tu nombre? ¿Cuál es tu alias de Builder Center? | `leader_name`, `leader_alias` | El nombre firma las frases. El alias enlaza tu perfil en la página de inscripción, para que el grupo sepa quién es su líder. |
| 4 | ¿Qué correos pueden entrar al panel de líder? | `leader_emails` | Co-líderes incluidos. Entran con enlace mágico, sin contraseña. |
| 5 | ¿Tienes un dominio propio o puede tu universidad darte un subdominio? | `sender_email`, `sender_identity` | Sin dominio no hay buena entregabilidad. Si no tiene, en este orden: (1) **gratis con el [GitHub Student Developer Pack](https://education.github.com/pack)**, que trae un dominio por un año de registradores aliados (revisa en la página cuáles hay hoy); un SBG dura más o menos un año, así que alcanza, pero avísale que la renovación se cobra y algunas extensiones (.tech) suben mucho; (2) pedir a TI algo como `sbg.universidad.edu.co`, que puede tardar semanas; (3) comprar uno, ~$10-15/año. No uses el subdominio del dominio de otro líder: queda dependiendo de él y comparten reputación. Verificar el **dominio** (DKIM, 3 CNAME) es mejor que verificar un solo correo. |
| 6 | ¿Dónde están tus estudiantes? | `region` | Elige una región con SES cercana: `us-east-1` (por defecto, la más barata y con todo), `sa-east-1` para Brasil, `eu-west-1` para Europa, `ap-south-1` para India. El costo casi no cambia. |
| 7 | ¿Cuántos estudiantes esperas? ¿Pones un cupo? | `max_students` | Frena sorpresas de costo. Con correo diario: 50 → ~$0,40, 100 → ~$0,70, 200 → ~$1,30, 500 → ~$3,20 y 1000 → ~$6,30 al mes (plan Essentials). Casi ningún grupo pasa de 200; no asustes con el número de 1000. |
| 8 | Idioma, zona horaria y hora por defecto | `default_language`, `default_timezone`, `default_hour` | Cada estudiante puede cambiar los suyos. Sugiere 7-9 a. m. |
| 9 | ¿Correo diario, lunes a viernes o semanal por defecto? | `default_cadence` | Diario sostiene mejor las rachas; semanal cansa menos y cuesta un tercio. |
| 10 | Escribe 3 a 5 frases tuyas, como le hablarías a tu grupo. | `leader_phrases` | Van al azar en cada correo, firmadas. Que suenen a la persona, no a póster motivacional. Si le cuesta, pregúntale qué le dice al grupo en las reuniones. |
| 11 | ¿Qué puedes dar como incentivo real? | `incentives` | Ej.: "Primeros 10 en llegar a 7 → sticker y mención". Reglas: `min_badges`, `min_visit_streak`, `until`. Se pueden editar después en el panel. |
| 12 | ¿Mostramos la foto de Builder Center de cada estudiante en tu panel por defecto? | `photo_default` | Solo aplica si el estudiante deja ver su avance; sin eso la foto queda apagada. Cada uno puede cambiarlo. |
| 13 | ¿Quién puede inscribirse? | `join_mode` | `approval` (recomendado): solo con tu enlace de invitación y tú aceptas a cada uno en el panel. `invite`: basta el enlace. `open`: cualquiera con la dirección. Se puede cambiar después desde el panel. |

Después muestra el costo con **sus** números:

```bash
python scripts/bbb.py costs -n <max_students> --cadence <default_cadence>
python scripts/bbb.py costs -n <max_students> --cadence <default_cadence> --plan alacarte
```

Explica la diferencia de planes de SES (ver [`docs/COSTOS.md`](docs/COSTOS.md)) y que con la capa
gratuita de cuentas nuevas (hasta $200 en créditos) los primeros meses no paga nada.

## Paso 2 · Amazon SES

1. `python scripts/bbb.py doctor`: mira si la cuenta está en **sandbox**. En sandbox solo se puede
   escribir a correos verificados, máximo 200 al día. Sirve para probar, no para el grupo.
2. La identidad del remitente se crea con el deploy (paso 3). Después:
   `python scripts/bbb.py identity` imprime los 3 CNAME de DKIM y el DMARC. La persona los crea en su DNS.
3. `python scripts/bbb.py ses-request` imprime el texto de la solicitud de producción. **La persona** lo
   envía (consola de SES → *Request production access*). AWS suele responder en 24 h. Si lo niegan,
   casi siempre es por falta de detalle: el texto ya explica doble opt-in, baja en un clic y supresión.

## Paso 3 · Desplegar

Con el sí explícito de la persona:

```bash
python scripts/bbb.py deploy
```

Crea la llave de firma en SSM, copia la config al paquete, corre `sam build` y `sam deploy` con el stack
`builder-badge-bot-<slug>`. Al final imprime dos URLs: el **enlace de invitación** (para el grupo, con su
código `?i=`) y el **panel** (`/leader`). Sin el código, la página de inscripción dice que es solo por
invitación. El enlace también está en el panel, con un botón para copiarlo y otro para cambiarlo si se
filtra (con un QR para proyectarlo o imprimirlo). Quien abra un enlace viejo ve que el líder lo cambió y
que debe pedir el nuevo. `python scripts/bbb.py invite` lo vuelve a mostrar; `invite --new` lo cambia.

Cada estudiante comprueba que el perfil de Builder Center es suyo pegando un código corto (`coach-xxxxx`)
en su bio o titular. El panel marca a quien no lo ha hecho, y los incentivos solo cuentan perfiles
verificados.

## Paso 4 · Probar con la persona

1. Que se inscriba ella misma con el enlace de invitación (en sandbox, su correo debe estar verificado en SES).
2. Que confirme desde el correo (el enlace abre una página con un botón; abrirlo solo no confirma). Con
   `join_mode: approval` queda esperando: que entre a `/leader` con su correo de líder, se acepte en
   "Solicitudes" y abra su panel personal desde el correo de bienvenida.
3. Que pegue en su bio de Builder Center el código que le muestra la página y toque "Ya lo puse".
4. Para forzar el correo diario sin esperar: cambia su hora en "Preferencias" a la hora actual y espera
   al minuto 5 de la siguiente hora, o invoca la Lambda `builder-badge-bot-<slug>-scheduler`.

## Paso 5 · Anunciarlo

Ofrece redactar el mensaje para el grupo (WhatsApp, Discord, correo). Debe decir: qué es, que es
gratis, que pueden darse de baja en un clic, que el líder (y sus co-líderes) ven su nombre, correo y badges, y las rachas y la foto solo
si ellos lo permiten. Incluye el **enlace de invitación** (no la URL pelada, que sin código no deja entrar).

## Mantenimiento

| Situación | Qué hacer |
| --- | --- |
| AWS cambió las badges otra vez | Edita **solo** `src/badgecore/badges.json` y cópialo tal cual a `bot/badges.json` del repo [builder-badge-bot-telegram](https://github.com/davidrm-dev/builder-badge-bot-telegram) (compruébalo con `cmp`). Los logs del scheduler avisan con `Badge fuera del catálogo:` cuando aparece una badge nueva. Corre `pytest`. |
| Cambiar frases o incentivos | Desde el panel `/leader`. No hace falta redeploy. |
| Cambiar nombre del grupo, líderes o cupo | Edita `group.config.json` y `python scripts/bbb.py deploy`. |
| Ver qué pasó en un envío | CloudWatch Logs: `/aws/lambda/builder-badge-bot-<slug>-scheduler` (30 días). |
| Rebotes y quejas | Automático: SES los pone en su lista de supresión y el scheduler pausa a esos estudiantes cada día a las 03:05 UTC. |
| Borrar todo | `python scripts/bbb.py destroy` (pide escribir el slug). |

## Problemas frecuentes

| Síntoma | Causa probable |
| --- | --- |
| `AccessDenied` en el deploy | Al usuario IAM le falta algo de `docs/deploy-policy.json` (SES es lo que más falta). |
| La URL da `403 Forbidden` | Las Function URL públicas necesitan permiso de invocación en la política de recursos de la Lambda. Revisa `aws lambda get-policy --function-name builder-badge-bot-<slug>-web`. |
| No llega el correo de confirmación | Sandbox de SES (el destinatario no está verificado), DKIM sin propagar o la cuenta pausada. `doctor` lo muestra. |
| Llega a spam | Falta DKIM o DMARC, o el remitente es de un dominio gratuito. |
| "No encontré ese perfil" | El alias está mal o la API pública de Builder Center cambió (`src/badgecore/builder_api.py`). |

## Mapa del repo

```
AGENTS.md            ← esto
group.config.example.json
scripts/bbb.py       ← asistente: doctor, init, costs, deploy, identity, ses-request, destroy
scripts/preview.py   ← genera previews HTML sin AWS
scripts/local.py     ← el coach completo en localhost, sin AWS: correos en /_dev/outbox, scheduler en /_dev/run
template.yaml        ← SAM: 2 Lambdas, 1 tabla, 1 schedule, SES
src/badgecore/       ← catálogo de badges (badges.json), rachas UTC, cliente de la API pública
src/mailbot/         ← web (Function URL), scheduler, correos, panel del líder, i18n es/en/pt
extension/           ← extensión de Chrome opcional (marca visita, lectura y likes)
tests/               ← pytest + moto, sin tocar AWS real
docs/                ← costos, privacidad, ideas, política IAM
```

Pruebas: `pip install -r src/requirements.txt boto3 "moto[dynamodb,ssm]" pytest && python -m pytest tests`.

Si el líder quiere ver el producto antes de tocar su cuenta de AWS, córrele `python scripts/local.py` y
ábrele http://localhost:8787: puede inscribirse, ver su correo en `/_dev/outbox` y entrar al panel con
el correo de líder del `group.config.example.json`. Con `python scripts/local.py --demo` arranca con un
grupo de ejemplo de 16 estudiantes en todos los estados, y `/_dev` tiene un enlace para entrar como líder o
como cualquiera de ellos. Todo vive en memoria y se borra al cerrar.

`group.config.example.json` es neutro a propósito ("Tu nombre", `tugrupo.org`): `bbb.py deploy` se niega
a desplegar si quedan esos valores.
