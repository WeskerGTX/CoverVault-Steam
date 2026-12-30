# Guía de uso — CoverVault v1.0 by WeskerGTX

¡Gracias por usar **CoverVault**! Esta guía te explica en pocos pasos cómo configurar y personalizar las portadas de tu biblioteca de Steam.

---

## 1. Primera vez que abrís CoverVault
Al iniciar el programa, se detecta automáticamente tu carpeta de Steam (si tenés Steam en una ruta personalizada, la podés elegir desde **⚙ Configuración**).

Ningún dato viene precargado: tus claves se guardan únicamente en tu PC, dentro de `~/.steamgrid_sync.json`.

---

## 2. Cómo conseguir tus API Keys (gratis)

### A. SteamGridDB API Key *(obligatoria)*
Permite buscar y descargar portadas verticales, horizontales, fondos Hero y logos.
1. Entrá a https://www.steamgriddb.com/profile/preferences/api e iniciá sesión con tu cuenta de Steam.
2. Hacé clic en tu foto de perfil → **Preferences** → **API**.
3. Tocá **Generate API Key** y copiá la clave.
4. En CoverVault, abrí **⚙ Configuración**, pegala en **SteamGridDB API Key** y presioná **Guardar**.

### B. Steam Web API Key *(opcional — recomendada para ver toda tu cuenta)*
Sin esta clave vas a ver solo tus juegos **instalados** y **No-Steam**. Con ella podés cargar toda tu biblioteca (incluyendo juegos sin instalar).
1. Entrá a https://steamcommunity.com/dev/apikey e iniciá sesión.
2. En **Domain Name** escribí: `localhost`.
3. Aceptá los términos y copiá la clave generada.
4. En tu **Perfil de Steam → Editar perfil → Configuración de privacidad**, cambiá **Detalles del juego** a **Público** (al menos mientras sincronizás).
5. En CoverVault, abrí **⚙ Configuración**, pegala en **Steam Web API Key** (el **SteamID64** se completa solo desde tu perfil local) y hacé clic en **Guardar y sincronizar**.

*Tip:* tus juegos de cuenta quedan guardados en caché local (`~/.steamgrid_sync_owned_cache.json`) para que la próxima vez carguen al instante.

---

## 3. Cómo buscar y aplicar portadas a un juego
1. En el panel izquierdo (**Biblioteca**), buscá un juego por nombre o AppID. Podés filtrar usando los botones **Steam**, **No-Steam** e **Instalados**.
2. Hacé clic en el juego. CoverVault buscará automáticamente las mejores coincidencias en SteamGridDB.
   - Si no coincide (por ejemplo, en un juego No-Steam con nombre raro), escribí el nombre real arriba y presioná **Buscar**, o elegí otra opción en el desplegable.
3. Elegí la categoría que quieras cambiar:
   - **Vertical (600×900)** — portada de la grilla de la biblioteca.
   - **Horizontal (920×430)** — cápsula ancha.
   - **Hero (1920×620)** — banner de fondo del juego.
   - **Logo PNG** — logo transparente del título.
4. Seleccioná la imagen que más te guste y hacé clic en **Aplicar imagen seleccionada**.
   - Si querés que CoverVault elija automáticamente la mejor puntuada para las 4 categorías, usá **Auto-aplicar los 4 tipos**.

---

## 4. Actualizar portadas faltantes en lote
1. Filtrá la lista según lo que quieras procesar (por ejemplo, marcá **Instalados** si no querés recorrer toda la cuenta).
2. Hacé clic en **Actualizar faltantes…**.
3. Elegí entre:
   - **Los 4 tipos** (Vertical, Horizontal, Hero y Logo).
   - **Solo portada vertical 600×900** (mucho más rápido).
4. Se abrirá una ventana de progreso en vivo con contadores (**Actualizados**, **Omitidos**, **Sin coincidencia**, **Errores**) y un registro juego por juego. Podés frenar el proceso en cualquier momento con **Cancelar**.

---

## 5. Ver cambios en Steam
Una vez aplicadas las portadas nuevas, **cerrá y volvé a abrir Steam** (Salir de Steam completamente, no solo minimizar la ventana) para que recargue las imágenes desde `userdata/<tu_id>/config/grid/`.

---

## 6. Respaldos y carpeta `grid/`
- Cada vez que **reemplazás** una portada personalizada existente (con la casilla de respaldo activada en *Configuración*, que viene marcada por defecto), CoverVault guarda la copia anterior en `userdata/<tu_id>/config/grid/backup/`.
- **↺ Restaurar backup:** devuelve las copias previas del juego seleccionado a `grid/`.
- **📁 Carpeta grid:** abre directamente la carpeta de portadas en tu explorador de archivos (útil si querés revisar archivos o borrar una portada personalizada para volver a la oficial de Steam).

---

## 7. Cambiar de tema (`✦ Themes ▾`)
En la barra superior derecha podés cambiar entre **12 temas en vivo**:
- **Glass Dusk (dinámico):** cristal ahumado con textura de grano que toma el color de acento de la portada seleccionada.
- **Steam Night** y **Steam Day**
- **Midnight Violet**, **Cyber Amber**, **Nordic Frost**, **Crimson Velvet**, **Emerald Forest**, **Oceanic Teal**, **Sunset Coral**, **Sakura Light** y **Monochrome Pro**.

Tu elección queda guardada automáticamente para la próxima vez que abras el programa.

---

## Contacto y soporte
- Autor: **WeskerGTX**
- Correo: weskergtx@gmail.com
