# bizcoder.py login 이 부른다: 이번 요청 번호(state)가 있는 창에서만 '허용하기'를 누른다(ISSUE-116).
param([string]$Profile,[string]$State)
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$A=[Windows.Automation.AutomationElement]; $T=[Windows.Automation.ControlType]
function Find-All($w,$type){ @($w.FindAll('Descendants',(New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty,$type)))) }
$wins=$A::RootElement.FindAll('Children',(New-Object Windows.Automation.PropertyCondition($A::ClassNameProperty,'Chrome_WidgetWin_1'))) | Where-Object { $_.Current.Name -match 'BizCoder|웍스' }
foreach($w in $wins){
  $buttons=Find-All $w $T::Button
  $url=''; try{ $url=(Find-All $w $T::Edit)[0].GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value }catch{}
  # 다 끝난 우리 창(탭 하나뿐일 때만)은 닫는다
  if($url -match '^(http://)?127\.0\.0\.1' -and $url.Contains("state=$State")){
    if(@(Find-All $w $T::TabItem).Count -eq 1){ $w.GetCurrentPattern([Windows.Automation.WindowPattern]::Pattern).Close(); '닫음' }; continue }
  $mine=$url.Contains("state=$State")   # 우리 요청 창이면 프로필을 안 따진다. 가려진 창은 프로필 단추가 안 읽힘
  if(-not $mine -and @($buttons | ForEach-Object { $_.Current.Name }) -notcontains $Profile){ continue }
  $want=''
  if($url -match '/cli/oauth/authorize' -and $mine){ $want='허용하기' }
  elseif($url -match '^(https://)?gov\.bizcoder\.ai/\?'){ $want='웍스AI(공공)로 로그인' }
  elseif($url -match 'wrks\.ai'){   # 웍스 로그인이 풀림: 크롬이 메일·비밀번호를 채워 둔 때만 누른다
    $pw=Find-All $w $T::Edit | Where-Object { $_.Current.IsPassword } | Select-Object -First 1
    $filled=$false; if($pw){ try{ $filled=$pw.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value.Length -gt 0 }catch{} }
    if($filled){ $want='로그인' } elseif(-not $pw){ $want='기관 이메일로 시작하기' } else { 'NEED_WRKS_LOGIN'; continue }
  }
  $b=$buttons | Where-Object { $_.Current.Name -eq $want } | Select-Object -First 1
  if($b){ $b.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); "누름: $want" }
  elseif($mine){ try{ $w.SetFocus() }catch{}; '앞으로 꺼냄' }   # 가려지면 단추가 안 읽힌다 — 다음 번에 누름
}
