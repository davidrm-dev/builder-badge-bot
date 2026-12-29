# Builder Badge Coach

[English](README.en.md)

Un coach por correo para que los estudiantes de un **AWS Student Builder Group** lleguen a las 21
badges de AWS Builder Center, que dan $10 y $20 en créditos y un voucher de $100 para AWS Certified
Cloud Practitioner.

Cada estudiante recibe un correo a la hora que elige con lo que le toca hoy, cuánto le falta para el
siguiente premio y **a qué hora suya se le cierra el día de racha**. Desde diciembre de 2026 AWS cuenta
las rachas en UTC, y en Bogotá eso es a las 7 de la noche. El líder del grupo tiene un panel con la
foto y el avance de cada uno, incentivos propios y sus frases en los correos.

Lo instala cada líder en su propia cuenta de AWS. Cuesta unos **$4-6 al mes con 1000 estudiantes**
y menos de $1 con 100 ([desglose](docs/COSTOS.md)).

## Instalar en tu grupo

La forma fácil: abre esta carpeta con un agente (Claude Code, Kiro, Amazon Q Developer). El agente lee
[`AGENTS.md`](AGENTS.md), te hace las preguntas necesarias sobre tu grupo, te muestra el costo y lo
despliega. Si prefieres hacerlo a mano:

```bash
python scripts/bbb.py doctor     # ¿tengo todo? ¿SES está en sandbox?
python scripts/bbb.py init       # preguntas sobre tu grupo → group.config.json
python scripts/bbb.py costs -n 300
python scripts/bbb.py deploy     # imprime la URL de inscripción y la de tu panel
python scripts/bbb.py identity   # registros DNS para que tus correos no caigan en spam
python scripts/bbb.py ses-request
```

Necesitas: Python 3.12+, AWS CLI v2, SAM CLI, una cuenta de AWS y un dominio (o subdominio de tu
universidad) para el remitente.

## Qué hay adentro

```
           estudiante ── formulario ──▶ Lambda "web" (Function URL) ◀── panel del líder
                                            │
EventBridge Scheduler (cada hora) ─▶ Lambda "scheduler" ─▶ Amazon SES ─▶ correo diario
                                            │
                              DynamoDB (una tabla por grupo) ◀── API pública de Builder Center
```

| Pieza | Para qué |
| --- | --- |
| `src/badgecore/badges.json` | Las 21 badges vigentes (y las retiradas). Si AWS las cambia, se edita solo este archivo y se copia tal cual a `bot/badges.json` del [bot de Telegram](https://github.com/davidrm-dev/builder-badge-bot-telegram). |
| `src/mailbot/` | Inscripción con doble confirmación, panel del estudiante, panel del líder, correos en es/en/pt. |
| `template.yaml` | Un stack `builder-badge-bot-<grupo>` con 2 Lambdas, 1 tabla, 1 schedule y SES. |
| `scripts/bbb.py` | El asistente de instalación. Solo usa la librería estándar. |
| `extension/` | Extensión de Chrome **opcional** que marca la visita, la lectura y los likes. |

El bot de Telegram original vive aparte, en [davidrm-dev/builder-badge-bot-telegram](https://github.com/davidrm-dev/builder-badge-bot-telegram): un servicio central que nadie tiene que instalar.

## Para el estudiante

- Se inscribe con su correo y su alias de Builder Center; confirma desde el correo.
- Cada correo trae sus 21 casillas, su racha, la próxima badge que le conviene y una frase de su líder.
- Crea imágenes para Instagram con su avance, su racha, su última badge o su logro al llegar a 21.
- En su panel marca lo que hizo (o lo marca la extensión), cambia hora, frecuencia e idioma, pausa
  o borra todo.
- Decide si su líder ve sus rachas y su foto. Las badges ya son públicas en su perfil.

## Para el líder

- Ve a todo el grupo: foto, X/21, racha y estado (al día, en riesgo, sin actividad).
- Quienes ya llegaron a 21 salen destacados, con una imagen para felicitarlos. Solo se nombra a quien deja ver su avance.
- Filtra por mes de ingreso, busca y descarga CSV.
- Crea incentivos ("primeros 10 en llegar a 7 → sticker") y felicita por correo a quien los cumple.
- Escribe sus frases; cada correo lleva una al azar con su nombre.
- Recibe un resumen los lunes.

## Documentos

- [Costos fijos y variables](docs/COSTOS.md)
- [Qué datos se guardan](docs/PRIVACIDAD.md)
- [Notas de instructor: riesgos y mejoras](docs/IDEAS.md)
- [Política IAM mínima](docs/deploy-policy.json)

## Desarrollo

```bash
pip install -r src/requirements.txt boto3 "moto[dynamodb,ssm]" pytest
python -m pytest tests            # edición email
python scripts/preview.py         # genera preview/ con las páginas y el correo de ejemplo
python scripts/local.py           # el coach completo en http://localhost:8787, sin AWS (DynamoDB simulado)
```

## Licencia

MIT. Ver [LICENSE](LICENSE). Proyecto comunitario; no es un producto de AWS ni está afiliado a Amazon.
