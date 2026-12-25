# Reproduce native outputs using PowerShell 7 on Windows and licensed Minitab 22.
# Only an empty private automation session is used. No open file is modified.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$culture = [Globalization.CultureInfo]::InvariantCulture
$output = Join-Path $PSScriptRoot 'results'
$summary = Get-Content -LiteralPath (Join-Path $output 'summary.json') -Raw | ConvertFrom-Json
if ($null -eq $summary.baseline) { throw 'The baseline failed its eligibility checks.' }
$gage = @(Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'data/crossed.csv') |
    Sort-Object { [int]$_.operator }, { [int]$_.part }, { [int]$_.trial })
$line = @(Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'data/production.csv') |
    Where-Object { $_.phase -eq 'baseline' })
if ($gage.Count -ne 180 -or $line.Count -ne 160) { throw 'Unexpected study size.' }

function Set-StudyColumn([int]$Index, [string]$Name, [string[]]$Values) {
    foreach ($value in $Values) {
        if ($value -notmatch '^\d+(\.\d+)?$') { throw "Invalid value for $Name" }
    }
    $project.ExecuteCommand("SET C$Index`n" + ($Values -join "`n") + "`nEND.")
    $column = $project.Worksheets.Item(1).Columns.Item($Index)
    $column.Name = $Name
    $loaded = @($column.GetData())
    if ($loaded.Count -ne $Values.Count) { throw "Incomplete data in $Name" }
    for ($j = 0; $j -lt $Values.Count; $j++) {
        if ([Math]::Abs($loaded[$j] - [double]::Parse($Values[$j], $culture)) -gt 1e-10) {
            throw "Round-trip mismatch in $Name"
        }
    }
}

function Invoke-StudyCommand([string]$Command, [string]$Figure) {
    $before = $project.Commands.Count
    $project.ExecuteCommand($Command)
    $graphs = 0
    for ($i = $before + 1; $i -le $project.Commands.Count; $i++) {
        $items = $project.Commands.Item($i).Outputs
        for ($k = 1; $k -le $items.Count; $k++) {
            $item = $items.Item($k)
            if ($item.ErrorCode -gt 0) { throw "Minitab error $($item.ErrorCode) in $Figure" }
            if ($Figure -eq 'minitab-grr.png' -and $k -le 2) {
                $tables.Add(([string]$item.Text).Trim())
            }
            $graph = $null
            try { $graph = $item.Graph } catch { continue }
            if ($null -ne $graph) {
                $graphs++
                # Keep the component comparison from the six separate Gage R&R plots.
                if ($graphs -eq 1) {
                    $graph.SaveAs((Join-Path $staging $Figure), $false, 3, 1600, 1200)
                }
            }
        }
    }
    if ($graphs -lt 1) { throw "Expected a graph for $Figure." }
}

$staging = (New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid()))).FullName
$tables = [Collections.Generic.List[string]]::new()
$app = New-Object -ComObject 'Mtb.Application'
try {
    $project = $app.ActiveProject
    if ($project.Commands.Count -ne 0 -or $project.Worksheets.Count -ne 1 -or
        $project.Worksheets.Item(1).Columns.Count -ne 0) {
        throw 'The initial worksheet is not empty. Existing work was preserved.'
    }
    $app.UserInterface.Visible = $false
    $app.UserInterface.DisplayAlerts = $false
    Set-StudyColumn 1 'Part' $gage.part
    Set-StudyColumn 2 'Operator' $gage.operator
    Set-StudyColumn 3 'Reading' $gage.diameter_mm
    Set-StudyColumn 4 'Diameter' $line.adjusted_mm
    Invoke-StudyCommand -Figure 'minitab-grr.png' -Command @'
GAGERR;
 PARTS C1;
 OPERS C2;
 RESPONSE C3;
 STUDYVAR 6;
 PVALUE 0.05;
 LSL 49.8;
 USL 50.2;
 SVARCOMP C5 C6;
 SSTUDYVAR C7 C8;
 SDISTINCT C9;
 SEPARATE.
'@
    Invoke-StudyCommand -Figure 'minitab-capability.png' -Command @'
CAPA C4 5;
 LSPEC 49.8;
 USPEC 50.2;
 TARGET 50;
 POOLED;
 BIASED;
 OBIASED;
 CP C10;
 CPK C11;
 PP C12;
 PPK C13;
 TITLE "Synthetic baseline | Corrected diameter (mm)".
'@
    $mapping = [ordered]@{gage_variance=5; pct_study=8; gage_six_sigma_mm=7; distinct_categories=9
        cp=10; cpk=11; pp=12; ppk=13}
    $csv = @('metric,value')
    foreach ($pair in $mapping.GetEnumerator()) {
        $column = $project.Worksheets.Item(1).Columns.Item($pair.Value)
        $value = [double]@($column.GetData())[0]
        $csv += "$($pair.Key),$($value.ToString('R', $culture))"
    }
    [IO.File]::WriteAllLines((Join-Path $staging 'minitab.csv'), $csv, [Text.UTF8Encoding]::new($false))
    [IO.File]::WriteAllText((Join-Path $staging 'minitab-anova.txt'),
                          (($tables -join "`n`n") -replace '(?m)[ \t]+(?=\r?$)', '') + "`n", [Text.UTF8Encoding]::new($false))
    foreach ($name in 'minitab-grr.png','minitab-capability.png','minitab.csv','minitab-anova.txt') {
        Copy-Item -LiteralPath (Join-Path $staging $name) -Destination (Join-Path $output $name) -Force
    }
    $csv
} finally {
    if ($null -ne $project) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($project) }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
