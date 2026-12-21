param(
 [string]$RunDirectory='',
 [switch]$All,
 [switch]$WhatIf
)
$ErrorActionPreference='Stop'
$runtimeRoot=Join-Path $env:LOCALAPPDATA 'WebBasicAds'

if($All -and $PSBoundParameters.ContainsKey('RunDirectory')){
 throw 'Use either -All or -RunDirectory.'
}

function Get-ArgumentValue([string]$CommandLine, [string]$Option){
 $escaped=[regex]::Escape($Option)
 $match=[regex]::Match($CommandLine,'(?:^|\s)(?:"'+$escaped+'([^"]+)"|'+$escaped+'(?:"([^"]+)"|([^"\s]+)))(?=\s|$)')
 if($match.Success){return $match.Groups[1].Value+$match.Groups[2].Value+$match.Groups[3].Value}
}

function Test-RunDirectory([string]$Path){
 $hasLogs=Test-Path -LiteralPath (Join-Path $Path 'mysql-error.log') -PathType Leaf
 $hasRecord=Test-Path -LiteralPath (Join-Path $Path 'pids.json') -PathType Leaf
 $defaultName=(Split-Path -Leaf $Path) -match '^ad-demo-local(?:-\d+-\d+)?$'
 return $hasLogs -and ($hasRecord -or $defaultName)
}

if($All){
 $searchRoots=@($runtimeRoot,$env:TEMP) | Where-Object {Test-Path -LiteralPath $_ -PathType Container}
 $directories=@(Get-ChildItem -LiteralPath $searchRoots -Directory -Filter 'ad-demo-*' |
  Where-Object {Test-RunDirectory $_.FullName} | ForEach-Object FullName)
}else{
 if(!$RunDirectory){
  $RunDirectory=Join-Path $runtimeRoot 'ad-demo-local'
  $legacy=Join-Path $env:TEMP 'ad-demo-local'
  if(!(Test-Path -LiteralPath $RunDirectory) -and (Test-Path -LiteralPath $legacy)){
   $RunDirectory=$legacy
  }
 }
 $resolved=Resolve-Path -LiteralPath $RunDirectory -ErrorAction SilentlyContinue
 if(!$resolved){throw "Local run directory not found: $RunDirectory"}
 $directories=@($resolved.ProviderPath)
}
if(!$directories.Count){Write-Output 'No project run directories found.';return}

try{
 $processes=@(Get-CimInstance Win32_Process -Filter "Name='java.exe' OR Name='mysqld.exe'" -ErrorAction Stop)
}catch{
 throw "Cannot read process command lines. Run this script from Windows PowerShell on the host where the project was started. $($_.Exception.Message)"
}
$websites=@()
$databaseCandidates=@()
foreach($process in $processes){
 $line=[string]$process.CommandLine
 if(!$line){continue}
 if($process.Name -eq 'java.exe'){
  $base=Get-ArgumentValue $line '-Dcatalina.base='
  if(!$base -or $line -notmatch 'org\.apache\.catalina\.startup\.Bootstrap'){continue}
  $run=Split-Path -Parent $base
  if((Split-Path -Leaf $base) -notin @('shop','platform','news','feed') -or $run -notin $directories){continue}
  $websites+=@{Process=$process;Run=$run}
 }else{
  $data=Get-ArgumentValue $line '--datadir='
  $port=Get-ArgumentValue $line '--port='
  if(!$data -or $port -notmatch '^\d+$'){continue}
  $run=Split-Path -Parent $data
  if((Split-Path -Leaf $data) -ne 'mysql' -or $run -notin $directories){continue}
  $databaseCandidates+=@{Process=$process;Run=$run;Port=[int]$port}
 }
}

function Get-ListeningOwner([int]$Port){
 foreach($row in (netstat.exe -ano -p tcp)){
  if($row -match "^\s*TCP\s+127\.0\.0\.1:$Port\s+0\.0\.0\.0:0\s+\S+\s+(\d+)\s*$"){return [int]$Matches[1]}
 }
}

$databases=@()
foreach($group in ($databaseCandidates | Group-Object -Property {$_.Port})){
 $databasePort=$group.Group[0].Port
 $ownerId=Get-ListeningOwner $databasePort
 $verified=$group.Group | Where-Object {$_.Process.ProcessId -eq $ownerId} | Select-Object -First 1
 if($verified){$databases+=$verified;continue}

 # The launch process and the MySQL server can have different PIDs.
 $server=$processes | Where-Object {$_.ProcessId -eq $ownerId -and $_.Name -eq 'mysqld.exe'} | Select-Object -First 1
 $launcher=$group.Group | Where-Object {$_.Process.ProcessId -eq $server.ParentProcessId} | Select-Object -First 1
 if($server -and $launcher){
  $databases+=@{Process=$server;Run=$launcher.Run;Port=$databasePort}
 }else{
  Write-Warning "Cannot verify the MySQL listener on port $databasePort. It was left running."
 }
}

$owned=@($websites)+@($databases)
if(!$owned.Count){Write-Output 'No matching project listeners or web processes were found.';return}

foreach($instance in $owned){
 $process=$instance.Process
 $current=Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ProcessId)" -ErrorAction Stop
 if(!$current -or $current.CreationDate -ne $process.CreationDate){continue}
 if($WhatIf){
  Write-Output "Would stop $($process.Name), PID $($process.ProcessId), in $($instance.Run)"
  continue
 }
 if($process.Name -eq 'mysqld.exe'){
  if((Get-ListeningOwner $instance.Port) -ne $process.ProcessId){
   Write-Warning "The listener on port $($instance.Port) changed. It was left running."
   continue
  }
  $admin=Join-Path (Split-Path $process.ExecutablePath -Parent) 'mysqladmin.exe'
  if(!(Test-Path -LiteralPath $admin)){throw "Missing MySQL shutdown utility: $admin"}
  & $admin --no-defaults --protocol=TCP --host=127.0.0.1 "--port=$($instance.Port)" --user=root --connect-timeout=3 shutdown
  if($LASTEXITCODE -ne 0){throw "MySQL shutdown failed on port $($instance.Port)."}
 }else{
  Stop-Process -Id $process.ProcessId -ErrorAction Stop
 }
 Write-Output "Stopped $($process.Name), PID $($process.ProcessId)."
}
