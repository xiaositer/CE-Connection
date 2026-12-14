# Windows PowerShell 5.1. Default: inspect only. No elevation or device restart.
# Administrator: .\prepare-aoa-interface.ps1 -Action Apply -ConfirmSerial 6723adef
# Administrator: .\prepare-aoa-interface.ps1 -Action Rollback -ConfirmSerial 6723adef -BackupId <printed-id>
# Keep the same MI00 attached for both operations. Stop v3 first.
[CmdletBinding()]
param(
    [ValidateSet('Inspect','Apply','Rollback')][string]$Action='Inspect',
    [string]$ConfirmSerial='',
    [string]$BackupId=''
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$guid='{A6C65F88-2AE2-4A50-8E82-8621075B73F5}'
$parentId='USB\VID_18D1&PID_2D01\6723adef'
$plural='DeviceInterfaceGUIDs'
$single='DeviceInterfaceGUID'
$write=$Action -ne 'Inspect'
if ($write) {
    $user=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if (!$user.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Administrator required. No elevation attempted.' }
    if ($ConfirmSerial -cne '6723adef') { throw 'Explicit -ConfirmSerial 6723adef required.' }
}
if ($Action -eq 'Rollback') {
    if ($BackupId -cnotmatch '\A[a-f0-9]{32}\z') { throw 'Exact backup ID required.' }
} elseif ($BackupId) { throw 'Backup ID is for rollback only.' }

function Get-VerifiedInterface {
    $nodes=@(Get-PnpDevice -PresentOnly | Where-Object {
        $_.InstanceId -match '^USB\\VID_18D1&PID_2D01&MI_00\\[^\\]+$'
    })
    if ($nodes.Count -ne 1) { throw 'Expected exactly one present AOA MI00.' }
    $id=$nodes[0].InstanceId
    if ($id -notmatch '^USB\\VID_18D1&PID_2D01&MI_00\\[a-z0-9&_\-]+$') { throw 'Unexpected instance ID.' }
    $props=@{}
    $names='Parent','ProblemCode','Service','DriverInfPath','DriverProvider','LocationPaths','HardwareIds'
    $keys=@($names | ForEach-Object { 'DEVPKEY_Device_'+$_ })
    foreach ($prop in (Get-PnpDeviceProperty -InstanceId $id -KeyName $keys)) {
        $props[$prop.KeyName]=$prop.Data
    }
    if ($props['DEVPKEY_Device_Parent'] -ne $parentId -or
        $props['DEVPKEY_Device_HardwareIds'] -notcontains 'USB\VID_18D1&PID_2D01&MI_00' -or
        $null -eq $props['DEVPKEY_Device_ProblemCode'] -or $props['DEVPKEY_Device_ProblemCode'] -ne 0 -or
        $props['DEVPKEY_Device_Service'] -ne 'WinUSB' -or
        $props['DEVPKEY_Device_DriverInfPath'] -ne 'winusb.inf' -or
        $props['DEVPKEY_Device_DriverProvider'] -notin @('Microsoft','Microsoft Corporation')) {
        throw 'Expected specified parent and healthy Microsoft inbox WinUSB on MI00.'
    }
    $drivers=@(Get-CimInstance -ClassName Win32_PnPSignedDriver -Filter "InfName='winusb.inf'" |
        Where-Object { $_.DeviceID -eq $id })
    if ($drivers.Count -ne 1 -or $drivers[0].IsSigned -ne $true -or
        $drivers[0].Signer -notmatch '^Microsoft (Windows|Corporation)( |$)') { throw 'Microsoft signature not confirmed.' }
    return [ordered]@{ Instance=$id; Properties=$props; Signer=$drivers[0].Signer }
}

function Read-InterfaceValues($key) {
    $values=[ordered]@{}
    foreach ($name in @($plural,$single)) {
        $entry=[ordered]@{ Present=$false; Kind=''; Data=@() }
        if ($key.GetValueNames() -contains $name) {
            $entry.Present=$true
            $entry.Kind=$key.GetValueKind($name).ToString()
            if (($name -eq $plural -and $entry.Kind -ne 'MultiString') -or
                $entry.Kind -notin @('String','MultiString')) { throw 'Unexpected registry type. Refusing changes.' }
            $entry.Data=@($key.GetValue($name))
        }
        $values[$name]=$entry
    }
    return $values
}

function Format-Snapshot($value) {
    return (ConvertTo-Json -InputObject $value -Depth 10 -Compress)
}

$target=Get-VerifiedInterface
$subkey='SYSTEM\CurrentControlSet\Enum\'+$target.Instance+'\Device Parameters'
$key=[Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($subkey,$write)
if ($null -eq $key) { throw 'Existing Device Parameters key required.' }
try {
    $current=Read-InterfaceValues $key
    if (!$write) {
        Format-Snapshot ([ordered]@{ Target=$target; Values=$current; ProjectGuid=$guid })
        return
    }
    $folder=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'CE-Connection\AOA-backups'
    if ($Action -eq 'Apply') {
        if ($current[$plural].Data -contains $guid) { Write-Output 'Already registered. No changes.'; return }
        $BackupId=[guid]::NewGuid().ToString('N')
        [void][IO.Directory]::CreateDirectory($folder)
        $path=Join-Path $folder ($BackupId+'.json')
        $record=Format-Snapshot ([ordered]@{ Target=$target; Values=$current; ProjectGuid=$guid })
        $stream=[IO.File]::Open($path,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        try {
            $bytes=[Text.Encoding]::UTF8.GetBytes($record)
            $stream.Write($bytes,0,$bytes.Length)
            $stream.Flush($true)
        } finally { $stream.Dispose() }
        if ([IO.File]::ReadAllText($path) -cne $record) { throw 'Backup verification failed.' }
        Write-Output "BackupId=$BackupId Path=$path"
        $after=Read-InterfaceValues $key
        if ((Format-Snapshot $after) -cne (Format-Snapshot $current)) { throw 'Values changed during backup.' }
        $after[$plural].Present=$true
        $after[$plural].Kind='MultiString'
        $after[$plural].Data=@($current[$plural].Data)+@($guid)
    } else {
        $path=Join-Path $folder ($BackupId+'.json')
        $backup=ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($path))
        if ($backup.Target.Instance -ne $target.Instance -or $backup.ProjectGuid -cne $guid -or
            $backup.Target.Properties.DEVPKEY_Device_Parent -ne $parentId) { throw 'Backup identity mismatch.' }
        $after=Read-InterfaceValues $key
        $prior=$backup.Values.DeviceInterfaceGUIDs
        if ($prior.Present -isnot [bool] -or $prior.Data -isnot [array] -or $prior.Data -contains $guid -or
            ($prior.Present -and $prior.Kind -cne 'MultiString') -or
            (!$prior.Present -and ($prior.Data.Count -ne 0 -or $prior.Kind -cne ''))) { throw 'Invalid prior state.' }
        if ((Format-Snapshot $current[$single]) -cne (Format-Snapshot $backup.Values.DeviceInterfaceGUID) -or
            (Format-Snapshot $current[$plural].Data) -cne (Format-Snapshot (@($prior.Data)+@($guid)))) {
            throw 'Registry has changed. Refusing rollback.'
        }
        $after[$plural]=$prior
    }
    if ((Get-VerifiedInterface).Instance -ne $target.Instance -or
        (Format-Snapshot (Read-InterfaceValues $key)) -cne (Format-Snapshot $current)) {
        throw 'Target or registry changed. Aborted.'
    }
    if ($after[$plural].Present) {
        $key.SetValue($plural,[string[]]$after[$plural].Data,[Microsoft.Win32.RegistryValueKind]::MultiString)
    } else {
        $key.DeleteValue($plural,$true)
    }
    $key.Flush()
    if ((Format-Snapshot (Read-InterfaceValues $key)) -cne (Format-Snapshot $after)) {
        throw "Read-back failed. Retain backup $BackupId for review."
    }
    Write-Output "$Action verified for MI00 registry value only. No restart performed."
} finally { $key.Dispose() }
