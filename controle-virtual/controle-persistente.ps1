# Controle virtual persistente: pluga o Xbox 360 virtual e aplica o estado do arquivo
# C:\Users\SEU_USUARIO\Muse\controle-estado.txt ("LX LY RX RY BOTOES LT RT" ou "SAIR")
# a cada 100ms, até receber SAIR.

$code = @"
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

public static class VigemPersistente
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

    public static void Rodar(string estadoPath, string logPath)
    {
        File.WriteAllText(logPath, "iniciando " + DateTime.Now.ToString() + "\n");
        string path = EncontrarBus();
        File.AppendAllText(logPath, "bus=" + path + "\n");
        IntPtr h = CreateFileW(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
        if (h == new IntPtr(-1)) throw new Exception("CreateFile falhou: " + Marshal.GetLastWin32Error());
        try
        {
            uint ret;
            var ver = new byte[8];
            Array.Copy(BitConverter.GetBytes((uint)8), 0, ver, 0, 4);
            Array.Copy(BitConverter.GetBytes((uint)1), 0, ver, 4, 4);
            if (!Ioctl(h, IOCTL_CHECK_VERSION, ver, out ret)) throw new Exception("CheckVersion falhou: " + Marshal.GetLastWin32Error());
            var un = new byte[8];
            Array.Copy(BitConverter.GetBytes((uint)8), 0, un, 0, 4);
            Array.Copy(BitConverter.GetBytes((uint)1), 0, un, 4, 4);
            Ioctl(h, IOCTL_UNPLUG, un, out ret);
            var plug = new byte[16];
            Array.Copy(BitConverter.GetBytes((uint)16), 0, plug, 0, 4);
            Array.Copy(BitConverter.GetBytes((uint)1), 0, plug, 4, 4);
            Array.Copy(BitConverter.GetBytes((uint)0), 0, plug, 8, 4);
            Array.Copy(BitConverter.GetBytes((ushort)0x045E), 0, plug, 12, 2);
            Array.Copy(BitConverter.GetBytes((ushort)0x028E), 0, plug, 14, 2);
            if (!Ioctl(h, IOCTL_PLUGIN, plug, out ret)) throw new Exception("Plugin falhou: " + Marshal.GetLastWin32Error());
            var wait = new byte[8];
            Array.Copy(BitConverter.GetBytes((uint)8), 0, wait, 0, 4);
            Array.Copy(BitConverter.GetBytes((uint)1), 0, wait, 4, 4);
            if (!Ioctl(h, IOCTL_WAIT_READY, wait, out ret)) throw new Exception("WaitReady falhou: " + Marshal.GetLastWin32Error());
            File.AppendAllText(logPath, "controle pronto\n");
            System.Threading.Thread.Sleep(1500);

            int lx = 0, ly = 0, rx = 0, ry = 0, lt = 0, rt = 0;
            ushort botoes = 0;
            while (true)
            {
                try
                {
                    if (File.Exists(estadoPath))
                    {
                        string txt = File.ReadAllText(estadoPath).Trim();
                        if (txt == "SAIR") break;
                        string[] p = txt.Split(new char[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                        if (p.Length >= 7)
                        {
                            int.TryParse(p[0], out lx);
                            int.TryParse(p[1], out ly);
                            int.TryParse(p[2], out rx);
                            int.TryParse(p[3], out ry);
                            int b = 0; int.TryParse(p[4], out b); botoes = (ushort)b;
                            int.TryParse(p[5], out lt);
                            int.TryParse(p[6], out rt);
                        }
                    }
                }
                catch { }

                var report = new byte[20];
                Array.Copy(BitConverter.GetBytes((uint)20), 0, report, 0, 4);
                Array.Copy(BitConverter.GetBytes((uint)1), 0, report, 4, 4);
                Array.Copy(BitConverter.GetBytes(botoes), 0, report, 8, 2);
                report[10] = (byte)Math.Max(0, Math.Min(255, lt));
                report[11] = (byte)Math.Max(0, Math.Min(255, rt));
                Array.Copy(BitConverter.GetBytes((short)lx), 0, report, 12, 2);
                Array.Copy(BitConverter.GetBytes((short)ly), 0, report, 14, 2);
                Array.Copy(BitConverter.GetBytes((short)rx), 0, report, 16, 2);
                Array.Copy(BitConverter.GetBytes((short)ry), 0, report, 18, 2);
                for (int t = 0; t < 5; t++)
                {
                    if (Ioctl(h, IOCTL_XUSB_SUBMIT, report, out ret)) break;
                    System.Threading.Thread.Sleep(150);
                }
                System.Threading.Thread.Sleep(80);
            }
            var zero = new byte[20];
            Array.Copy(BitConverter.GetBytes((uint)20), 0, zero, 0, 4);
            Array.Copy(BitConverter.GetBytes((uint)1), 0, zero, 4, 4);
            Ioctl(h, IOCTL_XUSB_SUBMIT, zero, out ret);
            Ioctl(h, IOCTL_UNPLUG, un, out ret);
            File.AppendAllText(logPath, "encerrado " + DateTime.Now.ToString() + "\n");
        }
        finally { CloseHandle(h); }
    }
}
"@

Add-Type -TypeDefinition $code -Language CSharp
$estado = Join-Path $env:USERPROFILE 'Muse\controle-estado.txt'
$log = Join-Path $env:USERPROFILE 'Muse\controle-persistente-log.txt'
"0 0 0 0 0 0 0" | Set-Content -LiteralPath $estado -Encoding ASCII
[VigemPersistente]::Rodar($estado, $log)
