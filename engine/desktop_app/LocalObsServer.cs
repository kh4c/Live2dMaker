using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Live2dMakerDesktop;

/// <summary>
/// Pure user-mode TcpListener HTTP + RFC-6455 WebSocket localhost server.
/// NEVER touches Windows HTTP.sys kernel URL ACLs, NEVER needs Admin rights,
/// and works cleanly on 100% of Windows 10/11 PCs (even restricted/low-integrity contexts).
/// </summary>
public sealed class LocalObsServer : IDisposable
{
    private const string WsMagicGuid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";

    private readonly TcpListener _listener;
    private readonly CancellationTokenSource _cts = new();
    private readonly byte[] _hostHtmlBytes;
    private readonly byte[] _obsHtmlBytes;
    private readonly byte[] _stageHtmlBytes;
    private readonly byte[] _atlasWebpBytes;
    private readonly string _atlasMime;
    private readonly string _paintDir;
    private readonly string _modelName;

    private readonly ConcurrentDictionary<Guid, WebSocket> _hostClients = new();
    private readonly ConcurrentDictionary<Guid, WebSocket> _obsFeedClients = new();
    private readonly ConcurrentDictionary<Guid, WebSocket> _stageClients = new();
    private readonly SemaphoreSlim _stateLock = new(1, 1);
    private string? _lastStateJson;
    private int _disposed;
    private volatile bool _stageOpen;
    private volatile string _stageMode = "closed";
    private volatile string _stageBg = "studio-transparent";
    private volatile string _stageZOrder = "normal";
    private volatile bool _stageClickThrough;

    public void UpdateStageStatus(bool open, string mode, string bg, bool clickThrough, string zOrder = "normal")
    {
        _stageOpen = open;
        _stageMode = mode;
        _stageBg = bg;
        _stageClickThrough = clickThrough;
        _stageZOrder = string.IsNullOrWhiteSpace(zOrder) ? "normal" : zOrder;
    }

    public int Port { get; }
    public string BaseUrl => $"http://127.0.0.1:{Port}";
    public string ObsUrl => $"{BaseUrl}/obs";
    public string StageUrl => $"{BaseUrl}/stage";
    public int ObsFeedClientCount => _obsFeedClients.Count;
    public int StageClientCount => _stageClients.Count;
    public int ObsClientCount => _obsFeedClients.Count + _stageClients.Count;
    public double HostHtmlKB => Math.Round(_hostHtmlBytes.Length / 1024.0, 1);
    public double ObsHtmlKB => Math.Round(_obsHtmlBytes.Length / 1024.0, 1);
    public double AtlasKB => Math.Round(_atlasWebpBytes.Length / 1024.0, 1);

    public LocalObsServer(string rawStudioHtml, string modelName, string dataDir, int preferredPort = 49210, bool isLowIntegrity = false)
    {
        _modelName = string.IsNullOrWhiteSpace(modelName) ? "Live2D Studio" : modelName;
        _paintDir = Path.Combine(dataDir, "paint");
        try { Directory.CreateDirectory(_paintDir); } catch { }

        (TcpListener listener, int boundPort) = BindListener(preferredPort);
        _listener = listener;
        Port = boundPort;

        // Extract inline base64 4K WebP atlas ONCE into binary bytes so Host and OBS both fetch
        // cached binary `/atlas.webp` instead of base64-decoding a 3.4 MB string inside HTML twice!
        (string lightHtml, byte[] atlasBytes, string atlasMime) = ExtractAtlasToBinary(rawStudioHtml);
        _atlasWebpBytes = atlasBytes;
        _atlasMime = atlasMime;

        // Strip heavy editing/camera/exporter/i18n modules from `/obs` and `/stage` receivers
        // so OBS CEF loads a lean ~250 KB WebGL2-only player!
        string thinReceiverHtml = StripNonReceiverModules(lightHtml);

        _hostHtmlBytes = Encoding.UTF8.GetBytes(InjectBootScript(lightHtml,
            $"window.__L2D_DESKTOP_HOST__=true;window.__L2D_DESKTOP_PORT__={Port};window.__L2D_LOW_INTEGRITY__={(isLowIntegrity ? "true" : "false")};"));
        _obsHtmlBytes = Encoding.UTF8.GetBytes(InjectBootScript(thinReceiverHtml,
            $"window.__L2D_OBS_FEED__=true;window.__L2D_DESKTOP_PORT__={Port};"));
        _stageHtmlBytes = Encoding.UTF8.GetBytes(InjectBootScript(thinReceiverHtml,
            $"window.__L2D_BORDERLESS_STAGE__=true;window.__L2D_DESKTOP_PORT__={Port};"));

        _ = Task.Run(AcceptLoopAsync);
    }

    private static (string Html, byte[] AtlasBytes, string Mime) ExtractAtlasToBinary(string html)
    {
        const string startTok = "/*__ATLAS_URI_START__*/";
        const string endTok = "/*__ATLAS_URI_END__*/";
        int iStart = html.IndexOf(startTok, StringComparison.Ordinal);
        if (iStart < 0) return (html, Array.Empty<byte>(), "image/webp");
        int iValStart = iStart + startTok.Length;
        int iEnd = html.IndexOf(endTok, iValStart, StringComparison.Ordinal);
        if (iEnd < 0) return (html, Array.Empty<byte>(), "image/webp");

        string literal = html[iValStart..iEnd].Trim();
        if (literal.Length >= 2 && literal[0] == '"' && literal[^1] == '"')
            literal = literal[1..^1];

        const string b64Marker = ";base64,";
        int mIdx = literal.IndexOf(b64Marker, StringComparison.OrdinalIgnoreCase);
        if (!literal.StartsWith("data:image/", StringComparison.OrdinalIgnoreCase) || mIdx < 0)
            return (html, Array.Empty<byte>(), "image/webp");

        try
        {
            string mime = literal["data:".Length..mIdx];
            byte[] raw = Convert.FromBase64String(literal[(mIdx + b64Marker.Length)..]);
            string ext = mime.Contains("png", StringComparison.OrdinalIgnoreCase) ? "png" : "webp";
            string patched = html[..iValStart] + $"\"/atlas.{ext}\"" + html[iEnd..];
            return (patched, raw, mime);
        }
        catch
        {
            return (html, Array.Empty<byte>(), "image/webp");
        }
    }

    private static string StripNonReceiverModules(string html)
    {
        string[] tags = { "CAMERA_BRIDGE", "PART_PAINTER", "STUDIO_EXPORTER", "STUDIO_I18N" };
        string cur = html;
        foreach (string tag in tags)
        {
            string sTok = $"<!--L2D_{tag}_START-->";
            string eTok = $"<!--L2D_{tag}_END-->";
            int sIdx = cur.IndexOf(sTok, StringComparison.Ordinal);
            if (sIdx < 0) continue;
            int eIdx = cur.IndexOf(eTok, sIdx + sTok.Length, StringComparison.Ordinal);
            if (eIdx < 0) continue;
            cur = cur[..sIdx] + cur[(eIdx + eTok.Length)..];
        }
        return cur;
    }

    private static (TcpListener, int) BindListener(int preferredPort)
    {
        for (int p = preferredPort; p < preferredPort + 30; p++)
        {
            var l = new TcpListener(IPAddress.Loopback, p);
            try
            {
                l.Start();
                return (l, p);
            }
            catch
            {
                try { l.Stop(); } catch { }
            }
        }
        // Final fallback: OS-assigned ephemeral loopback port
        var fallback = new TcpListener(IPAddress.Loopback, 0);
        fallback.Start();
        int assigned = ((IPEndPoint)fallback.LocalEndpoint).Port;
        return (fallback, assigned);
    }

    private static string InjectBootScript(string html, string js)
    {
        string tag = $"<script>{js}</script>";
        int idx = html.IndexOf("</head>", StringComparison.OrdinalIgnoreCase);
        if (idx >= 0) return html.Insert(idx, tag);
        return tag + html;
    }

    private async Task AcceptLoopAsync()
    {
        while (!_cts.IsCancellationRequested)
        {
            TcpClient client;
            try
            {
                client = await _listener.AcceptTcpClientAsync(_cts.Token).ConfigureAwait(false);
            }
            catch
            {
                break;
            }
            client.NoDelay = true;
            _ = Task.Run(() => HandleClientAsync(client));
        }
    }

    private async Task HandleClientAsync(TcpClient client)
    {
        bool keepOpenForWs = false;
        try
        {
            NetworkStream stream = client.GetStream();
            var headerBuf = new List<byte>(2048);
            byte[] one = new byte[4096];
            int headerEnd = -1;
            int totalRead = 0;

            while (headerEnd < 0 && totalRead < 32768)
            {
                int n = await stream.ReadAsync(one, _cts.Token).ConfigureAwait(false);
                if (n <= 0) return;
                for (int i = 0; i < n; i++) headerBuf.Add(one[i]);
                totalRead += n;
                headerEnd = FindHeaderEnd(headerBuf);
            }
            if (headerEnd < 0) return;

            string headerText = Encoding.ASCII.GetString(headerBuf.ToArray(), 0, headerEnd);
            string[] lines = headerText.Split("\r\n", StringSplitOptions.None);
            if (lines.Length == 0) return;

            string[] reqParts = lines[0].Split(' ');
            if (reqParts.Length < 2) return;
            string method = reqParts[0].ToUpperInvariant();
            string rawTarget = reqParts[1];

            var headers = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 1; i < lines.Length; i++)
            {
                int colon = lines[i].IndexOf(':');
                if (colon > 0)
                {
                    headers[lines[i][..colon].Trim()] = lines[i][(colon + 1)..].Trim();
                }
            }

            string path = rawTarget;
            string query = "";
            int qIdx = rawTarget.IndexOf('?');
            if (qIdx >= 0)
            {
                path = rawTarget[..qIdx];
                query = rawTarget[(qIdx + 1)..];
            }
            path = path.TrimEnd('/');
            if (string.IsNullOrEmpty(path)) path = "/";

            // WebSocket upgrade on /ws
            if (path == "/ws" &&
                headers.TryGetValue("Upgrade", out string? upg) &&
                upg.Equals("websocket", StringComparison.OrdinalIgnoreCase) &&
                headers.TryGetValue("Sec-WebSocket-Key", out string? wsKey))
            {
                string accept = Convert.ToBase64String(
                    SHA1.HashData(Encoding.ASCII.GetBytes(wsKey.Trim() + WsMagicGuid)));
                string handshake =
                    "HTTP/1.1 101 Switching Protocols\r\n" +
                    "Upgrade: websocket\r\n" +
                    "Connection: Upgrade\r\n" +
                    $"Sec-WebSocket-Accept: {accept}\r\n\r\n";
                await stream.WriteAsync(Encoding.ASCII.GetBytes(handshake), _cts.Token).ConfigureAwait(false);
                await stream.FlushAsync(_cts.Token).ConfigureAwait(false);

                keepOpenForWs = true;
                string role = query.Contains("role=host", StringComparison.OrdinalIgnoreCase)
                    ? "host"
                    : (query.Contains("role=stage", StringComparison.OrdinalIgnoreCase) ? "stage" : "obs");
                using WebSocket ws = WebSocket.CreateFromStream(stream, isServer: true, subProtocol: null, keepAliveInterval: TimeSpan.FromSeconds(25));
                await RunWebSocketLoopAsync(ws, role).ConfigureAwait(false);
                return;
            }

            // Read request body if Content-Length present
            int contentLength = 0;
            if (headers.TryGetValue("Content-Length", out string? clStr))
                int.TryParse(clStr, out contentLength);

            byte[] body = Array.Empty<byte>();
            if (contentLength > 0 && contentLength <= 32 * 1024 * 1024)
            {
                body = new byte[contentLength];
                int bodyStart = headerEnd + 4;
                int already = Math.Min(contentLength, headerBuf.Count - bodyStart);
                if (already > 0) headerBuf.CopyTo(bodyStart, body, 0, already);
                int offset = already;
                while (offset < contentLength)
                {
                    int n = await stream.ReadAsync(body.AsMemory(offset, contentLength - offset), _cts.Token).ConfigureAwait(false);
                    if (n <= 0) break;
                    offset += n;
                }
            }

            if (method == "OPTIONS")
            {
                await WriteHttpAsync(stream, 204, "No Content", "text/plain", Array.Empty<byte>()).ConfigureAwait(false);
                return;
            }

            if (path == "/")
            {
                await WriteHttpAsync(stream, 200, "OK", "text/html; charset=utf-8", _hostHtmlBytes).ConfigureAwait(false);
                return;
            }
            if (path == "/obs")
            {
                await WriteHttpAsync(stream, 200, "OK", "text/html; charset=utf-8", _obsHtmlBytes).ConfigureAwait(false);
                return;
            }
            if (path == "/stage")
            {
                await WriteHttpAsync(stream, 200, "OK", "text/html; charset=utf-8", _stageHtmlBytes).ConfigureAwait(false);
                return;
            }
            if ((path == "/atlas.webp" || path == "/atlas.png") && _atlasWebpBytes.Length > 0)
            {
                await WriteHttpAsync(stream, 200, "OK", _atlasMime, _atlasWebpBytes, cacheImmutable: true).ConfigureAwait(false);
                return;
            }
            if (path == "/api/health")
            {
                var payload = JsonSerializer.SerializeToUtf8Bytes(new
                {
                    ok = true,
                    model = _modelName,
                    port = Port,
                    obsUrl = ObsUrl,
                    obsClients = ObsClientCount,
                    obsFeedClients = _obsFeedClients.Count,
                    stageClients = _stageClients.Count,
                    hostClients = _hostClients.Count,
                    hostHtmlKB = Math.Round(_hostHtmlBytes.Length / 1024.0, 1),
                    obsHtmlKB = Math.Round(_obsHtmlBytes.Length / 1024.0, 1),
                    atlasKB = Math.Round(_atlasWebpBytes.Length / 1024.0, 1),
                    stageOpen = _stageOpen,
                    stageMode = _stageMode,
                    stageBg = _stageBg,
                    stageZOrder = _stageZOrder,
                    stageClickThrough = _stageClickThrough,
                });
                await WriteHttpAsync(stream, 200, "OK", "application/json; charset=utf-8", payload).ConfigureAwait(false);
                return;
            }
            if (path == "/api/paint/list")
            {
                var parts = Directory.Exists(_paintDir)
                    ? Directory.GetFiles(_paintDir, "*.png")
                        .Select(f => Path.GetFileNameWithoutExtension(f))
                        .Where(n => !string.IsNullOrWhiteSpace(n))
                        .OrderBy(n => n)
                        .ToArray()
                    : Array.Empty<string>();
                var payload = JsonSerializer.SerializeToUtf8Bytes(new { parts });
                await WriteHttpAsync(stream, 200, "OK", "application/json; charset=utf-8", payload).ConfigureAwait(false);
                return;
            }
            if (path.StartsWith("/api/paint/", StringComparison.Ordinal))
            {
                string rawId = Uri.UnescapeDataString(path["/api/paint/".Length..]);
                string safeId = Regex.Replace(rawId, @"[^A-Za-z0-9_\-]", "");
                if (string.IsNullOrEmpty(safeId))
                {
                    await WriteHttpAsync(stream, 400, "Bad Request", "text/plain", Array.Empty<byte>()).ConfigureAwait(false);
                    return;
                }
                string filePath = Path.Combine(_paintDir, safeId + ".png");
                if (method == "POST")
                {
                    Directory.CreateDirectory(_paintDir);
                    await File.WriteAllBytesAsync(filePath, body).ConfigureAwait(false);
                    await WriteHttpAsync(stream, 200, "OK", "application/json", Encoding.UTF8.GetBytes("{\"ok\":true}")).ConfigureAwait(false);
                    return;
                }
                if (method == "DELETE")
                {
                    if (File.Exists(filePath)) File.Delete(filePath);
                    await WriteHttpAsync(stream, 200, "OK", "application/json", Encoding.UTF8.GetBytes("{\"ok\":true}")).ConfigureAwait(false);
                    return;
                }
                if (File.Exists(filePath))
                {
                    byte[] png = await File.ReadAllBytesAsync(filePath).ConfigureAwait(false);
                    await WriteHttpAsync(stream, 200, "OK", "image/png", png).ConfigureAwait(false);
                    return;
                }
                await WriteHttpAsync(stream, 404, "Not Found", "text/plain", Array.Empty<byte>()).ConfigureAwait(false);
                return;
            }

            await WriteHttpAsync(stream, 404, "Not Found", "text/plain", Array.Empty<byte>()).ConfigureAwait(false);
        }
        catch { }
        finally
        {
            if (!keepOpenForWs)
            {
                try { client.Close(); } catch { }
            }
            else
            {
                try { client.Dispose(); } catch { }
            }
        }
    }

    private static int FindHeaderEnd(List<byte> buf)
    {
        for (int i = 0; i <= buf.Count - 4; i++)
        {
            if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' && buf[i + 3] == '\n')
                return i;
        }
        return -1;
    }

    private static async Task WriteHttpAsync(Stream stream, int code, string status, string contentType, byte[] body, bool cacheImmutable = false)
    {
        string cacheHdr = cacheImmutable
            ? "Cache-Control: public, max-age=31536000, immutable\r\n"
            : "Cache-Control: no-store\r\n";
        string hdr =
            $"HTTP/1.1 {code} {status}\r\n" +
            $"Content-Type: {contentType}\r\n" +
            $"Content-Length: {body.Length}\r\n" +
            cacheHdr +
            "Access-Control-Allow-Origin: *\r\n" +
            "Access-Control-Allow-Methods: GET, POST, DELETE, OPTIONS\r\n" +
            "Connection: close\r\n\r\n";
        byte[] hdrBytes = Encoding.ASCII.GetBytes(hdr);
        await stream.WriteAsync(hdrBytes).ConfigureAwait(false);
        if (body.Length > 0)
            await stream.WriteAsync(body).ConfigureAwait(false);
        await stream.FlushAsync().ConfigureAwait(false);
    }

    private async Task RunWebSocketLoopAsync(WebSocket ws, string role)
    {
        Guid id = Guid.NewGuid();
        bool isHost = role == "host";
        if (isHost)
        {
            _hostClients[id] = ws;
            await SendTextAsync(ws, BuildClientsJson()).ConfigureAwait(false);
        }
        else
        {
            if (role == "stage") _stageClients[id] = ws;
            else _obsFeedClients[id] = ws;
            await NotifyHostsClientCountAsync().ConfigureAwait(false);
            string? snap = _lastStateJson;
            if (!string.IsNullOrEmpty(snap))
                await SendTextAsync(ws, snap).ConfigureAwait(false);
        }

        byte[] buf = new byte[64 * 1024];
        try
        {
            while (ws.State == WebSocketState.Open && !_cts.IsCancellationRequested)
            {
                using var ms = new MemoryStream();
                WebSocketReceiveResult res;
                do
                {
                    res = await ws.ReceiveAsync(buf, _cts.Token).ConfigureAwait(false);
                    if (res.MessageType == WebSocketMessageType.Close) goto Done;
                    ms.Write(buf, 0, res.Count);
                } while (!res.EndOfMessage);

                if (res.MessageType != WebSocketMessageType.Text || !isHost) continue;
                byte[] msgBytes = ms.ToArray();

                if (msgBytes.Length > 6 && msgBytes.Length < 16384)
                {
                    string text = Encoding.UTF8.GetString(msgBytes);
                    if (text.Contains("\"t\":\"s\"", StringComparison.Ordinal))
                    {
                        await _stateLock.WaitAsync(_cts.Token).ConfigureAwait(false);
                        try { _lastStateJson = text; } finally { _stateLock.Release(); }
                    }
                }

                foreach (var kv in _obsFeedClients)
                {
                    if (kv.Value.State == WebSocketState.Open)
                        _ = SendRawAsync(kv.Value, msgBytes);
                }
                foreach (var kv in _stageClients)
                {
                    if (kv.Value.State == WebSocketState.Open)
                        _ = SendRawAsync(kv.Value, msgBytes);
                }
            }
        }
        catch { }

    Done:
        if (isHost)
        {
            _hostClients.TryRemove(id, out _);
        }
        else
        {
            if (role == "stage") _stageClients.TryRemove(id, out _);
            else _obsFeedClients.TryRemove(id, out _);
            await NotifyHostsClientCountAsync().ConfigureAwait(false);
        }
        try
        {
            if (ws.State == WebSocketState.Open)
                await ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "bye", CancellationToken.None).ConfigureAwait(false);
        }
        catch { }
    }

    private string BuildClientsJson()
        => $"{{\"t\":\"clients\",\"count\":{ObsClientCount},\"obsCount\":{_obsFeedClients.Count},\"stageCount\":{_stageClients.Count}}}";

    private async Task NotifyHostsClientCountAsync()
    {
        byte[] msg = Encoding.UTF8.GetBytes(BuildClientsJson());
        foreach (var kv in _hostClients)
        {
            if (kv.Value.State == WebSocketState.Open)
                await SendRawAsync(kv.Value, msg).ConfigureAwait(false);
        }
    }

    private static Task SendTextAsync(WebSocket ws, string text)
        => SendRawAsync(ws, Encoding.UTF8.GetBytes(text));

    private static async Task SendRawAsync(WebSocket ws, byte[] data)
    {
        try
        {
            if (ws.State == WebSocketState.Open)
                await ws.SendAsync(data, WebSocketMessageType.Text, true, CancellationToken.None).ConfigureAwait(false);
        }
        catch { }
    }

    public void Dispose()
    {
        if (Interlocked.Exchange(ref _disposed, 1) != 0) return;
        try { _cts.Cancel(); } catch { }
        foreach (var kv in _obsFeedClients) { try { kv.Value.Abort(); } catch { } }
        foreach (var kv in _stageClients) { try { kv.Value.Abort(); } catch { } }
        foreach (var kv in _hostClients) { try { kv.Value.Abort(); } catch { } }
        try { _listener.Stop(); } catch { }
        try { _cts.Dispose(); } catch { }
        try { _stateLock.Dispose(); } catch { }
    }
}
