param([string]$Src, [string]$Dst, [int]$W = 1200, [int]$H = 630, [long]$Quality = 82)
# 가운데 기준으로 W:H 비율만큼 잘라 W×H JPEG 로 저장
Add-Type -AssemblyName System.Drawing
$img = [System.Drawing.Image]::FromFile($Src)
try {
    $target = $W / $H
    if ($img.Width / $img.Height -gt $target) { $ch = $img.Height; $cw = [int][math]::Round($ch * $target) }
    else { $cw = $img.Width; $ch = [int][math]::Round($cw / $target) }
    $cx = [int](($img.Width - $cw) / 2); $cy = [int](($img.Height - $ch) / 2)
    $bmp = New-Object System.Drawing.Bitmap $W, $H
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.DrawImage($img, (New-Object System.Drawing.Rectangle 0, 0, $W, $H), (New-Object System.Drawing.Rectangle $cx, $cy, $cw, $ch), [System.Drawing.GraphicsUnit]::Pixel)
    $codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object MimeType -eq 'image/jpeg'
    $ep = New-Object System.Drawing.Imaging.EncoderParameters 1
    $ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), $Quality
    $bmp.Save($Dst, $codec, $ep)
    $g.Dispose(); $bmp.Dispose()
    "{0}: {1}x{2} -> {3}x{4}, {5} KB" -f (Split-Path $Dst -Leaf), $img.Width, $img.Height, $W, $H, [int]((Get-Item $Dst).Length / 1KB)
} finally { $img.Dispose() }
