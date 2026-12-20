# Cuánto cuesta tener el coach en tu grupo

**Resumen:** con 1000 estudiantes recibiendo un correo diario, la cuenta de AWS del líder paga unos
**$4 a $6 al mes**. Con 100 estudiantes, menos de un dólar. Casi todo es Amazon SES; lo demás cabe en
la capa gratuita o cuesta centavos. Lo único fijo que puede tocarte pagar es el dominio del
remitente, si no tienes uno.

Precios consultados el 19 de diciembre de 2026 en `us-east-1`. AWS los cambia: verifica en
[aws.amazon.com/ses/pricing](https://aws.amazon.com/ses/pricing/) y recalcula con:

```bash
python scripts/bbb.py costs -n 300 --cadence daily --plan alacarte
```

## Gastos fijos

| Concepto | Costo | Nota |
| --- | --- | --- |
| Dominio para el remitente | ~$10-15 al año | Solo si no tienes uno. Un subdominio de la universidad sale gratis. |
| Plan de SES | $0 | Essentials y "a la carta" no tienen cuota mensual. No elijas Pro ($105) ni Enterprise ($500): no los necesitas. |
| Function URL, Parameter Store, KMS administrada | $0 | |
| Todo lo demás cuando no hay estudiantes | ~$0 | Es serverless: sin uso, no hay cobro. |

## Gastos variables (al mes, sin capa gratuita)

| Estudiantes | Diario · Essentials | Diario · a la carta | Lunes a viernes · a la carta | Semanal · a la carta |
| ---: | ---: | ---: | ---: | ---: |
| 50 | $0.38 | $0.27 | $0.23 | $0.14 |
| 100 | $0.69 | $0.48 | $0.39 | $0.21 |
| 300 | $1.94 | $1.31 | $1.04 | $0.50 |
| 1000 | $6.32 | $4.21 | $3.30 | $1.50 |

Para 1000 estudiantes con correo diario son unos 35.000 correos al mes (incluye el 30 % que activa el
"último aviso" en los días de racha en riesgo, confirmaciones y el resumen semanal del líder). Desglose:

| Servicio | Al mes | Por qué |
| --- | ---: | --- |
| Amazon SES (Essentials, $0.16 / 1000) | $5.64 | 35.270 correos. Sin adjuntos, así que no hay cargo por GB. |
| Amazon SES (a la carta, $0.10 / 1000) | $3.53 | Mismo volumen. |
| AWS Lambda (arm64) | $0.26 | Un scheduler cada hora y la web. Normalmente lo cubre la capa gratuita. |
| DynamoDB on-demand | $0.17 | Check-ins, perfiles, badges. Normalmente lo cubre la capa gratuita. |
| CloudWatch Logs | $0.25 | Retención de 30 días. |
| EventBridge Scheduler | $0.00 | 744 ejecuciones; la capa gratuita da 14 millones. |
| **Total** | **$6.32 / $4.21** | **≈ medio centavo por estudiante al mes** |

### Essentials o a la carta

Desde el 21 de julio de 2026, las cuentas (o regiones) que no han usado SES desde junio de 2025
arrancan en el plan **Essentials** ($0.16 por 1000). Puedes cambiar a **a la carta** ($0.10 por 1000)
desde la consola de SES. AWS dice que el primer cambio, si te pusieron Essentials por defecto, aplica de
inmediato. Este bot no usa nada de lo que Essentials incluye de más, así que a la carta es más barato
para este caso.

### Capa gratuita

- Cuentas de AWS nuevas: hasta **$200 en créditos** durante los primeros 6 meses, que sirven para SES.
  Con eso, un grupo de 1000 estudiantes no paga nada en ese periodo.
- La capa gratuita de SES de 3000 correos al mes **ya no existe** para clientes nuevos desde julio de 2026.
- Lambda y DynamoDB suelen quedar dentro de sus cupos gratuitos con estos volúmenes.

## Lo que limita de verdad (y no es plata)

1. **Sandbox de SES.** Una cuenta nueva solo puede escribir a correos verificados, 200 al día y 1 por
   segundo. Para el grupo real hay que pedir acceso de producción (`bbb.py ses-request`). AWS puede
   pedir más detalle o negarlo si la cuenta es muy nueva.
2. **Tasa de envío.** En producción empiezas con unos 14 correos por segundo: 1000 correos salen en
   ~72 segundos. El scheduler respeta la tasa de tu cuenta y tiene 15 minutos por corrida.
3. **Concurrencia de Lambda en cuentas nuevas.** Algunas cuentas arrancan con 10 ejecuciones
   simultáneas. Para este bot alcanza; si el día de lanzamiento entran 300 personas a la vez, algunas
   verán un error y podrán reintentar.
4. **La API pública de Builder Center no está documentada.** El bot la consulta una vez al día por
   estudiante y con reintentos. Si AWS la cambia o la limita, se rompe la sincronización de badges (no
   los correos). El arreglo va en `src/badgecore/builder_api.py`.
5. **Entregabilidad.** Sin DKIM, SPF y DMARC, y con un remitente de Gmail, buena parte de los correos
   termina en spam. Eso se arregla configurando bien el dominio, no pagando más.

## Cómo bajar costos si hace falta

- Frecuencia "lunes a viernes" por defecto: −22 %.
- Frecuencia semanal por defecto: −65 % (pero las rachas diarias se sostienen peor).
- Desactivar "último aviso" (es opcional por estudiante).
- Cambiar SES a "a la carta": −33 %.
