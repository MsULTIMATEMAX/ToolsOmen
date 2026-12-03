# Tools Omen By MsULTIMATEMAX

Desempaqueta, empaqueta y parchea el `PILL.BIG` de **Blood Omen: Legacy of Kain**
(versión PS1 `PS1_PILL.BIG` y PC `PC_PILL.BIG`). Basada en BloodPill y SoulSpiral.

## Instalación y uso
1. **Extrae TODO el ZIP** en una carpeta (no ejecutes nada desde dentro del ZIP).
2. Python 3.9+ con tkinter (incluido en el instalador oficial de Windows).
3. `pip install -r requirements.txt`
4. Doble clic en `ToolsOmen.pyw` (o `ToolsOmen_debug.bat` para ver errores en consola).
   **Es 100 % autónomo**: no usa SQL ni ninguna base de datos ni servicio externo. Las tablas de hashnames,
   formatos, plantillas TIM y piezas son archivos JSON dentro de `toolsomen/data`; al empaquetar se
   lista la carpeta y se compara en memoria con esas tablas.
   El lanzador comprueba que estén todos los archivos y, si falta alguno, te dice cuáles.
   Para un `.exe`: `build_exe.bat`. **Para Windows 7** compílalo con Python 3.8.10 y `build_exe_win7.bat`
   (`pip install -r requirements-win7.txt`): un .exe hecho con Python 3.9+ no inicia en Windows 7.
5. Sin ventana: `python -m toolsomen.cli unpack|pack|patch|convert ...`

## Idiomas
Español, English, Português, Français, Deutsch e Italiano. Se cambian con el botón de idioma
(abajo a la izquierda, junto a *Ejecutar*); la elección se recuerda y también se traducen los
mensajes del registro. En el primer arranque se usa el idioma del sistema (o inglés).
Para añadir otro idioma latino basta copiar un bloque de `toolsomen/i18n.py`
(`python -c "from toolsomen import i18n; print(i18n.check_catalogs())"` verifica que no falte ninguna clave).

## Pestañas (5)
- **Desempaquetar**: lee el header directamente (cantidad, y por entrada: hash, tamaño, offset;
  little endian) y detecta solo si es PS1 o PC. Casillas: *Hashnames (con extensión)* / *Nombres*,
  convertir TIM→PNG y audio→WAV (sin conservar los originales), *Borrar Basura*.
- **Empaquetar**: elige carpeta y destino; casillas *PS1 (bloques de 2048)* / *PC (continuo)*.
- **Parchear**: toma un `.BIG` base y una carpeta con solo los archivos a cambiar; el resto se copia
  tal cual y se conservan orden, versión y cola del base. Siempre escribe un archivo nuevo.
- **Convertir**: TIM2PNG, PNG2TIM, FAG2WAV, WAV2FAG, VAG2WAV, WAV2VAG (archivo o carpeta).
- **PS1 / PC**: convierte directamente un `PILL.BIG` de PS1 a PC o de PC a PS1 (la dirección se detecta sola);
  exige el PILL.BIG ORIGINAL de la versión destino.

## Novedades de esta versión
- **Anti-Glitch** (pestaña Empaquetar, activada por defecto): `CONCEPT.tim` (121B1310, PS1 y PC) y
  `CONCEPT.HTM.TIM` (12060F10, solo PC) se escriben siempre con los originales incluidos en el programa,
  aunque la carpeta tenga otra versión (aunque falten o estén modificados). Al desempaquetar se
  convierten a PNG como el resto de TIM; al empaquetar, solo con la casilla activa se inyectan los originales.
- **Desempaquetar con conversión** ya no guarda los originales: se escribe solo el PNG / WAV, y al empaquetar se
  reconstruye el TIM (posiciones VRAM, CLUT y tamaños declarados salen de las tablas locales) o el audio
  (formato, frecuencia y cabecera VAGp según el hashname y la plataforma de destino).
- **wave\**: los 44 audios WAV de PC van a `wave\` (como BloodPill). Se valida su cabecera RIFF/WAVE/fmt/data:
  los 44 son PCM de 16 bit mono; 42 tienen el tamaño RIFF distinto del archivo y 1 va a 44100 Hz (se
  conservan intactos, solo se avisa).
- **ALL.VAG / SMALL.VAG** son obligatorios en PS1: si faltan piezas se completan con el ALL.VAG original incluido.
  Cada pieza nunca supera su tamaño original (p. ej. `27_VAE.vag` = 11 856 bytes): más corta -> se rellena con 00;
  más larga -> se acelera (tempo y velocidad) hasta que quepa. `wave\vae.wav` sustituye a `vag\all\27_VAE.vag`
  y viceversa (el nombre se une por nombre base, sin numeración). Con *convertir audio* las piezas se extraen
  como `NN_nombre.wav`.
- **TIM 6F14784C** y similares: el tamaño declarado de su bloque de imagen no coincidía con el real; el lector ahora
  usa las dimensiones (como BloodPill) y conserva el valor declarado para reconstruirlo igual.
- **mapglow.sdt**: el último objeto (08) está guardado sin comprimir; ahora se lee/escribe correctamente (el
  `08.bmp` coincide con tu `08_FIXED.bmp`), `tail` queda vacío y `size_field` se recalcula al empaquetar.

## Conversión PS1 <-> PC (pestaña "PS1 / PC")
**Requiere siempre el `PILL.BIG` ORIGINAL de la versión destino** (PS1 -> PC: el PC_PILL.BIG; PC -> PS1: el
PS1_PILL.BIG). Su header define qué entradas se construyen y en qué orden; lo que no se puede derivar del
origen se toma de él.
- Audio: PS-ADPCM <-> IMA ADPCM. Las canciones usan la tabla `songXX` PS1 <-> PC (00↔10, 03↔05, 04↔09, 05↔07,
  06↔00, 07↔04, 09↔03, 10↔06; las demás y `mustest` no cambian).
- `ALL.VAG`/`SMALL.VAG` (PS1) <-> 44 WAV de `wave\`: se decodifica a la frecuencia del header `.vag` y se
  remuestrea a la del header del WAV de PC (y al revés), sin cambiar duración ni tono. Las piezas PS1 conservan
  su tamaño original.
- **.HTM.TIM <-> .TIM**: PC -> PS1 reduce al 50 %; PS1 -> PC amplía al 200 % (191 parejas verificadas con
  proporción exacta 2:1; la CLUT se conserva siempre). En la base de datos el nombre de cada `.HTM.TIM` es el
  de su `.TIM` + `.htm.tim` (p. ej. `161A1E07` = `vorttim.htm.tim`); el hashname no cambia.
- Se toman **intactos del PILL.BIG original destino**: `loading0`, `loading1`, `loconfig` y `hiconfig`
  (.TIM y .HTM.TIM). `0C19732E` se llama ahora `hioption.tim` (su pareja, `hioption.htm.tim`).
- Casillas **Anti-Glitch** y **Borrar Basura** también aquí.

## Texturas: PNG sin compresión
- Todos los `.TIM` y `.HTM.TIM` se exportan e importan como **PNG sin compresión**. Los que tienen CLUT se
  guardan como PNG indexado (índices exactos) con transparencia `tRNS`; los de 16/24 bit como RGBA.
- TIM -> PNG: `0x0000` = Alpha 0; el resto = Alpha 255. Los TIM de **24 bit** (startup2, startup3, CONCEPT...) se
  exportan como PNG RGB **sin canal alfa** (totalmente opacos).
- PNG -> TIM: Alpha 0 -> `0x0000`. Todo píxel opaco cuyo color a 5 bits sea 0,0,0 (de #000000 a #070707) se
  escribe como **Negro STP `0x8000`**, así no se vuelve transparente. El bit STP del resto de píxeles y la
  paleta original salen de las tablas locales, por eso un PNG sin editar vuelve a ser **exactamente** el mismo TIM
  (662 de 662 capas comprobadas).
- Casilla **"Aplicar transparencia original (máscaras)"** en Empaquetar: aplica la zona transparente del TIM
  original (máscaras guardadas en `toolsomen/data/maskdb.json`, unos 0,6 MB) sobre texturas nuevas o modificadas.
  Solo actúa si el PNG tiene las mismas dimensiones; si no, se ignora sin error.
- `mapglow.sdt` y los 3 `.ctm` (726D1836, 726D1837, 76681837) solo se extraen en subcarpeta cuando
  **"Convertir TIM a PNG"** está activada; sus imágenes internas salen también en **PNG** (indexado, índice 0
  transparente en mapglow; CLUT con `tRNS` en los .ctm). Sin esa casilla quedan como archivos crudos. El programa
  ya no genera ningún `.bmp` (los BMP antiguos aún se pueden leer al empaquetar).

## Audio: cdtracks y otros
- `songXX` y `mustest` van siempre a `cdtracks\\`.
- **PS1 `songXX`** se tratan como **FAG** (PS-ADPCM sin cabecera) a **22050 Hz fijos**, igual que el resto de FAG
  (decodifica hasta el bloque de fin 01/05 y WAV -> FAG escribe flag 02 + 01 + 05 con relleno a 2048). Los
  `songXX` de PC son IMA ADPCM a 22050 Hz (coincide bit a bit con tu muestra de PC).
- **PS1 `mustest`** se trata como **VAG**: frecuencia y parámetros se leen de su header (VAG estándar: tamaño en
  big endian, 22050 Hz, mono). Al reconstruirlo se conserva ese header y su convención de tamaño.
- `av0302`, `av0303` y `av0364` (`vag\\`) también se convierten a WAV.
- PC ya no crea `all.vag` ni `small.vag` de 0 bytes.
- **Convertir > frecuencia de salida**: debajo de PS1 (PS-ADPCM) hay un selector (Auto / 8000 / 11025 / 22050 /
  44100 Hz). Auto usa la frecuencia propia de cada audio; con otro valor el WAV se remuestrea a esa frecuencia (y
  al convertir WAV -> FAG/VAG se codifica a ella).

## Rendimiento y comodidad
- **Varios núcleos** (`multiprocessing`): las conversiones por lotes, el desempaquetado/empaquetado con
  conversión, el parcheo y la conversión PS1/PC reparten el trabajo entre procesos. Usa hasta 8 núcleos, o los
  que indiques con la variable de entorno `TOOLSOMEN_WORKERS` (1 = sin paralelismo).
- **Cursor** (`assets/Cursor.png`, punta en la esquina superior izquierda) y **sonidos** (`OverCursor.wav` al
  pasar sobre botones, `ActivateClick.wav` al hacer clic, `ProcessComplete.wav` al terminar cualquier
  procedimiento). Solo Windows: usan un `.cur` y `winsound` (incluidos en Windows 7 y Python). Los WAV de
  `assets/` se pueden reemplazar.

## Novedades de la versión 4
- **Conversión mucho más rápida**: el programa compara los índices (header) del `PILL.BIG` de origen con los del
  `PILL.BIG` ORIGINAL de destino. Cada entrada del origen se compara (tamaño + CRC32) con la huella del PILL.BIG
  original de su plataforma (`toolsomen/data/fingerprints.json`); lo que no se ha tocado se toma tal cual del
  original destino y **solo lo modificado se convierte** (en varios núcleos). Con los originales sin cambios:
  PS1 -> PC ≈ 16 s y PC -> PS1 ≈ 1 s (antes unos 8-10 minutos cada una). Solo difieren las 2 piezas que la regla de
  audio manda convertir (ver abajo).
- **Paridad estricta de TIM con el original destino** (corrige el cuelgue en HIVolume/LoVolume): cada TIM generado en
  una conversión adopta del TIM homólogo del original destino el modo de color y la bandera CLUT (0x08/0x09/0x02/
  0x03), las coordenadas VRAM (DX, DY) de CLUT e imagen, las dimensiones (W, H) y el número de entradas de paleta
  (16/256); si la profundidad de color difiere, los píxeles se convierten o se cuantizan a ese formato. Al final se
  revisa cada TIM y, si algún campo no coincide, se usa el del original (con aviso).
- **Redimensión (`psxtim.py`)**: pestaña Convertir -> desplegable de tamaño (Original 100 %, 50 %, 25 %, 200 %,
  400 %) para `TIM2TIM`, `PNG2PNG`, `TIM2PNG` y `PNG2TIM`. Indexados (CLUT) y transparencia binaria usan **vecino más
  cercano** (la paleta y los bits 0x0000/0x8000 no se alteran); W y H se actualizan en la cabecera.
- **Frecuencia**: el desplegable de frecuencia (Auto, 8000, 11025, 16000, 22050, 32000, 44100, 48000) ocupa el lugar
  de las antiguas opciones.
- **Reglas de audio en conversiones**: en PC -> PS1 los `cdtracks\` (song00-song10 y mustest) **no se tocan**
  (se conservan los del PS1 original). De `ALL.VAG`/`SMALL.VAG` <-> `wave\` solo se convierten **27_VAE** y
  **33_Torch1** (remuestreadas, mismo tono y duración); el resto de `wave\` sale intacto del PC original y, en PS1,
  las demás piezas internas quedan intactas y ninguna supera su tamaño original (el límite de SMALL.VAG incluido).
- **Archivos sólidos**: la lista de 98 archivos (`.TIM`, `.HTM.TIM` y sus PNG: concept, hioption, vp00000-vp00013,
  startup2/3, mapnew0/1...) siempre se exporta/importa completamente opaca. Una consecuencia buscada: si uno de ellos
  tenía píxeles `0x0000`, al volver a TIM pasan a `0x8000`. El resto sigue la regla 0x0000 = Alfa 0, 0x8000 = Alfa 255.
- **crdlarge/crdsmall del SPA**: algunas herramientas escriben el bloque CLUT con ancho y alto 0 (tamaño declarado
  válido); ahora se leen (como BloodPill) y conservan su transparencia. Eran los "TIM inválidos" del SPA (31 de ellos).
- **Contenedores personalizados**: la plataforma se detecta por **estructura binaria**, nunca por el nombre
  (`Alpha_PILL.BIG` -> PS1: sectores de 2048 con relleno 00; `MsULTIMATEMAX.SPA` -> PC: continuo). Un `.wav` solo se trata
  como pieza de ALL.VAG si de verdad tiene cabecera RIFF/WAVE; los demás archivos con ese hash son archivos normales.
  Para reproducir exactamente un contenedor personalizado usa **Parchear** con él mismo como base.
- **Registro detallado**: cada línea lleva `[HH:MM:SS]`, la acción en curso y el archivo (Desempaquetando, Convirtiendo,
  Redimensionando, Transcodificando, Remuestreando, Parcheando, Empaquetando, Escribiendo cabecera...) y cada operación
  registra **Inicio**, **Fin** y **Duración** (fin − inicio).
- **Listas**: **desempaquetar no genera ninguna lista, cola ni índice** (recorre el header entrada a entrada; las
  conversiones usan una ventana acotada de tareas en vuelo). Empaquetar, parchear y convertir usan listas/diccionarios
  solo donde aceleran: índices por hash para comparar origen y destino, agrupar tareas por lote entre núcleos, y un
  índice de nombres base para asociar PNG/WAV sin recorrer todo.

## Audio y gráficos
- **PS1**: FAG = PS-ADPCM sin cabecera; VAG con cabecera `VAGp`. Decodificación hasta el primer bloque
  con flag 05/07. WAV→FAG escribe: bloque inicial, audio con flag 02, penúltimo con 01, final con 05 y
  relleno a 2048. Filtros y cuantización portados de psxsdk (`libadpcm`).
- **PC**: FAG = IMA ADPCM crudo (nibble alto primero). El códec incluido replica el `-t ima` de SoX
  (re-codifica byte a byte el av0001.fag original).
- WAV→FAG/VAG se remuestrea a la frecuencia del archivo (tabla de BloodPill / cabecera VAGp).

## Límites conocidos
- La ventana se probó con un tkinter simulado (la lógica, los flujos y la maqueta del diseño), no en
  una pantalla real. La verificación de archivos reales se hizo con `tests/test_roundtrip.py`.
- No se comprobó en consola/emulador que el juego acepte los FAG/VAG que se generen desde WAV nuevos.
- No se invocan los binarios de SoX, psxsdk ni PSn00bSDK: se portó su lógica a Python.
- Los sprites `.sdr/.sha/.shd` y las demás imágenes `.ctm` se extraen crudos (solo los 4 archivos
  especiales pedidos se convierten a BMP; los TIM a PNG).

## Continuidad del desarrollo (agentes)

