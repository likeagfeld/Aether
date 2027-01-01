// Aether Card Manager, GPL-3.0-or-later.
// The adapter once it is on the player's WiFi: finding it, asking how it is, telling it what to do.
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Adapter;

/// <summary>What an adapter on the network says. Door: the small first program is running, not the full firmware.</summary>
public sealed record AdapterState(string Host, bool Door, string Version, bool Ok = true, string Why = "", string Full = "", bool Busy = false,
                                  long Have = 0, long Total = 0, string Text = "", bool CanGoBack = false, string Update = "")
{
    /// <summary>The full firmware installs a new version by itself. Beside BlueRetro it has no second place for one.</summary>
    public bool OwnUpdates { get; init; }
    /// <summary>The first program: the full firmware is what starts.</summary>
    public bool Kept { get; init; }
    /// <summary>The first program runs because the full firmware failed to start three times.</summary>
    public bool FailedStarts { get; init; }
}

public interface IAdapterNet
{
    /// <summary>Any adapter of ours on this network that isn't in except, or null. Takes a few seconds at most.</summary>
    Task<AdapterState?> Find(CancellationToken ct, IReadOnlySet<string>? except = null);
    /// <summary>Null when it does not answer.</summary>
    Task<AdapterState?> Ask(string host, CancellationToken ct);
    /// <summary>"fetch", "keep" or "back" of the small first program, "door" of the full firmware: starts the first program. Null when it was accepted, else its answer.</summary>
    Task<string?> Tell(string host, string what, CancellationToken ct);
    /// <summary>Hands the full firmware to the small first program; at: how many bytes are there. Null when it has all of it.</summary>
    Task<string?> Give(string host, FullFirmware full, Action<long> at, CancellationToken ct);
    /// <summary>The chip's own number, as the small first program says it; null when nobody says it (the full firmware doesn't).</summary>
    Task<ulong?> Who(string host, CancellationToken ct);
}

/// <param name="where">The tests say where the adapter is; else it is looked for.</param>
public sealed class AdapterNet(HttpClient http, Func<CancellationToken, Task<string?>>? where = null) : IAdapterNet
{
    static readonly string[] Names = ["aether.local", "aether-adapter.local"];
    public const int Port = 8793;
    static readonly byte[] Question = Encoding.ASCII.GetBytes("AETHER?1");

    public async Task<AdapterState?> Find(CancellationToken ct, IReadOnlySet<string>? except = null)
    {
        if (where != null) return await where(ct) is { } known && except?.Contains(known) != true ? await Ask(known, ct) : null;
        var tasks = Names.Select(n => ByName(n, ct)).Append(ByQuestion(except, ct)).ToList();
        while (tasks.Count > 0)
        {
            var t = await Task.WhenAny(tasks);
            tasks.Remove(t);
            if (await t is { } host && except?.Contains(host) != true && await Ask(host, ct) is { } s) return s;
        }
        return null;
    }

    static async Task<string?> ByName(string name, CancellationToken ct)
    {
        try
        {
            var a = await Dns.GetHostAddressesAsync(name, AddressFamily.InterNetwork, ct).WaitAsync(TimeSpan.FromSeconds(3), ct);
            return a.Length > 0 ? a[0].ToString() : null;
        }
        catch (Exception e) when (e is SocketException or TimeoutException or ArgumentException) { return null; }
    }

    /// <summary>One small question to everybody on the home network; an adapter answers the asker alone.</summary>
    static async Task<string?> ByQuestion(IReadOnlySet<string>? except, CancellationToken ct)
    {
        try
        {
            using var u = new UdpClient(new IPEndPoint(IPAddress.Any, 0)) { EnableBroadcast = true };
            await u.SendAsync(Question, new IPEndPoint(IPAddress.Broadcast, Port), ct);
            for (var sw = System.Diagnostics.Stopwatch.StartNew(); ;)
            {
                var left = TimeSpan.FromSeconds(2) - sw.Elapsed;
                if (left <= TimeSpan.Zero) return null;
                var r = await u.ReceiveAsync(ct).AsTask().WaitAsync(left, ct);
                string host = r.RemoteEndPoint.Address.ToString();
                if (Encoding.ASCII.GetString(r.Buffer).StartsWith("AETHER!1", StringComparison.Ordinal) && except?.Contains(host) != true) return host;
            }
        }
        catch (Exception e) when (e is SocketException or TimeoutException) { return null; }
    }

    public Task<ulong?> Who(string host, CancellationToken ct) => Who(host, Port, ct);
    internal static async Task<ulong?> Who(string host, int port, CancellationToken ct)
    {
        if (!IPAddress.TryParse(host.Split(':')[0], out var at)) return null;
        for (int i = 0; i < 4; i++)         // a question can get lost
            try
            {
                using var u = new UdpClient(AddressFamily.InterNetwork);
                u.Connect(at, port);        // only its answers come through
                await u.SendAsync(Question, ct);
                string s = Encoding.ASCII.GetString((await u.ReceiveAsync(ct).AsTask().WaitAsync(TimeSpan.FromMilliseconds(700), ct)).Buffer);
                if (s.Length == 21 && s.StartsWith("AETHER!1 ", StringComparison.Ordinal) && s[9..].All(char.IsAsciiHexDigit)) return Convert.ToUInt64(s[9..], 16);
            }
            catch (TimeoutException) { }
            catch (SocketException) { await Task.Delay(200, ct); }
        return null;
    }

    public async Task<AdapterState?> Ask(string host, CancellationToken ct)
    {
        if (await Get(host, "/api/state", ct) is { } d && d.TryGetProperty("door", out _)) return Door(host, d);
        return await Get(host, "/api/status", ct) is { } f && f.TryGetProperty("version", out _) ? await Full(host, f, ct) : null;
    }

    async Task<AdapterState> Full(string host, JsonElement f, CancellationToken ct)
    {
        bool two = f.TryGetProperty("fw", out var fw) && fw.ValueKind == JsonValueKind.Object && N(fw, "slot_size") > 0;      // two places of its own: put on with a cable
        return new(host, false, S(f, "version"), CanGoBack: !two && await HasDoor(host, ct), Update: S(f, "update") is var u && u != S(f, "version") ? u : "") { OwnUpdates = two };
    }

    /// <summary>Whether BlueRetro can come back from this full firmware. Asked only when its status names no second
    /// place for a firmware. From 0.1.2 on the address "door" answers 403 with its own JSON when our header is missing, before it looks at a password
    /// or at BlueRetro, and does nothing (aedoor/dg_one.c, h_door); any older firmware says 405.</summary>
    async Task<bool> HasDoor(string host, CancellationToken ct)
    {
        try
        {
            using var limit = CancellationTokenSource.CreateLinkedTokenSource(ct);
            limit.CancelAfter(TimeSpan.FromSeconds(5));
            using var r = await http.PostAsync($"http://{host}/api/door", new ByteArrayContent([]), limit.Token);
            if (r.StatusCode != HttpStatusCode.Forbidden) return false;
            using var d = JsonDocument.Parse(await r.Content.ReadAsStringAsync(limit.Token));
            return d.RootElement.ValueKind == JsonValueKind.Object && d.RootElement.TryGetProperty("ok", out _);
        }
        catch (Exception e) when (e is HttpRequestException or IOException or JsonException || e is OperationCanceledException && !ct.IsCancellationRequested) { return false; }
    }

    async Task<JsonElement?> Get(string host, string path, CancellationToken ct)
    {
        try
        {
            using var limit = CancellationTokenSource.CreateLinkedTokenSource(ct);
            limit.CancelAfter(TimeSpan.FromSeconds(5));
            using var r = await http.GetAsync($"http://{host}{path}", limit.Token);
            if (!r.IsSuccessStatusCode) return null;
            using var j = JsonDocument.Parse(await r.Content.ReadAsStringAsync(limit.Token));
            return j.RootElement.ValueKind == JsonValueKind.Object ? j.RootElement.Clone() : null;
        }
        catch (Exception e) when (e is HttpRequestException or JsonException or IOException || e is OperationCanceledException && !ct.IsCancellationRequested) { return null; }
    }

    static string S(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString()! : "";
    static bool B(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.True;
    static long N(JsonElement e, string n) => e.TryGetProperty(n, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt64(out var x) ? x : 0;

    /// <summary>"start" in the first program's answer: three starts of the full firmware failed (aedoor/dg_core.h, DG_FAILED_STARTS).</summary>
    public const int StartsFailed = 5;

    static AdapterState Door(string host, JsonElement d) =>
        new(host, true, S(d, "door"), B(d, "ok"), S(d, "why"), S(d, "full"), B(d, "busy"), N(d, "have"), N(d, "total"), S(d, "text"), true) { Kept = B(d, "kept"), FailedStarts = B(d, "kept") && N(d, "start") == StartsFailed };

    public const string HasPassword = "The adapter has a password, so this window can't do it.";
    static readonly JsonElement Locked = JsonSerializer.SerializeToElement(new { ok = false, msg = HasPassword });
    const string NoAnswer = "The adapter didn't answer.";
    static string? No(JsonElement e) => B(e, "ok") ? null : S(e, "msg") is { Length: > 0 } m ? m : "The adapter said no.";

    /// <summary>Null when it did not answer.</summary>
    async Task<JsonElement?> Post(string host, string what, ReadOnlyMemory<byte> body, int seconds, CancellationToken ct)
    {
        try
        {
            using var limit = CancellationTokenSource.CreateLinkedTokenSource(ct);
            limit.CancelAfter(TimeSpan.FromSeconds(seconds));
            using var q = new HttpRequestMessage(HttpMethod.Post, $"http://{host}/api/{what}") { Content = new ReadOnlyMemoryContent(body) };
            q.Headers.Add("X-Aether", "1");
            using var r = await http.SendAsync(q, limit.Token);
            if (r.StatusCode == HttpStatusCode.Unauthorized) return Locked;
            using var j = JsonDocument.Parse(await r.Content.ReadAsStringAsync(limit.Token));
            return j.RootElement.ValueKind == JsonValueKind.Object ? j.RootElement.Clone() : null;
        }
        catch (Exception e) when (e is HttpRequestException or JsonException or IOException || e is OperationCanceledException && !ct.IsCancellationRequested) { return null; }
    }

    /// <summary>"keep" takes longest: the adapter checks both of its programs before it answers.</summary>
    public async Task<string?> Tell(string host, string what, CancellationToken ct) =>
        await Post(host, what, ReadOnlyMemory<byte>.Empty, what == "keep" ? 30 : 10, ct) is { } a ? No(a) : NoAnswer;

    public const int Piece = 32768;

    public async Task<string?> Give(string host, FullFirmware full, Action<long> at, CancellationToken ct)
    {
        if (await Post(host, "signed", full.Signed, 10, ct) is not { } s) return NoAnswer;
        if (No(s) is { } no) return no;
        long have = 0;
        for (int stuck = 0; stuck < 10;)
        {
            var part = full.Image.AsMemory((int)have, (int)Math.Min(Piece, full.Image.Length - have));
            if (await Post(host, "image?off=" + have, part, 60, ct) is not { } a) { stuck++; await Task.Delay(500, ct); continue; }
            if (No(a) is { } bad) return bad;
            if (S(a, "msg") == "done") { at(full.Image.Length); return null; }
            long now = N(a, "have");                    // the adapter says where to go on, also after a piece that arrived in part
            if (now < 0 || now >= full.Image.Length) return "The adapter said no.";
            stuck = now > have ? 0 : stuck + 1;
            have = now;
            at(have);
        }
        return NoAnswer;
    }
}
