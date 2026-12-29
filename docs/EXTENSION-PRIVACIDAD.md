# Privacidad de la extensión Builder Badge Coach

*English below.*

Builder Badge Coach es una extensión opcional para estudiantes de un AWS Student Builder Group que usan el
coach de badges de su grupo. No es un producto de Amazon Web Services ni está afiliada a AWS.

## Qué hace

En `builder.aws.com` detecta tres cosas:

- que abriste Builder Center con tu sesión iniciada (una vez al día),
- que abriste un artículo y te quedaste al menos 30 segundos,
- que tocaste un botón de "Me gusta".

Cuando pasa una de ellas, le envía al coach de tu grupo el nombre de la tarea (`visit`, `read` o `like`).
El coach la guarda con la fecha para llevar tus rachas.

Además, una vez al día lee **tu propio avance** en las badges de racha (visitas, likes, encuesta, artículo
y voto semanales), el mismo que ves en tu perfil (por ejemplo, «81 de 90 días»). Lo pide a Builder Center desde la misma página, con la sesión
que ya tienes abierta. La sesión no sale de la página: la extensión no la guarda ni la envía. Al coach solo le
pasa cuánto lleva cada racha y la fecha, para que tu racha en el coach sea la misma que la de AWS.

## Qué datos envía y a dónde

- **El nombre de la tarea** (`visit`, `read` o `like`).
- **Tus rachas en AWS** (visitas, likes, encuesta, artículo y voto semanales): cuántos días o semanas llevan y
  la fecha, una vez al día.
- **Un código de conexión** que identifica tu inscripción en el coach.

Los envía solo a la dirección del coach de tu grupo, la que conectaste tú desde tu página «Mi avance». Esa
dirección es un servicio que tu líder despliega en su propia cuenta de AWS. Nada va a los autores de la
extensión ni a terceros.

## Qué nunca envía

- El contenido de lo que lees: artículos, comentarios, mensajes.
- Datos de otras personas.
- Tu sesión de Builder Center: se usa solo dentro de la página para leer tu avance.
- Tu historial de navegación ni lo que haces en otros sitios. La extensión solo corre en `builder.aws.com` y
  en la página del coach de tu grupo.

## Qué guarda en tu navegador

En el almacenamiento local de la extensión (`chrome.storage.local`): la dirección del coach, tu código de
conexión y qué tareas ya se enviaron hoy, para no repetirlas. Se borra al quitar la extensión.

## Lo que no hace

- No vende ni comparte datos.
- No los usa para publicidad ni para nada distinto de tus rachas en el coach.
- No descarga ni ejecuta código remoto.

## Cómo dejar de usarla

- Para desconectarla, toca «Cambiar código» en la ventana de la extensión.
- Para que tu código anterior deje de servir, toca «Generar otro código» en tu página del coach.
- También puedes quitar la extensión desde `chrome://extensions`.

Lo que el coach guarda de ti, y cómo borrarlo, está en [PRIVACIDAD.md](PRIVACIDAD.md).

---

# Builder Badge Coach extension privacy

Builder Badge Coach is an optional extension for AWS Student Builder Group members who use their group's
badge coach. It is not an Amazon Web Services product and is not affiliated with AWS.

**What it does.** On `builder.aws.com` it detects three things:

- that you opened Builder Center while signed in (once a day),
- that you opened an article and stayed at least 30 seconds,
- that you clicked a "Like" button.

When one of them happens, it sends the task name (`visit`, `read` or `like`) to your group's coach, which
stores it with the date to track your streaks.

Once a day it also reads **your own progress** on the streak badges (visits, likes, and the weekly poll,
article and vote), the same numbers your profile shows (for example, "81 of 90 days"). It asks Builder Center from the page itself, with the session you
already have open. The session never leaves the page and the extension doesn't store or send it. The coach
only gets each streak's count and the date, so your streak in the coach matches AWS's.

**What it sends and where.** It sends three things:

- the task name,
- your streaks on AWS (visits, likes, and the weekly poll, article and vote): how many days or weeks, and the
  date, once a day,
- a connection code that identifies your enrollment in the coach.

They go only to your group's coach address, the one you connected from your "My progress" page. That
address is a service your leader runs in their own AWS account. Nothing goes to the extension's authors or
to third parties.

**What it never sends:**

- The content you read: articles, comments, messages.
- Your Builder Center session: it's only used inside the page to read your progress.
- Anyone else's data.
- Your browsing history. The extension only runs on `builder.aws.com` and on your group's coach page.

**What it stores in your browser.** The coach address, your connection code and which tasks were already
sent today, in `chrome.storage.local`. They are removed when you remove the extension.

**What it doesn't do:**

- No selling or sharing of data.
- No advertising.
- No use beyond your coach streaks.
- No remote code.

**How to stop using it:**

- Click "Cambiar código" in the extension popup to disconnect.
- Click "Make a new code" on your coach page to make the old code useless.
- Or remove the extension at `chrome://extensions`.
