# Synthesise one WAV per narration line using the Windows OneCore speech voices.
#
# System.Speech (the usual PowerShell route) only sees the two legacy SAPI5
# voices. The OneCore voices - including the Indian-English Heera and Ravi -
# are only reachable through the WinRT SpeechSynthesizer, which is what this
# script drives. No registry edits, no downloads, nothing to install.
#
#   powershell -File tts.ps1 -ManifestPath lines.json -OutDir audio -Voice Heera
#
# The manifest is [{ "id": "01-intro", "text": "..." }, ...]; each entry becomes
# <OutDir>\<id>.wav.

param(
  [Parameter(Mandatory = $true)][string]$ManifestPath,
  [Parameter(Mandatory = $true)][string]$OutDir,
  [string]$Voice = "Heera",
  [double]$Rate = 1.0
)

$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and
    $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
  })[0]

function Await($operation, $resultType) {
  $method = $asTaskGeneric.MakeGenericMethod($resultType)
  $task = $method.Invoke($null, @($operation))
  $task.Wait(-1) | Out-Null
  $task.Result
}

[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataReader, Windows.Storage, ContentType = WindowsRuntime] | Out-Null

$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$chosen = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices |
  Where-Object { $_.DisplayName -match $Voice } | Select-Object -First 1
if ($null -eq $chosen) {
  $available = ([Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices |
    ForEach-Object { $_.DisplayName }) -join ', '
  throw "No installed voice matches '$Voice'. Available: $available"
}
$synth.Voice = $chosen
$synth.Options.SpeakingRate = $Rate
Write-Host "voice: $($chosen.DisplayName) ($($chosen.Language)) at rate $Rate"

if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }

$lines = Get-Content -Raw -Encoding UTF8 $ManifestPath | ConvertFrom-Json
foreach ($line in $lines) {
  $target = Join-Path $OutDir ("{0}.wav" -f $line.id)
  $stream = Await ($synth.SynthesizeTextToStreamAsync($line.text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
  Await ($reader.LoadAsync($stream.Size)) ([uint32]) | Out-Null
  $bytes = New-Object byte[] $stream.Size
  $reader.ReadBytes($bytes)
  [IO.File]::WriteAllBytes($target, $bytes)
  $reader.Dispose()
  Write-Host ("  {0,-28} {1,8:N0} bytes" -f $line.id, $bytes.Length)
}

Write-Host "done: $($lines.Count) lines"
