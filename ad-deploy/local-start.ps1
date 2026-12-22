param([string]$TomcatHome='', [switch]$KeepAlive, [int]$BasePort=19100,
      [int]$DatabasePort=33317, [string]$RunDirectory='')
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent

# Keep new databases out of Temp and away from the project path, which may contain non-ASCII characters.
$runtimeRoot=Join-Path $env:LOCALAPPDATA 'WebBasicAds'
function Get-DefaultRunDirectory([string]$Name){
 $persistent=Join-Path $runtimeRoot $Name
 $legacy=Join-Path $env:TEMP $Name
 $legacyData=Join-Path $legacy 'mysql'
 if(!(Test-Path -LiteralPath $persistent) -and (Test-Path -LiteralPath $legacyData -PathType Container)){
  if(Get-ChildItem -LiteralPath $legacyData -File -Recurse -Force | Select-Object -First 1){
   return $legacy
  }
 }
 return $persistent
}
function Test-LocalPortAvailable([int]$Candidate){
 $probe=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,$Candidate)
 try{
  $probe.Server.ExclusiveAddressUse=$true
  $probe.Start()
  return $true
 }catch [Net.Sockets.SocketException]{return $false}
 finally{$probe.Stop()}
}
if($BasePort -lt 1024 -or $BasePort -gt 65532 -or $DatabasePort -lt 1024 -or $DatabasePort -gt 65535){throw 'Choose website ports between 1024 and 65532, and a database port between 1024 and 65535.'}
if($DatabasePort -ge $BasePort -and $DatabasePort -le ($BasePort+3)){throw 'The database port must be different from the four website ports.'}
# With the default command, avoid an old instance without stopping it or
# copying files into its running Tomcat webapps or database directory.
if(!$PSBoundParameters.ContainsKey('BasePort') -and !$PSBoundParameters.ContainsKey('DatabasePort') -and !$RunDirectory){
 $moved=$false
 while($true){
  $busy=@(@($DatabasePort,$BasePort,($BasePort+1),($BasePort+2),($BasePort+3)) | Where-Object {!(Test-LocalPortAvailable $_)})
  if(!$busy.Count){break}
  $moved=$true;$BasePort+=100;$DatabasePort+=100
  if($BasePort -gt 65532 -or $DatabasePort -gt 65535){throw 'No free local port group found. Choose -BasePort and -DatabasePort explicitly.'}
 }
 if($moved){
  $RunDirectory=Get-DefaultRunDirectory "ad-demo-local-$BasePort-$DatabasePort"
  Write-Output "Default ports are occupied. Using website ports $BasePort-$($BasePort+3), database port $DatabasePort, and a separate local run directory."
 }
}
$run=if($RunDirectory){$RunDirectory}else{Get-DefaultRunDirectory 'ad-demo-local'}
foreach($checkPort in @($DatabasePort,$BasePort,($BasePort+1),($BasePort+2),($BasePort+3))){
 if(!(Test-LocalPortAvailable $checkPort)){throw "Port $checkPort is already in use. Stop the previous local instance or choose different ports."}
}
if(!$TomcatHome){$TomcatHome=Join-Path $root 'course-system\.local\apache-tomcat-10.1.62'}
if(!(Test-Path "$TomcatHome\bin\bootstrap.jar")){throw 'Specify -TomcatHome with an installed Tomcat directory.'}
$jdk=Join-Path $root '.tools\jdk21\jdk-21.0.12.1+1'
$mysql='C:\Program Files\MySQL\MySQL Server 8.0\bin'
New-Item -ItemType Directory -Force $run | Out-Null
$dbdata=Join-Path $run 'mysql'
$systemTables=Join-Path $dbdata 'mysql.ibd'
if(!(Test-Path -LiteralPath $systemTables -PathType Leaf)){
 if((Test-Path -LiteralPath (Join-Path $run 'initialized')) -or
    ((Test-Path -LiteralPath $dbdata) -and (Get-ChildItem -LiteralPath $dbdata -Force | Select-Object -First 1))){
  throw "MySQL data directory is incomplete: $dbdata. Existing files were kept. Select a new -RunDirectory or restore the database from backup."
 }
 New-Item -ItemType Directory -Force $dbdata | Out-Null
 $ErrorActionPreference='Continue'
 & "$mysql\mysqld.exe" --no-defaults --initialize-insecure "--basedir=$(Split-Path $mysql)" "--datadir=$dbdata" --console 2> "$run\mysql-init.log"
 $ErrorActionPreference='Stop'
 if($LASTEXITCODE -ne 0){throw "MySQL initialization failed. Read $run\mysql-init.log"}
}
$db=Start-Process "$mysql\mysqld.exe" -ArgumentList @('--no-defaults',('"--basedir='+ (Split-Path $mysql)+'"'),('"--datadir='+$dbdata+'"'),"--port=$DatabasePort",'--bind-address=127.0.0.1','--mysqlx=OFF','--console') -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\mysql-out.log" -RedirectStandardError "$run\mysql-error.log"
$pids=@($db.Id)
$ErrorActionPreference='Continue'
$dbReady=$false
for($i=0;$i -lt 30;$i++){
 if($db.HasExited){break}
 & "$mysql\mysqladmin.exe" --no-defaults '--host=127.0.0.1' "--port=$DatabasePort" '--user=root' '--connect-timeout=2' ping 2>$null | Out-Null
 if($LASTEXITCODE -eq 0){$dbReady=$true;break}
 Start-Sleep -Milliseconds 500
}
$ErrorActionPreference='Stop'
if(!$dbReady){throw "Local MySQL is not reachable. Read $run\mysql-error.log"}
function Invoke-LocalSqlFile([string]$FileName){
 $sql=[IO.File]::ReadAllText((Join-Path $PSScriptRoot $FileName))
 $pi=[Diagnostics.ProcessStartInfo]::new("$mysql\mysql.exe","--no-defaults --default-character-set=utf8mb4 --host=127.0.0.1 --port=$DatabasePort --user=root");$pi.UseShellExecute=$false;$pi.RedirectStandardInput=$true;$pi.CreateNoWindow=$true
 $proc=[Diagnostics.Process]::Start($pi);$bytes=[Text.Encoding]::UTF8.GetBytes($sql);$proc.StandardInput.BaseStream.Write($bytes,0,$bytes.Length);$proc.StandardInput.Close();$proc.WaitForExit()
 if($proc.ExitCode -ne 0){throw "SQL failed: $FileName"}
}
try{
 if(!(Test-Path "$run\initialized")){
  Invoke-LocalSqlFile 'init.sql'
  Set-Content "$run\initialized" 'ok'
 }else{
  Invoke-LocalSqlFile 'migrate-local-accounts.sql'
  Invoke-LocalSqlFile 'migrate-shop-catalog.sql'
  Invoke-LocalSqlFile 'migrate-shop-members.sql'
 }
}catch{
 & "$mysql\mysqladmin.exe" --no-defaults --host=127.0.0.1 "--port=$DatabasePort" --user=root shutdown
 throw
}
$gson='C:\Users\tester\.m2\repository\com\google\code\gson\gson\2.11.0\gson-2.11.0.jar'
$jdbc='C:\Users\tester\.m2\repository\com\mysql\mysql-connector-j\9.7.0\mysql-connector-j-9.7.0.jar'
function Install-LocalWebClasses([string]$SiteBase, [string]$SourceDirectory){
 $sitePath=(Resolve-Path -LiteralPath $SiteBase).ProviderPath
 $classes=Join-Path $sitePath 'webapps\ROOT\WEB-INF\classes'
 $stage=Join-Path $sitePath "temp\classes-$([Guid]::NewGuid().ToString('N'))"
 $previous="$stage.previous"
 New-Item -ItemType Directory -Path $stage | Out-Null
 try {
  # Tomcat checks the real path's case even on Windows. Compile into an empty
  # directory so a previous release's package names cannot affect the output.
  $sources=@(Get-ChildItem -LiteralPath $SourceDirectory -Recurse -Filter '*.java' | ForEach-Object FullName)
  & "$jdk\bin\javac.exe" --release 17 -encoding UTF-8 -cp "$TomcatHome\lib\servlet-api.jar;$gson" -d $stage @sources
  if($LASTEXITCODE -ne 0){throw "Compile failed: $SourceDirectory"}
  if(Test-Path -LiteralPath $classes){[IO.Directory]::Move($classes,$previous)}
  try {
   [IO.Directory]::Move($stage,$classes)
  } catch {
   if(Test-Path -LiteralPath $previous){[IO.Directory]::Move($previous,$classes)}
   throw
  }
  if(Test-Path -LiteralPath $previous){Remove-Item -LiteralPath $previous -Recurse -Force}
 } finally {
  if(Test-Path -LiteralPath $stage){Remove-Item -LiteralPath $stage -Recurse -Force}
 }
}
function Read-LocalWebsite([int]$Port, [string]$ApiPath){
 $request=[Net.HttpWebRequest]::Create("http://127.0.0.1:$Port/api/$ApiPath")
 $request.Proxy=$null
 $request.Timeout=2000
 $response=$request.GetResponse()
 try {
  $reader=[IO.StreamReader]::new($response.GetResponseStream())
  try { return $reader.ReadToEnd() }
  finally { $reader.Dispose() }
 } finally { $response.Dispose() }
}
$names=@('shop','platform','news','feed');$origins=($names | ForEach-Object -Begin {$port=$BasePort} -Process {"http://127.0.0.1:$port";$port++}) -join ','
$relayKey=[Guid]::NewGuid().ToString('N')+[Guid]::NewGuid().ToString('N')
# Keep existing local interest records readable while rotating the relay credential.
$env:AD_IDENTITY_KEY='local-demo-only-secret'
foreach($site in $names){
 $port=$BasePort+[Array]::IndexOf($names,$site);$base=Join-Path $run $site;$web=Join-Path $base 'webapps\ROOT'
 foreach($dir in @('conf','logs','temp','work','webapps\ROOT\WEB-INF\lib')){New-Item -ItemType Directory -Force "$base\$dir" | Out-Null}
 Copy-Item "$TomcatHome\conf\*" "$base\conf" -Recurse -Force
 Copy-Item "$root\ad-$site\view\*" $web -Recurse -Force
 Copy-Item $gson,$jdbc "$web\WEB-INF\lib" -Force
 Install-LocalWebClasses $base "$root\ad-$site\backend\src\main\java"
 [IO.File]::WriteAllText("$base\conf\server.xml",'<Server port="-1"><Service name="local"><Connector port="'+$port+'" address="127.0.0.1" protocol="HTTP/1.1" URIEncoding="UTF-8"/><Engine name="local" defaultHost="localhost"><Host name="localhost" appBase="webapps" autoDeploy="true"/></Engine></Service></Server>')
 [IO.File]::WriteAllText("$base\conf\context.xml",'<Context sessionCookieName="AD_'+$site.ToUpper()+'"/>')
 $env:SITE=$site;$env:DB_URL="jdbc:mysql://127.0.0.1:${DatabasePort}/${site}?allowPublicKeyRetrieval=true&useSSL=false&characterEncoding=UTF-8";$env:DB_USER=$site;$env:DB_PASSWORD='demo-local-password';$env:PLATFORM_URL="http://127.0.0.1:$($BasePort+1)";$env:PLATFORM_INTERNAL=$env:PLATFORM_URL;$env:PUBLIC_URL="http://127.0.0.1:$port";$env:SHOP_URL="http://127.0.0.1:$BasePort";$env:ALLOWED_ORIGINS=$origins;$env:INTERNAL_KEY=$relayKey
 $args=@('-Dcatalina.home="'+$TomcatHome+'"','-Dcatalina.base="'+$base+'"','-Dfile.encoding=UTF-8','-cp','"'+$TomcatHome+'\bin\bootstrap.jar;'+$TomcatHome+'\bin\tomcat-juli.jar"','org.apache.catalina.startup.Bootstrap','start')
 $proc=Start-Process "$jdk\bin\java.exe" -ArgumentList $args -WindowStyle Hidden -PassThru -RedirectStandardOutput "$base\logs\out.log" -RedirectStandardError "$base\logs\error.log"
 $pids+=$proc.Id
}
$pids | ConvertTo-Json | Set-Content "$run\pids.json"
Write-Output "Local run directory: $run"
Write-Output "Local websites starting: http://127.0.0.1:$BasePort through $($BasePort+3)"
foreach($site in $names){
 $port=$BasePort+[Array]::IndexOf($names,$site);$ready=$false
 for($i=0;$i -lt 30;$i++){
  try {
  $config=Read-LocalWebsite $port 'session' | ConvertFrom-Json
   if($config.site -eq $site){$ready=$true;break}
  } catch {}
  Start-Sleep -Milliseconds 500
 }
 if(!$ready){throw "Website $site not ready. Read $run\$site\logs\error.log"}
 try {
 if($site -eq 'platform'){continue}
 $catalog=@{shop='products'; news='articles'; feed='posts'}[$site]
 $content=Read-LocalWebsite $port $catalog
 if(!$content.TrimStart().StartsWith('[')){throw "Expected a JSON array from /api/$catalog."}
 } catch {
  throw "Website $site could not load public content. $($_.Exception.Message) Read $run\$site\logs\error.log"
 }
}
Write-Output "All four websites ready. Test in another terminal: `$env:AD_TEST_BASE_PORT='$BasePort'; python ad-deploy/test-local.py"
for($i=0;$i -lt $names.Count;$i++){Write-Output "$($names[$i]): http://127.0.0.1:$($BasePort+$i)/"}
if($KeepAlive){
 try{while($true){Start-Sleep -Seconds 10}}
 finally{& (Join-Path $PSScriptRoot 'local-stop.ps1') -RunDirectory $run}
}
