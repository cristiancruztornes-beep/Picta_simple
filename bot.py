"""
Subida simple a Picta por tipología (tu cuenta, tu canal).
Envía un video a tu cuenta de Telegram con la leyenda:

  Título | tipo
  Ejemplo: La Odisea 2026 | 8

Película (tipo 1), leyenda completa:
  Título | 1 | año | género | director | reparto
  Ejemplo: Los Puentes de Madison | 1 | 1995 | drama | Clint Eastwood | Meryl Streep
  (año, género, director y reparto son opcionales)
"""
import os
import re
import asyncio
import requests
from telethon import TelegramClient, events
from dotenv import load_dotenv
load_dotenv()

# Telegram (tu cuenta de usuario)
API_ID = int(os.environ["TELEGRAM_API_ID"])
API_HASH = os.environ["TELEGRAM_API_HASH"]
OWNER_ID = int(os.environ["OWNER_ID"])
SESSION = os.environ.get("SESSION_NAME", "picta_simple")
DESCARGAS = os.environ.get("DOWNLOAD_DIR", "/tmp/descargas")
os.makedirs(DESCARGAS, exist_ok=True)

# Picta
PICTA_USER = os.environ["PICTA_USERNAME"]
PICTA_PASS = os.environ["PICTA_PASSWORD"]
PICTA_CLIENT_ID = os.environ["PICTA_CLIENT_ID"]
PICTA_CANAL = os.environ["PICTA_CHANNEL_ID"]
PALABRA_CLAVE = os.environ["PICTA_PALABRA_CLAVE"]
CLASIFICACION = os.environ.get("PICTA_CLASIFICACION", "18+")

HDR = {"Origin": "https://admin.picta.cu", "Referer": "https://admin.picta.cu/"}

TIPOS = {
    "8": "Audiovisual", "2": "Documental", "15": "Shorts", "19": "Humorístico",
    "3": "Video Musical", "11": "Videoclip", "14": "Gameplay", "18": "Receta",
    "17": "Reportaje", "1": "Película",
}
NO_SOPORTADOS = {"5": "Serie", "6": "Deporte"}

# Géneros oficiales de Picta (id y palabras clave para reconocerlos)
GENEROS = [
    (5, ["accion", "acción", "action"]),
    (17, ["ciencia ficcion", "ciencia ficción", "sci-fi", "scifi", "ficcion"]),
    (6, ["aventura", "adventure"]),
    (12, ["drama", "dramático", "dramatico"]),
    (11, ["comedia", "comedy", "humor"]),
    (42, ["terror", "horror", "miedo"]),
    (19, ["animacion", "animación", "animation", "dibujos", "animada"]),
    (23, ["suspenso", "thriller", "misterio"]),
    (92, ["anime", "manga", "otaku"]),
    (26, ["fantasia", "fantasía", "fantasy"]),
    (14, ["crimen", "policial", "policiaco", "mafia"]),
    (24, ["romance", "romantica", "romántica", "amor"]),
    (18, ["familiar", "infantil", "niños", "kids"]),
    (15, ["belico", "bélico", "guerra", "war"]),
    (10, ["documental", "documentary"]),
    (22, ["musical", "musica", "música"]),
    (20, ["historico", "histórico", "historia"]),
    (28, ["western", "vaqueros"]),
]


def obtener_token():
    usuario = PICTA_USER.strip()
    if re.fullmatch(r"\d{8}", usuario):
        usuario = "+53" + usuario
    elif re.fullmatch(r"53\d{8}", usuario):
        usuario = "+" + usuario
    r = requests.post(
        "https://api.picta.cu/o/token/",
        data={
            "username": usuario,
            "password": PICTA_PASS.strip(),
            "grant_type": "password",
            "client_id": PICTA_CLIENT_ID,
        },
        headers=HDR,
        timeout=60,
    )
    d = r.json()
    if not r.ok or "access_token" not in d:
        raise RuntimeError(d.get("error_description") or d.get("error") or f"login HTTP {r.status_code}")
    return d["access_token"]


def subir_video(token, ruta):
    r = requests.get(
        "https://api.picta.cu/v2/publicacion/devolver_url_minio/",
        headers={**HDR, "Authorization": f"Bearer {token}"},
        timeout=60,
    )
    r.raise_for_status()
    endpoint, campos = r.json()["url_minio"][0], r.json()["url_minio"][1]
    with open(ruta, "rb") as f:
        r2 = requests.post(
            endpoint,
            data=dict(campos),
            files={"file": (os.path.basename(ruta), f, "video/mp4")},
            timeout=None,
        )
    if r2.status_code not in (200, 201, 204):
        raise RuntimeError(f"Subida a MinIO HTTP {r2.status_code}: {r2.text[:200]}")
    return campos["key"]


def resolver_genero(texto):
    if not texto:
        return 5
    t = texto.strip()
    if t.isdigit():
        return int(t)
    bajo = t.lower()
    for gid, palabras in GENEROS:
        if any(p in bajo for p in palabras):
            return gid
    return 5


def resolver_productora(token, nombre):
    limpio = (nombre or "").strip()
    if len(limpio) > 2:
        try:
            r = requests.get(
                "https://api.picta.cu/v2/extra/",
                params={"tipo": "productora", "search": limpio},
                headers={**HDR, "Authorization": f"Bearer {token}"},
                timeout=30,
            )
            if r.ok:
                resultados = r.json().get("results") or []
                for x in resultados:
                    if x["nombre"].strip().lower() == limpio.lower():
                        return x["id"]
                if resultados:
                    return resultados[0]["id"]
        except Exception:
            pass
    return 679


def resolver_personas(token, nombres, defecto):
    ids = []
    for nombre in nombres:
        limpio = nombre.strip()
        if len(limpio) < 2:
            continue
        try:
            r = requests.get(
                "https://api.picta.cu/v2/persona/",
                params={"search": limpio},
                headers={**HDR, "Authorization": f"Bearer {token}"},
                timeout=30,
            )
            if r.ok:
                resultados = r.json().get("results") or []
                exacto = next((x for x in resultados if x["nombre"].strip().lower() == limpio.lower()), None)
                parcial = next((x for x in resultados if limpio.lower() in x["nombre"].lower()), None)
                elegido = exacto or parcial
                if elegido:
                    ids.append(elegido["id"])
                    continue
        except Exception:
            pass
    return ids or [defecto]


def crear_publicacion(token, titulo, tipo, clave_s3, extra=None):
    datos = [
        ("tipo", "publicacion"),
        ("tipologia", tipo),
        ("nombre", titulo),
        ("descripcion", titulo),
        ("canal", PICTA_CANAL),
        ("url_manifiesto", clave_s3),
        ("publicado", "true"),
        ("descargable", "true"),
        ("mostrar_comentarios", "true"),
        ("mostrar_chat", "false"),
        ("internacional", "false"),
        ("es_exclusivo", "false"),
        ("clasificacion", CLASIFICACION),
        ("palabraClave", PALABRA_CLAVE),
    ] + (extra or [])
    r = requests.post(
        "https://api.picta.cu/v1/publicacion/",
        data=datos,
        headers={**HDR, "Authorization": f"Bearer {token}"},
        timeout=300,
    )
    if not r.ok:
        raise RuntimeError(f"Picta HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def campos_pelicula(token, partes, titulo):
    ano = partes[2] if len(partes) > 2 and partes[2].isdigit() else None
    if not ano:
        m = re.search(r"\b(19\d\d|20\d\d)\b", titulo)
        ano = m.group(1) if m else "2024"
    genero = resolver_genero(partes[3] if len(partes) > 3 else "")
    director = partes[4] if len(partes) > 4 and partes[4] else "Dirección General"
    reparto = partes[5] if len(partes) > 5 and partes[5] else "Elenco Principal"

    campos = [("ano", ano), ("pais", "Internacional"), ("genero", str(genero))]
    campos.append(("productora", str(resolver_productora(token, ""))))
    for did in resolver_personas(token, director.split(","), 1022):
        campos.append(("director", str(did)))
    for gid in resolver_personas(token, director.split(","), 1022):
        campos.append(("guion", str(gid)))
    for rid in resolver_personas(token, reparto.split(","), 646):
        campos.append(("reparto", str(rid)))
    return campos


client = TelegramClient(SESSION, API_ID, API_HASH)


def es_video(event):
    if event.video:
        return True
    doc = event.document
    return bool(doc and (doc.mime_type or "").startswith("video/"))


@client.on(events.NewMessage(from_users=OWNER_ID))
async def manejar(event):
    texto = (event.raw_text or "").strip()

    if texto.startswith("/ayuda") or texto.startswith("/start"):
        lista = "\n".join(f"{k} = {v}" for k, v in TIPOS.items())
        await event.reply(f"Envía un video con la leyenda:\nTítulo | número\n\nTipos:\n{lista}")
        return

    if not es_video(event):
        return

    partes = [p.strip() for p in texto.split("|")]
    titulo = partes[0] if partes and partes[0] else "Sin título"
    tipo = partes[1] if len(partes) > 1 and partes[1] else "8"

    if tipo in NO_SOPORTADOS:
        await event.reply(f"❌ {NO_SOPORTADOS[tipo]} todavía no está en esta versión.")
        return
    if tipo not in TIPOS:
        await event.reply("❌ Tipo no válido. Escribe /ayuda para ver la lista.")
        return

    aviso = await event.reply("⏳ Descargando...")
    ruta = await event.download_media(file=DESCARGAS + "/")
    try:
        await aviso.edit("🔑 Entrando a Picta...")
        tok = await asyncio.to_thread(obtener_token)
        await aviso.edit("⬆️ Subiendo video a Picta...")
        clave = await asyncio.to_thread(subir_video, tok, ruta)
        await aviso.edit("📝 Publicando en tu canal...")
        extra = []
        if tipo == "1":
            extra = await asyncio.to_thread(campos_pelicula, tok, partes, titulo)
        await asyncio.to_thread(crear_publicacion, tok, titulo, tipo, clave, extra)
        await aviso.edit(f"✅ Publicado en {TIPOS[tipo]}: {titulo}")
    except Exception as e:
        await aviso.edit(f"❌ Error: {e}")
    finally:
        if os.path.exists(ruta):
            os.remove(ruta)


async def main():
    await client.start()
    print("Bot listo", flush=True)
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
