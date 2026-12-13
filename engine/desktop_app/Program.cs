using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.Core;

namespace Live2dMakerDesktop;

internal static class Program
{
    private static string? _resolvedLoaderPath;

    [STAThread]
    private static void Main(string[] args)
    {
        try
        {
            // Initialize WinForms INSIDE try/catch so even extreme Low-Integrity / locked-TEMP environments never crash unhandled!
            Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
            Application.SetCompatibleTextRenderingDefault(false);
            try { Application.EnableVisualStyles(); } catch { }

            string? studioHtml = LoadStudioHtml(args);
            if (string.IsNullOrEmpty(studioHtml))
            {
                MessageBox.Show(
                    "Could not find Studio HTML payload.\nPlace '<Model>_Studio.html' next to this .exe or pass its path as an argument.",
                    "Live2dMaker Desktop Studio",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return;
            }

            string modelName = ExtractModelName(studioHtml);
            string slug = Regex.Replace(modelName, @"[^A-Za-z0-9_\-]", "_");
            if (string.IsNullOrWhiteSpace(slug)) slug = "Live2DModel";

            string dataDir = ResolveWritableDataDir(slug);
            string nativeDir = EnsureEmbeddedWebView2Loader(dataDir);
            bool isLowIntegrity = IsLowIntegrityProcess(dataDir);

            int preferredPort = 49210;
            for (int i = 0; i < args.Length - 1; i++)
            {
                if (args[i] == "--port" && int.TryParse(args[i + 1], out int p) && p >= 1024 && p <= 65535)
                    preferredPort = p;
            }

            using var server = new LocalObsServer(studioHtml, modelName, dataDir, preferredPort, isLowIntegrity);

            if (args.Contains("--self-test"))
            {
                Console.WriteLine(
                    $"{{\"ok\":true,\"model\":\"{modelName}\",\"port\":{server.Port},\"obsUrl\":\"{server.ObsUrl}\"," +
                    $"\"stageUrl\":\"{server.StageUrl}\",\"hostHtmlKB\":{server.HostHtmlKB},\"obsHtmlKB\":{server.ObsHtmlKB}," +
                    $"\"atlasKB\":{server.AtlasKB},\"lowIntegrity\":{(isLowIntegrity ? "true" : "false")}," +
                    $"\"dataDir\":\"{dataDir.Replace("\\", "\\\\")}\"," +
                    $"\"nativeDir\":\"{nativeDir.Replace("\\", "\\\\")}\"}}");
                Thread.Sleep(400);
                return;
            }

            bool autoOpenStage = args.Contains("--open-stage");
            Application.Run(new MainForm(server, modelName, dataDir, autoOpenStage));
        }
        catch (Exception ex)
        {
            string logDir = ResolveWritableDataDir("CrashLogs");
            string logPath = Path.Combine(logDir, "Live2dMaker_startup_error.log");
            try { File.WriteAllText(logPath, ex.ToString(), Encoding.UTF8); } catch { }
            MessageBox.Show(
                $"Live2dMaker Desktop Studio could not start:\n\n{ex.GetType().Name}: {ex.Message}\n\n" +
                $"Tip: Try extracting the ZIP into your Downloads or Desktop folder.\n" +
                $"Log saved to: {logPath}",
                "Live2dMaker Desktop Studio — Startup Error",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }

    /// <summary>
    /// Extracts embedded win-x64 WebView2Loader.dll into our writable dataDir (LocalAppData -> LocalLow -> Temp)
    /// and binds Microsoft.Web.WebView2.Core to load it from there — ZERO %TEMP%\.net\ bundle extraction ever!
    /// </summary>
    private static string EnsureEmbeddedWebView2Loader(string dataDir)
    {
        string nativeDir = Path.Combine(dataDir, "native");
        string dllPath = Path.Combine(nativeDir, "WebView2Loader.dll");
        try
        {
            var asm = Assembly.GetExecutingAssembly();
            using Stream? res = asm.GetManifestResourceStream("Live2dMakerDesktop.WebView2Loader.dll");
            if (res != null)
            {
                Directory.CreateDirectory(nativeDir);
                bool needWrite = true;
                if (File.Exists(dllPath))
                {
                    try
                    {
                        var fi = new FileInfo(dllPath);
                        if (fi.Length == res.Length && fi.Length > 10000) needWrite = false;
                    }
                    catch { }
                }
                if (needWrite)
                {
                    string tmpPath = dllPath + $".{Environment.ProcessId}.tmp";
                    using (var fs = new FileStream(tmpPath, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        res.CopyTo(fs);
                    }
                    try
                    {
                        File.Move(tmpPath, dllPath, overwrite: true);
                    }
                    catch
                    {
                        // Another instance may hold WebView2Loader.dll locked with identical bytes
                        try { File.Delete(tmpPath); } catch { }
                    }
                }
                if (File.Exists(dllPath))
                {
                    _resolvedLoaderPath = dllPath;
                    try { CoreWebView2Environment.SetLoaderDllFolderPath(nativeDir); } catch { }
                    try
                    {
                        NativeLibrary.SetDllImportResolver(typeof(CoreWebView2Environment).Assembly, (name, _, _) =>
                        {
                            if (!string.IsNullOrEmpty(_resolvedLoaderPath) &&
                                name.Contains("WebView2Loader", StringComparison.OrdinalIgnoreCase) &&
                                NativeLibrary.TryLoad(_resolvedLoaderPath, out IntPtr handle))
                            {
                                return handle;
                            }
                            return IntPtr.Zero;
                        });
                    }
                    catch { }
                }
            }
        }
        catch { }
        return nativeDir;
    }

    /// <summary>
    /// Try LocalAppData -> LocalLow -> Temp so even Low-Integrity launches NEVER crash with UnauthorizedAccessException!
    /// </summary>
    private static string ResolveWritableDataDir(string slug)
    {
        string userProfile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        string[] candidates =
        {
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Live2dMaker", slug),
            Path.Combine(userProfile, "AppData", "LocalLow", "Live2dMaker", slug),
            Path.Combine(Path.GetTempPath(), "Live2dMaker", slug),
        };

        foreach (string dir in candidates)
        {
            try
            {
                Directory.CreateDirectory(dir);
                string probe = Path.Combine(dir, $".write_test_{Environment.ProcessId}");
                File.WriteAllText(probe, "ok");
                File.Delete(probe);
                return dir;
            }
            catch
            {
                // Try next writable location
            }
        }
        return Path.Combine(userProfile, "AppData", "LocalLow");
    }

    private const uint TOKEN_QUERY = 0x0008;
    private const int TokenIntegrityLevel = 25;
    private const uint SECURITY_MANDATORY_MEDIUM_RID = 0x2000;

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool OpenProcessToken(IntPtr ProcessHandle, uint DesiredAccess, out IntPtr TokenHandle);

    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool GetTokenInformation(
        IntPtr TokenHandle, int TokenInformationClass, IntPtr TokenInformation, int TokenInformationLength, out int ReturnLength);

    [DllImport("advapi32.dll")]
    private static extern IntPtr GetSidSubAuthorityCount(IntPtr pSid);

    [DllImport("advapi32.dll")]
    private static extern IntPtr GetSidSubAuthority(IntPtr pSid, uint nSubAuthority);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr hObject);

    private static bool IsLowIntegrityProcess(string resolvedDataDir)
    {
        IntPtr token = IntPtr.Zero;
        IntPtr buf = IntPtr.Zero;
        try
        {
            if (OpenProcessToken(System.Diagnostics.Process.GetCurrentProcess().Handle, TOKEN_QUERY, out token))
            {
                GetTokenInformation(token, TokenIntegrityLevel, IntPtr.Zero, 0, out int len);
                if (len > 0)
                {
                    buf = Marshal.AllocHGlobal(len);
                    if (GetTokenInformation(token, TokenIntegrityLevel, buf, len, out _))
                    {
                        IntPtr pSid = Marshal.ReadIntPtr(buf);
                        if (pSid != IntPtr.Zero)
                        {
                            byte count = Marshal.ReadByte(GetSidSubAuthorityCount(pSid));
                            if (count > 0)
                            {
                                uint rid = (uint)Marshal.ReadInt32(GetSidSubAuthority(pSid, (uint)(count - 1)));
                                return rid < SECURITY_MANDATORY_MEDIUM_RID;
                            }
                        }
                    }
                }
            }
        }
        catch { }
        finally
        {
            if (buf != IntPtr.Zero) Marshal.FreeHGlobal(buf);
            if (token != IntPtr.Zero) CloseHandle(token);
        }
        return resolvedDataDir.Contains("LocalLow", StringComparison.OrdinalIgnoreCase);
    }

    private static string? LoadStudioHtml(string[] args)
    {
        foreach (string a in args)
        {
            if (!a.StartsWith("--", StringComparison.Ordinal) && File.Exists(a) &&
                a.EndsWith(".html", StringComparison.OrdinalIgnoreCase))
            {
                return File.ReadAllText(a, Encoding.UTF8);
            }
        }

        string baseDir = AppContext.BaseDirectory;
        try
        {
            string? sidecar = Directory.GetFiles(baseDir, "*_Studio.html").FirstOrDefault()
                           ?? Directory.GetFiles(baseDir, "studio.html").FirstOrDefault();
            if (!string.IsNullOrEmpty(sidecar) && File.Exists(sidecar))
                return File.ReadAllText(sidecar, Encoding.UTF8);
        }
        catch { }

        var asm = Assembly.GetExecutingAssembly();
        using Stream? s = asm.GetManifestResourceStream("Live2dMakerDesktop.Studio.html");
        if (s != null)
        {
            using var sr = new StreamReader(s, Encoding.UTF8);
            return sr.ReadToEnd();
        }
        return null;
    }

    private static string ExtractModelName(string html)
    {
        var m = Regex.Match(html, @"""name""\s*:\s*""([^""]{1,64})""");
        if (m.Success) return m.Groups[1].Value;
        var t = Regex.Match(html, @"<title>([^<—\-]{1,64})", RegexOptions.IgnoreCase);
        if (t.Success) return t.Groups[1].Value.Trim();
        return "Live2D Studio";
    }
}
