# Minimiza janelas de console (PowerShell) e traz o PoE 2 para frente.
Add-Type -TypeDefinition @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
public static class TJ {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
    [DllImport("user32.dll")] public static extern int GetClassName(IntPtr hWnd, StringBuilder lpString, int nMaxCount);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    public static void MinimizarConsoles() {
        EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
            if (!IsWindowVisible(hWnd)) return true;
            var cls = new StringBuilder(256);
            GetClassName(hWnd, cls, 256);
            if (cls.ToString() == "ConsoleWindowClass") {
                var t = new StringBuilder(256);
                GetWindowText(hWnd, t, 256);
                Console.WriteLine("minimizando console: " + t.ToString());
                ShowWindow(hWnd, 6);
            }
            return true;
        }, IntPtr.Zero);
    }
    public static void AtivarJogo() {
        foreach (var p in Process.GetProcessesByName("PathOfExileSteam")) {
            if (p.MainWindowHandle != IntPtr.Zero) {
                Console.WriteLine("jogo encontrado, handle=" + p.MainWindowHandle);
                ShowWindow(p.MainWindowHandle, 9);
                SetForegroundWindow(p.MainWindowHandle);
            } else {
                Console.WriteLine("jogo sem MainWindowHandle (pid " + p.Id + ")");
            }
        }
    }
}
"@ -Language CSharp
[TJ]::MinimizarConsoles()
Start-Sleep -Milliseconds 500
[TJ]::AtivarJogo()
"concluido"
