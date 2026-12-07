# Trusted disposable CI controller, not a product tool. No arbitrary path,
# drive, size, or partition arguments. Only the newly created VHD is formatted.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $args.Count -ne 0) {
    throw 'capacity_controller_ci_only'
}
function New-PrivateFixtureDirectory([string] $Path) {
    if (Test-Path -LiteralPath $Path) { throw 'fixture_directory_exists' }
    $item = New-Item -ItemType Directory -Path $Path
    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = [System.Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true, $false)
    $rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
        $sid, [System.Security.AccessControl.FileSystemRights]::FullControl,
        [System.Security.AccessControl.InheritanceFlags]'ContainerInherit,ObjectInherit',
        [System.Security.AccessControl.PropagationFlags]::None,
        [System.Security.AccessControl.AccessControlType]::Allow)
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $item.FullName -AclObject $acl
    return $item.FullName
}
$original = (Get-Item -LiteralPath $env:RUNNER_TEMP).FullName
if ($original -notmatch '^[A-Za-z]:\\' -or $original -match '["\r\n]') {
    throw 'invalid_controller_root'
}
if ((Get-Item -LiteralPath $original).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'invalid_controller_root'
}
$python = (Get-Command python -CommandType Application).Source
$worker = Join-Path $PSScriptRoot 'generated_recovery_windows_roundtrip.py'
foreach ($phase in @('backup', 'restore')) {
    $hostFolder = New-PrivateFixtureDirectory (Join-Path $original ('docrefactor-l2b-vhd-' + [guid]::NewGuid().ToString('N')))
    $image = Join-Path $hostFolder 'fixture.vhd'
    $commands = Join-Path $hostFolder 'create.txt'
    # DiskPart only creates a new file, never selects or formats a host disk.
    ('create vdisk file="' + $image + '" type=fixed maximum=64') |
        Set-Content -LiteralPath $commands -Encoding ASCII
    $stage = 'create'
    try {
        $priorDisks = @(Get-Disk | ForEach-Object Number)
        $null = & diskpart.exe /s $commands
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $image -PathType Leaf)) {
            throw 'image_creation_failed'
        }
        $file = Get-Item -LiteralPath $image
        if ($file.Length -lt 64MB -or $file.Length -gt (64MB + 4096) -or
            ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'image_size_or_type_invalid'
        }
        $stage = 'mount'
        $mounted = Mount-DiskImage -ImagePath $image -StorageType VHD -PassThru
        $disks = @(Get-DiskImage -ImagePath $image | Get-Disk)
        if ($disks.Count -ne 1) { throw 'image_disk_not_unique' }
        $disk = $disks[0]
        if ($priorDisks -contains $disk.Number -or $disk.IsBoot -or $disk.IsSystem -or
            $disk.PartitionStyle -ne 'RAW' -or $disk.Size -ne 64MB) {
            throw 'image_disk_scope_invalid'
        }
        $stage = 'format'
        # Use the verified fresh disk object and its resulting partition, not
        # a drive letter, volume label, or a disk selected from the host.
        $initialized = Initialize-Disk -InputObject $disk -PartitionStyle MBR -PassThru
        $part = New-Partition -InputObject $initialized -UseMaximumSize -AssignDriveLetter
        $check = @(Get-DiskImage -ImagePath $image | Get-Disk)
        if ($check.Count -ne 1 -or $check[0].Number -ne $part.DiskNumber -or
            $check[0].Number -ne $disk.Number -or $check[0].IsBoot -or $check[0].IsSystem) {
            throw 'image_partition_scope_invalid'
        }
        $volume = Format-Volume -Partition $part -FileSystem NTFS -NewFileSystemLabel DOCREFACTOR_L2B -Confirm:$false -Force
        if ($volume.DriveLetter -notmatch '^[A-Z]$' -or $volume.Size -gt 64MB -or
            $volume.Size -lt 32MB -or $volume.FileSystem -ne 'NTFS') {
            throw 'image_volume_invalid'
        }
        $stage = 'witness'
        $drive = [string]$volume.DriveLetter + ':\'
        $env:RUNNER_TEMP = New-PrivateFixtureDirectory (Join-Path $drive ('docrefactor-l2b-fixtures-' + [guid]::NewGuid().ToString('N')))
        & $python $worker ('--capacity-' + $phase)
        if ($LASTEXITCODE -ne 0) { throw 'capacity_witness_failed' }
    } catch {
        # Keep the image, incomplete fixture, and diagnostics in the
        # disposable environment. Do not expose native paths or identifiers.
        throw ('L2b Windows bounded-volume controller failed: ' + $stage)
    } finally {
        $env:RUNNER_TEMP = $original
        if (Test-Path -LiteralPath $image -PathType Leaf) {
            $attached = Get-DiskImage -ImagePath $image -ErrorAction SilentlyContinue
            if ($attached -and $attached.Attached) {
                $null = Dismount-DiskImage -ImagePath $image
            }
        }
    }
}
