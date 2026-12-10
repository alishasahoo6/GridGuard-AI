$ErrorActionPreference = 'Stop'
$directory = Join-Path (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path 'artifacts/ml-research/phase-6-4b-input'
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$site = 'https://dataverse.harvard.edu'
$metadata = Join-Path $directory 'release.json'
if (-not (Test-Path -LiteralPath $metadata)) {
    curl.exe -fsSL --max-time 45 --max-filesize 131072 --output $metadata "$site/api/datasets/:persistentId/versions/2.0?persistentId=doi%3A10.7910%2FDVN%2FGOCHJH"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
$release = (Get-Content -LiteralPath $metadata -Raw | ConvertFrom-Json).data
if ($release.datasetPersistentId -ne 'doi:10.7910/DVN/GOCHJH' -or
    $release.versionNumber -ne 2 -or $release.versionMinorNumber -ne 0 -or
    $release.license.rightsIdentifier -ne 'CC0-1.0') {
    throw 'Unexpected CEEW DOI, version or license'
}
$selection = [ordered]@{
    '5425327' = 'bareilly_daily.csv'
    '5425326' = 'mathura_daily.csv'
    '5425312' = 'mathura_interval.csv'
    '5425325' = 'bareilly_interval.csv'
}
$selected = @($release.files | Where-Object { -not $_.restricted -and $selection.Contains([string]$_.dataFile.id) })
if ($selected.Count -ne 4 -or (($selected.dataFile.originalFileSize | Measure-Object -Sum).Sum + 131072) -gt 250000000) {
    throw 'Unexpected file inventory or download budget exceeded'
}
foreach ($id in $selection.Keys) {
    $file = ($selected | Where-Object { $_.dataFile.id -eq $id }).dataFile
    $size = [long]$file.originalFileSize
    if ($size -le 0 -or $file.checksum.type -ne 'MD5') {
        throw "Missing catalog size or checksum for $id"
    }
    $target = Join-Path $directory $selection[$id]
    if (-not (Test-Path -LiteralPath $target)) {
        curl.exe -fsSL --max-time 360 --max-filesize $size --output $target "$site/api/access/datafile/${id}?format=original"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    if ((Get-Item -LiteralPath $target).Length -ne $size -or
        (Get-FileHash -Algorithm MD5 -LiteralPath $target).Hash -ne $file.checksum.value) {
        throw "Original CSV size or checksum mismatch for $id"
    }
    Write-Output "$id $size bytes verified"
}
