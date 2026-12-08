# 바탕화면에 'AI 차트 분석' 바로 가기를 만듭니다
$dir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$desk = [Environment]::GetFolderPath('Desktop')
$lnk  = Join-Path $desk 'AI 차트 분석.lnk'
$ws   = New-Object -ComObject WScript.Shell
$s    = $ws.CreateShortcut($lnk)
$s.TargetPath       = Join-Path $dir 'start_web.bat'
$s.WorkingDirectory = $dir
$s.IconLocation     = (Join-Path $dir 'chart.ico') + ',0'
$s.Description      = 'AI 차트 분석 웹 화면 (http://127.0.0.1:8877)'
$s.Save()
Write-Host ''
Write-Host "  바탕화면에 바로 가기를 만들었어요 → $lnk"
Write-Host '  이제 바탕화면의 [AI 차트 분석] 아이콘을 더블클릭하세요.'
