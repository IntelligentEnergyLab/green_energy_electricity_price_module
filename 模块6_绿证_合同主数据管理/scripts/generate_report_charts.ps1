Add-Type -AssemblyName System.Drawing
$out = Join-Path (Get-Location) 'report_assets'
[System.IO.Directory]::CreateDirectory($out) | Out-Null
$green = [System.Drawing.ColorTranslator]::FromHtml('#1c7b52')
$lime = [System.Drawing.ColorTranslator]::FromHtml('#c9f06b')
$amber = [System.Drawing.ColorTranslator]::FromHtml('#e7a536')
$gray = [System.Drawing.ColorTranslator]::FromHtml('#8e9a93')
$light = [System.Drawing.ColorTranslator]::FromHtml('#d8ded9')
$mid = [System.Drawing.ColorTranslator]::FromHtml('#94b6a2')
$ink = [System.Drawing.ColorTranslator]::FromHtml('#17211b')
$font = New-Object System.Drawing.Font('Microsoft YaHei UI', 10)
$small = New-Object System.Drawing.Font('Microsoft YaHei UI', 8)
$title = New-Object System.Drawing.Font('Microsoft YaHei UI', 15, [System.Drawing.FontStyle]::Bold)

function New-Chart([string]$name, [string]$heading, [scriptblock]$draw) {
  $bmp = New-Object System.Drawing.Bitmap(1200, 650)
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
  $g.Clear([System.Drawing.Color]::White)
  $g.DrawString($heading, $title, [System.Drawing.Brushes]::Black, 55, 28)
  & $draw $g
  $bmp.Save((Join-Path $out $name), [System.Drawing.Imaging.ImageFormat]::Png)
  $g.Dispose(); $bmp.Dispose()
}

New-Chart 'official_market_stats.png' '国家能源局公开绿证市场数据快照' {
  param($g)
  $months=@('2025-12','2026-04','2026-05'); $issued=@(211,237,358); $traded=@(202,71.1,33.88); $price=@('5.15','5.84','未取')
  $g.DrawLine([System.Drawing.Pens]::LightGray,80,560,1140,560)
  for($i=0;$i -lt 3;$i++){
    $x=180+$i*330; $hi=$issued[$i]/358*410; $ht=$traded[$i]/358*410
    $g.FillRectangle((New-Object System.Drawing.SolidBrush($green)),$x,560-$hi,72,$hi)
    $g.FillRectangle((New-Object System.Drawing.SolidBrush($lime)),$x+82,560-$ht,72,$ht)
    $g.DrawString($months[$i],$font,[System.Drawing.Brushes]::Black,$x+35,575)
    $priceText = if($price[$i] -eq '未取'){'均价未取'}else{"均价 ¥$($price[$i])/个"}
    $g.DrawString($priceText,$small,[System.Drawing.Brushes]::DimGray,$x+20,535-[Math]::Max($hi,$ht))
  }
  $g.FillRectangle((New-Object System.Drawing.SolidBrush($green)),880,80,18,18); $g.DrawString('核发量（百万个）',$small,[System.Drawing.Brushes]::Black,905,80)
  $g.FillRectangle((New-Object System.Drawing.SolidBrush($lime)),1010,80,18,18); $g.DrawString('交易量',$small,[System.Drawing.Brushes]::Black,1035,80)
}

New-Chart 'contract_delivery.png' '合同计划—计量—结算对比（确定性仿真）' {
  param($g)
  $names=@('GPC-2026-001','GPC-2026-002','GPC-2026-003'); $plan=@(1000,800,720); $meter=@(985,746,681); $settle=@(985,724,671)
  for($i=0;$i -lt 3;$i++){
    $y=155+$i*145; $g.DrawString($names[$i],$font,[System.Drawing.Brushes]::Black,55,$y+28)
    $g.FillRectangle((New-Object System.Drawing.SolidBrush($light)),230,$y,$plan[$i]*0.82,24)
    $g.FillRectangle((New-Object System.Drawing.SolidBrush($mid)),230,$y+32,$meter[$i]*0.82,24)
    $g.FillRectangle((New-Object System.Drawing.SolidBrush($green)),230,$y+64,$settle[$i]*0.82,24)
    $g.DrawString("结算 $($settle[$i]) MWh",$small,[System.Drawing.Brushes]::DimGray,1060,$y+65)
  }
}

New-Chart 'certificate_stock.png' '绿证权益库存构成（事件回放结果）' {
  param($g)
  $labels=@('可用','冻结','已核销'); $values=@(25420,7200,580); $colors=@($green,$amber,$gray)
  for($i=0;$i -lt 3;$i++){
    $x=210+$i*310; $h=$values[$i]/25420*390; $g.FillRectangle((New-Object System.Drawing.SolidBrush($colors[$i])),$x,540-$h,160,$h)
    $g.DrawString("$($values[$i].ToString('N0')) MWh",$font,[System.Drawing.Brushes]::Black,$x+20,515-$h)
    $g.DrawString($labels[$i],$font,[System.Drawing.Brushes]::Black,$x+55,565)
  }
  $g.DrawLine([System.Drawing.Pens]::LightGray,90,540,1130,540)
}

$font.Dispose(); $small.Dispose(); $title.Dispose()
Write-Output "generated charts in $out"
