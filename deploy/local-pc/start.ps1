# เปิดระบบ A.I.D.A. PNRU บนคอมเครื่องนี้ และเปิดลิงก์ให้คนนอกเข้า
#
# ใช้:  คลิกขวาไฟล์นี้ > Run with PowerShell   (หรือพิมพ์  .\start.ps1  ในโฟลเดอร์นี้)
# ต้องเปิด Docker Desktop ไว้ก่อน
#
# ลิงก์ที่ได้เป็นลิงก์ชั่วคราวของ Cloudflare — เปลี่ยนใหม่ทุกครั้งที่รันไฟล์นี้
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"

Write-Host "1/3 เปิดฐานข้อมูลและโมเดลในเครื่อง"
Push-Location "D:\workspace\course-advisor-system"
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d postgres ollama
Pop-Location

Write-Host "2/3 เปิด backend หน้าเว็บ และตัวกลางรับคำขอ"
Push-Location $here
docker compose up -d
Pop-Location

Write-Host "3/3 เปิดลิงก์สาธารณะ"
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false
$log = Join-Path $here "tunnel.log"
if (Test-Path $log) { Remove-Item $log -Confirm:$false }
Start-Process -FilePath $cloudflared `
  -ArgumentList @("tunnel", "--no-autoupdate", "--url", "http://localhost:8088") `
  -RedirectStandardError $log -RedirectStandardOutput (Join-Path $here "tunnel.out.log") `
  -WindowStyle Hidden

$url = $null
foreach ($i in 1..30) {
  Start-Sleep -Seconds 2
  if (Test-Path $log) {
    $m = Select-String -Path $log -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
    if ($m) { $url = $m.Matches[0].Value; break }
  }
}

Write-Host ""
Write-Host "ในเครื่องนี้ : http://localhost:8088"
if ($url) { Write-Host "ลิงก์สาธารณะ: $url" } else { Write-Host "ยังไม่ได้ลิงก์สาธารณะ ดูไฟล์ $log" }
Write-Host ""
Write-Host "คำถามแรกหลังเปิดเครื่องอาจช้าหรือขึ้นว่าตอบไม่ได้ เพราะโมเดลกำลังโหลด ให้ถามซ้ำอีกครั้ง"
