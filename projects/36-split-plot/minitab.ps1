# Run after run.py on Windows with licensed Minitab 22. Use a fresh worksheet.
$ErrorActionPreference='Stop'
$culture=[Globalization.CultureInfo]::InvariantCulture
$days=@(Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'results/paired.csv'))
if ($days.Count -ne 12) { throw 'Expected 12 independent day pairs' }
$app=New-Object -ComObject 'Mtb.Application'
try {
    $project=$app.ActiveProject
    if ($project.Commands.Count -ne 0 -or $project.Worksheets.Count -ne 1 -or
        $project.Worksheets.Item(1).Columns.Count -ne 0) {throw 'Use an empty Minitab session.'}
    $app.UserInterface.Visible=$false
    $app.UserInterface.DisplayAlerts=$false
    $values=@($days.warm)
    foreach ($v in $values) {
        if ($v -notmatch '^-?\d+(\.\d+)?$') {throw 'Invalid day contrast'}
    }
    $project.ExecuteCommand("SET C1`n"+($values -join "`n")+"`nEND.")
    $column=$project.Worksheets.Item(1).Columns.Item(1)
    $column.Name='WarmDiff'
    $read=@($column.GetData())
    if ($read.Count -ne 12) {throw 'Incomplete load'}
    for($i=0;$i -lt 12;$i++){
        if ([Math]::Abs($read[$i]-[double]::Parse($values[$i],$culture)) -gt 1e-9) {throw 'Round-trip mismatch'}
    }
    $before=$project.Commands.Count
    $project.ExecuteCommand("ONET C1;`n TEST 0;`n SPVALUE C2;`n SCONF C3 C4.")
    $tables=[Collections.Generic.List[string]]::new()
    for ($j=$before+1;$j -le $project.Commands.Count;$j++) {
        $items=$project.Commands.Item($j).Outputs
        for ($i=1;$i -le $items.Count;$i++) {
            $item=$items.Item($i)
            if ($item.ErrorCode -gt 0) {throw "Minitab error $($item.ErrorCode)"}
            $value=([string]$item.Text).Trim()
            if ($value.Length) { $tables.Add($value) }
        }
    }
    $result=@('p_two_sided','lower95','upper95')
    $estimate=@(Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'results/estimates.csv') | Where-Object effect -EQ Warm)[0]
    foreach ($i in 2..4) {
        $x=@($project.Worksheets.Item(1).Columns.Item($i).GetData())[0]
        if ($null -eq $x) {throw "No numeric result in C$i"}
        $name=$result[$i-2]
        if ([Math]::Abs($x-[double]::Parse($estimate.$name,$culture)) -gt 1e-7){throw "Mismatch for $name"}
        Write-Output "$name = $($x.ToString('R',$culture))"
    }
    $tables
} finally {
    if ($null -ne $project) {[void][Runtime.InteropServices.Marshal]::ReleaseComObject($project)}
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
