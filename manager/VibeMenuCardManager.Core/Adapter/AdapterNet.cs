// Aether Card Manager, GPL-3.0-or-later.
// The adapter once it is on the player's WiFi: finding it, asking how it is, telling it what to do.
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Adapter;

/// <summary>What an adapter on the network says. Door: the small first program is running, not the full firmware.</summary>
public sealed record AdapterState(string Host, bool Door, string Version, bool Ok = true, string Why = "", string Full = "", bool Busy = false,
                                  long Have = 0, long Total = 0, string Text = "", bool CanGoBack = false, string Update = "");

public interface IAdapterNet
{
    /// <summary>Any adapter of ours on this network, or null. Takes a few seconds at most.</summary>
    Task<AdapterState?> Find(CancellationToken ct);
    /// <summary>Null when it does not answer.</summary>
    Task<AdapterState?> Ask(string host, CancellationToken ct);
    /// <summary>"fetch", "keep" or "back" of the small first program. Null when it was accepted, else its answer.</summary>
    Task<string?> Tell(string host, string what, CancellationToken ct);
    /// <summary>Hands the full firmware to the small first program; at: how many bytes are there. Null when it has all of it.</summary>
    Task<string?> Give(string host, FullFirmware full, Action<long> at, CancellationToken ct);
}

public sealed class AdapterNet(HttpClient http) : IAdapterNet
{
    static readonly string[] Names = ["aether.local", "aether-adapter.local"];
    public const int Port = 8793;
    static readonly byte[] Question = Encoding.ASCII.GetBytes("AETHER?1");

    public async Task<AdapterState?> Find(CancellationToken ct)
    {
        var tasks = Names.Select(n => ByName(n, ct)).Append(ByQuestion(ct)).ToList();
        while (tasks.Count > 0)
        {
            var t = await Task.WhenAny(tasks);
            tasks.Remove(t);
            if (await t is { } host && await Ask(host, ct) is { } s) return s;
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
    static async Task<string?> ByQuestion(CancellationToken ct)
    {
        try
        {
            using var u = new UdpClient(new IPEndPoint(IPAddress.Any, 0)) { EnableBroadcast = true };
            await u.SendAsync(Question, new IPEndPoint(IPAddress.Broadcast, Port), ct);
            var r = await u.ReceiveAsync(ct).AsTask().WaitAsync(TimeSpan.FromSeconds(2), ct);
            return Encoding.ASCII.GetString(r.Buffer).StartsWith("AETHER!1", StringComparison.Ordinal) ? r.RemoteEndPoint.Address.ToString() : null;
        }
        catch (Exception e) when (e is SocketException or TimeoutException) { return null; }
    }

    public async Task<AdapterState?> Ask(string host, CancellationToken ct)
    {
        if (await Get(host, "/api/state", ct) is { } d && d.TryGetProperty("door", out _)) return Door(host, d);
        return await Get(host, "/api/status", ct) is { } f && f.TryGetProperty("version", out _) ? Full(host, f) : null;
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

    static AdapterState Door(string host, JsonElement d) =>
        new(host, true, S(d, "door"), B(d, "ok"), S(d, "why"), S(d, "full"), B(d, "busy"), N(d, "have"), N(d, "total"), S(d, "text"), true);

    static AdapterState Full(string host, JsonElement f) => new(host, false, S(f, "version"), CanGoBack: B(f, "door"), Update: S(f, "update"));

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
            using var j = JsonDocument.Parse(await r.Content.ReadAsStringAsync(limit.Token));
            return j.RootElement.ValueKind == JsonValueKind.Object ? j.RootElement.Clone() : null;
        }
        catch (Exception e) when (e is HttpRequestException or JsonException or IOException || e is OperationCanceledException && !ct.IsCancellationRequested) { return null; }
    }

    /// <summary>"keep" takes longest: the adapter checks both of its programs before it answers.</summary>
    public async Task<string?> Tell(string host, string what, CancellationToken ct) =>
        await Post(host, what, ReadOnlyMemory<byte>.Empty, what == "keep" ? 30 : 10, ct) is { } a ? No(a) : NoAnswer;

    const int Piece = 32768;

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
