# Feeder de controle virtual Xbox 360 via ViGEmBus (IOCTL direto, sem VigEmClient.dll)
# Uso: -LX -16000 -LY 16000 -Ms 3000 [-Botoes 0x1000]
param([int]$LX = 0, [int]$LY = 0, [int]$RX = 0, [int]$RY = 0, [int]$Botoes = 0, [int]$Ms = 3000)

$code = @"
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class VigemIoctl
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
                Marshal.WriteInt32(buf, 8); // cbSize = 8 em 64-bit
                uint req2 = 0;
                if (!SetupDiGetDeviceInterfaceDetailW(set, ref data, buf, req, out req2, IntPtr.Zero))
                    throw new Exception("GetDetail falhou: " + Marshal.GetLastWin32Error());
                return Marshal.PtrToStringUni(new IntPtr(buf.ToInt64() + 4));
            }
            finally { Marshal.FreeHGlobal(buf); }
        }
        finally { SetupDiDestroyDeviceInfoList(set); }
    }

    public static bool Ioctl(IntPtr h, uint code, byte[] input, byte[] output, out uint ret)
    {
        return DeviceIoControl(h, code, input, (uint)(input == null ? 0 : input.Length), output, (uint)(output == null ? 0 : output.Length), out ret, IntPtr.Zero);
    }

    public static byte[] U32(uint v) { return BitConverter.GetBytes(v); }
    public static byte[] U16(ushort v) { return BitConverter.GetBytes(v); }
    public static byte[] I16(short v) { return BitConverter.GetBytes(v); }

    public static string Testar(int lx, int ly, int rx, int ry, ushort botoes, int ms)
    {
        var log = new StringBuilder();
        string path = EncontrarBus();
        log.AppendLine("bus=" + path);
        IntPtr h = CreateFileW(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
        if (h == new IntPtr(-1)) throw new Exception("CreateFile falhou: " + Marshal.GetLastWin32Error());
        try
        {
            uint ret;
            // CHECK_VERSION (Size=8, Version=1)
            var ver = new byte[8];
            Array.Copy(U32(8), 0, ver, 0, 4);
            Array.Copy(U32(1), 0, ver, 4, 4);
            if (!Ioctl(h, IOCTL_CHECK_VERSION, ver, null, out ret)) throw new Exception("CheckVersion falhou: " + Marshal.GetLastWin32Error());
            log.AppendLine("versao ok");
            // UNPLUG previo (ignora erro)
            var un = new byte[8];
            Array.Copy(U32(8), 0, un, 0, 4);
            Array.Copy(U32(1), 0, un, 4, 4);
            Ioctl(h, IOCTL_UNPLUG, un, null, out ret);
            // PLUGIN_TARGET (Size=16, Serial=1, Type=0 Xbox360, Vendor=0x045E, Product=0x028E)
            var plug = new byte[16];
            Array.Copy(U32(16), 0, plug, 0, 4);
            Array.Copy(U32(1), 0, plug, 4, 4);
            Array.Copy(U32(0), 0, plug, 8, 4);
            Array.Copy(U16(0x045E), 0, plug, 12, 2);
            Array.Copy(U16(0x028E), 0, plug, 14, 2);
            if (!Ioctl(h, IOCTL_PLUGIN, plug, null, out ret)) throw new Exception("Plugin falhou: " + Marshal.GetLastWin32Error());
            log.AppendLine("controle virtual plugado (serial 1)");
            // WAIT_DEVICE_READY
            var wait = new byte[8];
            Array.Copy(U32(8), 0, wait, 0, 4);
            Array.Copy(U32(1), 0, wait, 4, 4);
            if (!Ioctl(h, IOCTL_WAIT_READY, wait, null, out ret)) throw new Exception("WaitReady falhou: " + Marshal.GetLastWin32Error());
            log.AppendLine("controle pronto");
            System.Threading.Thread.Sleep(1500);
            // SUBMIT_REPORT loop
            var report = new byte[20];
            Array.Copy(U32(20), 0, report, 0, 4);
            Array.Copy(U32(1), 0, report, 4, 4);
            Array.Copy(U16(botoes), 0, report, 8, 2);
            report[10] = 0; // LT
            report[11] = 0; // RT
            Array.Copy(I16((short)lx), 0, report, 12, 2);
            Array.Copy(I16((short)ly), 0, report, 14, 2);
            Array.Copy(I16((short)rx), 0, report, 16, 2);
            Array.Copy(I16((short)ry), 0, report, 18, 2);
            var fim = DateTime.Now.AddMilliseconds(ms);
            int n = 0;
            int falhas = 0;
            while (DateTime.Now < fim)
            {
                bool ok = false;
                for (int t = 0; t < 5 && !ok; t++)
                {
                    if (Ioctl(h, IOCTL_XUSB_SUBMIT, report, null, out ret)) ok = true;
                    else { falhas++; System.Threading.Thread.Sleep(200); }
                }
                if (!ok) throw new Exception("Submit falhou apos retries: " + Marshal.GetLastWin32Error());
                n++;
                System.Threading.Thread.Sleep(100);
            }
            log.AppendLine("reports enviados: " + n + " tentativas falhas: " + falhas);
            // zera o controle
            var zero = new byte[20];
            Array.Copy(U32(20), 0, zero, 0, 4);
            Array.Copy(U32(1), 0, zero, 4, 4);
            Ioctl(h, IOCTL_XUSB_SUBMIT, zero, null, out ret);
            // UNPLUG
            Ioctl(h, IOCTL_UNPLUG, un, null, out ret);
            log.AppendLine("controle desplugado");
        }
        finally { CloseHandle(h); }
        return log.ToString();
    }
}
"@

Add-Type -TypeDefinition $code -Language CSharp
$resultado = [VigemIoctl]::Testar($LX, $LY, $RX, $RY, [uint16]$Botoes, $Ms)
$resultado | Set-Content -LiteralPath (Join-Path $env:USERPROFILE 'Muse\controle-log.txt') -Encoding UTF8
$resultado
