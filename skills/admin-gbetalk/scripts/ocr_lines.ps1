# 그림 파일의 글자를 윈도우 내장 OCR(한국어)로 읽어 "y<TAB>줄" 로 출력. reply_watch.py 가 지비톡 쪽지 머리글(보낸 사람)을 읽을 때 씀.
param([string]$Path)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
function Aw($op,[Type]$t){$m=[System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|select -First 1; $m.MakeGenericMethod($t).Invoke($null,@($op)).GetAwaiter().GetResult()}
$f=Aw ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
$s=Aw ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$d=Aw ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
$b=Aw ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$null=[Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new("ko"))
if(-not $e){$e=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}
$r=Aw ($e.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
foreach($l in $r.Lines){ $y=[int]($l.Words | Select-Object -First 1).BoundingRect.Y; "$y`t$($l.Text)" }
