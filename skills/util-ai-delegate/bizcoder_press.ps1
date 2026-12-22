# bizcoder.py login 이 부른다: 이번 요청 번호(state)가 있는 창에서만 '허용하기'를 누른다(ISSUE-116).
param([string]$Profile,[string]$State)
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$A=[Windows.Automation.AutomationElement]; $T=[Windows.Automation.ControlType]
function Find-All($w,$type){ @($w.FindAll('Descendants',(New-Object Windows.Automation.PropertyCondition($A::ControlTypeProperty,$type)))) }
$wins=$A::RootElement.FindAll('Children',(New-Object Windows.Automation.PropertyCondition($A::ClassNameProperty,'Chrome_WidgetWin_1'))) | Where-Object { $_.Current.Name -match 'BizCoder|웍스' }
foreach($w in $wins){
  $buttons=Find-All $w $T::Button
  if(@($buttons | ForEach-Object { $_.Current.Name }) -notcontains $Profile){ continue }
  $url=''; try{ $url=(Find-All $w $T::Edit)[0].GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value }catch{}
  $want=''
  if($url -match '/cli/oauth/authorize' -and $url.Contains("state=$State")){ $want='허용하기' }
  elseif($url -match '^(https://)?gov\.bizcoder\.ai/\?'){ $want='웍스AI(공공)로 로그인' }
  elseif($url -match 'wrks\.ai'){ 'NEED_WRKS_LOGIN'; continue }
  $b=$buttons | Where-Object { $_.Current.Name -eq $want } | Select-Object -First 1
  if($b){ $b.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); "누름: $want" }
}
