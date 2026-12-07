# Diagnostico de foco: qual janela esta em primeiro plano? O jogo esta?
$code = @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class Win {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
}
"@
Add-Type -TypeDefinition $code
function Get-Title($hwnd) {
    $sb = New-Object System.Text.StringBuilder 256
    [Win]::GetWindowText($hwnd, $sb, 256) | Out-Null
    return $sb.ToString()
}
$fg = [Win]::GetForegroundWindow()
$pidFg = 0; [Win]::GetWindowThreadProcessId($fg, [ref]$pidFg) | Out-Null
Write-Output ("FOREGROUND hwnd={0} pid={1} titulo='{2}'" -f $fg, $pidFg, (Get-Title $fg))
$game = Get-Process PathOfExileSteam -ErrorAction SilentlyContinue
Write-Output ("JOGO pid={0} MainWindowHandle={1} MainWindowTitle='{2}'" -f $game.Id, $game.MainWindowHandle, $game.MainWindowTitle)
# procura a janela do jogo por enumeracao
$script:achado = $null
$cb = [Win+EnumWindowsProc]{
    param($hwnd, $lp)
    $p = 0; [Win]::GetWindowThreadProcessId($hwnd, [ref]$p) | Out-Null
    if ($p -eq $game.Id -and [Win]::IsWindowVisible($hwnd)) { $script:achado = $hwnd; return $false }
    return $true
}
[Win]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null
Write-Output ("JANELA-DO-JOGO-ENUM hwnd={0} titulo='{1}'" -f $script:achado, (Get-Title $script:achado))
if ($script:achado) {
    [Win]::ShowWindow($script:achado, 9) | Out-Null
    $ok = [Win]::SetForegroundWindow($script:achado)
    Start-Sleep -Milliseconds 800
    $fg2 = [Win]::GetForegroundWindow()
    Write-Output ("SetForegroundWindow={0} foreground-agora hwnd={1} titulo='{2}'" -f $ok, $fg2, (Get-Title $fg2))
}
