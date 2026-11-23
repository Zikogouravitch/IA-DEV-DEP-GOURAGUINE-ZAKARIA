param(
    [string]$Roue,
    [string]$PythonVersion,
    [switch]$SansCompilation
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$ici    = $PSScriptRoot
$racine = Split-Path -Parent $ici
$build  = Join-Path $ici 'build'
$app    = Join-Path $build 'app'
$pyDir  = Join-Path $app 'python'
$site   = Join-Path $pyDir 'Lib\site-packages'

function Ok($m) { Write-Host "OK  $m" -ForegroundColor Green }

function Run-Native {
    param([string]$Exe, [string[]]$Arguments)
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = & $Exe @Arguments 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $old
    return @{ Code = $code; Out = ($out -join "`n") }
}

try {
    # ---------- 1. Verifications ----------
    if (-not $Roue) {
        $w = Get-ChildItem (Join-Path $racine 'dist') -Filter 'sentiment_app-*.whl' -ErrorAction SilentlyContinue |
             Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $w) { throw "aucune roue dans dist\ (lancez : python -m build)" }
        $Roue = $w.FullName
    } else {
        $Roue = (Resolve-Path $Roue).Path
    }
    if ((Split-Path $Roue -Leaf) -notmatch '^sentiment_app-([^-]+)-') {
        throw "nom de roue inattendu : $Roue"
    }
    $version = $Matches[1]
    Write-Host "roue : $(Split-Path $Roue -Leaf)"

    $pythonActif = (Get-Command python -ErrorAction Stop).Source
    $pvActif = (Run-Native $pythonActif @('-c', 'import platform;print(platform.python_version())')).Out.Trim()
    if (-not $PythonVersion) { $PythonVersion = $pvActif }
    $mm  = ($PythonVersion.Split('.')[0..1]) -join '.'
    $tag = $mm.Replace('.', '')
    Write-Host "python : $PythonVersion (actif : $pvActif)"

    $iscc = @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc -and -not $SansCompilation) {
        throw "Inno Setup introuvable (winget install JRSoftware.InnoSetup) ou utilisez -SansCompilation"
    }

    # ---------- 2. Python embarque ----------
    if (Test-Path $build) { Remove-Item $build -Recurse -Force }
    New-Item -ItemType Directory -Force $build | Out-Null

    $url = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
    $cache = Join-Path $ici 'cache'
    New-Item -ItemType Directory -Force $cache | Out-Null
    $zip = Join-Path $cache "python-$PythonVersion-embed-amd64.zip"
    if (Test-Path $zip) {
        Write-Host "zip en cache : $zip"
    } else {
        $derniereErreur = ''
        for ($essai = 1; $essai -le 3; $essai++) {
            try {
                Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
                break
            } catch {
                $derniereErreur = $_.Exception.Message
                if (Test-Path $zip) { Remove-Item $zip -Force }
                Write-Host "  essai $essai/3 echoue : $derniereErreur" -ForegroundColor Yellow
                Start-Sleep -Seconds 3
            }
        }
        if (-not (Test-Path $zip)) {
            throw "telechargement impossible : $url`n  cause : $derniereErreur`n  Telechargez le zip dans votre navigateur et placez-le ici : $zip"
        }
    }
    Expand-Archive $zip -DestinationPath $pyDir -Force

    $pth = Join-Path $pyDir "python$tag._pth"
    if (-not (Test-Path $pth)) { throw "fichier introuvable : $pth" }
    $lignes = @("python$tag.zip", ".", "Lib\site-packages", "import site")
    [IO.File]::WriteAllText($pth, ($lignes -join "`r`n") + "`r`n", (New-Object Text.UTF8Encoding($false)))
    New-Item -ItemType Directory -Force $site | Out-Null
    Ok "python$tag._pth : $($lignes[0..2] -join ' ; ')"

    # ---------- 3. Installation avec les versions de l'environnement actif ----------
    $freeze = Run-Native $pythonActif @('-m', 'pip', 'freeze')
    if ($freeze.Code -ne 0) { throw "pip freeze a echoue" }
    $contraintes = @{}
    foreach ($l in ($freeze.Out -split "`n")) {
        if ($l -match '^([A-Za-z0-9_.\-]+)==(\S+)\s*$') {
            $nom = $Matches[1]
            $ver = $Matches[2]
            if ($nom -match '^(numpy|scipy|scikit[-_.]learn|joblib|threadpoolctl)$') {
                $contraintes[($nom.ToLower() -replace '[-_.]+', '-')] = $ver
            }
        }
    }
    $cfile = Join-Path $build 'constraints.txt'
    ($contraintes.GetEnumerator() | ForEach-Object { "$($_.Key)==$($_.Value)" }) |
        Out-File -FilePath $cfile -Encoding ascii

    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $pythonActif -m pip install --target $site --platform win_amd64 --python-version $mm `
        --implementation cp --only-binary=:all: -c $cfile --no-warn-script-location --disable-pip-version-check $Roue
    $codePip = $LASTEXITCODE
    $ErrorActionPreference = $old
    if ($codePip -ne 0) { throw "pip install a echoue (voir le message ci-dessus)" }

    $incoherences = @()
    Get-ChildItem $site -Directory -Filter '*.dist-info' | ForEach-Object {
        if ($_.Name -match '^(.+?)-([^-]+)\.dist-info$') {
            $n = ($Matches[1].ToLower() -replace '[-_.]+', '-')
            $v = $Matches[2]
            Write-Host "  + $($_.BaseName)"
            if ($contraintes.ContainsKey($n) -and $contraintes[$n] -ne $v) {
                $incoherences += "$n : installe $v, environnement $($contraintes[$n])"
            }
        }
    }
    if ($incoherences.Count -gt 0) {
        throw "versions incoherentes avec le modele :`n  $($incoherences -join "`n  ")"
    }
    Ok "versions identiques a pip freeze"

    # ---------- 4. Lanceur et verification ----------
    Copy-Item (Join-Path $ici 'sentiment.cmd') $app -Force
    Copy-Item (Join-Path $ici 'LISEZMOI.txt') $app -Force
    $cmd = Join-Path $app 'sentiment.cmd'

    $r = Run-Native $cmd @('--version')
    if ($r.Code -ne 0 -or $r.Out -notmatch [regex]::Escape($version)) { throw "--version : $($r.Out)" }
    Ok "sentiment --version : $($r.Out.Trim())"

    $r = Run-Native $cmd @('Livraison rapide, tres satisfait')
    if ($r.Code -ne 0 -or $r.Out -notmatch 'positive') { throw "prediction positive : $($r.Out)" }
    Ok "prediction : $($r.Out.Trim())"

    $r = Run-Native $cmd @('--json', 'Colis abime, service client injoignable')
    if ($r.Code -ne 0 -or $r.Out -notmatch 'negative') { throw "prediction negative : $($r.Out)" }
    Ok "sortie JSON : $($r.Out.Trim())"

    $r = Run-Native $cmd @(' ')
    if ($r.Code -ne 2) { throw "texte vide : code $($r.Code) au lieu de 2 ($($r.Out))" }
    Ok "texte vide : code 2"

    $taille = (Get-ChildItem $app -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
    Write-Host ("taille de build\app : {0:N0} Mo" -f $taille)

    # ---------- 5. Compilation ----------
    if ($SansCompilation) {
        Write-Host "Compilation ignoree (-SansCompilation). Dossier pret : $app"
    } else {
        & $iscc "/DAppVersion=$version" (Join-Path $ici 'sentiment.iss')
        if ($LASTEXITCODE -ne 0) { throw "ISCC a echoue" }
        Write-Host "Installateur : $(Join-Path $ici "Output\sentiment-app-$version-setup.exe")" -ForegroundColor Cyan
    }
}
catch {
    Write-Host "ECHEC $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
