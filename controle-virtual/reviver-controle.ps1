# Revive no PoE 2 via controle virtual: D-pad p/ cima + botao A
# (o botao REVIVER ignora clique de mouse quando o jogo esta em modo
# Controle — D-pad p/ cima + A funcionou em 06/12/2026).
$code = @"
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class VigemReviver
{
    public const uint IOCTL_PLUGIN = 0x2AA004;
    public const uint IOCTL_UNPLUG = 0x2AA008;
    public const uint IOCTL_CHECK_VERSION = 0x2AA00C;
    public const uint IOCTL_WAIT_READY = 0x2AA010;
    public const uint IOCTL_XUSB_SUBMIT = 0x2AA808;

    [StructLayout(LayoutKind.Sequential)]
    public struct SP_DEVICE_INTERFACE_DATA
    {
        public int cbSize;
        public Guid InterfaceClassGuid;
        public int Flags;
        public IntPtr Reserved;
    }

    [DllImport("setupapi.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr SetupDiGetClassDevsW(ref Guid ClassGuid, string Enumerator, IntPtr hwndParent, uint Flags);
    [DllImport("setupapi.dll", SetLastError = true)]
    public static extern bool SetupDiEnumDeviceInterfaces(IntPtr DeviceInfoSet, IntPtr DeviceInfoData, ref Guid InterfaceClassGuid, uint MemberIndex, ref SP_DEVICE_INTERFACE_DATA DeviceInterfaceData);
    [DllImport("setupapi.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern bool SetupDiGetDeviceInterfaceDetailW(IntPtr DeviceInfoSet, ref SP_DEVICE_INTERFACE_DATA DeviceInterfaceData, IntPtr DeviceInterfaceDetailData, uint DeviceInterfaceDetailDataSize, out uint RequiredSize, IntPtr DeviceInfoData);
    [DllImport("setupapi.dll", SetLastError = true)]
    public static extern bool SetupDiDestroyDeviceInfoList(IntPtr DeviceInfoSet);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr CreateFileW(string lpFileName, uint dwDesiredAccess, uint dwShareMode, IntPtr lpSecurityAttributes, uint dwCreationDisposition, uint dwFlagsAndAttributes, IntPtr hTemplateFile);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool DeviceIoControl(IntPtr hDevice, uint dwIoControlCode, byte[] lpInBuffer, uint nInBufferSize, byte[] lpOutBuffer, uint nOutBufferSize, out uint lpBytesReturned, IntPtr lpOverlapped);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr hObject);

    public static string EncontrarBus()
    {
        Guid guid = new Guid("96E42B22-F5E9-42F8-B043-ED0F932F014F");
        IntPtr set = SetupDiGetClassDevsW(ref guid, null, IntPtr.Zero, 0x12);
        if (set == new IntPtr(-1)) throw new Exception("SetupDiGetClassDevs falhou: " + Marshal.GetLastWin32Error());
        try
        {
            var data = new SP_DEVICE_INTERFACE_DATA();
            data.cbSize = Marshal.SizeOf(typeof(SP_DEVICE_INTERFACE_DATA));
            if (!SetupDiEnumDeviceInterfaces(set, IntPtr.Zero, ref guid, 0, ref data))
                throw new Exception("Nenhuma interface do bus encontrada: " + Marshal.GetLastWin32Error());
            uint req = 0;
            SetupDiGetDeviceInterfaceDetailW(set, ref data, IntPtr.Zero, 0, out req, IntPtr.Zero);
            IntPtr buf = Marshal.AllocHGlobal((int)req);
            try
            {
                Marshal.WriteInt32(buf, 8);
                uint req2 = 0;
                if (!SetupDiGetDeviceInterfaceDetailW(set, ref data, buf, req, out req2, IntPtr.Zero))
                    throw new Exception("GetDetail falhou: " + Marshal.GetLastWin32Error());
                return Marshal.PtrToStringUni(new IntPtr(buf.ToInt64() + 4));
            }
            finally { Marshal.FreeHGlobal(buf); }
        }
        finally { SetupDiDestroyDeviceInfoList(set); }
    }

    public static bool Ioctl(IntPtr h, uint code, byte[] input, out uint ret)
    {
        return DeviceIoControl(h, code, input, (uint)(input == null ? 0 : input.Length), null, 0, out ret, IntPtr.Zero);
    }

    public static byte[] U32(uint v) { return BitConverter.GetBytes(v); }
    public static byte[] U16(ushort v) { return BitConverter.GetBytes(v); }
    public static byte[] I16(short v) { return BitConverter.GetBytes(v); }

    public static byte[] Report(ushort botoes)
    {
        var r = new byte[20];
        Array.Copy(U32(20), 0, r, 0, 4);
        Array.Copy(U32(1), 0, r, 4, 4);
        Array.Copy(U16(botoes), 0, r, 8, 2);
        return r;
    }

    public static void Enviar(IntPtr h, ushort botoes, int ms)
    {
        uint ret;
        var fim = DateTime.Now.AddMilliseconds(ms);
        while (DateTime.Now < fim)
        {
            Ioctl(h, IOCTL_XUSB_SUBMIT, Report(botoes), out ret);
            System.Threading.Thread.Sleep(100);
        }
    }

    public static string Reviver()
    {
        var log = new StringBuilder();
        string path = EncontrarBus();
        log.AppendLine("bus=" + path);
        IntPtr h = CreateFileW(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
        if (h == new IntPtr(-1)) throw new Exception("CreateFile falhou: " + Marshal.GetLastWin32Error());
        try
        {
            uint ret;
            var ver = new byte[8];
            Array.Copy(U32(8), 0, ver, 0, 4);
            Array.Copy(U32(1), 0, ver, 4, 4);
            if (!Ioctl(h, IOCTL_CHECK_VERSION, ver, out ret)) throw new Exception("CheckVersion falhou: " + Marshal.GetLastWin32Error());
            var un = new byte[8];
            Array.Copy(U32(8), 0, un, 0, 4);
            Array.Copy(U32(1), 0, un, 4, 4);
            Ioctl(h, IOCTL_UNPLUG, un, out ret);
            var plug = new byte[16];
            Array.Copy(U32(16), 0, plug, 0, 4);
            Array.Copy(U32(1), 0, plug, 4, 4);
            Array.Copy(U32(0), 0, plug, 8, 4);
            Array.Copy(U16(0x045E), 0, plug, 12, 2);
            Array.Copy(U16(0x028E), 0, plug, 14, 2);
            if (!Ioctl(h, IOCTL_PLUGIN, plug, out ret)) throw new Exception("Plugin falhou: " + Marshal.GetLastWin32Error());
            log.AppendLine("controle virtual plugado");
            var wait = new byte[8];
            Array.Copy(U32(8), 0, wait, 0, 4);
            Array.Copy(U32(1), 0, wait, 4, 4);
            if (!Ioctl(h, IOCTL_WAIT_READY, wait, out ret)) throw new Exception("WaitReady falhou: " + Marshal.GetLastWin32Error());
            System.Threading.Thread.Sleep(1500);
            Enviar(h, 0x0001, 700);   // D-pad p/ cima
            log.AppendLine("D-pad cima enviado");
            Enviar(h, 0, 200);
            Enviar(h, 0x1000, 800);   // botao A
            log.AppendLine("botao A enviado");
            Enviar(h, 0, 200);
            Ioctl(h, IOCTL_UNPLUG, un, out ret);
            log.AppendLine("controle desplugado");
        }
        finally { CloseHandle(h); }
        return log.ToString();
    }
}
"@

Add-Type -TypeDefinition $code -Language CSharp
$resultado = [VigemReviver]::Reviver()
$resultado | Set-Content -LiteralPath (Join-Path $env:USERPROFILE 'Muse\reviver-log.txt') -Encoding UTF8
$resultado
