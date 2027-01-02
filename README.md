<p align="center">
  <img src="icon.png" width="96" alt="CoverVault icon">
</p>

# CoverVault v1.0.1 by WeskerGTX

Aplicación de escritorio para Windows (también ejecutable en Linux/macOS con Python) que vincula tu biblioteca de **Steam** con **SteamGridDB** para buscar, previsualizar y aplicar portadas personalizadas (vertical 600×900, horizontal 920×430, Hero y Logo PNG).

## Características

- **Menú `Themes` con 36 temas en vivo**, incluido *Glass Dusk* (cristal ahumado con textura de grano y color de acento dinámico extraído de cada portada).
- **Partículas de fondo:** 13 efectos animados, con opción para apagarlas.
- **Selector de fuentes:** 9 tipografías (algunas se cargan desde Google Fonts y requieren conexión).
- **Biblioteca completa:** detecta juegos instalados en todas tus bibliotecas (`libraryfolders.vdf`), juegos No-Steam (`shortcuts.vdf`) y opcionalmente todos los juegos de tu cuenta mediante la Steam Web API.
- **Actualización por lotes en vivo:** elegí entre los 4 tipos de imagen o solo portada vertical `600×900`, con barra de progreso, contadores, registro juego por juego y botón **Cancelar**.
- **Respaldo y acceso rápido:** antes del primer reemplazo guarda una copia de tu portada en `config/grid/backup/` y no la pisa después. Incluye botones **↺ Restaurar backup** y **📁 Carpeta grid**.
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

También incluye un workflow de **GitHub Actions** (`.github/workflows/build-windows.yml`) que compila y adjunta `CoverVault.exe` automáticamente cada vez que publicás un tag `v*` (por ejemplo `v1.0.1`).

## Capturas

<img width="1919" height="1046" alt="10" src="https://github.com/user-attachments/assets/ef149763-e765-489c-871e-0470f0e06a46" />
<img width="1919" height="1048" alt="09" src="https://github.com/user-attachments/assets/f5d79ba7-16a1-409a-967d-a95a3f844ce1" />
<img width="1919" height="1048" alt="08" src="https://github.com/user-attachments/assets/07273db9-0f32-4e6e-a774-95326011a3c1" />
<img width="1919" height="1048" alt="07" src="https://github.com/user-attachments/assets/91ccbf1d-0bd4-4760-b5e4-4a82f0ea3679" />
<img width="1919" height="1046" alt="06" src="https://github.com/user-attachments/assets/23341eee-6b02-4b24-a0ec-05339c8f3dbb" />
<img width="1919" height="1047" alt="05" src="https://github.com/user-attachments/assets/a5f17b01-3d96-4314-ba07-31f90627876b" />
<img width="1919" height="1046" alt="04" src="https://github.com/user-attachments/assets/96d27f24-3390-43f4-8275-9c55419e7e51" />
<img width="1919" height="1046" alt="03" src="https://github.com/user-attachments/assets/df8722be-7069-40ef-822b-bc4f4a8d2e34" />
<img width="1919" height="1046" alt="02" src="https://github.com/user-attachments/assets/afaee0e9-1420-46d8-b6e6-fddd34a007ea" />
<img width="1919" height="1046" alt="01" src="https://github.com/user-attachments/assets/c366d412-225b-4fa8-9a2f-a84b108afd15" />


## Contacto y soporte

- Autor: **WeskerGTX**
- Correo: [weskergtx@gmail.com](mailto:weskergtx@gmail.com)

## Créditos y aviso legal

- La estética *Glass Dusk* está inspirada en el tema **Glass Dusk** para Millennium creado por [Yareli0i](https://github.com/Yareli0i/glass-dusk). Todo el código HTML/CSS/JS de este proyecto fue escrito desde cero.
- Proyecto independiente sin afiliación ni respaldo de Valve Corporation ni de SteamGridDB. *Steam* es una marca registrada de Valve Corporation.

## Licencia

Distribuido bajo licencia **MIT**. Consultá `LICENSE`.
