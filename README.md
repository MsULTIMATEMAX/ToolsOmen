# Tools Omen By MsULTIMATEMAX

Desempaqueta, empaqueta y parchea el `PILL.BIG` de **Blood Omen: Legacy of Kain**
(versión PS1 `PS1_PILL.BIG` y PC `PC_PILL.BIG`). Inspirada en BloodPill y SoulSpiral.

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
  convertir TIM→PNG y audio→WAV (sin conservar los originales).

  ![Desempaquetar](Preview/Desempaquetar.png)
- **Empaquetar**: elige carpeta y destino; casillas *PS1 (bloques de 2048)* / *PC (continuo)*.

  ![Empaquetar](Preview/Empaquetar.png)
- **Parchear**: toma un `.BIG` base y una carpeta con solo los archivos a cambiar; el resto se copia
  tal cual y se conservan orden, versión y cola del base. Siempre escribe un archivo nuevo.

  ![Parchear](Preview/Parchear.png)
- **Convertir**: TIM2PNG, PNG2TIM, FAG2WAV, WAV2FAG, VAG2WAV, WAV2VAG (archivo o carpeta).

  ![Convertir](Preview/Convertir.png)
- **PS1 / PC**: convierte directamente un `PILL.BIG` de PS1 a PC o de PC a PS1 (la dirección se detecta sola);
  exige el PILL.BIG ORIGINAL de la versión destino.

  ![PS1 / PC](Preview/PS1-PC.png)

## Novedades de la aplicación
- **Anti-Glitch** (pestaña Empaquetar, activada por defecto): `CONCEPT.tim` (121B1310, PS1 y PC) y
  `CONCEPT.HTM.TIM` (12060F10, solo PC) se escriben siempre con los originales incluidos en el programa,
  aunque la carpeta tenga otra versión (aunque falten o estén modificados). Al desempaquetar se
  convierten a PNG como el resto de TIM; al empaquetar, solo con la casilla activa se inyectan los originales.
- **Desempaquetar con conversión** no se guardan los originales: se escribe solo el PNG / WAV, y al empaquetar se
  reconstruye el TIM (posiciones VRAM, CLUT y tamaños declarados salen de las tablas locales) o el audio
  (formato, frecuencia y cabecera VAGp según el hashname y la plataforma de destino).
- **wave\**: los 44 audios WAV de PC van a `wave\`. Se valida su cabecera RIFF/WAVE/fmt/data:
  los 44 son PCM de 16 bit mono; 42 tienen el tamaño RIFF distinto del archivo y 1 va a 44100 Hz (se
  conservan intactos, solo se avisa).
- **ALL.VAG / SMALL.VAG** son obligatorios en PS1 para PILL.BIG release version: si faltan piezas se completan con el ALL.VAG original incluido.
  Cada pieza nunca supera su tamaño original (p. ej. `27_VAE.vag` = 11 856 bytes): más corta -> se rellena con 00;
  más larga -> se acelera (tempo y velocidad) hasta que quepa. `wave\vae.wav` sustituye a `vag\all\27_VAE.vag`
  y viceversa (el nombre se une por nombre base, sin numeración).

## Conversión PS1 <-> PC (pestaña "PS1 / PC")
**Requiere siempre el `PILL.BIG` ORIGINAL de la versión destino** (PS1 -> PC: el PC_PILL.BIG; PC -> PS1: el
PS1_PILL.BIG). Su header define qué entradas se construyen y en qué orden; lo que no se puede derivar del
origen se toma de él.
- `ALL.VAG`/`SMALL.VAG` (PS1) <-> 44 WAV de `wave\`: se decodifica a la frecuencia del header `.vag` y se
  remuestrea a la del header del WAV de PC (y al revés), sin cambiar duración ni tono. Las piezas PS1 conservan
  su tamaño original.
- **.HTM.TIM <-> .TIM**: PC -> PS1 reduce al 50 %; PS1 -> PC amplía al 200 % (191 parejas verificadas con
  proporción exacta 2:1; la CLUT se conserva siempre).
- Se toman **intactos del PILL.BIG original destino**: `loading0`, `loading1`, `loconfig` y `hiconfig`
  (.TIM y .HTM.TIM).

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
  transparente en mapglow; CLUT con `tRNS` en los .ctm). Sin esa casilla quedan como archivos crudos.
  Ilustración de traducción archivos `.ctm` (726D1836, 726D1837, 76681837):

  ![Desempaquetar](Preview/Tiles_Comparison.png)

## Rendimiento y comodidad
- **Varios núcleos** (`multiprocessing`): las conversiones por lotes, el desempaquetado/empaquetado con
  conversión, el parcheo y la conversión PS1/PC reparten el trabajo entre procesos. Usa hasta 8 núcleos, o los
  que indiques con la variable de entorno `TOOLSOMEN_WORKERS` (1 = sin paralelismo).

## Límites conocidos
- No se ha verificado la funcionabilidad del empaquetado en versiones prototipo pese a que no debería
  presentar errores pues comparte similitud en estructura.
