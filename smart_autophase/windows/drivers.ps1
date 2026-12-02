param([ValidateSet('inventory','scan','download')][string]$Mode='inventory',[string]$Id='', [int]$Revision=0)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$devices=@(Get-PnpDevice -PresentOnly | Where-Object {$_.Class -in @('MEDIA','AudioEndpoint')})
$ids=@{}
foreach($d in $devices){
  if($d.Class -ne 'MEDIA'){continue}
  foreach($key in @('DEVPKEY_Device_HardwareIds','DEVPKEY_Device_CompatibleIds')){
    try{ foreach($h in (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName $key -ErrorAction Stop).Data){if($h){$ids[$h]=$true}} }catch{}
  }
}
if($Mode -eq 'inventory'){
  $signed=@(Get-CimInstance Win32_PnPSignedDriver | Where-Object {$_.DeviceClass -eq 'MEDIA'} )
  $rows=@(foreach($d in $devices){$s=$signed | Where-Object {$_.DeviceID -eq $d.InstanceId} | Select-Object -First 1; [pscustomobject]@{name=$d.FriendlyName; class=$d.Class; status=$d.Status; provider=$s.DriverProviderName; version=$s.DriverVersion; signed=$s.IsSigned; instance=$d.InstanceId}})
  $asio=@(Get-ChildItem 'HKLM:\SOFTWARE\ASIO' -ErrorAction SilentlyContinue | ForEach-Object {$_.PSChildName})
  [pscustomobject]@{devices=$rows; asio=$asio}|ConvertTo-Json -Depth 5 -Compress; exit
}
$session=New-Object -ComObject Microsoft.Update.Session
$session.ClientApplicationID='Smart AutoPhase EQ'
$searcher=$session.CreateUpdateSearcher()
$result=$searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Driver'")
$rows=@();$chosen=$null
foreach($u in $result.Updates){
  if($u.DriverClass -ne 'MEDIA' -or -not $ids.ContainsKey([string]$u.DriverHardwareID)){continue}
  $rows+= [pscustomobject]@{title=$u.Title; manufacturer=$u.DriverManufacturer; hardware_id=$u.DriverHardwareID; id=$u.Identity.UpdateID; revision=$u.Identity.RevisionNumber; downloaded=$u.IsDownloaded; eula_accepted=$u.EulaAccepted}
  if($u.Identity.UpdateID -eq $Id -and $u.Identity.RevisionNumber -eq $Revision){$chosen=$u}
}
if($Mode -eq 'scan'){ ConvertTo-Json -InputObject @($rows) -Depth 4 -Compress; exit }
if($null -eq $chosen){throw 'Update no longer applicable to present audio hardware.'}
if(-not $chosen.EulaAccepted){throw 'Update requires license acceptance. Use Windows Update to review it.'}
$collection=New-Object -ComObject Microsoft.Update.UpdateColl
[void]$collection.Add($chosen)
$downloader=$session.CreateUpdateDownloader(); $downloader.Updates=$collection
$r=$downloader.Download()
[pscustomobject]@{result_code=[int]$r.ResultCode; downloaded=$chosen.IsDownloaded; title=$chosen.Title}|ConvertTo-Json -Compress
