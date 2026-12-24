$ErrorActionPreference='Continue'; $ProgressPreference='SilentlyContinue'; mkdir shots -Force | Out-Null
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
function Shot($n){ $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height; $g=[Drawing.Graphics]::FromImage($i); $g.CopyFromScreen(0,0,0,0,$i.Size); $i.Save("$pwd\shots\$n.png") }
$D="$env:LOCALAPPDATA\Linkfolio\data"; $I="$env:LOCALAPPDATA\Programs\Linkfolio"; $H=@{'X-App'='1'}
function Api($p,$b){ $u="http://127.0.0.1:$(Get-Content $D\port)/api/$p"; if($b){Invoke-RestMethod $u -Method Post -Headers $H -ContentType 'application/json' -Body $b}else{Invoke-RestMethod $u} }
function Wins { Get-Process Linkfolio -EA 0 | % { "$($_.Id) '$($_.MainWindowTitle)' $($_.MainWindowHandle)" } }
(Get-CimInstance Win32_OperatingSystem).Caption
Start-Process .\Linkfolio-Setup.exe '/S' -Wait
"installed: $(Test-Path $I\Linkfolio.exe) desktop: $(Test-Path "$([Environment]::GetFolderPath('Desktop'))\Linkfolio.lnk") start: $(Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Linkfolio.lnk")"
$sw=[Diagnostics.Stopwatch]::StartNew(); Invoke-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Linkfolio.lnk"
while(-not (Test-Path $D\port) -and $sw.Elapsed.TotalSeconds -lt 60){Start-Sleep -m 200}; "server up after $($sw.Elapsed.TotalSeconds)s"
Start-Sleep 14; Shot 1-first; "windows:"; Wins; "log:"; Get-Content $D\log.txt
"state: $(Api state | ConvertTo-Json -Compress -Depth 3)"
"icons: $((ls $D\icons -EA 0).Count)"
"ping: $(Api test-ping '{}' | ConvertTo-Json -Compress)"; Start-Sleep 2; Shot 2-ping
"autostart on: $((Api settings '{"autostart":true}').autostart) reg: $((Get-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\Run -EA 0).Linkfolio)"
"badkey: $(try{Api settings '{"serper_key":"notakey123"}'}catch{$_.ErrorDetails.Message})"
"add: $(Api add '{"text":"Loom | https://example.com/loom","patterns":["coupon code"]}' | ConvertTo-Json -Compress)"
"csv: $(Api file '{"do":"csv"}' | ConvertTo-Json -Compress) backup: $(Api file '{"do":"backup"}' | ConvertTo-Json -Compress)"; ls $env:USERPROFILE\Downloads | select -Expand Name
Get-Process explorer | ? MainWindowTitle | % { $_.CloseMainWindow() | Out-Null }; Start-Sleep 1
# closing the window keeps it in the tray, opening it again brings the same one back
$p=Get-Process Linkfolio | ? MainWindowTitle | select -First 1; $p.CloseMainWindow(); Start-Sleep 3; "after close:"; Wins; "still answering: $((Api state).keywords)"
Start-Process $I\Linkfolio.exe; Start-Sleep 7; "after opening the exe again:"; Wins; "processes: $((Get-Process Linkfolio).Count)"; Shot 3-reopened
taskkill /F /IM Linkfolio.exe | Out-Null; Start-Sleep 1; rm $D\port
Start-Process $I\Linkfolio.exe "`"$I\app\main.py`" --background"; Start-Sleep 9; "background:"; Wins; "state: $((Api state).keywords)"; Shot 4-background
taskkill /F /IM Linkfolio.exe | Out-Null; Start-Sleep 1
Start-Process $I\Linkfolio.exe "`"$I\app\main.py`" --demo"; Start-Sleep 10
$D="$env:LOCALAPPDATA\Linkfolio\sample"; "demo scan: $(Api scan '{"scope":"new"}' | ConvertTo-Json -Compress)"; Start-Sleep 9; "demo state: $((Api state).scan | ConvertTo-Json -Compress)"; "write: $((Api today).write.Count)"
taskkill /F /IM Linkfolio.exe | Out-Null; Start-Sleep 1; rm $D\port; Start-Process $I\Linkfolio.exe "`"$I\app\main.py`" --demo"; Start-Sleep 11; Shot 5-demo; $D="$env:LOCALAPPDATA\Linkfolio\data"
"log:"; Get-Content $D\log.txt
Start-Process $I\Uninstall.exe '/S' -Wait; Start-Sleep 5; "after uninstall: app $(Test-Path $I\Linkfolio.exe) data $(Test-Path $D\linkfolio.db)"
