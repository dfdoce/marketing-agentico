<#
.SYNOPSIS
  Instala o actualiza marketing-agentico en Windows.

.DESCRIPTION
  Se puede ejecutar tantas veces como se quiera: la primera vez instala y
  las siguientes actualizan. Hace lo siguiente:
    1. Actualiza el código con git pull (si la carpeta es un clon de git).
    2. Instala Python 3.12 con winget si no hay un Python 3.11 o superior.
    3. Crea o actualiza el entorno virtual (.venv) y las dependencias.
    4. Crea el fichero .env con un token nuevo (solo la primera vez).
    5. Instala Ollama y descarga el modelo local ligero (opcional).
    6. Deja la API arrancando sola al iniciar sesión y la (re)arranca ahora.
    7. Comprueba que responde y explica cómo cargar la extensión de Chrome.

.PARAMETER SinOllama
  No instala Ollama ni descarga el modelo local.

.PARAMETER Modelo
  Modelo de Ollama a descargar. Por defecto el de .env o qwen2.5:1.5b.
#>
param(
    [switch]$SinOllama,
    [string]$Modelo = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Port = 8765

# Registro completo de la instalación, para poder revisar errores después.
New-Item -ItemType Directory -Force -Path (Join-Path $Root "data\logs") | Out-Null
try { Start-Transcript -Path (Join-Path $Root "data\logs\instalar.log") -Append | Out-Null } catch { }

# Cualquier error sin controlar se muestra en rojo y termina con código 1,
# sin cerrar la ventana (la pausa la hace instalar.cmd).
trap {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "    en: $($_.InvocationInfo.PositionMessage)" -ForegroundColor DarkGray
    try { Stop-Transcript | Out-Null } catch { }
    exit 1
}

function Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Ok($texto) { Write-Host "    $texto" -ForegroundColor Green }
function Aviso($texto) { Write-Host "    $texto" -ForegroundColor Yellow }

function Refrescar-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

function Tiene($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

function Winget-Instalar($id) {
    if (-not (Tiene "winget")) {
        throw "No encuentro winget. Instala 'App Installer' desde Microsoft Store y vuelve a ejecutar."
    }
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements
    Refrescar-Path
}

function Leer-Env {
    $vals = @{}
    if (Test-Path ".env") {
        foreach ($l in Get-Content ".env") {
            if ($l -match '^\s*([A-Z_]+)\s*=\s*(.*)$') { $vals[$Matches[1]] = $Matches[2].Trim('"', "'", ' ') }
        }
    }
    return $vals
}

function Buscar-Python {
    foreach ($s in @("py -3.13", "py -3.12", "py -3.11", "python")) {
        $c = $s -split " "
        if (-not (Tiene $c[0])) { continue }
        $args_ = @($c | Select-Object -Skip 1) + @("-c", "import sys; print(sys.version_info >= (3, 11))")
        try { $r = & $c[0] @args_ 2>$null } catch { continue }
        if ($r -eq "True") { return ,$c }
    }
    return $null
}

function Parar-Servicio {
    Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" |
        Where-Object { $_.CommandLine -like "*scripts\servicio.py*" -and $_.CommandLine -like "*$Root*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

# 1. Código --------------------------------------------------------------------
Paso "Actualizando el código"
if ((Test-Path ".git") -and (Tiene "git")) {
    git pull --ff-only
    if ($LASTEXITCODE -ne 0) { Aviso "git pull no ha podido actualizar (¿cambios locales?). Sigo con la versión actual." }
    else { Ok "Código al día." }
} else {
    Aviso "Esta carpeta no es un clon de git: para actualizar, descarga la última versión y vuelve a ejecutar."
}

# 2. Python --------------------------------------------------------------------
Paso "Comprobando Python"
$py = Buscar-Python
if (-not $py) {
    Aviso "No hay Python 3.11 o superior. Instalando Python 3.12..."
    Winget-Instalar "Python.Python.3.12"
    $py = Buscar-Python
    if (-not $py) { throw "Python se ha instalado pero no lo encuentro. Cierra esta ventana y vuelve a ejecutar el instalador." }
}
Ok ("Python: " + ($py -join " "))

# 3. Entorno virtual y dependencias --------------------------------------------
Paso "Instalando dependencias"
Parar-Servicio
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & $py[0] @($py | Select-Object -Skip 1) -m venv .venv
}
$VenvPy = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPyw = Join-Path $Root ".venv\Scripts\pythonw.exe"
& $VenvPy -m pip install --upgrade --quiet pip
& $VenvPy -m pip install --upgrade --quiet -e .
if ($LASTEXITCODE -ne 0) { throw "Ha fallado la instalación de dependencias." }
Ok "Dependencias instaladas."

# 4. Configuración -------------------------------------------------------------
Paso "Configuración (.env)"
if (-not (Test-Path ".env")) {
    $bytes = New-Object byte[] 24
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $token = [Convert]::ToBase64String($bytes).TrimEnd("=").Replace("+", "-").Replace("/", "_")
    $proveedor = if ($SinOllama) { "none" } else { "ollama" }
    @(
        "# Configuración de marketing-agentico. Ver README.md.",
        "MA_BRIDGE_TOKEN=$token",
        "MA_PORT=$Port",
        "# Proveedor de IA: none | ollama | claude_cli | claude_api",
        "MA_AI_PROVIDER=$proveedor",
        "MA_OLLAMA_URL=http://127.0.0.1:11434",
        "MA_OLLAMA_MODEL=qwen2.5:1.5b",
        "# Pon true para permitir proveedores que envían datos fuera del equipo (Claude).",
        "MA_ALLOW_EXTERNAL=false",
        "# MA_ANTHROPIC_API_KEY=",
        "# MA_CLAUDE_MODEL=claude-sonnet-5-5"
    ) | Set-Content -Encoding UTF8 ".env"
    Ok "Creado .env con un token nuevo."
} else {
    Ok ".env ya existe: se conserva tu configuración."
}
$cfg = Leer-Env
if ($cfg["MA_PORT"]) { $Port = [int]$cfg["MA_PORT"] }

# 5. Ollama y modelo local -----------------------------------------------------
if (-not $SinOllama) {
    Paso "Modelo local (Ollama)"
    if (-not (Tiene "ollama")) {
        Aviso "Instalando Ollama..."
        Winget-Instalar "Ollama.Ollama"
    }
    if (Tiene "ollama") {
        if (-not $Modelo) { $Modelo = if ($cfg["MA_OLLAMA_MODEL"]) { $cfg["MA_OLLAMA_MODEL"] } else { "qwen2.5:1.5b" } }
        try { Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 3 | Out-Null }
        catch { Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 3 }
        ollama pull $Modelo
        if ($LASTEXITCODE -eq 0) { Ok "Modelo $Modelo listo." } else { Aviso "No se ha podido descargar $Modelo." }
    } else {
        Aviso "No encuentro Ollama tras instalarlo. Vuelve a ejecutar el instalador en una ventana nueva."
    }
}

# 6. Arranque automático -------------------------------------------------------
Paso "Arranque automático"
$startup = [Environment]::GetFolderPath("Startup")
$lnk = Join-Path $startup "marketing-agentico.lnk"
$sh = New-Object -ComObject WScript.Shell
$acceso = $sh.CreateShortcut($lnk)
$acceso.TargetPath = $VenvPyw
$acceso.Arguments = "`"$Root\scripts\servicio.py`""
$acceso.WorkingDirectory = $Root
$acceso.Description = "API local de marketing-agentico"
$acceso.Save()
Ok "La API arrancará sola al iniciar sesión."

Start-Process -FilePath $VenvPyw -ArgumentList "`"$Root\scripts\servicio.py`"" -WorkingDirectory $Root -WindowStyle Hidden

# 7. Comprobación --------------------------------------------------------------
Paso "Comprobando la API"
$salud = $null
foreach ($i in 1..15) {
    try { $salud = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2; break } catch { Start-Sleep 1 }
}
if ($salud) {
    Ok "API en marcha en http://127.0.0.1:$Port (IA: $($salud.ai_provider), datos fuera del equipo permitidos: $($salud.allow_external))"
} else {
    Aviso "La API no responde. Mira data\logs\servicio.log"
}

if (Tiene "claude") { Ok "Claude Code está instalado: puedes usar MA_AI_PROVIDER=claude_cli (requiere MA_ALLOW_EXTERNAL=true)." }

# Extensión --------------------------------------------------------------------
Paso "Extensión de Chrome"
$cfg = Leer-Env
if ($cfg["MA_BRIDGE_TOKEN"]) {
    try {
        Set-Clipboard -Value $cfg["MA_BRIDGE_TOKEN"]
        Ok "He copiado el token al portapapeles."
    } catch {
        Aviso "No he podido copiar el token al portapapeles. Lo tienes en el archivo .env (línea MA_BRIDGE_TOKEN)."
    }
}
Write-Host @"
    Primera vez:
      1. Abre chrome://extensions y activa 'Modo de desarrollador'.
      2. Pulsa 'Cargar descomprimida' y elige la carpeta:
         $Root\extension
      3. Abre las opciones de la extensión y pega el token.
    Al actualizar: en chrome://extensions pulsa el botón de recargar de la extensión.
"@

Write-Host "`nListo." -ForegroundColor Green
try { Stop-Transcript | Out-Null } catch { }
exit 0
