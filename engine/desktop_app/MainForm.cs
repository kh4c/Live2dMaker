using System.Runtime.InteropServices;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Live2dMakerDesktop;

/// <summary>
/// Native Windows Desktop Studio Window:
///  - Zero Admin rights, zero %TEMP% writes (works cleanly even in Low-Integrity directories!)
///  - Auto-allows Webcam & Microphone permissions silently (zero browser popups!)
///  - Disables background timer/occlusion throttling so webcam tracking keeps running behind fullscreen games!
///  - Registers true Windows Global Hotkeys (Ctrl+1..8 / Alt+1..8 / Ctrl+Shift+1..8) across all apps & games!
///  - Hosts an in-process localhost HTTP+WebSocket OBS True-Alpha Feed (http://127.0.0.1:49210/obs)
///  - 1-Click launches a 0px Frameless DirectComposition Per-Pixel Transparent Stage Popup!
/// </summary>
public sealed class MainForm : Form
{
    private const int WM_HOTKEY = 0x0312;
    private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
    private const uint MOD_ALT = 0x0001;
    private const uint MOD_CONTROL = 0x0002;
    private const uint MOD_SHIFT = 0x0004;
    private const uint MOD_NOREPEAT = 0x4000;

    // 12 standard expression slots matching STREAMER_EXPR_KEYS: 1..9, 0, -, =
    private static readonly uint[] ExprVirtualKeys =
    {
        0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x30, 0xBD, 0xBB
    };

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    private readonly WebView2 _webView = new();
    private readonly LocalObsServer _server;
    private readonly string _modelName;
    private readonly string _dataDir;
    private readonly string _wv2DataDir;
    private readonly string _stagePrefsPath;
    private readonly bool _autoOpenStage;
    private CoreWebView2Environment? _env;
    private BorderlessStageForm? _stageForm;
    private readonly List<int> _registeredHotkeys = new();
    private string _currentHotkeyMod = "ctrl";
    private string _currentLang = "en";
    private StagePrefs _stagePrefs = new();
    private System.Windows.Forms.Timer? _prefsSaveTimer;

    private sealed class StagePrefs
    {
        public int? X { get; set; }
        public int? Y { get; set; }
        public int? Width { get; set; }
        public int? Height { get; set; }
        public string ZOrder { get; set; } = "normal";
        public string Backdrop { get; set; } = "studio-transparent";
        public string Frame { get; set; } = "bust";
    }

    public MainForm(LocalObsServer server, string modelName, string dataDir, bool autoOpenStage = false)
    {
        _server = server;
        _modelName = modelName;
        _dataDir = dataDir;
        _wv2DataDir = Path.Combine(dataDir, "wv2");
        _stagePrefsPath = Path.Combine(dataDir, "stage_prefs.json");
        _autoOpenStage = autoOpenStage;
        Directory.CreateDirectory(_wv2DataDir);
        LoadStagePrefs();

        Text = $"{_modelName} — Live2D Desktop Studio";
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(1380, 860);
        MinimumSize = new Size(920, 620);
        BackColor = Color.FromArgb(14, 18, 32);

        try
        {
            string? exePath = Environment.ProcessPath;
            if (!string.IsNullOrEmpty(exePath) && File.Exists(exePath))
            {
                Icon = Icon.ExtractAssociatedIcon(exePath);
            }
        }
        catch { }

        _webView.Dock = DockStyle.Fill;
        _webView.DefaultBackgroundColor = Color.FromArgb(14, 18, 32);
        Controls.Add(_webView);

        HandleCreated += (_, _) =>
        {
            try
            {
                int dark = 1;
                DwmSetWindowAttribute(Handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ref dark, sizeof(int));
            }
            catch { }
        };

        Load += async (_, _) => await InitWebViewAsync();
        FormClosing += (_, _) => CleanupAll();
    }

    private async Task InitWebViewAsync()
    {
        try
        {
            // Keep MediaPipe webcam tracking running at full speed even behind fullscreen games or when minimized!
            var opts = new CoreWebView2EnvironmentOptions(
                "--disable-background-timer-throttling " +
                "--disable-renderer-backgrounding " +
                "--disable-backgrounding-occluded-windows " +
                "--autoplay-policy=no-user-gesture-required"
            );
            _env = await CoreWebView2Environment.CreateAsync(null, _wv2DataDir, opts);
            await _webView.EnsureCoreWebView2Async(_env);

            var core = _webView.CoreWebView2;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;

            // Auto-allow Webcam, Microphone, and Clipboard silently so buyers never fight browser permission dialogs!
            core.PermissionRequested += (_, e) =>
            {
                if (e.PermissionKind == CoreWebView2PermissionKind.Camera ||
                    e.PermissionKind == CoreWebView2PermissionKind.Microphone ||
                    e.PermissionKind == CoreWebView2PermissionKind.ClipboardRead)
                {
                    e.State = CoreWebView2PermissionState.Allow;
                }
            };

            core.WebMessageReceived += (_, e) =>
            {
                HandleWebMessage(e.TryGetWebMessageAsString());
            };

            // Prevent accidental in-window navigation if user clicks the draggable `/obs` link instead of dragging it
            core.NavigationStarting += (_, e) =>
            {
                if (Uri.TryCreate(e.Uri, UriKind.Absolute, out Uri? u) &&
                    u.Host == "127.0.0.1" && u.Port == _server.Port &&
                    (u.AbsolutePath.StartsWith("/obs", StringComparison.OrdinalIgnoreCase) ||
                     u.AbsolutePath.StartsWith("/stage", StringComparison.OrdinalIgnoreCase)))
                {
                    e.Cancel = true;
                }
            };
            core.NewWindowRequested += (_, e) =>
            {
                e.Handled = true;
            };

            if (_autoOpenStage)
            {
                bool triggered = false;
                core.NavigationCompleted += async (_, _) =>
                {
                    if (triggered) return;
                    triggered = true;
                    await Task.Delay(700);
                    try { await core.ExecuteScriptAsync("document.getElementById('btnGoLiveObs')?.click();"); } catch { }
                };
            }

            RegisterGlobalHotkeys(_currentHotkeyMod);
            core.Navigate(_server.BaseUrl + "/");
        }
        catch (WebView2RuntimeNotFoundException)
        {
            MessageBox.Show(
                "Microsoft Edge WebView2 Runtime is required (pre-installed on Windows 11 and most Windows 10 PCs).\n\n" +
                "Download official Microsoft installer:\nhttps://developer.microsoft.com/en-us/microsoft-edge/webview2/",
                $"{_modelName} — WebView2 Runtime Required",
                MessageBoxButtons.OK,
                MessageBoxIcon.Information);
            Close();
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                $"Failed to initialize Desktop Studio:\n{ex.Message}",
                $"{_modelName} — Startup Error",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
        }
    }

    private void HandleWebMessage(string raw)
    {
        try
        {
            using var doc = JsonDocument.Parse(raw);
            JsonElement root = doc.RootElement;
            string? cmd = root.TryGetProperty("cmd", out var c) ? c.GetString() : null;
            if (string.IsNullOrEmpty(cmd)) return;

            // Extract ALL fields synchronously BEFORE BeginInvoke so `doc` is never accessed after Dispose()!
            string? textArg = root.TryGetProperty("text", out var tEl) ? tEl.GetString() : null;
            string? modArg = root.TryGetProperty("mod", out var mEl) ? mEl.GetString() : null;
            string? bgArg = root.TryGetProperty("bg", out var bgEl) ? bgEl.GetString() : null;
            string? zOrderArg = root.TryGetProperty("zOrder", out var zEl) ? zEl.GetString() : null;
            string? frameArg = root.TryGetProperty("frame", out var fEl) ? fEl.GetString() : null;
            string? langArg = root.TryGetProperty("lang", out var lEl) ? lEl.GetString() : null;
            bool? enabledArg = root.TryGetProperty("enabled", out var enEl) &&
                               (enEl.ValueKind == JsonValueKind.True || enEl.ValueKind == JsonValueKind.False)
                ? enEl.GetBoolean()
                : null;

            BeginInvoke(() =>
            {
                switch (cmd)
                {
                    case "copy_text":
                        if (textArg != null)
                        {
                            try { Clipboard.SetText(textArg); } catch { }
                        }
                        break;

                    case "set_hotkey_mod":
                        if (modArg != null)
                        {
                            RegisterGlobalHotkeys(modArg);
                        }
                        break;

                    case "open_borderless_stage":
                        OpenBorderlessStage(
                            string.IsNullOrWhiteSpace(bgArg) ? _stagePrefs.Backdrop : bgArg,
                            string.IsNullOrWhiteSpace(zOrderArg) ? _stagePrefs.ZOrder : zOrderArg,
                            string.IsNullOrWhiteSpace(frameArg) ? _stagePrefs.Frame : frameArg);
                        break;

                    case "close_borderless_stage":
                        CloseBorderlessStage();
                        break;

                    case "focus_borderless_stage":
                        if (_stageForm != null && !_stageForm.IsDisposed)
                        {
                            _stageForm.Activate();
                        }
                        break;

                    case "set_stage_bg":
                        if (!string.IsNullOrWhiteSpace(bgArg))
                        {
                            _stagePrefs.Backdrop = bgArg;
                            ScheduleSaveStagePrefs();
                            if (_stageForm != null && !_stageForm.IsDisposed)
                            {
                                _stageForm.SetBackdrop(bgArg, notifyHost: false);
                                _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
                            }
                        }
                        break;

                    case "set_stage_zorder":
                        if (!string.IsNullOrWhiteSpace(zOrderArg))
                        {
                            _stagePrefs.ZOrder = zOrderArg;
                            ScheduleSaveStagePrefs();
                            if (_stageForm != null && !_stageForm.IsDisposed)
                            {
                                _stageForm.SetZOrderMode(zOrderArg, notifyHost: false);
                                if (zOrderArg == "normal") _stageForm.PlaceBehindWindow(Handle);
                                _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
                            }
                        }
                        break;

                    case "set_stage_frame":
                        if (!string.IsNullOrWhiteSpace(frameArg))
                        {
                            _stagePrefs.Frame = frameArg;
                            ScheduleSaveStagePrefs();
                            if (_stageForm != null && !_stageForm.IsDisposed)
                            {
                                _stageForm.SetFrame(frameArg, notifyHost: false);
                            }
                        }
                        break;

                    case "reset_stage_bounds":
                        if (_stageForm != null && !_stageForm.IsDisposed)
                        {
                            _stageForm.ResetBoundsToDefault();
                        }
                        break;

                    case "set_stage_clickthrough":
                        if (enabledArg.HasValue && _stageForm != null && !_stageForm.IsDisposed)
                        {
                            _stageForm.SetClickThrough(enabledArg.Value, notifyHost: false);
                            _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
                        }
                        break;

                    case "request_stage_prefs":
                        PushStagePrefsToWeb();
                        break;

                    case "set_lang":
                        if (!string.IsNullOrWhiteSpace(langArg))
                        {
                            _currentLang = langArg.Trim().ToLowerInvariant();
                            if (_stageForm != null && !_stageForm.IsDisposed)
                            {
                                _stageForm.SetLanguage(_currentLang);
                            }
                        }
                        break;
                }
            });
        }
        catch { }
    }

    private void LoadStagePrefs()
    {
        try
        {
            if (File.Exists(_stagePrefsPath))
            {
                var loaded = JsonSerializer.Deserialize<StagePrefs>(File.ReadAllText(_stagePrefsPath));
                if (loaded != null) _stagePrefs = loaded;
            }
        }
        catch { }
    }

    private void ScheduleSaveStagePrefs()
    {
        if (IsDisposed) return;
        _prefsSaveTimer ??= new System.Windows.Forms.Timer { Interval = 350 };
        _prefsSaveTimer.Stop();
        _prefsSaveTimer.Tick -= OnSaveStagePrefsTick;
        _prefsSaveTimer.Tick += OnSaveStagePrefsTick;
        _prefsSaveTimer.Start();
    }

    private void OnSaveStagePrefsTick(object? sender, EventArgs e)
    {
        _prefsSaveTimer?.Stop();
        SaveStagePrefsNow();
    }

    private void SaveStagePrefsNow()
    {
        try
        {
            Directory.CreateDirectory(_dataDir);
            string json = JsonSerializer.Serialize(_stagePrefs, new JsonSerializerOptions { WriteIndented = true });
            File.WriteAllText(_stagePrefsPath, json);
        }
        catch { }
    }

    private void PushStagePrefsToWeb()
    {
        try
        {
            string payload = JsonSerializer.Serialize(new
            {
                zOrder = _stagePrefs.ZOrder,
                backdrop = _stagePrefs.Backdrop,
                frame = _stagePrefs.Frame,
            });
            _webView.CoreWebView2?.ExecuteScriptAsync(
                $"window.__onDesktopStagePrefsLoaded && window.__onDesktopStagePrefsLoaded({payload});");
        }
        catch { }
    }

    private Rectangle ResolveInitialStageBounds()
    {
        Rectangle wa = Screen.FromControl(this).WorkingArea;
        if (_stagePrefs.X.HasValue && _stagePrefs.Y.HasValue && _stagePrefs.Width.HasValue && _stagePrefs.Height.HasValue)
        {
            int w = Math.Max(220, Math.Min(wa.Width, _stagePrefs.Width.Value));
            int h = Math.Max(280, Math.Min(wa.Height, _stagePrefs.Height.Value));
            var saved = new Rectangle(_stagePrefs.X.Value, _stagePrefs.Y.Value, w, h);
            // Make sure the saved rectangle is still visible on an attached monitor (e.g. if 2nd monitor unplugged)
            foreach (Screen scr in Screen.AllScreens)
            {
                Rectangle inter = Rectangle.Intersect(scr.WorkingArea, saved);
                if (inter.Width >= 140 && inter.Height >= 140)
                    return saved;
            }
        }
        return BorderlessStageForm.ComputeDefaultBounds(wa);
    }

    private void OpenBorderlessStage(string initialBg = "studio-transparent", string initialZOrder = "normal", string initialFrame = "bust")
    {
        if (_env == null) return;
        if (_stageForm != null && !_stageForm.IsDisposed)
        {
            _stageForm.SetBackdrop(initialBg, notifyHost: false);
            _stageForm.SetZOrderMode(initialZOrder, notifyHost: false);
            _stageForm.SetFrame(initialFrame, notifyHost: false);
            if (_stageForm.ZOrderMode != "topmost") _stageForm.PlaceBehindWindow(Handle);
            _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
            return;
        }

        Rectangle bounds = ResolveInitialStageBounds();
        _stageForm = new BorderlessStageForm(_modelName, _server.StageUrl, _env, Icon, bounds, initialBg, initialZOrder, initialFrame, _currentLang);
        _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
        _stageForm.RenderModeReady += rm =>
        {
            if (_stageForm != null && !_stageForm.IsDisposed)
                _server.UpdateStageStatus(true, rm, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
        };
        _stageForm.BoundsCommitted += rect =>
        {
            _stagePrefs.X = rect.X;
            _stagePrefs.Y = rect.Y;
            _stagePrefs.Width = rect.Width;
            _stagePrefs.Height = rect.Height;
            ScheduleSaveStagePrefs();
        };
        _stageForm.BackdropChanged += bg =>
        {
            _stagePrefs.Backdrop = bg;
            ScheduleSaveStagePrefs();
            if (_stageForm != null && !_stageForm.IsDisposed)
                _server.UpdateStageStatus(true, _stageForm.RenderMode, bg, _stageForm.IsClickThrough, _stageForm.ZOrderMode);
            try
            {
                string escaped = JsonSerializer.Serialize(bg);
                _webView.CoreWebView2?.ExecuteScriptAsync(
                    $"window.__onDesktopStageBgChanged && window.__onDesktopStageBgChanged({escaped});");
            }
            catch { }
        };
        _stageForm.FrameChanged += frame =>
        {
            _stagePrefs.Frame = frame;
            ScheduleSaveStagePrefs();
            try
            {
                string escaped = JsonSerializer.Serialize(frame);
                _webView.CoreWebView2?.ExecuteScriptAsync(
                    $"window.__onDesktopStageFrameChanged && window.__onDesktopStageFrameChanged({escaped});");
            }
            catch { }
        };
        _stageForm.ZOrderChanged += zMode =>
        {
            _stagePrefs.ZOrder = zMode;
            ScheduleSaveStagePrefs();
            if (_stageForm != null && !_stageForm.IsDisposed)
                _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, _stageForm.IsClickThrough, zMode);
            try
            {
                string escaped = JsonSerializer.Serialize(zMode);
                _webView.CoreWebView2?.ExecuteScriptAsync(
                    $"window.__onDesktopStageZOrderChanged && window.__onDesktopStageZOrderChanged({escaped});");
            }
            catch { }
        };
        _stageForm.ClickThroughChanged += enabled =>
        {
            if (_stageForm != null && !_stageForm.IsDisposed)
                _server.UpdateStageStatus(true, _stageForm.RenderMode, _stageForm.CurrentBackdrop, enabled, _stageForm.ZOrderMode);
            try
            {
                string jsBool = enabled ? "true" : "false";
                _webView.CoreWebView2?.ExecuteScriptAsync(
                    $"window.__onDesktopStageClickThroughChanged && window.__onDesktopStageClickThroughChanged({jsBool});");
            }
            catch { }
        };
        _stageForm.FormClosed += (_, _) =>
        {
            SaveStagePrefsNow();
            _stageForm = null;
            _server.UpdateStageStatus(false, "closed", _stagePrefs.Backdrop, false, _stagePrefs.ZOrder);
            try
            {
                _webView.CoreWebView2?.ExecuteScriptAsync("window.__onDesktopStageClosed && window.__onDesktopStageClosed();");
            }
            catch { }
        };
        // Show WITHOUT stealing focus or jumping on top of the Remote Deck!
        _stageForm.Show();
        if (_stageForm.ZOrderMode != "topmost")
        {
            _stageForm.PlaceBehindWindow(Handle);
        }
    }

    private void CloseBorderlessStage()
    {
        if (_stageForm != null && !_stageForm.IsDisposed)
        {
            try { _stageForm.Close(); } catch { }
        }
        _stageForm = null;
    }

    private void UnregisterAllHotkeys()
    {
        foreach (int id in _registeredHotkeys)
        {
            try { UnregisterHotKey(Handle, id); } catch { }
        }
        _registeredHotkeys.Clear();
    }

    private void RegisterGlobalHotkeys(string mod)
    {
        UnregisterAllHotkeys();
        _currentHotkeyMod = string.IsNullOrWhiteSpace(mod) ? "ctrl" : mod.ToLowerInvariant();
        uint flags = _currentHotkeyMod switch
        {
            "alt" => MOD_ALT | MOD_NOREPEAT,
            "ctrl+shift" => MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT,
            _ => MOD_CONTROL | MOD_NOREPEAT,
        };

        for (int i = 0; i < ExprVirtualKeys.Length; i++)
        {
            int hkId = 9000 + i;
            if (RegisterHotKey(Handle, hkId, flags, ExprVirtualKeys[i]))
            {
                _registeredHotkeys.Add(hkId);
            }
        }
    }

    protected override void WndProc(ref Message m)
    {
        if (m.Msg == WM_HOTKEY)
        {
            int idx = m.WParam.ToInt32() - 9000;
            if (idx >= 0 && idx < ExprVirtualKeys.Length)
            {
                try
                {
                    _webView.CoreWebView2?.ExecuteScriptAsync(
                        $"window.__onDesktopGlobalHotkey && window.__onDesktopGlobalHotkey({idx});");
                }
                catch { }
            }
            return;
        }
        base.WndProc(ref m);
    }

    private void CleanupAll()
    {
        SaveStagePrefsNow();
        try { _prefsSaveTimer?.Dispose(); } catch { }
        UnregisterAllHotkeys();
        CloseBorderlessStage();
        _server.Dispose();
    }
}
