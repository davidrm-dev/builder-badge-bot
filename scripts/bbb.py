#!/usr/bin/env python3
"""Asistente de instalación del Builder Badge Coach para líderes de Student Builder Groups.

Solo usa la librería estándar de Python + AWS CLI + SAM CLI. Pensado para que lo corra una
persona o un agente (Claude Code, Kiro, Q Developer…) siguiendo AGENTS.md.

    python scripts/bbb.py doctor              # revisa herramientas, credenciales y estado de SES
    python scripts/bbb.py init                # preguntas → group.config.json
    python scripts/bbb.py costs -n 300        # cuánto te va a costar al mes
    python scripts/bbb.py deploy              # llave de firma + sam build + sam deploy
    python scripts/bbb.py identity            # registros DNS (DKIM) que debes crear
    python scripts/bbb.py ses-request         # texto para pedir salir del sandbox de SES
    python scripts/bbb.py destroy             # borra todo lo del grupo
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "group.config.json"
EXAMPLE = ROOT / "group.config.example.json"

# Precios de referencia (us-east-1, consultados el 19-dic-2026). Verifica en aws.amazon.com/ses/pricing.
PRICES = {
    "ses_essentials_per_1000": 0.16,  # plan por defecto para cuentas/regiones nuevas desde el 21-jul-2026
    "ses_alacarte_per_1000": 0.10,  # sin cuota fija; se puede cambiar desde la consola de SES
    "lambda_gb_s_arm": 0.0000133334,
    "lambda_per_million_req": 0.20,
    "ddb_write_per_million": 0.625,
    "ddb_read_per_million": 0.125,
    "logs_ingest_per_gb": 0.50,
    "scheduler_per_million": 1.00,
}


# --------------------------------------------------------------------------- utilidades
def sh(cmd: list[str], *, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    exe = shutil.which(cmd[0])
    if not exe:
        raise SystemExit(f"✗ No encuentro '{cmd[0]}'. Instálalo primero (ver AGENTS.md, paso 0).")
    return subprocess.run([exe, *cmd[1:]], check=check, capture_output=capture, text=True)


def aws_json(*args: str, region: str | None = None) -> dict:
    cmd = ["aws", *args, "--output", "json"]
    if region:
        cmd += ["--region", region]
    out = sh(cmd, check=False)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or out.stdout.strip())
    return json.loads(out.stdout or "{}")


def load_config() -> dict:
    if not CONFIG.exists():
        raise SystemExit("✗ Falta group.config.json. Corre primero: python scripts/bbb.py init")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    problems = validate(cfg)
    if problems:
        raise SystemExit("✗ group.config.json tiene problemas:\n  - " + "\n  - ".join(problems))
    return cfg


def validate(cfg: dict) -> list[str]:
    p = []
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,24}", cfg.get("group_slug", "")):
        p.append("group_slug: minúsculas, números y guiones, 2 a 25 caracteres")
    if not cfg.get("leader_emails"):
        p.append("leader_emails: al menos un correo de líder")
    if "@" not in cfg.get("sender_email", ""):
        p.append("sender_email: el remitente que verificarás en SES")
    domain = cfg.get("sender_email", "@").split("@")[-1].lower()
    if domain in {"gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "live.com", "icloud.com"}:
        p.append(f"sender_email: no uses @{domain} como remitente; esos dominios publican DMARC y tus correos "
                 "caerán en spam o serán rechazados. Usa un dominio propio o el de tu universidad.")
    if cfg.get("default_language") not in ("es", "en", "pt"):
        p.append("default_language: es, en o pt")
    if cfg.get("join_mode", "approval") not in ("approval", "invite", "open"):
        p.append("join_mode: approval (invitación + tú aceptas), invite (basta la invitación) u open")
    # Lo que viene en group.config.example.json no puede llegar a producción: el grupo vería "Líder: Tu nombre".
    leftovers = [k for k in ("leader_name", "group_name", "sender_email", "sender_identity")
                 if "tu nombre" in str(cfg.get(k, "")).lower() or "tu universidad" in str(cfg.get(k, "")).lower()
                 or "tugrupo.org" in str(cfg.get(k, "")).lower()]
    leftovers += ["leader_emails"] if any("tugrupo.org" in e.lower() for e in cfg.get("leader_emails") or []) else []
    if leftovers:
        p.append("todavía tiene valores del ejemplo en: " + ", ".join(leftovers) + ". Pon los de tu grupo.")
    return p


def stack_name(cfg: dict) -> str:
    return f"builder-badge-bot-{cfg['group_slug']}"


def ask(question: str, default: str = "") -> str:
    hint = f" [{default}]" if default else ""
    answer = input(f"{question}{hint}: ").strip()
    return answer or default


# --------------------------------------------------------------------------- comandos
WINDOWS_PATHS = {
    "aws": [r"C:\Program Files\Amazon\AWSCLIV2\aws.exe", r"%LOCALAPPDATA%\Programs\Amazon\AWSCLIV2\aws.exe"],
    "sam": [r"C:\Program Files\Amazon\AWSSAMCLI\bin\sam.cmd", r"C:\Program Files\Amazon\AWSSAMCLI\bin\sam.exe"],
}


def installed_but_not_on_path(tool: str) -> str | None:
    """En Windows, winget instala en rutas fijas que una terminal ya abierta todavía no ve."""
    if os.name != "nt":
        return None
    paths = (os.path.expandvars(p) for p in WINDOWS_PATHS.get(tool, []))
    return next((p for p in paths if Path(p).exists()), None)


def cmd_doctor(args) -> None:
    ok = True
    print("Herramientas")
    py_ok = sys.version_info >= (3, 12)
    ok = ok and py_ok
    print(f"  {'✓' if py_ok else '✗'} python: {sys.version.split()[0]}" + ("" if py_ok else " (se necesita 3.12+)"))
    for tool, flag in (("aws", "--version"), ("sam", "--version")):
        exe = shutil.which(tool)
        if exe:
            out = subprocess.run([exe, flag], check=False, capture_output=True, text=True)
            print(f"  ✓ {tool}: {(out.stdout or out.stderr).strip().splitlines()[0]}")
        elif hidden := installed_but_not_on_path(tool):
            ok = False
            print(f"  ✗ {tool}: está instalado ({hidden}) pero esta terminal no lo ve.\n"
                  "    → Cierra la terminal y abre una nueva: el instalador cambió el PATH después de abrirla.")
        else:
            ok = False
            print(f"  ✗ {tool}: no instalado")
    print("Credenciales")
    try:
        ident = aws_json("sts", "get-caller-identity")
        print(f"  ✓ cuenta {ident['Account']} como {ident['Arn'].split('/')[-1]}")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"  ✗ sin credenciales: {exc}\n    → corre 'aws configure' o 'aws login' tú mismo (nunca pegues llaves en el chat).")
        return
    region = (json.loads(CONFIG.read_text(encoding="utf-8")).get("region") if CONFIG.exists() else None) or args.region
    print(f"Amazon SES en {region}")
    try:
        acct = aws_json("sesv2", "get-account", region=region)
        prod = acct.get("ProductionAccessEnabled")
        quota = acct.get("SendQuota", {})
        print(f"  {'✓' if prod else '!'} acceso de producción: {'sí' if prod else 'NO (sandbox)'}")
        print(f"    cupo 24 h: {quota.get('Max24HourSend')} · tasa: {quota.get('MaxSendRate')}/s · "
              f"enviados hoy: {quota.get('SentLast24Hours')}")
        print(f"    estado: {acct.get('EnforcementStatus')}")
        if not prod:
            print("    → En sandbox solo puedes escribir a correos verificados (máx. 200/día).")
            print("      Para el grupo real pide producción: python scripts/bbb.py ses-request")
    except Exception as exc:  # noqa: BLE001
        ok = False
        print(f"  ✗ no puedo leer SES: {exc}\n    → a tu usuario IAM le faltan permisos de SES v2 (ver docs/deploy-policy.json)")
    if CONFIG.exists():
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        problems = validate(cfg)
        print("group.config.json")
        print("  ✓ válido" if not problems else "  ✗ " + "\n  ✗ ".join(problems))
        ok = ok and not problems
    print("\nListo para desplegar." if ok else "\nArregla lo marcado con ✗ antes de desplegar.")


def cmd_init(args) -> None:
    base = json.loads((CONFIG if CONFIG.exists() else EXAMPLE).read_text(encoding="utf-8"))
    if args.from_json:
        base.update(json.loads(Path(args.from_json).read_text(encoding="utf-8")))
    elif sys.stdin.isatty():
        print("Te hago unas preguntas para dejar el bot a la medida de tu grupo. Enter = valor sugerido.\n")
        base["group_name"] = ask("Nombre del grupo", base["group_name"])
        slug = re.sub(r"[^a-z0-9-]+", "-", ask("Identificador corto (va en los nombres de AWS)", base["group_slug"]).lower()).strip("-")
        base["group_slug"] = slug[:25]
        base["leader_name"] = ask("Tu nombre como lo verán los estudiantes", base["leader_name"])
        base["leader_alias"] = ask("Tu alias de Builder Center (para que el grupo sepa quién eres)", base.get("leader_alias", "")).lstrip("@").lower()
        base["leader_emails"] = [e.strip() for e in ask("Correo(s) de líder, separados por coma", ",".join(base["leader_emails"])).split(",") if e.strip()]
        base["sender_email"] = ask("Remitente (de un dominio que controles)", base["sender_email"])
        base["sender_identity"] = ask("¿Qué verifico en SES? dominio (recomendado) o el correo", base["sender_email"].split("@")[-1])
        base["region"] = ask("Región de AWS", base["region"])
        base["default_language"] = ask("Idioma por defecto (es/en/pt)", base["default_language"])
        base["default_timezone"] = ask("Zona horaria por defecto", base["default_timezone"])
        base["max_students"] = int(ask("Cupo máximo de estudiantes", str(base["max_students"])))
        print("¿Quién puede inscribirse? approval = con tu enlace de invitación y tú aceptas a cada uno;")
        print("  invite = basta tener el enlace; open = cualquiera con la dirección.")
        base["join_mode"] = ask("Modo de inscripción", base.get("join_mode", "approval"))
        phrases = ask("Una frase tuya para los correos (Enter para dejar las de ejemplo)", "")
        if phrases:
            base["leader_phrases"] = [phrases]
    problems = validate(base)
    CONFIG.write_text(json.dumps(base, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ Guardé {CONFIG.name}")
    if problems:
        print("! Revisa:\n  - " + "\n  - ".join(problems))


def estimate(students: int, cadence: str, last_call_share: float, plan: str) -> list[tuple[str, float, str]]:
    per_month = {"daily": 30.4, "weekdays": 21.7, "weekly": 4.35}[cadence]
    daily_mails = students * per_month
    extra = students * 30.4 * last_call_share * 0.5  # solo días con racha en riesgo (~la mitad)
    overhead = students * 0.3 + 10  # confirmaciones, incentivos, resumen al líder
    mails = daily_mails + extra + overhead
    ses_rate = PRICES["ses_alacarte_per_1000" if plan == "alacarte" else "ses_essentials_per_1000"]
    ses = mails / 1000 * ses_rate
    lambda_gb_s = (mails * 0.6 + students * 30.4 * 0.4 + 744 * 3) * 0.5  # segundos × GB
    lam = lambda_gb_s * PRICES["lambda_gb_s_arm"] + (students * 30.4 * 4 + 744) / 1e6 * PRICES["lambda_per_million_req"]
    writes = students * 30.4 * 6
    reads = students * 30.4 * 8 + 744 * students / 4
    ddb = writes / 1e6 * PRICES["ddb_write_per_million"] + reads / 1e6 * PRICES["ddb_read_per_million"]
    logs = 0.05 + students * 0.0002
    sched = 744 / 1e6 * PRICES["scheduler_per_million"]
    return [
        (f"Amazon SES ({plan}) · {mails:,.0f} correos", ses, "lo único que crece de verdad con el grupo"),
        ("AWS Lambda (2 funciones, arm64)", lam, "suele quedar dentro de la capa gratuita"),
        ("DynamoDB on-demand", ddb, "suele quedar dentro de la capa gratuita"),
        ("CloudWatch Logs (30 días)", logs, ""),
        ("EventBridge Scheduler (744 ejecuciones)", sched, "capa gratuita: 14 M/mes"),
        ("SSM Parameter Store + KMS (aws/ssm)", 0.0, "parámetro Standard y llave administrada: gratis"),
        ("Function URL (sin API Gateway)", 0.0, "gratis; pagas solo la Lambda"),
    ]


def cmd_costs(args) -> None:
    rows = estimate(args.students, args.cadence, args.last_call, args.plan)
    total = sum(c for _, c, _ in rows)
    print(f"\nEstimado mensual para {args.students} estudiantes · frecuencia {args.cadence} · plan SES {args.plan}\n")
    for name, cost, note in rows:
        print(f"  {name:<52} ${cost:7.2f}  {note}")
    print(f"  {'-' * 52} {'-' * 8}")
    print(f"  {'Total sin capa gratuita':<52} ${total:7.2f}")
    print(f"  {'Por estudiante':<52} ${total / max(args.students, 1):7.4f}")
    print("\n  No incluye el dominio para el remitente (~$10-15/año si no tienes uno).")
    print("  Cuentas nuevas: hasta $200 en créditos de capa gratuita los primeros 6 meses cubren todo esto.\n")


def cmd_deploy(args) -> None:
    cfg = load_config()
    region = cfg["region"]
    slug = cfg["group_slug"]
    param = f"/builder-badge-bot/{slug}/signing-key"
    try:
        aws_json("ssm", "get-parameter", "--name", param, region=region)
        print(f"✓ Llave de firma ya existe ({param})")
    except RuntimeError as err:
        if "ParameterNotFound" not in str(err):  # sin permiso u otro error: no seguir a ciegas
            raise SystemExit(f"✗ No pude leer {param} en SSM:\n  {err}\n"
                             "  → a tu usuario IAM le faltan permisos (ver docs/deploy-policy.json)") from None
        made = sh(["aws", "ssm", "put-parameter", "--name", param, "--type", "SecureString",
                   "--value", secrets.token_urlsafe(48), "--region", region], check=False)
        if made.returncode != 0:
            raise SystemExit(f"✗ No pude crear la llave de firma: {made.stderr.strip()}")
        print(f"✓ Creé la llave de firma en SSM ({param})")
    # La config viaja con el código (sin secretos: solo nombres, correos de líder y frases)
    public = {k: v for k, v in cfg.items() if k not in ("region", "sender_identity")}
    (ROOT / "src" / "group.config.json").write_text(json.dumps(public, ensure_ascii=False, indent=2), encoding="utf-8")
    identity = "" if args.identity_exists else cfg.get("sender_identity", "")
    if identity:
        try:
            aws_json("sesv2", "get-email-identity", "--email-identity", identity, region=region)
            identity = ""  # ya existe en la cuenta: no la creamos en el stack
            print(f"✓ La identidad {cfg.get('sender_identity')} ya existe en SES; el stack no la toca.")
        except RuntimeError:
            pass
    # La extensión viaja con la Lambda para servirla en /extension.zip (src/extension está en .gitignore)
    shutil.copytree(ROOT / "extension", ROOT / "src" / "extension", dirs_exist_ok=True)
    # Carpeta de build corta: en Windows, una ruta de proyecto larga pasa el límite de 260 caracteres
    # cuando pip descomprime dependencias (WinError 206).
    build_dir = Path(tempfile.gettempdir()) / f"bbb-build-{slug}"
    sh(["sam", "build", "--template-file", str(ROOT / "template.yaml"), "--build-dir", str(build_dir)], capture=False)
    sh(["sam", "deploy", "--template-file", str(build_dir / "template.yaml"),
        "--stack-name", stack_name(cfg), "--region", region, "--resolve-s3",
        "--capabilities", "CAPABILITY_IAM", "--no-fail-on-empty-changeset",
        *(["--no-confirm-changeset"] if args.yes else []),
        "--tags", "app=builder-badge-bot", f"group={slug}",
        # SAM no acepta "SenderIdentity=" vacío: sin identidad que crear, se omite y queda el default ("")
        "--parameter-overrides", f"GroupSlug={slug}", f"SenderEmail={cfg['sender_email']}",
        *([f"SenderIdentity={identity}"] if identity else [])], capture=False)
    out = aws_json("cloudformation", "describe-stacks", "--stack-name", stack_name(cfg), region=region)
    outputs = {o["OutputKey"]: o["OutputValue"] for o in out["Stacks"][0].get("Outputs", [])}
    print("\n✓ Desplegado")
    print(f"  Enlace para tu grupo: {invite_url(cfg, outputs.get('SignupUrl', ''))}")
    print(f"  Tu panel:             {outputs.get('LeaderUrl')}")
    if cfg.get("join_mode", "approval") == "approval":
        print("  Quien se inscriba con el enlace te queda esperando en el panel hasta que lo aceptes.")
    print("  Siguiente: python scripts/bbb.py identity   (registros DNS del remitente)")


def invite_code(n: int = 12) -> str:
    """Igual que mailbot.store.new_code: minúsculas y números sin confusos, nada que WhatsApp corte."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "".join(secrets.choice(alphabet) for _ in range(n))


def invite_url(cfg: dict, signup_url: str, renew: bool = False) -> str:
    """Crea (o renueva) el código de invitación en la tabla y devuelve el enlace para el grupo."""
    base = signup_url.rstrip("/")
    if cfg.get("join_mode", "approval") == "open":
        return base + "/"
    expr = "SET invite_code = :c" if renew else "SET invite_code = if_not_exists(invite_code, :c)"
    item = aws_json("dynamodb", "update-item", "--table-name", stack_name(cfg),
                    "--key", json.dumps({"pk": {"S": "GROUP"}, "sk": {"S": "SETTINGS"}}),
                    "--update-expression", expr,
                    "--expression-attribute-values", json.dumps({":c": {"S": invite_code()}}),
                    "--return-values", "ALL_NEW", region=cfg["region"])
    return f"{base}/?i={item['Attributes']['invite_code']['S']}"


def cmd_invite(args) -> None:
    cfg = load_config()
    out = aws_json("cloudformation", "describe-stacks", "--stack-name", stack_name(cfg), region=cfg["region"])
    outputs = {o["OutputKey"]: o["OutputValue"] for o in out["Stacks"][0].get("Outputs", [])}
    url = invite_url(cfg, outputs.get("SignupUrl", ""), renew=args.new)
    print(("✓ Enlace nuevo (el anterior ya no sirve): " if args.new else "Enlace para tu grupo: ") + url)


def cmd_identity(args) -> None:
    cfg = load_config()
    ident = cfg.get("sender_identity") or cfg["sender_email"]
    data = aws_json("sesv2", "get-email-identity", "--email-identity", ident, region=cfg["region"])
    print(f"Identidad: {ident} · verificada: {data.get('VerifiedForSendingStatus')}")
    if "@" in ident:
        print("Es un correo: AWS te mandó un enlace de verificación a esa bandeja. Ábrelo.")
        return
    dkim = data.get("DkimAttributes", {})
    print(f"DKIM: {dkim.get('Status')}\nCrea estos 3 registros CNAME en el DNS de {ident}:")
    for tok in dkim.get("Tokens", []):
        print(f"  {tok}._domainkey.{ident}  CNAME  {tok}.dkim.amazonses.com")
    print(f"Y un DMARC si no tienes:\n  _dmarc.{ident}  TXT  \"v=DMARC1; p=none; rua=mailto:{cfg['leader_emails'][0]}\"")


def cmd_ses_request(args) -> None:
    cfg = load_config()
    text = (
        f"We run a free study-habit coach for the {cfg['group_name']}, an AWS Student Builder Group. "
        f"Students sign up themselves on a page we host, confirm their address through a double opt-in link, "
        f"and receive one email per day (or per week, their choice) with their AWS Builder Center badge progress. "
        f"Expected volume: up to {cfg.get('max_students', 300)} recipients, about {int(cfg.get('max_students', 300)) * 31} emails per month. "
        "Every email has a one-click unsubscribe (List-Unsubscribe + List-Unsubscribe-Post) and a preferences page. "
        "Bounces and complaints go to the SES account-level suppression list and those students are disabled automatically. "
        "We never buy or import lists; only the student's own confirmed address is used."
    )
    print("Texto sugerido para la solicitud de acceso de producción (en inglés, como lo pide AWS):\n")
    print(text)
    print("\nPuedes enviarlo desde la consola de SES (Get set up → Request production access) o con:")
    print(f'  aws sesv2 put-account-details --region {cfg["region"]} --mail-type TRANSACTIONAL '
          f'--website-url <tu URL de inscripción> --use-case-description "<el texto de arriba>" '
          f'--additional-contact-email-addresses {cfg["leader_emails"][0]} --contact-language EN')
    print("\nEsto lo envías tú: es una solicitud a AWS en nombre de tu cuenta.")


def cmd_destroy(args) -> None:
    cfg = load_config()
    prompt = f"Esto borra el stack {stack_name(cfg)}, sus datos y la llave de firma. Escribe el slug para confirmar: "
    if not args.yes and input(prompt) != cfg["group_slug"]:
        raise SystemExit("Cancelado.")
    sh(["sam", "delete", "--stack-name", stack_name(cfg), "--region", cfg["region"], "--no-prompts"], capture=False)
    sh(["aws", "ssm", "delete-parameter", "--name", f"/builder-badge-bot/{cfg['group_slug']}/signing-key",
        "--region", cfg["region"]], check=False)
    print("✓ Borrado.")


def cmd_ext_zip(args) -> None:
    """Empaqueta la extensión para subirla a la Chrome Web Store (archivos en la raíz del .zip)."""
    import zipfile
    src = ROOT / "extension"
    version = json.loads((src / "manifest.json").read_text(encoding="utf-8"))["version"]
    dist = ROOT / "store" / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    out = dist / f"builder-badge-coach-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.iterdir()):
            if f.is_file() and not f.name.startswith("."):
                z.write(f, f.name)
    print(f"✓ Paquete listo: {out.relative_to(ROOT)}")


def main() -> None:
    # La consola de Windows usa cp1252 por defecto y se cae con ✓/✗: forzamos UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("doctor")
    d.add_argument("--region", default="us-east-1")
    i = sub.add_parser("init")
    i.add_argument("--from-json", help="JSON con las respuestas (para agentes)")
    c = sub.add_parser("costs")
    c.add_argument("-n", "--students", type=int, default=1000)
    c.add_argument("--cadence", choices=("daily", "weekdays", "weekly"), default="daily")
    c.add_argument("--last-call", type=float, default=0.3, help="fracción que activa el último aviso")
    c.add_argument("--plan", choices=("essentials", "alacarte"), default="essentials")
    dp = sub.add_parser("deploy")
    dp.add_argument("--yes", action="store_true", help="no pedir confirmación del changeset")
    dp.add_argument("--identity-exists", action="store_true", help="el remitente ya está verificado")
    inv = sub.add_parser("invite", help="muestra el enlace de invitación; --new lo cambia")
    inv.add_argument("--new", action="store_true")
    sub.add_parser("identity")
    sub.add_parser("ses-request")
    sub.add_parser("ext-zip", help="empaqueta la extensión para la Chrome Web Store")
    ds = sub.add_parser("destroy")
    ds.add_argument("--yes", action="store_true")
    args = p.parse_args()
    {"doctor": cmd_doctor, "init": cmd_init, "costs": cmd_costs, "deploy": cmd_deploy, "identity": cmd_identity, "invite": cmd_invite,
     "ses-request": cmd_ses_request, "destroy": cmd_destroy, "ext-zip": cmd_ext_zip}[args.cmd](args)


if __name__ == "__main__":
    main()
