# Probe XInput: mostra os 4 slots e os botoes do controle virtual.
param([int]$SegurarMs = 0)
$code = @"
using System;
using System.Runtime.InteropServices;
public static class XI {
    [DllImport("xinput1_4.dll")]
    public static extern uint XInputGetState(uint dwUserIndex, out XINPUT_STATE pState);
    [StructLayout(LayoutKind.Sequential)]
    public struct XINPUT_GAMEPAD {
        public ushort wButtons; public byte bLeftTrigger; public byte bRightTrigger;
        public short sThumbLX; public short sThumbLY; public short sThumbRX; public short sThumbRY;
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct XINPUT_STATE { public uint dwPacketNumber; public XINPUT_GAMEPAD Gamepad; }
}
"@
Add-Type -TypeDefinition $code
for ($i = 0; $i -lt 4; $i++) {
    $st = New-Object XI+XINPUT_STATE
    $r = [XI]::XInputGetState($i, [ref]$st)
    if ($r -eq 0) {
        Write-Output ("slot {0}: CONECTADO botoes={1} LT={2} RT={3} LX={4} LY={5} RX={6} RY={7}" -f $i, $st.Gamepad.wButtons, $st.Gamepad.bLeftTrigger, $st.Gamepad.bRightTrigger, $st.Gamepad.sThumbLX, $st.Gamepad.sThumbLY, $st.Gamepad.sThumbRX, $st.Gamepad.sThumbRY)
    } else {
        Write-Output ("slot {0}: sem controle (erro {1})" -f $i, $r)
    }
}
