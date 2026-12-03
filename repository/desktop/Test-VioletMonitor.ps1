[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Executable,
    [Parameter(Mandatory = $true)][string]$OutputDirectory,
    [string]$LiveSnapshot
)

$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -ne 'Desktop') { throw 'Run this fixture with Windows PowerShell 5.1.' }
Add-Type -AssemblyName System.Drawing,System.Windows.Forms
$assembly = [Reflection.Assembly]::LoadFrom((Resolve-Path -LiteralPath $Executable).Path)
$dataType = $assembly.GetType('VioletMonitor.MonitorData', $true)
$windowType = $assembly.GetType('VioletMonitor.MonitorWindow', $true)
$members = [Reflection.BindingFlags]'Static,Instance,Public,NonPublic'
$checks = [Collections.Generic.List[string]]::new()

function Check([bool]$condition, [string]$name) {
    if (-not $condition) { throw "Failed: $name" }
    $checks.Add($name)
}

function Field($target, [string]$name) {
    $target.GetType().GetField($name, $members).GetValue($target)
}

function Project-Snapshot($sample, [datetime]$time) {
    $json = ConvertTo-Json -InputObject $sample -Depth 12 -Compress
    $dataType.GetMethod('FromJson', $members).Invoke($null, @($json.PSObject.BaseObject, $time))
}

function Press-Key($form, [Windows.Forms.Keys]$key) {
    $message = [Windows.Forms.Message]::new()
    $windowType.GetMethod('ProcessCmdKey', $members).Invoke($form, @($message, $key))
}

function Get-SampleHost([string]$id, [string]$model, [array]$requests) {
    @{
        id=$id; available=$true; stale=$false; observedAt=$stamp; modelObservationVersion=1
        residencyStatus='fresh'; loadedModels=@(@{id=$model;digest='sample-digest'})
        additionalLoadedCount=0; requestStatus='observed'; requestCoverage='interlinked-node'; modelRequests=$requests
    }
}

$folder = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $folder) { throw 'Choose a fresh output folder.' }
[void][IO.Directory]::CreateDirectory($folder)
$feed = Join-Path $folder 'synthetic-snapshot.json'
$now = [DateTime]::UtcNow
$stamp = $now.ToString('o')
$projects = foreach ($name in 'ED-IT Buddy','INTERLINKED','MW5 MOD') {
    $active = $name -eq 'INTERLINKED'
    @{id=$name;label=$name;activity=@{status= $(if ($active) {'working'} else {'idle'});observedAt=$stamp;stale=$false}
        subagents=@{status='observed';workingCount=[int]$active;observedAt=$stamp}}
}
$nodes = foreach ($project in $projects) {
    @{nodeId=$project.id;kind='codex_main';projectId=$project.id;status=$project.activity.status;confidence='observed';observedAt=$stamp}
}
$local = Get-SampleHost 'local' 'Qwen / vision' @(@{phase='running'})
$remote = Get-SampleHost 'msi' 'Gemma / analysis' @()
$local.loadedModels += @{id='Alias with same digest';digest='sample-digest'}
$remote.additionalLoadedCount = 2
$sample = @{
    format='interlinked-master-snapshot-v1';version=1;utc=$stamp;demo=$true;projects=@($projects)
    lifecycleGraph=@{available=$true;observedAt=$stamp;partial=$false;nodes=@($nodes)}
    ai=@{available=$true;observedAt=$stamp;partial=$false;hosts=@($local,$remote)}
    temperatures=@{cpu=@{status='available';unit='C';value=52;observedAt=$stamp}
                    gpu=@{status='available';unit='C';value=47;observedAt=$stamp}}
}
$snapshot = Project-Snapshot $sample $now
Check ((Field $snapshot 'FeedStatus') -eq 'Demo' -and (Field $snapshot 'VioletState') -eq 'working') 'Demo projects drive Violet activity'
Check ((Field $snapshot 'WorkingChats') -eq '1') 'Only observed working main chats count toward the monitor total'
$localView = Field $snapshot 'Local'
$remoteView = Field $snapshot 'Remote'
Check ((Field $localView 'Model') -ceq 'Qwen / vision' -and (Field $remoteView 'Model') -ceq 'Gemma / analysis +2') 'Model aliases deduplicate per host and overflow is visible'
Check ((Field $localView 'Request') -eq '1 running' -and (Field $remoteView 'Request') -eq 'No node call') 'Node calls stay scoped to their host'
$dash = [string][char]0x2014
$cooling = Project-Snapshot $sample $now.AddSeconds(6)
Check ((Field (Field $cooling 'Local') 'Gpu') -eq $dash -and (Field (Field $cooling 'Local') 'Model') -eq $dash) 'Sensor and node samples expire independently of the snapshot'
Check ((Field (Field $snapshot 'Remote') 'Gpu') -eq $dash) 'Missing MSI telemetry remains unavailable'
$expired = Project-Snapshot $sample $now.AddSeconds(16)
Check ((Field $expired 'FeedStatus') -eq 'Stale' -and (Field $expired 'VioletState') -eq 'unknown') 'Expired snapshot clears live activity'
$absent = [IO.Path]::Combine($folder, 'missing.json')
$missing = $dataType.GetMethod('Read', $members).Invoke($null, @($absent, $now))
Check ((Field $missing 'FeedStatus') -eq 'Offline') 'Absent publisher shows offline'
$invalid = $dataType.GetMethod('FromJson', $members).Invoke($null, @('{', $now))
Check ((Field $invalid 'FeedStatus') -eq 'Offline') 'Malformed snapshot shows offline'

[IO.File]::WriteAllText($feed, (ConvertTo-Json -InputObject $sample -Depth 12), [Text.UTF8Encoding]::new($false))
$constructor = $windowType.GetConstructor($members, $null, [type[]]@([string],[string]), $null)
$form = $constructor.Invoke(@($feed.PSObject.BaseObject, [IO.Path]::Combine($folder, 'no-atlas.png')))
try {
    # Drive the real menu, keyboard handler and Paint callback without displaying a window.
    $surface = Field $form 'surface'
    $menu = (Field $form 'menu').Items[0].DropDownItems
    foreach ($mode in @(@('hd',1920,1080), @('qhd',2560,1440))) {
        $width = [int]$mode[1]; $height = [int]$mode[2]
        $menu[$mode[0]].PerformClick()
        Check ($menu[$mode[0]].Checked -and $windowType.GetProperty('RenderHeight', $members).GetValue($form) -eq $height) "View menu selects ${width}x${height}"
        $canvas = [Drawing.Bitmap]::new(480, 270)
        try {
            $graphics = [Drawing.Graphics]::FromImage($canvas)
            try {
                $paint = [Windows.Forms.PaintEventArgs]::new($graphics, [Drawing.Rectangle]::new(0,0,480,270))
                try { $windowType.GetMethod('PaintMonitor', $members).Invoke($form, @($surface,$paint)) }
                finally { $paint.Dispose() }
            } finally { $graphics.Dispose() }
        } finally { $canvas.Dispose() }
        $frame = Field $form 'frame'
        Check ($frame.Width -eq $width -and $frame.Height -eq $height) "Native rendered buffer is ${width}x${height}"
        $colors = [Collections.Generic.HashSet[int]]::new()
        for ($y=0; $y -lt $height; $y+=23) {
            for ($x=0; $x -lt $width; $x+=23) { [void]$colors.Add($frame.GetPixel($x,$y).ToArgb()) }
        }
        Check ($colors.Count -gt 30) "Native ${width}x${height} frame contains drawn scene detail"
        $frame.Save((Join-Path $folder "Violet-${width}x${height}.png"), [Drawing.Imaging.ImageFormat]::Png)
    }
    $sourceSize = [Drawing.Size]::new(2560,1440)
    $fit = $windowType.GetMethod('Fit', $members).Invoke($null, @([Drawing.Size]::new(1200,1200),$sourceSize))
    Check ($fit -eq [Drawing.Rectangle]::new(0,262,1200,675)) 'Square client centers intact 16:9 picture'
    $fit = $windowType.GetMethod('Fit', $members).Invoke($null, @([Drawing.Size]::new(2560,1080),$sourceSize))
    Check ($fit -eq [Drawing.Rectangle]::new(320,0,1920,1080)) 'Ultrawide client centers intact 16:9 picture'
    Check ((Press-Key $form 'D1') -and $menu['hd'].Checked) 'Keyboard selects 1080p'
    Check ((Press-Key $form 'D2') -and $menu['qhd'].Checked) 'Keyboard selects 1440p'
    $before = $form.Bounds
    $monitor = [Windows.Forms.Screen]::FromControl($form)
    Check ((Press-Key $form 'F11') -and $form.FormBorderStyle -eq 'None' -and $form.Bounds -eq $monitor.Bounds) 'F11 covers the selected monitor'
    Check ((Press-Key $form 'Escape') -and $form.FormBorderStyle -eq 'Sizable' -and $form.Bounds -eq $before) 'Esc restores original window bounds'
    Check (-not $form.Visible) 'Test form stayed hidden'
} finally { $form.Dispose() }
if ($LiveSnapshot) {
    $time = [DateTime]::UtcNow
    $live = $dataType.GetMethod('Read', $members).Invoke($null, @((Resolve-Path -LiteralPath $LiveSnapshot).Path,$time))
    Check ((Field $live 'FeedStatus') -in 'Live','Partial') 'Current read-only production feed'
}
[pscustomobject]@{checks=$checks.Count;passed=$checks.ToArray();frames=$folder}
