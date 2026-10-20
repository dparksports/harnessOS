# Zero-elevation QEMU for the harnessOS metal dev rig (Day 0).
# scoop is user-scope (no UAC); qemu lands in ~\scoop with shims.
$ErrorActionPreference = "Stop"
if (-not (Test-Path "$env:USERPROFILE\scoop\apps\scoop")) {
    irm https://get.scoop.sh -outfile "$env:TEMP\install-scoop.ps1"
    & "$env:TEMP\install-scoop.ps1" -RunAsAdmin
}
$scoop = "$env:USERPROFILE\scoop\apps\scoop\current\bin\scoop.ps1"
if (-not (Test-Path "$env:USERPROFILE\scoop\apps\qemu\current\qemu-system-i386.exe")) {
    & $scoop install qemu
}
& "$env:USERPROFILE\scoop\shims\qemu-system-i386.exe" --version
