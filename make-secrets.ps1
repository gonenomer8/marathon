# Creates the text to paste into GitHub secrets GARMIN_TOKENS_<ID> for every runner in runners.json.
# Run on Omer's computer:  powershell -ExecutionPolicy Bypass -File .\make-secrets.ps1
# Output goes to a folder on the Desktop. DELETE that folder after pasting the secrets.

$out = Join-Path ([Environment]::GetFolderPath('Desktop')) "garmin-secrets-DELETE-ME"
New-Item -ItemType Directory -Force -Path $out | Out-Null

$runners = Get-Content (Join-Path $PSScriptRoot "runners.json") -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($id in ($runners | ForEach-Object { $_.id })) {
    $folder = Join-Path $HOME ".garminconnect-$id"
    if (-not (Test-Path $folder)) { Write-Host "$id : no token folder - skipped"; continue }
    $files = @{}
    Get-ChildItem -Path $folder -File | ForEach-Object {
        $files[$_.Name] = [IO.File]::ReadAllText($_.FullName)
    }
    $json = $files | ConvertTo-Json -Compress
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
    $name = "GARMIN_TOKENS_" + $id.ToUpper()
    Set-Content -Path (Join-Path $out "$name.txt") -Value $b64 -NoNewline
    Write-Host "$id : $name.txt created ($($files.Count) files)"
}
Write-Host ""
Write-Host "Done. Files are in: $out"
Write-Host "Paste each file's content into the GitHub secret with the same name, then DELETE the folder."
