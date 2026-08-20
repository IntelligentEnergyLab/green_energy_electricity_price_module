param(
    [string]$OutputDirectory = (Join-Path $PSScriptRoot 'downloads')
)

$ErrorActionPreference = 'Stop'
$resolvedOutput = [System.IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Path $resolvedOutput -Force | Out-Null

# Official OPSD package (CC BY 4.0 package metadata; inspect upstream source rights).
$opsd15 = 'https://data.open-power-system-data.org/time_series/2020-10-06/time_series_15min_singleindex.csv'
$opsd60 = 'https://data.open-power-system-data.org/time_series/2020-10-06/time_series_60min_singleindex.csv'
Invoke-WebRequest -Uri $opsd15 -OutFile (Join-Path $resolvedOutput 'time_series_15min_singleindex.csv')
Invoke-WebRequest -Uri $opsd60 -OutFile (Join-Path $resolvedOutput 'time_series_60min_singleindex.csv')

# Official SimBench complete time-series package (ODbL), code 1-complete_data-mixed-all-2-sw.
$simbench = 'https://daks.uni-kassel.de/bitstreams/f0af709d-72cd-403c-a8fa-51ee93c34f66/download'
Invoke-WebRequest -Uri $simbench -OutFile (Join-Path $resolvedOutput 'simbench_complete.zip')

Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $resolvedOutput 'time_series_15min_singleindex.csv')
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $resolvedOutput 'time_series_60min_singleindex.csv')
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $resolvedOutput 'simbench_complete.zip')

Write-Host 'Downloads complete. The demo keeps only the documented 96-row subsets; see each source_manifest.json.'
