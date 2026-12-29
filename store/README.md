# Publicar la extensión en la Chrome Web Store

Aquí está todo lo que pide la tienda. Lo publica **una sola persona** y sirve para todos los grupos: cada
estudiante la conecta con el coach de su grupo desde su página «Mi avance».

| Qué | Dónde |
| --- | --- |
| Paquete para subir | `python scripts/bbb.py ext-zip` → `store/dist/builder-badge-coach-<versión>.zip` |
| Ícono de la tienda (128×128) | `extension/icon128.png` |
| Capturas (1280×800) | `store/images/es-1-popup.png`, `es-2-connect.png`, `es-3-privacy.png` (y `en-…` para la ficha en inglés) |
| Mosaico promocional pequeño (440×280) | `store/images/es-promo-440x280.png` / `en-promo-440x280.png` |
| Política de privacidad | `docs/EXTENSION-PRIVACIDAD.md` (enlace abajo) |

## Pasos

1. **Cuenta de desarrollador.**
   - Entra a <https://chrome.google.com/webstore/devconsole> con la cuenta de Google que va a ser dueña de la
     extensión.
   - Acepta el acuerdo y paga el registro, que es un solo pago de USD 5. Lo hace la persona dueña de la cuenta.
   - Verifica el correo de contacto.
2. **Subir el paquete.** En *Elementos* → *Nuevo elemento*, sube el `.zip`.
3. **Ficha de la tienda** (*Store listing*). Copia los textos de abajo, elige la categoría *Educación*, sube el
   ícono, las capturas y el mosaico. Agrega el idioma *English* y pega la versión en inglés con las imágenes `en-…`.
4. **Privacidad** (*Privacy*). Copia el propósito único, las justificaciones y las respuestas de datos.
5. **Distribución.**
   - Para empezar, recomiendo visibilidad *No listada*: solo la encuentra quien tenga el enlace, que es lo que
     reciben los estudiantes desde el coach. Luego se puede pasar a *Pública*.
   - Países: todos.
6. **Enviar a revisión.** Google suele tardar de unos días a un par de semanas. El permiso amplio
   `https://*.on.aws/*` puede alargar la revisión; la justificación de abajo lo explica.
7. **Cuando esté aprobada**, pasa el enlace de la tienda: la página del coach cambia los cinco pasos por un
   botón «Agregar a Chrome».

## Política de privacidad (URL)

`https://github.com/davidrm-dev/builder-badge-bot/blob/main/docs/EXTENSION-PRIVACIDAD.md`

Esa dirección funciona cuando el PR se una a `main`. Mientras tanto, usa la de la rama:
`https://github.com/davidrm-dev/builder-badge-bot/blob/feat/email-edition-sbgl/docs/EXTENSION-PRIVACIDAD.md`

---

## Ficha en español

**Nombre:** Builder Badge Coach

**Resumen** (viene del manifiesto, 132 caracteres máximo):
Marca tu visita, tus likes y tus lecturas en AWS Builder Center para el coach de badges de tu grupo. No es de AWS.

**Descripción:**

```
Para estudiantes de un AWS Student Builder Group que usan el coach de badges de su grupo.

Las rachas de AWS Builder Center (visitar, leer, dar like) cuentan días seguidos, y marcarlas a mano se olvida. Esta extensión lo hace por ti mientras usas Builder Center como siempre:

• Visita: abriste Builder Center con tu sesión iniciada (una vez al día).
• Lectura: abriste un artículo y te quedaste al menos 30 segundos.
• Like: tocaste «Me gusta».

Cada vez le avisa al coach de tu grupo qué tarea hiciste, y tus rachas quedan al día en tu página y en el correo diario.

Cómo conectarla: abre tu página «Mi avance» del coach (el enlace de tu correo) y toca «Conectar la extensión». No hay que copiar códigos.

Privacidad: solo envía el nombre de la tarea («visit», «read» o «like»), cuántos días llevan tus rachas de visitas y likes en AWS (una vez al día) y tu código de conexión, y solo a la dirección del coach de tu grupo. Nunca envía lo que lees, tus comentarios ni datos de otras personas. Solo corre en builder.aws.com y en la página del coach.

La hace la comunidad de AWS Student Builder Groups. No es un producto de Amazon Web Services ni está afiliada a AWS.

En el celular Chrome no acepta extensiones: ahí el coach marca tu visita con el botón del correo o con el acceso directo de la pantalla de inicio.
```

**Categoría:** Educación · **Idioma:** Español

## Listing in English

**Name:** Builder Badge Coach

**Summary:** the store takes it from the manifest, so for now the English listing shows the Spanish one. To have it in English, the extension needs `_locales/` (a later change).

**Description:**

```
For AWS Student Builder Group members who use their group's badge coach.

AWS Builder Center streaks (visiting, reading, liking) count consecutive days, and checking them off by hand is easy to forget. This extension does it for you while you use Builder Center as usual:

• Visit: you opened Builder Center while signed in (once a day).
• Read: you opened an article and stayed at least 30 seconds.
• Like: you clicked "Like".

Each time it tells your group's coach which task you did, so your streaks stay up to date on your page and in the daily email.

How to connect it: open your coach's "My progress" page (the link in your email) and click "Connect the extension". No codes to copy.

Privacy: it only sends the task name ("visit", "read" or "like"), how many days your AWS visit and like streaks have (once a day) and your connection code, and only to your group's coach address. It never sends what you read, your comments or anyone else's data. It only runs on builder.aws.com and on your coach page.

Made by the AWS Student Builder Group community. Not an Amazon Web Services product and not affiliated with AWS.

Chrome on phones doesn't support extensions: there the coach logs your visit from the email button or the home-screen shortcut.
```

> The extension's own screens are in Spanish for now; the English listing explains it for groups in other countries.

---

## Pestaña de privacidad

**Propósito único** (*Single purpose*):

```
Llevar las rachas de AWS Builder Center del estudiante en el coach de badges de su grupo: detecta la visita diaria, la lectura de un artículo y los likes en builder.aws.com y le avisa al coach qué tarea se hizo.
```

**Justificación de permisos:**

| Permiso | Justificación |
| --- | --- |
| `storage` | Guarda en el navegador la dirección del coach del grupo, el código de conexión del estudiante y qué tareas ya se enviaron hoy, para no repetirlas. |
| `https://builder.aws.com/*` | Los scripts de contenido corren solo en Builder Center. Uno detecta la visita con sesión iniciada, la lectura de un artículo (30 s) y el clic en «Me gusta». Otro (`progress.js`, en el mundo de la página) lee una vez al día el avance del propio usuario en sus badges de racha, como lo hace su perfil, para que la racha del coach coincida con la de AWS. No lee ni envía el contenido de la página, y la sesión no sale de la página. |
| `https://*.on.aws/*` | Cada grupo despliega su propio coach en su cuenta de AWS, en una dirección de AWS Lambda (`<id>.lambda-url.<región>.on.aws`) que no se conoce de antemano. El permiso deja enviar la tarea a la dirección que el estudiante conectó y mostrar el botón «Conectar la extensión» en su página del coach. Chrome no permite un comodín en medio del dominio, por eso no puede ser más estrecho; el código solo actúa en direcciones `*.lambda-url.*.on.aws`. |
| `http://localhost/*`, `http://127.0.0.1/*` (opcionales) | Solo para quien prueba el coach en su computador (`scripts/local.py`). Se piden al conectarse a una dirección local y no vienen activados. |

**Código remoto** (*Remote code*): No. Todo el código va dentro del paquete.

**Uso de datos** (*Data usage*). Marca:

- **Actividad del usuario** (*User activity*): se detecta el clic en «Me gusta» y que se abrió Builder Center o un artículo, y se lee el avance del propio usuario en sus badges de racha. Solo se envían el nombre de la tarea y los días de racha.
- **Información de autenticación** (*Authentication information*): el código de conexión con el coach del grupo.

Y las tres certificaciones:

- No vendo ni transfiero datos a terceros fuera de los casos permitidos.
- No los uso ni transfiero para fines que no tengan que ver con el propósito único.
- No los uso para determinar solvencia ni para préstamos.
