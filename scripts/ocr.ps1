# Lê o texto de imagens com o leitor de texto (OCR) que já vem no Windows 10 e 11. Não instala nada.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File ocr.ps1 <pasta com PNG> <arquivo JSON de saída>
# Saída: { "arquivo.png": [ { "texto": "...", "palavras": [ {"p": "...", "x":0,"y":0,"w":0,"h":0} ] } ] }
param([string]$pasta, [string]$saida)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, [Type]$tipo) {
    $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result
}
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime] | Out-Null
[Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime] | Out-Null
$motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new('pt-BR'))
if ($null -eq $motor) { $motor = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if ($null -eq $motor) { Write-Error "sem OCR"; exit 3 }
$tudo = [ordered]@{}
foreach ($f in (Get-ChildItem -LiteralPath $pasta -Filter *.png | Sort-Object Name)) {
    $arq = Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($f.FullName)) ([Windows.Storage.StorageFile])
    $fluxo = Esperar ($arq.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Esperar ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($fluxo)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Esperar ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Esperar ($motor.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $linhas = @()
    foreach ($l in $res.Lines) {
        $ps = @()
        foreach ($w in $l.Words) {
            $r = $w.BoundingRect
            $ps += [ordered]@{ p = $w.Text; x = [int]$r.X; y = [int]$r.Y; w = [int]$r.Width; h = [int]$r.Height }
        }
        $linhas += [ordered]@{ texto = $l.Text; palavras = $ps }
    }
    $tudo[$f.Name] = $linhas
    $fluxo.Dispose()
}
$json = $tudo | ConvertTo-Json -Depth 6 -Compress
[System.IO.File]::WriteAllText($saida, $json, (New-Object System.Text.UTF8Encoding($false)))
