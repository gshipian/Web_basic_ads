param([string]$RunDirectory=(Join-Path $env:TEMP 'ad-demo-local'), [switch]$WhatIf)
$ErrorActionPreference='Stop'
$run=[IO.Path]::GetFullPath($RunDirectory).TrimEnd('\','/').Replace('/','\')
$pidFile=Join-Path $run 'pids.json'
if(!(Test-Path -LiteralPath $pidFile)){throw "No instance record found: $pidFile"}
$owned=@()
foreach($recordedId in (Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json)){
 $process=Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$recordedId)" -ErrorAction Stop
 if(!$process){continue}
 $line=([string]$process.CommandLine).Replace('/','\')
 $base=[regex]::Escape($run)
 $isWeb=$process.Name -eq 'java.exe' -and $line -match ('(?i)-Dcatalina\.base="?'+$base+'\\(shop|platform|news|feed)(?=["\s]|$)')
 $isDatabase=$process.Name -eq 'mysqld.exe' -and $line -match ('(?i)--datadir="?'+$base+'\\mysql(?=["\s]|$)')
 if($isWeb -or $isDatabase){$owned+=$process}
 else{Write-Warning "Skipped PID ${recordedId}: it does not belong to $run"}
}
if(!$owned.Count){Write-Output 'No matching local instance is running.';exit 0}
# Stop websites first, then shut down only their own test database.
foreach($process in ($owned | Sort-Object @{Expression={if($_.Name -eq 'mysqld.exe'){1}else{0}}})){
 $current=Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ProcessId)" -ErrorAction Stop
 if(!$current -or $current.CreationDate -ne $process.CreationDate){continue}
 if($WhatIf){Write-Output "Would stop $($process.Name), PID $($process.ProcessId), in $run";continue}
 if($process.Name -eq 'mysqld.exe'){
  $line=[string]$process.CommandLine
  if($line -notmatch '--port=(\d+)'){throw 'Cannot determine this local database port.'}
  $databasePort=[int]$Matches[1]
  $admin=Join-Path (Split-Path $process.ExecutablePath -Parent) 'mysqladmin.exe'
  if(!(Test-Path -LiteralPath $admin)){throw "Missing database shutdown utility: $admin"}
  & $admin --no-defaults --protocol=TCP --host=127.0.0.1 "--port=$databasePort" --user=root --connect-timeout=3 shutdown
  if($LASTEXITCODE -ne 0){throw "Database shutdown failed. The database was not force-killed (PID $($process.ProcessId))."}
 }else{Stop-Process -Id $process.ProcessId -ErrorAction Stop}
 Write-Output "Stopped $($process.Name), PID $($process.ProcessId)"
}
if(!$WhatIf){Write-Output 'Local instance stopped. Its database files were kept.'}
