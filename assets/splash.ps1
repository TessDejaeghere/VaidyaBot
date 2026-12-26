# Startscherm met laadbalk: blijft staan tot de app antwoordt. Exitcode 0 = klaar, 2 = niet gestart.
param([string]$Url = "http://localhost:8765", [int]$Timeout = 420)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$maroon = [System.Drawing.ColorTranslator]::FromHtml("#6D2B22")
$f = New-Object System.Windows.Forms.Form
$f.Text = "VaidyaBot"; $f.FormBorderStyle = "None"; $f.StartPosition = "CenterScreen"; $f.TopMost = $true
$f.ClientSize = New-Object System.Drawing.Size(420, 250); $f.BackColor = [System.Drawing.ColorTranslator]::FromHtml("#FBF7EC")
$ico = Join-Path $PSScriptRoot "app.ico"
if (Test-Path $ico) { $f.Icon = New-Object System.Drawing.Icon($ico) }
$img = Join-Path (Split-Path $PSScriptRoot) "public\welcome_badge.png"
if (Test-Path $img) {
  $p = New-Object System.Windows.Forms.PictureBox
  $p.Image = [System.Drawing.Image]::FromFile($img); $p.SizeMode = "Zoom"
  $p.SetBounds(150, 18, 120, 120); $f.Controls.Add($p)
}
$l = New-Object System.Windows.Forms.Label
$l.Text = "VaidyaBot is starting, one moment please...`nThe first time can take a few minutes."; $l.ForeColor = $maroon; $l.TextAlign = "MiddleCenter"
$l.Font = New-Object System.Drawing.Font("Segoe UI", 11); $l.SetBounds(10, 144, 400, 44); $f.Controls.Add($l)
$b = New-Object System.Windows.Forms.ProgressBar
$b.Style = "Marquee"; $b.MarqueeAnimationSpeed = 25; $b.SetBounds(60, 194, 300, 12); $f.Controls.Add($b)
$script:code = 2; $script:task = $null; $t0 = Get-Date
$c = New-Object System.Net.Sockets.TcpClient
$u = [Uri]$Url
$t = New-Object System.Windows.Forms.Timer; $t.Interval = 300
$t.Add_Tick({
  # verbinden zonder te wachten, zodat de balk blijft bewegen
  if ($null -eq $script:task) { $script:c = New-Object System.Net.Sockets.TcpClient; $script:task = $script:c.ConnectAsync("127.0.0.1", $u.Port) }
  elseif ($script:task.IsCompleted) {
    $ok = -not $script:task.IsFaulted -and $script:c.Connected
    $script:c.Close(); $script:task = $null
    if ($ok) { $script:code = 0; $f.Close() }
  }
  if ($script:code -ne 0 -and ((Get-Date) - $t0).TotalSeconds -gt $Timeout) {
    $t.Stop(); $f.TopMost = $false
    [void][System.Windows.Forms.MessageBox]::Show("VaidyaBot could not be started. Restart the computer and try again. If it still does not work, please let Tess know.", "VaidyaBot")
    $f.Close()
  }
})
$t.Start(); [void]$f.ShowDialog(); exit $script:code
