<p align="center">
  <img src="icon.png" width="96" alt="CoverVault icon">
</p>

# CoverVault v1.0 by WeskerGTX

Aplicación de escritorio para Windows (también ejecutable en Linux/macOS con Python) que vincula tu biblioteca de **Steam** con **SteamGridDB** para buscar, previsualizar y aplicar portadas personalizadas (vertical 600×900, horizontal 920×430, Hero y Logo PNG).

## Características

- **Menú `Themes` con 12 temas en vivo:** *Glass Dusk* (cristal ahumado con textura de grano y color de acento dinámico extraído de cada portada), *Steam Night*, *Steam Day*, *Midnight Violet*, *Cyber Amber*, *Nordic Frost*, *Crimson Velvet*, *Emerald Forest*, *Oceanic Teal*, *Sunset Coral*, *Sakura Light* y *Monochrome Pro*.
- **Biblioteca completa:** detecta juegos instalados en todas tus bibliotecas (`libraryfolders.vdf`), juegos No-Steam (`shortcuts.vdf`) y opcionalmente todos los juegos de tu cuenta mediante la Steam Web API.
- **Actualización por lotes en vivo:** elegí entre los 4 tipos de imagen o solo portada vertical `600×900`, con barra de progreso, contadores, registro juego por juego y botón **Cancelar**.
- **Respaldo y acceso rápido:** guarda copia en `config/grid/backup/` antes de reemplazar, incluye botones **↺ Restaurar backup** y **📁 Carpeta grid**.
- **Privacidad limpia:** no incluye claves ni datos personales. Cada usuario ingresa sus propias API Keys, guardadas únicamente en `~/.steamgrid_sync.json`.

## Requisitos y ejecución desde código fuente

```powershell
py -m pip install -r requirements.txt
py covervault.py
```

## Cómo obtener las API Keys

1. **SteamGridDB API Key (obligatoria):** iniciá sesión en [SteamGridDB](https://www.steamgriddb.com/profile/preferences/api), entrá en *Preferences → API* y generá tu clave gratuita.
2. **Steam Web API Key (opcional, para cargar toda tu cuenta):** ingresá a [Steam Web API](https://steamcommunity.com/dev/apikey), usá `localhost` como *Domain Name* y verificá en la privacidad de tu perfil que **Detalles del juego** esté en **Público**.

## Compilar a `.exe` (Windows)

Hacé doble clic en `build_exe.bat` o ejecutá:

```powershell
py -m PyInstaller --onefile --noconsole --icon=icon.ico --name "CoverVault" covervault.py
```

También incluye un workflow de **GitHub Actions** (`.github/workflows/build-windows.yml`) que compila y adjunta `CoverVault.exe` automáticamente cada vez que publicás un tag `v*` (por ejemplo `v1.0.0`).

## Contacto y soporte

- Autor: **WeskerGTX**
- Correo: [weskergtx@gmail.com](mailto:weskergtx@gmail.com)

## Créditos y aviso legal

- La estética *Glass Dusk* está inspirada en el tema **Glass Dusk** para Millennium creado por [Yareli0i](https://github.com/Yareli0i/glass-dusk). Todo el código HTML/CSS/JS de este proyecto fue escrito desde cero.
- Proyecto independiente sin afiliación ni respaldo de Valve Corporation ni de SteamGridDB. *Steam* es una marca registrada de Valve Corporation.

## Licencia

Distribuido bajo licencia **MIT**. Consultá `LICENSE`.
