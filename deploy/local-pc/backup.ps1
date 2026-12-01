# สำรองฐานข้อมูลของระบบ A.I.D.A. PNRU ที่รันบนคอมเครื่องนี้
#
# ใช้:  .\backup.ps1            สำรองลง .\backups\auto
#       .\backup.ps1 -Dest E:\aida-backup    สำรองลงโฟลเดอร์อื่น (แนะนำให้เป็นอีกไดรฟ์)
#
# ได้ไฟล์ aida_local_YYYYMMDD-HHmm.dump (รูปแบบ custom ของ pg_dump) และเก็บไว้ล่าสุด 14 ไฟล์
# กู้คืน:  Get-Content <ไฟล์> -AsByteStream | docker exec -i course-advisor-system-postgres-1 pg_restore -U postgres -d <ฐานเปล่า>
param(
  [string]$Dest = (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "backups\auto"),
  [int]$Keep = 14
)
$ErrorActionPreference = "Stop"
$container = "course-advisor-system-postgres-1"
$db = "aida_local"

New-Item -ItemType Directory -Force $Dest | Out-Null
$name = "{0}_{1}.dump" -f $db, (Get-Date -Format "yyyyMMdd-HHmm")
$inContainer = "/tmp/$name"
$target = Join-Path $Dest $name

# เขียนไฟล์ในคอนเทนเนอร์แล้วคัดลอกออกมา — ไม่ส่งผ่านท่อของ PowerShell ซึ่งทำให้ไฟล์ไบนารีเพี้ยนได้
docker exec $container pg_dump -U postgres -Fc -f $inContainer $db
if ($LASTEXITCODE -ne 0) { throw "pg_dump ล้มเหลว (ตรวจว่า Docker และคอนเทนเนอร์ $container รันอยู่)" }
docker cp "${container}:$inContainer" $target
if ($LASTEXITCODE -ne 0) { throw "คัดลอกไฟล์สำรองออกจากคอนเทนเนอร์ไม่สำเร็จ" }
docker exec $container rm -f $inContainer | Out-Null

# ไฟล์สำรองที่อ่านไม่ได้ไม่มีค่า — ให้ pg_restore ลองอ่านสารบัญก่อนถือว่าสำเร็จ
docker cp $target "${container}:$inContainer" | Out-Null
$toc = docker exec $container pg_restore -l $inContainer
docker exec $container rm -f $inContainer | Out-Null
if ($LASTEXITCODE -ne 0 -or -not $toc) { throw "ไฟล์สำรอง $target อ่านไม่ได้" }

$size = [math]::Round((Get-Item $target).Length / 1MB, 1)
Write-Host "สำรองแล้ว: $target ($size MB, $(@($toc | Where-Object { $_ -match 'TABLE DATA' }).Count) ตาราง)"

Get-ChildItem $Dest -Filter "${db}_*.dump" | Sort-Object LastWriteTime -Descending |
  Select-Object -Skip $Keep | Remove-Item -Confirm:$false
