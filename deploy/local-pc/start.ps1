# เปิดระบบ A.I.D.A. PNRU บนคอมเครื่องนี้ และเปิดลิงก์ให้คนนอกเข้า
#
# ใช้:  คลิกขวาไฟล์นี้ > Run with PowerShell   (หรือพิมพ์  .\start.ps1  ในโฟลเดอร์นี้)
# ต้องเปิด Docker Desktop ไว้ก่อน
#
# ลิงก์ที่ได้เป็นลิงก์ชั่วคราวของ Cloudflare — ถ้าอุโมงค์ยังเปิดอยู่จะใช้ลิงก์เดิม
# ลิงก์เปลี่ยนเมื่อปิดคอม รีสตาร์ต หรือปิด cloudflared เท่านั้น
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"

Write-Host "1/5 เปิดโมเดลในเครื่อง"
Push-Location "D:\workspace\course-advisor-system"
# ไฟล์ที่สามปิดการเปิดพอร์ต 11434 ที่เครื่อง ซึ่งชนกับแอป Ollama ของ Windows (ดูเหตุผลในไฟล์นั้น)
# --no-deps: ฐานข้อมูลของระบบนี้อยู่ใน compose.yml ของโฟลเดอร์นี้แล้ว ไม่ต้องเปิดฐานพัฒนา
docker compose -f docker-compose.yml -f docker-compose.gpu.yml -f (Join-Path $here "ollama-no-host-port.yml") up -d --no-deps ollama
$infraOk = ($LASTEXITCODE -eq 0)
Pop-Location
if (-not $infraOk) { throw "เปิดโมเดลไม่สำเร็จ ดูข้อความด้านบน (ถ้าโมเดลไม่ขึ้น แชตจะค้นเอกสารไม่ได้)" }

Write-Host "2/5 เปิดฐานข้อมูล backend หน้าเว็บ และตัวกลางรับคำขอ"
Push-Location $here
docker compose up -d
$appOk = ($LASTEXITCODE -eq 0)
Pop-Location
if (-not $appOk) { throw "เปิดฐานข้อมูลหรือ backend ไม่สำเร็จ ดูข้อความด้านบน" }

Write-Host "3/5 สำรองฐานข้อมูล"
try { & (Join-Path $here "backup.ps1") } catch { Write-Host "สำรองไม่สำเร็จ: $_ (ระบบยังเปิดต่อ)" }

Write-Host "4/5 ดึงข่าว SCI Connect ล่าสุดจากเว็บคณะ"
# เรียกฟังก์ชันเดียวกับปุ่มดึงข่าวของแอดมิน จากในคอนเทนเนอร์ จึงไม่ต้องใช้รหัสผ่านแอดมิน
# เว็บคณะล่มหรือเน็ตหลุด = ข้ามไป ข่าวชุดเดิมยังแสดงอยู่
foreach ($i in 1..20) {
  try { if ((Invoke-WebRequest "http://localhost:8088/api/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200) { break } } catch { }
  Start-Sleep -Seconds 3
}
$sync = "from app.api.routes.site_admin import sync_news`nfrom app.db.session import SessionLocal`nwith SessionLocal() as db:`n    print(sync_news(_s=None, db=db))"
$out = docker exec aida-local-backend-1 python -c $sync 2>&1 | Select-Object -Last 1
if ($LASTEXITCODE -eq 0) { Write-Host "ดึงข่าวแล้ว: $out" } else { Write-Host "ดึงข่าวไม่สำเร็จ (ระบบยังเปิดต่อ): $out" }

Write-Host "5/5 เปิดลิงก์สาธารณะ"
$log = Join-Path $here "tunnel.log"
$pattern = "https://[a-z0-9-]+\.trycloudflare\.com"
$url = $null

# อุโมงค์ยังเปิดอยู่ = ใช้ลิงก์เดิม ไม่ปิดแล้วเปิดใหม่ เพราะลิงก์จะเปลี่ยนและต้องแจ้งทุกคนใหม่
# ต้องการลิงก์ใหม่จริง ๆ ให้ปิด cloudflared ใน Task Manager ก่อนรันสคริปต์นี้
if ((Get-Process cloudflared -ErrorAction SilentlyContinue) -and (Test-Path $log)) {
  $m = Select-String -Path $log -Pattern $pattern | Select-Object -First 1
  if ($m) { $url = $m.Matches[0].Value; Write-Host "อุโมงค์เดิมยังเปิดอยู่ ใช้ลิงก์เดิม" }
}

if (-not $url) {
  Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false
  if (Test-Path $log) { Remove-Item $log -Confirm:$false }
  Start-Process -FilePath $cloudflared `
    -ArgumentList @("tunnel", "--no-autoupdate", "--url", "http://localhost:8088") `
    -RedirectStandardError $log -RedirectStandardOutput (Join-Path $here "tunnel.out.log") `
    -WindowStyle Hidden
  foreach ($i in 1..30) {
    Start-Sleep -Seconds 2
    if (Test-Path $log) {
      $m = Select-String -Path $log -Pattern $pattern | Select-Object -First 1
      if ($m) { $url = $m.Matches[0].Value; break }
    }
  }
}

Write-Host ""
Write-Host "ในเครื่องนี้ : http://localhost:8088"
if ($url) { Write-Host "ลิงก์สาธารณะ: $url" } else { Write-Host "ยังไม่ได้ลิงก์สาธารณะ ดูไฟล์ $log" }
Write-Host ""
Write-Host "คำถามแรกหลังเปิดเครื่องอาจช้าหรือขึ้นว่าตอบไม่ได้ เพราะโมเดลกำลังโหลด ให้ถามซ้ำอีกครั้ง"
