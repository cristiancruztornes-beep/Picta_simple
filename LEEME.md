# Subida simple a Picta

1. `pip install -r requirements.txt`
2. Copia `.env.example` a `.env` y llénalo.
   - PICTA_CLIENT_ID: el valor de PICTA_OFFICIAL_CLIENT_ID en server.js.
   - PICTA_PALABRA_CLAVE: el valor de palabraClave en server.js.
3. `python bot.py` (la primera vez pide tu número de Telegram y el código).
4. Envía a tu cuenta un video con la leyenda: `Título | número`
   Ejemplo: `La Odisea 2026 | 8`

Soportado: Película(1), Audiovisual(8), Documental(2), Shorts(15), Humorístico(19), Video Musical(3), Videoclip(11), Gameplay(14), Receta(18), Reportaje(17).
No soportado todavía: Serie(5), Deporte(6).

Película (1), leyenda completa:
  Título | 1 | año | género | director | reparto
  Ejemplo: Los Puentes de Madison | 1 | 1995 | drama | Clint Eastwood | Meryl Streep
  (año, género, director y reparto son opcionales)
