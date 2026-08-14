param([string]$Out = "$env:TEMP\setup_shot.png", [int]$Delay = 8)

$p = Start-Process "D:\coding\MetaMage\dist\MetaMage-Setup.exe" -PassThru
Start-Sleep -Seconds $Delay
if ($p.HasExited) { "EXITED $($p.ExitCode)"; exit 1 }

Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public struct RECT { public int L, T, R, B; }
public class W2 {
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr p);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  public delegate bool EnumProc(IntPtr h, IntPtr p);
  public static IntPtr Found = IntPtr.Zero;
  public static uint Target = 0;
  public static bool Cb(IntPtr h, IntPtr p) {
    if (IsWindowVisible(h)) {
      var sb = new StringBuilder(256); GetWindowText(h, sb, 256);
      if (sb.ToString().StartsWith("Install MetaMage")) { Found = h; return false; }
    }
    return true;
  }
  public static IntPtr Find(uint pid) { Target = pid; Found = IntPtr.Zero; EnumWindows(Cb, IntPtr.Zero); return Found; }
}
"@
Add-Type -AssemblyName System.Drawing

$h = [W2]::Find([uint32]$p.Id)
if ($h -eq [IntPtr]::Zero) { "NO WINDOW"; Stop-Process -Id $p.Id -Force; exit 1 }
$r = New-Object RECT
[void][W2]::GetWindowRect($h, [ref]$r)
$w = $r.R - $r.L; $ht = $r.B - $r.T
$bmp = New-Object Drawing.Bitmap($w, $ht)
$g = [Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc(); [void][W2]::PrintWindow($h, $hdc, 2); $g.ReleaseHdc($hdc)
$bmp.Save($Out)
"SAVED $Out ($w x $ht)"
Stop-Process -Id $p.Id -Force
