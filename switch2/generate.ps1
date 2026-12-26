param(
    [Parameter(Mandatory=$true)][string]$GameRoot,
    [Parameter(Mandatory=$true)][string]$ReXGlue
)
$ErrorActionPreference = 'Stop'
$cli = (Resolve-Path -LiteralPath $ReXGlue).Path
$files = (Resolve-Path -LiteralPath $GameRoot).Path.Replace('\','/').TrimEnd('/')
foreach ($name in @('default.xex','XMediaFacade_default.xex','SpeechFacade_default.xex')) {
    if (!(Test-Path -LiteralPath (Join-Path $files $name) -PathType Leaf)) { throw "Missing $name" }
}
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $source = Get-Content -Raw -LiteralPath forzahorizon2_manifest.toml
    $match = [regex]::Match($source, '(?m)^game_root *= *"([^"]+)"')
    if (!$match.Success) {throw "Cannot find game_root"}
    $local = $source.Replace($match.Groups[1].Value,$files)
    [System.IO.File]::WriteAllText((Join-Path $PWD 'fh2_local.toml'),$local,[System.Text.UTF8Encoding]::new($false))
    & $cli codegen fh2_local.toml
    if ($LASTEXITCODE -ne 0) {throw "ReXGlue exited with code $LASTEXITCODE"}
} finally { Pop-Location }
