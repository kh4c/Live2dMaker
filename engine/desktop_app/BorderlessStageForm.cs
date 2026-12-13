using System.Runtime.InteropServices;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Live2dMakerDesktop;

[ComImport, Guid("C37EA93A-E7AA-450D-B16F-9746CB0407F3"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
internal interface IDCompositionDevice
{
    [PreserveSig] int Commit();
    [PreserveSig] int WaitForCommitCompletion();
    [PreserveSig] int GetFrameStatistics(IntPtr statistics);
    [PreserveSig] int CreateTargetForHwnd(IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool topmost, out IDCompositionTarget target);
    [PreserveSig] int CreateVisual(out IDCompositionVisual visual);
}

[ComImport, Guid("eacdd04c-117e-4e17-88f4-d1b12b0e3d89"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
internal interface IDCompositionTarget
{
    [PreserveSig] int SetRoot(IDCompositionVisual? visual);
}

[ComImport, Guid("4d93059d-097b-4651-9a60-f0f25116e2f3"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
internal interface IDCompositionVisual
{
}

/// <summary>
/// True 0px-Borderless, Per-Pixel Smooth Alpha Transparent Stage Window built for real streamers:
///  - Uses Win32 DirectComposition (WS_EX_NOREDIRECTIONBITMAP + IDCompositionDevice + CoreWebView2CompositionController)
///    with DefaultBackgroundColor = Color.Transparent (0px title bar, 0px URL bar, 0px borders, smooth 8-bit hair alpha).
///  - Defaults to Normal Z-order (TopMost = false) so it stays cleanly UNDER active games, OBS, browser & Remote Deck!
///  - Plain Mouse Wheel smoothly scales the window proportionally (ZERO cropping of head, ears, or wide hair!).
///  - Ctrl + Mouse Wheel adjusts internal framing zoom; Double-Click resets clean uncropped fit.
///  - Right-click menu offers Framing (Bust/Full/Face), Window Layer (Stay Under / Always Behind / Pin on Top),
///    Click-Through, Transparent / Green Screen (#00FF00), Quick Sizes, Reset Position, and Close (Esc).
/// </summary>
public sealed class BorderlessStageForm : Form
{
    private const int WM_WINDOWPOSCHANGING = 0x0046;
    private const int WM_NCHITTEST = 0x0084;
    private const int WM_NCLBUTTONDOWN = 0x00A1;
    private const int WM_NCLBUTTONDBLCLK = 0x00A3;
    private const int WM_KEYDOWN = 0x0100;
    private const int WM_LBUTTONDOWN = 0x0201;
    private const int WM_LBUTTONDBLCLK = 0x0203;
    private const int WM_RBUTTONUP = 0x0205;
    private const int WM_MOUSEWHEEL = 0x020A;
    private const int VK_ESCAPE = 0x1B;

    private const int HTCLIENT = 1;
    private const int HTCAPTION = 2;
    private const int HTLEFT = 10;
    private const int HTRIGHT = 11;
    private const int HTTOP = 12;
    private const int HTTOPLEFT = 13;
    private const int HTTOPRIGHT = 14;
    private const int HTBOTTOM = 15;
    private const int HTBOTTOMLEFT = 16;
    private const int HTBOTTOMRIGHT = 17;

    private const int GWL_EXSTYLE = -20;
    private const int WS_EX_TRANSPARENT = 0x00000020;
    private const int WS_EX_LAYERED = 0x00080000;
    private const int WS_EX_NOREDIRECTIONBITMAP = 0x00200000;

    private static readonly IntPtr HWND_BOTTOM = new(1);
    private static readonly IntPtr HWND_TOPMOST = new(-1);
    private static readonly IntPtr HWND_NOTOPMOST = new(-2);

    private const uint SWP_NOSIZE = 0x0001;
    private const uint SWP_NOMOVE = 0x0002;
    private const uint SWP_NOZORDER = 0x0004;
    private const uint SWP_NOACTIVATE = 0x0010;
    private const uint SWP_FRAMECHANGED = 0x0020;

    private const int DWMWA_NCRENDERING_POLICY = 2;
    private const int DWMNCRP_DISABLED = 1;
    private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
    private const int DWMWCP_DONOTROUND = 1;
    private const int DWMWA_BORDER_COLOR = 34;
    private const uint DWMWA_COLOR_NONE = 0xFFFFFFFE;

    [StructLayout(LayoutKind.Sequential)]
    private struct WINDOWPOS
    {
        public IntPtr hwnd;
        public IntPtr hwndInsertAfter;
        public int x;
        public int y;
        public int cx;
        public int cy;
        public uint flags;
    }

    [DllImport("dcomp.dll", PreserveSig = true)]
    private static extern int DCompositionCreateDevice(IntPtr dxgiDevice, ref Guid iid, out IDCompositionDevice dcompDevice);

    [DllImport("user32.dll")]
    private static extern bool ReleaseCapture();

    [DllImport("user32.dll")]
    private static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

    [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW")]
    private static extern IntPtr GetWindowLongPtr(IntPtr hWnd, int nIndex);

    [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
    private static extern IntPtr SetWindowLongPtr(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

    [DllImport("user32.dll")]
    private static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref uint attrValue, int attrSize);

    private readonly string _stageUrl;
    private readonly CoreWebView2Environment _env;
    private readonly ContextMenuStrip _menu;
    private readonly ToolStripMenuItem _miFrameBust;
    private readonly ToolStripMenuItem _miFrameFull;
    private readonly ToolStripMenuItem _miFrameFace;
    private readonly ToolStripMenuItem _miZNormal;
    private readonly ToolStripMenuItem _miZBottom;
    private readonly ToolStripMenuItem _miZTopMost;
    private readonly ToolStripMenuItem _miTransparent;
    private readonly ToolStripMenuItem _miGreen;
    private readonly ToolStripMenuItem _miClickThrough;
    private readonly ToolStripMenuItem _miQuickSize;
    private readonly ToolStripMenuItem _miSizeCompact;
    private readonly ToolStripMenuItem _miSizeMedium;
    private readonly ToolStripMenuItem _miSizeLarge;
    private readonly ToolStripMenuItem _miSize16x9;
    private readonly ToolStripMenuItem _miResetBounds;
    private readonly ToolStripMenuItem _miClose;

    private IDCompositionDevice? _dcompDevice;
    private IDCompositionTarget? _dcompTarget;
    private IDCompositionVisual? _rootVisual;
    private CoreWebView2CompositionController? _compController;
    private WebView2? _fallbackWebView;

    private string _currentBg = "studio-transparent";
    private string _currentFrame = "bust";
    private string _zOrderMode = "normal"; // "normal" | "bottom" | "topmost"
    private string _lang = "en";
    private bool _clickThrough;
    private bool _isDisposing;

    public event Action<string>? BackdropChanged;
    public event Action<string>? FrameChanged;
    public event Action<string>? ZOrderChanged;
    public event Action<bool>? ClickThroughChanged;
    public event Action<string>? RenderModeReady;
    public event Action<Rectangle>? BoundsCommitted;

    public bool IsClickThrough => _clickThrough;
    public string CurrentBackdrop => _currentBg;
    public string CurrentFrame => _currentFrame;
    public string ZOrderMode => _zOrderMode;
    public string RenderMode { get; private set; } = "initializing";

    protected override bool ShowWithoutActivation => true;

    public BorderlessStageForm(
        string modelName,
        string stageUrl,
        CoreWebView2Environment env,
        Icon? appIcon,
        Rectangle? preferredBounds = null,
        string initialBg = "studio-transparent",
        string initialZOrder = "normal",
        string initialFrame = "bust",
        string initialLang = "en")
    {
        _stageUrl = stageUrl;
        _env = env;
        _currentBg = string.IsNullOrWhiteSpace(initialBg) ? "studio-transparent" : initialBg;
        _currentFrame = NormalizeFrame(initialFrame);
        _zOrderMode = NormalizeZOrder(initialZOrder);
        _lang = NormalizeLang(initialLang);

        Text = $"{modelName} — OBS Stage";
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.Manual;
        MinimumSize = new Size(220, 280);
        BackColor = Color.Black;
        ShowInTaskbar = true;
        TopMost = _zOrderMode == "topmost";
        KeyPreview = true;
        if (appIcon != null) Icon = appIcon;

        if (preferredBounds.HasValue)
        {
            Location = preferredBounds.Value.Location;
            Size = preferredBounds.Value.Size;
        }
        else
        {
            Rectangle defBounds = ComputeDefaultBounds(Screen.PrimaryScreen?.WorkingArea ?? new Rectangle(0, 0, 1920, 1080));
            Location = defBounds.Location;
            Size = defBounds.Size;
        }

        _menu = BuildDarkContextMenu(
            out _miFrameBust, out _miFrameFull, out _miFrameFace,
            out _miZNormal, out _miZBottom, out _miZTopMost,
            out _miTransparent, out _miGreen, out _miClickThrough,
            out _miQuickSize, out _miSizeCompact, out _miSizeMedium, out _miSizeLarge, out _miSize16x9,
            out _miResetBounds, out _miClose);

        ApplyMenuLanguage(_lang);
        UpdateFrameMenuChecks(_currentFrame);
        UpdateZOrderMenuChecks(_zOrderMode);
        UpdateBackdropMenuChecks(_currentBg);
        _miClickThrough.Checked = _clickThrough;

        HandleCreated += (_, _) =>
        {
            SuppressWindows11Border();
            ApplyZOrderNative(_zOrderMode);
        };
        Load += async (_, _) => await InitDirectCompositionWebViewAsync();
        SizeChanged += (_, _) =>
        {
            SyncCompositionBounds();
            if (!_isDisposing && IsHandleCreated) BoundsCommitted?.Invoke(Bounds);
        };
        LocationChanged += (_, _) =>
        {
            if (!_isDisposing && IsHandleCreated) BoundsCommitted?.Invoke(Bounds);
        };
        DpiChanged += (_, _) => SyncCompositionBounds();
        FormClosing += (_, _) => CleanupComposition();
    }

    public static Rectangle ComputeDefaultBounds(Rectangle workingArea)
    {
        // Portrait-balanced silhouette frame (~0.79 aspect) so wide anime hair fits cleanly without clipping!
        int h = Math.Min(780, Math.Max(480, workingArea.Height - 100));
        int w = Math.Min(640, Math.Max(380, (int)Math.Round(h * 0.795)));
        int x = workingArea.Right - w - 24;
        int y = workingArea.Bottom - h - 12;
        return new Rectangle(Math.Max(workingArea.Left, x), Math.Max(workingArea.Top, y), w, h);
    }

    private static string NormalizeZOrder(string? mode)
    {
        return (mode ?? "").Trim().ToLowerInvariant() switch
        {
            "bottom" => "bottom",
            "topmost" => "topmost",
            _ => "normal",
        };
    }

    private static string NormalizeFrame(string? frame)
    {
        return (frame ?? "").Trim().ToLowerInvariant() switch
        {
            "full" => "full",
            "face" => "face",
            _ => "bust",
        };
    }

    private static string NormalizeLang(string? lang)
    {
        string s = (lang ?? "").Trim().ToLowerInvariant();
        if (s.StartsWith("ja") || s == "jp") return "ja";
        if (s.StartsWith("zh") || s == "cn" || s == "tw") return "zh";
        if (s.StartsWith("ko") || s == "kr") return "ko";
        return "en";
    }

    public void SetLanguage(string? lang)
    {
        _lang = NormalizeLang(lang);
        ApplyMenuLanguage(_lang);
    }

    protected override CreateParams CreateParams
    {
        get
        {
            CreateParams cp = base.CreateParams;
            // Remove GDI redirection bitmap completely so DWM composites ONLY our DirectComposition per-pixel alpha visual!
            cp.ExStyle |= WS_EX_NOREDIRECTIONBITMAP;
            return cp;
        }
    }

    private void SuppressWindows11Border()
    {
        try
        {
            int ncrp = DWMNCRP_DISABLED;
            DwmSetWindowAttribute(Handle, DWMWA_NCRENDERING_POLICY, ref ncrp, sizeof(int));
        }
        catch { }
        try
        {
            int corner = DWMWCP_DONOTROUND;
            DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref corner, sizeof(int));
        }
        catch { }
        try
        {
            uint noColor = DWMWA_COLOR_NONE;
            DwmSetWindowAttribute(Handle, DWMWA_BORDER_COLOR, ref noColor, sizeof(uint));
        }
        catch { }
    }

    private ContextMenuStrip BuildDarkContextMenu(
        out ToolStripMenuItem miFrameBust,
        out ToolStripMenuItem miFrameFull,
        out ToolStripMenuItem miFrameFace,
        out ToolStripMenuItem miZNormal,
        out ToolStripMenuItem miZBottom,
        out ToolStripMenuItem miZTopMost,
        out ToolStripMenuItem miTransparent,
        out ToolStripMenuItem miGreen,
        out ToolStripMenuItem miClickThrough,
        out ToolStripMenuItem miQuickSize,
        out ToolStripMenuItem miSizeCompact,
        out ToolStripMenuItem miSizeMedium,
        out ToolStripMenuItem miSizeLarge,
        out ToolStripMenuItem miSize16x9,
        out ToolStripMenuItem miResetBounds,
        out ToolStripMenuItem miClose)
    {
        var darkBg = Color.FromArgb(18, 24, 38);
        var darkFg = Color.FromArgb(241, 245, 249);
        var menu = new ContextMenuStrip
        {
            ShowImageMargin = false,
            ShowCheckMargin = true,
            BackColor = darkBg,
            ForeColor = darkFg,
            Font = new Font("Segoe UI", 9.5f, FontStyle.Regular),
            Renderer = new ToolStripProfessionalRenderer(new DarkMenuColorTable()),
        };

        miFrameBust = new ToolStripMenuItem("Frame: Bust (Default)", null, (_, _) => SetFrame("bust", notifyHost: true));
        miFrameFull = new ToolStripMenuItem("Frame: Full Body", null, (_, _) => SetFrame("full", notifyHost: true));
        miFrameFace = new ToolStripMenuItem("Frame: Face Close-Up", null, (_, _) => SetFrame("face", notifyHost: true));

        miZNormal = new ToolStripMenuItem("Layer: Stay Under Active Apps (Default)", null, (_, _) => SetZOrderMode("normal", notifyHost: true));
        miZBottom = new ToolStripMenuItem("Layer: Always Behind Windows", null, (_, _) => SetZOrderMode("bottom", notifyHost: true));
        miZTopMost = new ToolStripMenuItem("Layer: Pin Always on Top", null, (_, _) => SetZOrderMode("topmost", notifyHost: true));

        miClickThrough = new ToolStripMenuItem("Click-Through (Unlock in Remote Deck)", null, (_, _) =>
        {
            SetClickThrough(!_clickThrough, notifyHost: true);
        });

        miTransparent = new ToolStripMenuItem("Background: Transparent (Smooth Alpha)", null, (_, _) =>
        {
            SetBackdrop("studio-transparent", notifyHost: true);
        });
        miGreen = new ToolStripMenuItem("Background: Green Screen (#00FF00 · OBS Window Capture)", null, (_, _) =>
        {
            SetBackdrop("studio-green", notifyHost: true);
        });

        miQuickSize = new ToolStripMenuItem("Quick Size");
        miSizeCompact = new ToolStripMenuItem("Compact (460 × 580)", null, (_, _) => ResizeStageAnchored(460, 580));
        miSizeMedium = new ToolStripMenuItem("Medium (620 × 780)", null, (_, _) => ResizeStageAnchored(620, 780));
        miSizeLarge = new ToolStripMenuItem("Large (780 × 980)", null, (_, _) => ResizeStageAnchored(780, 980));
        miSize16x9 = new ToolStripMenuItem("16:9 Stage (1280 × 720)", null, (_, _) => ResizeStageAnchored(1280, 720));
        foreach (var sub in new[] { miSizeCompact, miSizeMedium, miSizeLarge, miSize16x9 })
        {
            sub.BackColor = darkBg;
            sub.ForeColor = darkFg;
            miQuickSize.DropDownItems.Add(sub);
        }
        if (miQuickSize.DropDown is ToolStripDropDownMenu subMenu)
        {
            subMenu.ShowImageMargin = false;
            subMenu.BackColor = darkBg;
            subMenu.ForeColor = darkFg;
            subMenu.Renderer = menu.Renderer;
        }

        miResetBounds = new ToolStripMenuItem("Reset Size & Position", null, (_, _) => ResetBoundsToDefault());
        miClose = new ToolStripMenuItem("Close Popup (Esc)", null, (_, _) => Close());

        menu.Items.Add(miFrameBust);
        menu.Items.Add(miFrameFull);
        menu.Items.Add(miFrameFace);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(miZNormal);
        menu.Items.Add(miZBottom);
        menu.Items.Add(miZTopMost);
        menu.Items.Add(miClickThrough);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(miTransparent);
        menu.Items.Add(miGreen);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(miQuickSize);
        menu.Items.Add(miResetBounds);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(miClose);
        return menu;
    }

    private void ApplyMenuLanguage(string lang)
    {
        switch (lang)
        {
            case "ja":
                _miFrameBust.Text = "画角: バストアップ（標準）";
                _miFrameFull.Text = "画角: 全身";
                _miFrameFace.Text = "画角: 顔クローズアップ";
                _miZNormal.Text = "重ね順: 操作中の窓の背面に回る（標準）";
                _miZBottom.Text = "重ね順: 常にすべての窓の背面";
                _miZTopMost.Text = "重ね順: 常に最前面に固定";
                _miClickThrough.Text = "クリック透過（解除はリモコンから）";
                _miTransparent.Text = "背景: 完全透過（滑らかアルファ）";
                _miGreen.Text = "背景: グリーンバック（#00FF00 · OBSウィンドウ用）";
                _miQuickSize.Text = "クイックサイズ";
                _miSizeCompact.Text = "コンパクト (460 × 580)";
                _miSizeMedium.Text = "標準 (620 × 780)";
                _miSizeLarge.Text = "大きめ (780 × 980)";
                _miSize16x9.Text = "16:9 ステージ (1280 × 720)";
                _miResetBounds.Text = "サイズと位置をリセット";
                _miClose.Text = "ポップアップを閉じる (Esc)";
                break;

            case "zh":
                _miFrameBust.Text = "景别: 半身（默认）";
                _miFrameFull.Text = "景别: 全身";
                _miFrameFace.Text = "景别: 脸部特写";
                _miZNormal.Text = "层级: 不遮挡当前窗口（默认）";
                _miZBottom.Text = "层级: 始终置底";
                _miZTopMost.Text = "层级: 始终置顶悬浮";
                _miClickThrough.Text = "鼠标穿透（在遥控器中关闭）";
                _miTransparent.Text = "背景: 真透明（平滑边缘）";
                _miGreen.Text = "背景: 绿幕（#00FF00 · OBS 窗口采集用）";
                _miQuickSize.Text = "快捷尺寸";
                _miSizeCompact.Text = "小号 (460 × 580)";
                _miSizeMedium.Text = "中号 (620 × 780)";
                _miSizeLarge.Text = "大号 (780 × 980)";
                _miSize16x9.Text = "16:9 宽屏 (1280 × 720)";
                _miResetBounds.Text = "重置尺寸与位置";
                _miClose.Text = "关闭弹窗 (Esc)";
                break;

            case "ko":
                _miFrameBust.Text = "구도: 상반신 (기본)";
                _miFrameFull.Text = "구도: 전신";
                _miFrameFace.Text = "구도: 얼굴 클로즈업";
                _miZNormal.Text = "창 순서: 활성 앱 뒤로 유지 (기본)";
                _miZBottom.Text = "창 순서: 항상 모든 창 맨 뒤";
                _miZTopMost.Text = "창 순서: 항상 위 고정";
                _miClickThrough.Text = "클릭 통과 (리모컨에서 해제)";
                _miTransparent.Text = "배경: 완전 투명 (부드러운 알파)";
                _miGreen.Text = "배경: 그린 스크린 (#00FF00 · OBS 윈도우 캡처용)";
                _miQuickSize.Text = "빠른 크기";
                _miSizeCompact.Text = "작게 (460 × 580)";
                _miSizeMedium.Text = "보통 (620 × 780)";
                _miSizeLarge.Text = "크게 (780 × 980)";
                _miSize16x9.Text = "16:9 스테이지 (1280 × 720)";
                _miResetBounds.Text = "크기 및 위치 초기화";
                _miClose.Text = "팝업 닫기 (Esc)";
                break;

            default:
                _miFrameBust.Text = "Frame: Bust (Default)";
                _miFrameFull.Text = "Frame: Full Body";
                _miFrameFace.Text = "Frame: Face Close-Up";
                _miZNormal.Text = "Layer: Stay Under Active Apps (Default)";
                _miZBottom.Text = "Layer: Always Behind Windows";
                _miZTopMost.Text = "Layer: Pin Always on Top";
                _miClickThrough.Text = "Click-Through (Unlock in Remote Deck)";
                _miTransparent.Text = "Background: Transparent (Smooth Alpha)";
                _miGreen.Text = "Background: Green Screen (#00FF00 · OBS Window Capture)";
                _miQuickSize.Text = "Quick Size";
                _miSizeCompact.Text = "Compact (460 × 580)";
                _miSizeMedium.Text = "Medium (620 × 780)";
                _miSizeLarge.Text = "Large (780 × 980)";
                _miSize16x9.Text = "16:9 Stage (1280 × 720)";
                _miResetBounds.Text = "Reset Size & Position";
                _miClose.Text = "Close Popup (Esc)";
                break;
        }
    }

    public void ResetBoundsToDefault()
    {
        Rectangle wa = Screen.FromControl(this).WorkingArea;
        Rectangle def = ComputeDefaultBounds(wa);
        SetBounds(def.X, def.Y, def.Width, def.Height);
        SyncCompositionBounds();
        TriggerWebResetFit();
    }

    private void ResizeStageAnchored(int targetW, int targetH)
    {
        Rectangle wa = Screen.FromControl(this).WorkingArea;
        int w = Math.Min(wa.Width, Math.Max(MinimumSize.Width, targetW));
        int h = Math.Min(wa.Height, Math.Max(MinimumSize.Height, targetH));
        // Anchor bottom-center so the character grows/shrinks upward cleanly!
        int x = Left + (Width - w) / 2;
        int y = Bottom - h;
        x = Math.Max(wa.Left, Math.Min(wa.Right - w, x));
        y = Math.Max(wa.Top, Math.Min(wa.Bottom - h, y));
        SetBounds(x, y, w, h);
        SyncCompositionBounds();
    }

    private void ScaleWindowByWheel(short wheelDelta, Point screenCursor)
    {
        Rectangle wa = Screen.FromControl(this).WorkingArea;
        double notches = wheelDelta / 120.0;
        double factor = Math.Pow(1.10, notches);

        double aspect = Width / (double)Math.Max(1, Height);
        int minH = MinimumSize.Height;
        int maxH = Math.Max(minH, wa.Height);
        int maxW = Math.Max(MinimumSize.Width, wa.Width);

        int newH = (int)Math.Round(Height * factor);
        newH = Math.Max(minH, Math.Min(maxH, newH));
        int newW = (int)Math.Round(newH * aspect);
        if (newW > maxW)
        {
            newW = maxW;
            newH = Math.Max(minH, (int)Math.Round(newW / Math.Max(0.25, aspect)));
        }
        if (newW < MinimumSize.Width)
        {
            newW = MinimumSize.Width;
            newH = Math.Min(maxH, (int)Math.Round(newW / Math.Max(0.25, aspect)));
        }
        if (newW == Width && newH == Height) return;

        int newX, newY;
        // If resting near the bottom of the screen (taskbar), anchor bottom-center so VTuber grows upward smoothly!
        if (Math.Abs(Bottom - wa.Bottom) <= 48)
        {
            newX = Left + (Width - newW) / 2;
            newY = Bottom - newH;
        }
        else
        {
            double rx = Math.Clamp((screenCursor.X - Left) / (double)Math.Max(1, Width), 0.0, 1.0);
            double ry = Math.Clamp((screenCursor.Y - Top) / (double)Math.Max(1, Height), 0.0, 1.0);
            newX = (int)Math.Round(screenCursor.X - rx * newW);
            newY = (int)Math.Round(screenCursor.Y - ry * newH);
        }

        newX = Math.Max(wa.Left, Math.Min(wa.Right - newW, newX));
        newY = Math.Max(wa.Top, Math.Min(wa.Bottom - newH, newY));

        SetBounds(newX, newY, newW, newH);
        SyncCompositionBounds();
    }

    public void PlaceBehindWindow(IntPtr anchorHwnd)
    {
        if (!IsHandleCreated || _zOrderMode == "topmost") return;
        try
        {
            IntPtr insertAfter = _zOrderMode == "bottom" ? HWND_BOTTOM : anchorHwnd;
            if (insertAfter == IntPtr.Zero) insertAfter = HWND_BOTTOM;
            SetWindowPos(Handle, insertAfter, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
        }
        catch { }
    }

    public void SetZOrderMode(string mode, bool notifyHost = false)
    {
        string normalized = NormalizeZOrder(mode);
        _zOrderMode = normalized;
        UpdateZOrderMenuChecks(normalized);
        ApplyZOrderNative(normalized);

        if (notifyHost)
        {
            ZOrderChanged?.Invoke(normalized);
        }
    }

    private void ApplyZOrderNative(string mode)
    {
        try
        {
            TopMost = (mode == "topmost");
            if (!IsHandleCreated) return;
            if (mode == "topmost")
            {
                SetWindowPos(Handle, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
            }
            else if (mode == "bottom")
            {
                SetWindowPos(Handle, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
                SetWindowPos(Handle, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
            }
            else
            {
                SetWindowPos(Handle, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
            }
        }
        catch { }
    }

    private void UpdateZOrderMenuChecks(string mode)
    {
        _miZNormal.Checked = mode == "normal";
        _miZBottom.Checked = mode == "bottom";
        _miZTopMost.Checked = mode == "topmost";
    }

    public void SetFrame(string frame, bool notifyHost = false)
    {
        string normalized = NormalizeFrame(frame);
        _currentFrame = normalized;
        UpdateFrameMenuChecks(normalized);
        try
        {
            var core = _compController?.CoreWebView2 ?? _fallbackWebView?.CoreWebView2;
            if (core != null)
            {
                string escaped = JsonSerializer.Serialize(normalized);
                _ = core.ExecuteScriptAsync($"if (typeof window.__setStageFrameFromHost === 'function') window.__setStageFrameFromHost({escaped}); else if (typeof frameStreamerView === 'function') frameStreamerView({escaped});");
            }
        }
        catch { }

        if (notifyHost)
        {
            FrameChanged?.Invoke(normalized);
        }
    }

    private void UpdateFrameMenuChecks(string frame)
    {
        _miFrameBust.Checked = frame == "bust";
        _miFrameFull.Checked = frame == "full";
        _miFrameFace.Checked = frame == "face";
    }

    private void TriggerWebResetFit()
    {
        try
        {
            var core = _compController?.CoreWebView2 ?? _fallbackWebView?.CoreWebView2;
            core?.ExecuteScriptAsync("if (typeof window.__resetStageCleanFit === 'function') window.__resetStageCleanFit();");
        }
        catch { }
    }

    public void SetBackdrop(string bgClass, bool notifyHost = false)
    {
        string normalized = string.IsNullOrWhiteSpace(bgClass) ? "studio-transparent" : bgClass;
        _currentBg = normalized;
        UpdateBackdropMenuChecks(normalized);

        try
        {
            var core = _compController?.CoreWebView2 ?? _fallbackWebView?.CoreWebView2;
            if (core != null)
            {
                string escaped = JsonSerializer.Serialize(normalized);
                _ = core.ExecuteScriptAsync($"if (typeof applyStageBackdrop === 'function') applyStageBackdrop({escaped}, false);");
            }
        }
        catch { }

        if (notifyHost)
        {
            BackdropChanged?.Invoke(normalized);
        }
    }

    private void UpdateBackdropMenuChecks(string bgClass)
    {
        _miTransparent.Checked = string.Equals(bgClass, "studio-transparent", StringComparison.OrdinalIgnoreCase);
        _miGreen.Checked = string.Equals(bgClass, "studio-green", StringComparison.OrdinalIgnoreCase);
    }

    public void SetClickThrough(bool enabled, bool notifyHost = false)
    {
        if (_clickThrough == enabled && !notifyHost) return;
        _clickThrough = enabled;
        _miClickThrough.Checked = enabled;

        try
        {
            if (IsHandleCreated)
            {
                long ex = GetWindowLongPtr(Handle, GWL_EXSTYLE).ToInt64();
                if (enabled)
                {
                    ex |= WS_EX_LAYERED | WS_EX_TRANSPARENT;
                }
                else
                {
                    ex &= ~(long)(WS_EX_LAYERED | WS_EX_TRANSPARENT);
                }
                SetWindowLongPtr(Handle, GWL_EXSTYLE, new IntPtr(ex));
                SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
            }
        }
        catch { }

        if (notifyHost)
        {
            ClickThroughChanged?.Invoke(enabled);
        }
    }

    private async Task InitDirectCompositionWebViewAsync()
    {
        try
        {
            Guid dcompIid = new("C37EA93A-E7AA-450D-B16F-9746CB0407F3");
            int hrDev = DCompositionCreateDevice(IntPtr.Zero, ref dcompIid, out _dcompDevice);
            if (hrDev != 0 || _dcompDevice == null)
                throw new COMException("DCompositionCreateDevice failed", hrDev);

            int hrTgt = _dcompDevice.CreateTargetForHwnd(Handle, topmost: true, out _dcompTarget);
            if (hrTgt != 0 || _dcompTarget == null)
                throw new COMException("CreateTargetForHwnd failed", hrTgt);

            int hrVis = _dcompDevice.CreateVisual(out _rootVisual);
            if (hrVis != 0 || _rootVisual == null)
                throw new COMException("CreateVisual failed", hrVis);

            int hrRoot = _dcompTarget.SetRoot(_rootVisual);
            if (hrRoot != 0)
                throw new COMException("IDCompositionTarget.SetRoot failed", hrRoot);

            var controllerOpts = _env.CreateCoreWebView2ControllerOptions();
            _compController = await _env.CreateCoreWebView2CompositionControllerAsync(Handle, controllerOpts);
            if (_isDisposing || IsDisposed)
            {
                CleanupComposition();
                return;
            }

            _compController.DefaultBackgroundColor = Color.Transparent;
            _compController.BoundsMode = CoreWebView2BoundsMode.UseRawPixels;
            _compController.ShouldDetectMonitorScaleChanges = true;
            _compController.RasterizationScale = DeviceDpi / 96.0;
            _compController.Bounds = new Rectangle(0, 0, Math.Max(1, ClientSize.Width), Math.Max(1, ClientSize.Height));
            _compController.RootVisualTarget = _rootVisual;
            _compController.IsVisible = true;
            _dcompDevice.Commit();

            RenderMode = "directcomp";
            RenderModeReady?.Invoke(RenderMode);
            ConfigureCoreWebView(_compController.CoreWebView2);
        }
        catch
        {
            await InitFallbackHwndWebViewAsync();
        }
    }

    private async Task InitFallbackHwndWebViewAsync()
    {
        try
        {
            if (_isDisposing || IsDisposed) return;
            _fallbackWebView = new WebView2
            {
                Dock = DockStyle.Fill,
                DefaultBackgroundColor = Color.Transparent,
            };
            Controls.Add(_fallbackWebView);
            await _fallbackWebView.EnsureCoreWebView2Async(_env);
            if (_isDisposing || IsDisposed) return;
            RenderMode = "fallback_hwnd";
            RenderModeReady?.Invoke(RenderMode);
            ConfigureCoreWebView(_fallbackWebView.CoreWebView2);
        }
        catch { }
    }

    private void ConfigureCoreWebView(CoreWebView2 core)
    {
        core.Settings.AreDefaultContextMenusEnabled = false;
        core.Settings.AreDevToolsEnabled = false;
        core.Settings.IsStatusBarEnabled = false;

        core.NavigationCompleted += (_, _) =>
        {
            if (!string.Equals(_currentBg, "studio-transparent", StringComparison.OrdinalIgnoreCase))
            {
                SetBackdrop(_currentBg, notifyHost: false);
            }
            SetFrame(_currentFrame, notifyHost: false);
        };

        core.WebMessageReceived += (_, e) =>
        {
            try
            {
                using var doc = JsonDocument.Parse(e.TryGetWebMessageAsString());
                string? cmd = doc.RootElement.TryGetProperty("cmd", out var c) ? c.GetString() : null;
                if (cmd == "drag_stage")
                {
                    BeginInvoke(() =>
                    {
                        ReleaseCapture();
                        SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)HTCAPTION, IntPtr.Zero);
                    });
                }
                else if (cmd == "close_borderless_stage")
                {
                    BeginInvoke(Close);
                }
                else if (cmd == "open_stage_menu")
                {
                    BeginInvoke(() => _menu.Show(Cursor.Position));
                }
            }
            catch { }
        };

        core.Navigate(_stageUrl);
    }

    private void SyncCompositionBounds()
    {
        if (_compController == null || _isDisposing || IsDisposed) return;
        try
        {
            _compController.RasterizationScale = DeviceDpi / 96.0;
            _compController.Bounds = new Rectangle(0, 0, Math.Max(1, ClientSize.Width), Math.Max(1, ClientSize.Height));
            _dcompDevice?.Commit();
        }
        catch { }
    }

    private void ForwardCtrlWheelToWebView(short wheelDelta, IntPtr lParam)
    {
        if (_compController == null) return;
        try
        {
            int screenX = (short)(lParam.ToInt64() & 0xFFFF);
            int screenY = (short)((lParam.ToInt64() >> 16) & 0xFFFF);
            Point clientPt = PointToClient(new Point(screenX, screenY));
            _compController.SendMouseInput(
                CoreWebView2MouseEventKind.Wheel,
                CoreWebView2MouseEventVirtualKeys.Control,
                unchecked((uint)wheelDelta),
                clientPt);
        }
        catch { }
    }

    protected override void WndProc(ref Message m)
    {
        // In "bottom" layer mode, keep window pinned behind all normal desktop windows even on click/drag!
        if (m.Msg == WM_WINDOWPOSCHANGING && _zOrderMode == "bottom" && !_isDisposing)
        {
            try
            {
                WINDOWPOS wp = Marshal.PtrToStructure<WINDOWPOS>(m.LParam);
                wp.hwndInsertAfter = HWND_BOTTOM;
                wp.flags &= ~SWP_NOZORDER;
                Marshal.StructureToPtr(wp, m.LParam, false);
            }
            catch { }
        }

        if (m.Msg == WM_NCHITTEST && !_clickThrough)
        {
            Point pt = PointToClient(Cursor.Position);
            const int edge = 12;
            const int corner = 22;
            bool left = pt.X <= edge;
            bool right = pt.X >= ClientSize.Width - edge;
            bool top = pt.Y <= edge;
            bool bottom = pt.Y >= ClientSize.Height - edge;

            if (pt.X <= corner && pt.Y <= corner) { m.Result = (IntPtr)HTTOPLEFT; return; }
            if (pt.X >= ClientSize.Width - corner && pt.Y <= corner) { m.Result = (IntPtr)HTTOPRIGHT; return; }
            if (pt.X <= corner && pt.Y >= ClientSize.Height - corner) { m.Result = (IntPtr)HTBOTTOMLEFT; return; }
            if (pt.X >= ClientSize.Width - corner && pt.Y >= ClientSize.Height - corner) { m.Result = (IntPtr)HTBOTTOMRIGHT; return; }
            if (left) { m.Result = (IntPtr)HTLEFT; return; }
            if (right) { m.Result = (IntPtr)HTRIGHT; return; }
            if (top) { m.Result = (IntPtr)HTTOP; return; }
            if (bottom) { m.Result = (IntPtr)HTBOTTOM; return; }
            m.Result = (IntPtr)HTCLIENT;
            return;
        }

        // Prevent HTCAPTION double-click from maximizing the borderless window; reset clean uncropped fit instead!
        if ((m.Msg == WM_NCLBUTTONDBLCLK || m.Msg == WM_LBUTTONDBLCLK) && !_clickThrough)
        {
            TriggerWebResetFit();
            return;
        }

        if (m.Msg == WM_LBUTTONDOWN && !_clickThrough)
        {
            ReleaseCapture();
            SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)HTCAPTION, IntPtr.Zero);
            return;
        }

        if (m.Msg == WM_RBUTTONUP && !_clickThrough)
        {
            _menu.Show(Cursor.Position);
            return;
        }

        if (m.Msg == WM_MOUSEWHEEL && !_clickThrough)
        {
            short wheelDelta = (short)((m.WParam.ToInt64() >> 16) & 0xFFFF);
            bool ctrlDown = (ModifierKeys & Keys.Control) != 0;
            if (!ctrlDown)
            {
                // Plain Mouse Wheel = scale the borderless popup window itself (ZERO CROPPING!)
                int screenX = (short)(m.LParam.ToInt64() & 0xFFFF);
                int screenY = (short)((m.LParam.ToInt64() >> 16) & 0xFFFF);
                ScaleWindowByWheel(wheelDelta, new Point(screenX, screenY));
                return;
            }
            // Ctrl + Mouse Wheel = intentional internal framing zoom inside WebView2
            ForwardCtrlWheelToWebView(wheelDelta, m.LParam);
            return;
        }

        if (m.Msg == WM_KEYDOWN && m.WParam.ToInt32() == VK_ESCAPE)
        {
            Close();
            return;
        }

        base.WndProc(ref m);
    }

    private void CleanupComposition()
    {
        if (_isDisposing) return;
        _isDisposing = true;

        try { _compController?.Close(); } catch { }
        _compController = null;

        try { _dcompTarget?.SetRoot(null); } catch { }
        try { _dcompDevice?.Commit(); } catch { }

        if (_rootVisual != null) { try { Marshal.FinalReleaseComObject(_rootVisual); } catch { } _rootVisual = null; }
        if (_dcompTarget != null) { try { Marshal.FinalReleaseComObject(_dcompTarget); } catch { } _dcompTarget = null; }
        if (_dcompDevice != null) { try { Marshal.FinalReleaseComObject(_dcompDevice); } catch { } _dcompDevice = null; }
    }

    private sealed class DarkMenuColorTable : ProfessionalColorTable
    {
        public override Color MenuBorder => Color.FromArgb(56, 189, 248);
        public override Color MenuItemBorder => Color.FromArgb(56, 189, 248);
        public override Color MenuItemSelected => Color.FromArgb(30, 58, 95);
        public override Color MenuStripGradientBegin => Color.FromArgb(18, 24, 38);
        public override Color MenuStripGradientEnd => Color.FromArgb(18, 24, 38);
        public override Color ToolStripDropDownBackground => Color.FromArgb(18, 24, 38);
        public override Color ImageMarginGradientBegin => Color.FromArgb(18, 24, 38);
        public override Color ImageMarginGradientEnd => Color.FromArgb(18, 24, 38);
        public override Color ImageMarginGradientMiddle => Color.FromArgb(18, 24, 38);
        public override Color SeparatorDark => Color.FromArgb(51, 65, 85);
        public override Color SeparatorLight => Color.FromArgb(51, 65, 85);
        public override Color CheckBackground => Color.FromArgb(16, 185, 129);
        public override Color CheckSelectedBackground => Color.FromArgb(16, 185, 129);
    }
}
