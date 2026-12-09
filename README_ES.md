<p align="center">
  <a href="README.md">简体中文</a> ·
  <a href="README_EN.md">English</a> ·
  <a href="README_JA.md">日本語</a> ·
  <a href="README_KO.md">한국어</a> ·
  <b>Español</b> ·
  <a href="README_RU.md">Русский</a>
</p>

# 🛰 release-radar

**Monitor de releases de repositorios con estrella en GitHub + notificaciones a WeChat / Telegram**. Sigue automáticamente todos los repositorios que has marcado con estrella y, cuando se publica una versión nueva, te envía al instante el «nombre del repositorio + número de versión + fecha de publicación + resumen de cambios + enlace de Release» a tu WeChat o Telegram.

> English: A self-hosted watcher that monitors all your GitHub starred repos for new releases and pushes version, release notes and links to WeCom (personal WeChat), ServerChan, PushPlus or Telegram.

## ✨ Características

- 🔄 **Sincronización automática de estrellas** — obtiene periódicamente todas tus estrellas de GitHub. Los repositorios recién marcados se añaden a la vigilancia automáticamente; los desmarcados se eliminan
- 📦 **Todo vigilado por defecto, activación libre** — interruptores de notificación por repositorio, búsqueda, acciones por lotes, ⭐ fijar como «prioritario», ocultar los que no interesen
- 🔔 **Notificaciones completas** — número de versión, fecha de publicación (zona horaria local), registro de cambios (líneas configurables), enlace directo a la Release, transición de versión tipo `v1.4.296 → v1.4.297`
- ⚡ **Dos modos de envío** — en tiempo real por cada release, o resumen programado (p. ej. diario a las 08:00 y 20:00 en un solo mensaje); los repositorios fijados siguen en tiempo real incluso en modo resumen
- 🌐 **Traducción integrada** — los cambios en inglés se traducen al chino automáticamente vía MyMemory (sin clave) o la API de Baidu Translate (con tu APPID/clave), con caché y reintento seguro
- 📄 **Resumen como archivo** — el detalle del resumen se empaqueta en un único `.md` (mensaje de archivo de WeCom) + un mensaje de texto con el panorama; adiós al bombardeo de mensajes
- 📮 **Multicanal** — app propia de WeCom (directo a WeChat personal) / robot de grupo de WeCom / ServerChan / PushPlus / Telegram; combina y cambia canales desde la interfaz web
- 🔧 **Configuración 100 % visual** — token de GitHub, credenciales de todos los canales, modo/intervalos/horas del resumen se configuran en la página de Ajustes; los cambios aplican al instante y las claves siempre enmascaradas
- 🔍 **Página de repos potente** — búsqueda instantánea (nombre/descripción/URL), orden por estrellas/último push/última comprobación, vista plegable del último registro de cambios por fila, modo de selección múltiple
- 💰 **Ahorro de cuota** — peticiones condicionales con ETag: las respuestas 304 de GitHub no consumen nada; guarda automático cuando la cuota baja
- 🛡 **Seguridad** — límite de intentos de inicio de sesión (anti fuerza bruta), cookies de sesión del lado servidor (HttpOnly, el token real nunca se guarda en el navegador), cabeceras de seguridad
- 🐳 **Despliegue en un contenedor** — un solo `docker compose up -d --build`, todos los datos en el volumen `data/`, copia de seguridad = copiar la carpeta

## 🚀 Inicio rápido (Docker, recomendado)

```bash
# 1. Consigue el código (git clone / descomprime el paquete) y entra en la carpeta
cd release-radar

# 2. Crea la configuración — el único campo obligatorio es el token del panel
cp .env.example .env
sed -i "s/^ADMIN_TOKEN=.*/ADMIN_TOKEN=$(openssl rand -hex 16)/" .env

# 3. Arranca
docker compose up -d --build

# 4. Abre el panel
#    http://<ip-del-servidor>:8620  (puerto configurable con RR_PORT)
#    Introduce ADMIN_TOKEN en la primera visita
# 5. Todo lo demás se configura visualmente en la página de Ajustes:
#    Token de GitHub → Guardar y sincronizar estrellas
#    Canales (WeCom / ServerChan / PushPlus / Telegram) → credenciales → Guardar → Enviar prueba
```

**Instalador de un comando** (fuentes incrustadas, sin descargas extra): sube `install.sh` (adjunto en la Release) a tu servidor y ejecuta `bash install.sh` — restaura las fuentes en `/opt/release-radar`, genera un `ADMIN_TOKEN` aleatorio, construye y arranca el contenedor, y muestra la URL y el token del panel.

Comandos útiles:

```bash
docker compose logs -f release-radar   # logs en vivo
docker compose restart                 # aplica cambios del .env
docker compose up -d --build           # reconstruye tras actualizar código
# Copia de seguridad: archiva la carpeta data/ y listo
```

> ¿Sin servidor? Vale cualquier entorno con Docker: NAS, Raspberry Pi, equipo doméstico, VPS. Solo necesita acceso a `api.github.com` y a las APIs de tus canales.

## ⚙️ Referencia de configuración

### `.env` (solo esto)

| Variable | Obligatoria | Descripción |
|---|---|---|
| `ADMIN_TOKEN` | ✅ | Token de acceso al panel/API. Usa una cadena aleatoria larga (`openssl rand -hex 16`) |
| `RR_PORT` | — | Puerto del host, por defecto 8620 |
| `TIMEZONE` | — | Por defecto Asia/Shanghai; afecta a la programación del resumen y a las horas mostradas |
| `QUOTA_GUARD_MIN` | — | Salta una ronda de comprobación si la cuota restante de GitHub baja de este valor (50 por defecto, 0 = desactivado) |
| `MYMEMORY_EMAIL` | — | Correo de tu cuenta MyMemory: sube el cupo diario de traducción de ~5k a 50k caracteres |
| `BASE_IMAGE` | — | Imagen base de Docker; pon un mirror si Docker Hub no es alcanzable |
| `PIP_INDEX_URL` | — | Índice pip; usa un mirror (p. ej. Tsinghua) si pypi.org va lento o está bloqueado |
| `GITHUB_API` | — | Avanzado: cámbialo para GitHub Enterprise Server |

> Todo lo demás — token de GitHub, credenciales e interruptores de los 5 canales, modo de envío (tiempo real/resumen), intervalos de comprobación y sincronización de estrellas, horas del resumen, filtro de pre-releases, límite de líneas del changelog, aviso de línea base del primer día, resumen como archivo, proveedor de traducción — se configura en la **página de Ajustes** web y aplica al instante.
> Las credenciales antiguas del `.env` (`GITHUB_TOKEN` / `WECOM_*` / `SERVERCHAN_SENDKEY` / `PUSHPLUS_TOKEN` / `TG_*`) se importan automáticamente en el primer arranque.

## 🔑 Token de GitHub

1. Abre <https://github.com/settings/tokens> → **Generate new token (classic)**
2. No hace falta marcar ningún permiso para repos públicos (estrellas + releases); marca `repo` solo si además sigues repos privados
3. Pega el `ghp_…` en Ajustes → Token de GitHub → Guardar (efectivo al instante, sin reiniciar); después pulsa **Guardar y sincronizar estrellas**

**Tabla de cuota** (GitHub REST core):

| Modo | Límite | Notas |
|---|---|---|
| Sin token | 60 peticiones/h | Solo para pruebas |
| Con token | 5000 peticiones/h | 1000 repos ≈ una ronda en 12 minutos |
| Acierto ETag 304 | **0 consumo** | La mayoría de rondas son 304; el consumo real ronda cero |

Protección automática: se salta una ronda si la cuota restante < `QUOTA_GUARD_MIN`; el panel muestra la cuota en vivo.

## 📮 Guías de canales

### ① App propia de WeCom (recomendado: gratis, sin límite, directo a WeChat personal)

1. Registra WeCom en <https://work.weixin.qq.com> — el registro personal es válido, sin licencia comercial
2. Consola de administración → **Apps** → **Crear app** (nombre libre, p. ej. release-radar) → anota `AgentId` y `Secret`
3. **Mi empresa** → **Información de la empresa** → anota el `ID de empresa (CorpID)`
4. **IP de confianza**: en la app → Enterprise Trusted IP → añade la IP de tu servidor. Si la consola pide antes un «dominio de confianza o URL de recepción»: usa **modo texto plano**, genera Token + EncodingAESKey, pon ambos en la tarjeta WeCom del panel (campos de callback), la URL es `http://<ip-servidor>:8620/wecom_callback`, guarda — la verificación pasa al momento y entonces acepta tu IP de confianza
5. **Paso clave**: consola → Mi empresa → **Plugin de WeChat**, escanea el QR con tu WeChat personal y sigue «微工作台» — a partir de ahí los mensajes llegan **directamente a tu WeChat personal**
6. Rellena CorpID / AgentId / Secret en el panel (destinatario `@all` por defecto) → Guardar → **Enviar prueba**

El estilo de mensaje es elegible: **texto plano** (visible en WeChat personal, recomendado) o tarjeta Markdown (solo en la app de WeCom — en WeChat personal aparece «tipo de mensaje no compatible»).

### ② Robot de grupo de WeCom

Chat de grupo → … → Robot de grupo → Añadir → copia la URL del Webhook en el panel. Ojo: los mensajes de grupo no se ven en WeChat personal.

### ③ ServerChan

<https://sct.ftqq.com> → inicia sesión con WeChat → copia el SendKey. Cupo gratuito 5/día; combínalo con el **modo resumen**.

### ④ PushPlus

<https://pushplus.plus> → inicia sesión con WeChat → copia el token.

### ⑤ Telegram

Crea un bot con @BotFather para obtener el token; mándale un mensaje a tu bot y abre `https://api.telegram.org/bot<TOKEN>/getUpdates` para localizar `chat.id`. Ambos campos van al panel.
⚠️ El servidor debe alcanzar `api.telegram.org` (suele estar bloqueado en servidores de China continental).

## 🖥 Panel web

- **Página Repos** — todos los repos vigilados; el interruptor = notificaciones on/off; ⭐ = prioritario (sigue en tiempo real en modo resumen); búsqueda en nombre/descripción/URL; orden por notificados/nombre, último push, fecha de estrella, última comprobación; selección múltiple (activar/desactivar/ocultar); añadir manualmente cualquier `owner/repo`; botones «Sincronizar estrellas» / «Comprobar ahora»; cada fila muestra ⭐ estrellas, última etiqueta, hora del último push, hora de la última comprobación y un «último registro de cambios» plegable (con traducción a un clic)
- **Página Historial** — cada envío: canal, estado, motivo del fallo; los mensajes pendientes se reintentan con el siguiente resumen
- **Página Ajustes** — modo de envío (tiempo real/resumen), intervalos, horas del resumen, filtro de pre-releases, límite de líneas, aviso de línea base; token de GitHub; servicio de traducción (MyMemory / Baidu) con guías; credenciales / interruptores / prueba de los 5 canales — todo aplica al instante

## 🔁 Modos de envío

| | Tiempo real (por defecto) | Resumen |
|---|---|---|
| Disparo | se envía al detectar una release nueva | se agrupa en uno (o pocos) mensajes a horas fijas |
| Ideal para | pocas estrellas, urgencia | muchas estrellas, evitar inundación / canales con poco cupo |
| Mezcla | ⭐ los repos prioritarios siguen en tiempo real | al pasar a resumen, los repos normales entran en el informe diario |

**Salida del resumen** (modo archivo, por defecto): el detalle → un `.md` (tabla panorámica + changelog completo por repo + enlaces) enviado como mensaje de archivo de WeCom; después un mensaje de texto con el panorama (repo + transición de versión + fecha por línea). Puedes volver al modo de texto paginado cuando quieras en Ajustes.

## ❓ Preguntas frecuentes

- **¿No llega ningún mensaje?** Mira primero el Historial: si hay registro, el problema está en el envío (usa «Enviar prueba» en Ajustes); si no hay registro, aún no se ha detectado nada nuevo (usa «Comprobar ahora»).
- **¿Repositorios que solo crean tags sin releases?** Esta versión vigila GitHub Releases (cubre la mayoría); los de solo-tag no se detectan — el soporte vía `tags.atom` está en la hoja de ruta.
- **¿Cambié credenciales y no aplica?** Todo lo configurado en la web aplica al instante. Solo `ADMIN_TOKEN` vive en `.env` y necesita reinicio. La API nunca devuelve secretos en claro.
- **¿Dónde están los datos? ¿Copia de seguridad / migración?** Todo está en `data/` (SQLite). Copiar la carpeta = backup; soltarla en otro host = migración.
- **¿«Cuota de GitHub insuficiente» en el panel?** Sin token compartes 60 peticiones/h por IP de salida. Configura un token (5000/h). Redes especiales pueden ajustar `QUOTA_GUARD_MIN` (0 = desactivado).
- **¿No puedes descargar `python:3.12-slim` (China)?** Pon en `.env` `BASE_IMAGE=docker.m.daocloud.io/library/python:3.12-slim` y `PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` (los valores por defecto siguen siendo los oficiales).

## 🛠 Desarrollo local (sin Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # edítalo
uvicorn app.main:app --host 127.0.0.1 --port 8620
```

Python ≥ 3.10. Mapa de código: `app/main.py` (web/API, autenticación y sesiones) · `scheduler.py` (tareas de sincronización/comprobación/resumen) · `github.py` (cliente API con caché ETag) · `notify.py` (canales y construcción de mensajes) · `translate.py` (traducción MyMemory/Baidu con caché) · `db.py` (SQLite) · `static/index.html` (frontend en un solo archivo).

## 🗺 Hoja de ruta

- [ ] Vigilancia de repos de solo tags (tags.atom)
- [ ] Modo serverless con GitHub Actions
- [ ] Multiusuario / multicuenta
- [ ] Informe semanal

## 📄 Licencia

[MIT](LICENSE)
