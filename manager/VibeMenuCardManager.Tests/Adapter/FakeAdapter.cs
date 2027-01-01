// Aether Card Manager, GPL-3.0-or-later.
// A stand-in for the adapter: BlueRetro over Bluetooth, our two programs on the network. It keeps to PROTOCOL's rules: only a
// whole file is started, a refused one is acknowledged all the same, and a broken link leaves BlueRetro as it was.
using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.Tests.Adapter;

public sealed class FakeAdapter : IBlueRetroRadio, IAdapterNet
{
    public enum Runs { Off, BlueRetro, Door, Full }

    public volatile Runs Now = Runs.Off;
    public RadioState Radio = RadioState.On;
    public string Version = "v1.8.3 hw1 saturn", Name = "";
    public List<Heard> Others = [];
    /// <summary>So long after this adapter the others are heard.</summary>
    public TimeSpan Between = TimeSpan.Zero;
    /// <summary>Whom each Bluetooth write went to.</summary>
    public readonly System.Collections.Concurrent.ConcurrentQueue<ulong> Wrote = new();
    public int RefuseConnects, RefuseFiles;
    /// <summary>The link breaks at this byte of the next transfer; -1 = never.</summary>
    public int BreakAt = -1;
    /// <summary>Called as it breaks, before the other side can know.</summary>
    public Action? AtBreak;
    public int EveryWrites = int.MaxValue;
    public TimeSpan Slow = TimeSpan.Zero, Boot = TimeSpan.FromMilliseconds(20), FetchStep = TimeSpan.FromMilliseconds(5);

    public int Connects, Starts, Fetches, Backs, Gives, RefuseGives;
    /// <summary>Hands itself back to BlueRetro instead of starting our program: an adapter that was updated before.</summary>
    public bool HandsBack;
    public byte[]? Given;
    public byte[]? Taken;
    public string? WifiName;
    public const ulong Id = 0x112233445566;
    bool _listening, _busy;
    long _have;
    string _full = "";
    const long Total = 1_177_008;

    public event Action<Heard>? Found;
    readonly Timer _air;

    public FakeAdapter() => _air = new Timer(_ =>
    {
        if (!Volatile.Read(ref _listening) || Radio != RadioState.On) return;
        if (Now == Runs.BlueRetro && _link is not { Up: true }) Found?.Invoke(new(Id, "BlueRetro", -50));
        var others = Others.ToArray();
        if (others.Length > 0) Thread.Sleep(Between);
        foreach (var o in others) Found?.Invoke(o);
    }, null, 10, 10);

    public Task<RadioState> State(CancellationToken ct) => Task.FromResult(Radio);
    public void Listen() => Volatile.Write(ref _listening, true);
    public void Quiet() => Volatile.Write(ref _listening, false);

    Link? _link;
    public async Task<IBlueRetroLink> Connect(ulong id, CancellationToken ct)
    {
        Interlocked.Increment(ref Connects);
        await Task.Delay(5, ct);
        if (RefuseConnects > 0) { RefuseConnects--; throw new LinkLostException("refused"); }
        if (!Here(id)) throw new LinkLostException("not there");
        var link = new Link(this, id);
        return id == Id ? _link = link : link;
    }
    bool Here(ulong id) => id == Id ? Now == Runs.BlueRetro : Others.Any(o => o.Id == id);
    public void Drop() => _link?.Break();

    async Task Restart(byte[] file)
    {
        await Task.Delay(Boot);
        if (HandsBack) { Now = Runs.BlueRetro; return; }
        int at = file.Length - DoorFile.Sector;
        Assert.Equal("AETHWIFI", Encoding.ASCII.GetString(file, at, 8));
        WifiName = Encoding.UTF8.GetString(file, at + 10, file[at + 8]);
        _full = ""; _have = 0; _busy = _kept = false;
        Now = Runs.Door;
    }

    sealed class Link(FakeAdapter a, ulong id) : IBlueRetroLink
    {
        readonly MemoryStream _file = new();
        bool _open;
        byte _asked;
        int _writes;
        public ulong Id => id;
        public bool Up { get; private set; } = true;
        public int MaxWrite => 509;
        public void Break() => Up = false;
        void Need() { if (!Up || !a.Here(id)) { Up = false; throw new LinkLostException("gone"); } }

        public Task<byte[]> Read(int place, CancellationToken ct)
        {
            Need();
            return Task.FromResult(place switch
            {
                BlueRetroService.Version => Encoding.ASCII.GetBytes(a.Version + "\0"),
                BlueRetroService.Address => [0x66, 0x55, 0x44, 0x33, 0x22, 0x11],
                BlueRetroService.Command when _asked == BlueRetroService.GetName => Encoding.ASCII.GetBytes(a.Name),
                _ => throw new InvalidOperationException("place " + place),
            });
        }

        public async Task Write(int place, ReadOnlyMemory<byte> data, CancellationToken ct)
        {
            Need();
            a.Wrote.Enqueue(id);
            if (place == BlueRetroService.Firmware)
            {
                Assert.True(_open);
                Assert.InRange(data.Length, 1, 244);
                if (a.BreakAt >= 0 && _file.Length >= a.BreakAt) { a.BreakAt = -1; a.AtBreak?.Invoke(); Up = false; throw new LinkLostException("broke off"); }
                _file.Write(data.Span);
                if (++_writes % a.EveryWrites == 0) await Task.Delay(a.Slow, ct);
                return;
            }
            Assert.Equal(BlueRetroService.Command, place);
            switch (_asked = data.Span[0])
            {
                case BlueRetroService.GetName: break;
                case BlueRetroService.UpdateAbort: _open = false; _file.SetLength(0); break;
                case BlueRetroService.UpdateStart: a.Starts++; _open = true; _file.SetLength(0); break;
                case BlueRetroService.UpdateEnd:
                    Assert.True(_open);
                    _open = false;
                    if (a.RefuseFiles > 0) { a.RefuseFiles--; break; }
                    a.Taken = _file.ToArray();
                    a.Now = Runs.Off;
                    Up = false;
                    _ = a.Restart(a.Taken);
                    break;
                default: throw new InvalidOperationException("command " + data.Span[0].ToString("x2"));     // 37, 38, 39 must never be sent
            }
        }
        public ValueTask DisposeAsync() { Up = false; return ValueTask.CompletedTask; }
    }

    /// <summary>The full firmware stands beside BlueRetro; false: it was put on with a cable and there is no BlueRetro any more.</summary>
    public bool Beside = true;
    /// <summary>Put on with a cable, and new enough to know the address "door": it says 403 there too.</summary>
    public bool KnowsDoor;
    public string Update = "";
    public bool Password, Online;
    /// <summary>Why the first program refuses this adapter; empty: it doesn't.</summary>
    public string Why = "";
    public string FullVersion = "0.1.2";
    /// <summary>Nothing of it is on the network.</summary>
    public volatile bool Silent;
    /// <summary>After the full firmware started the first program, that one isn't on the network until Silent is taken back.</summary>
    public bool DoorIsLate;
    /// <summary>What runs after the full firmware was started; the first program in its place: it failed three times.</summary>
    public Runs AfterKeep = Runs.Full;
    /// <summary>Another version than the one handed over answers after the start: the one from before.</summary>
    public string? Instead;
    /// <summary>A question nobody answers ends only after this time, as on a real network.</summary>
    public TimeSpan NobodyAfter = TimeSpan.Zero;
    /// <summary>Called when the order to start the full firmware has arrived, before the answer.</summary>
    public Action? AtKeep;
    int _start;
    /// <summary>Every change that was asked for, in order.</summary>
    public readonly List<string> Asked = [];
    bool _kept;
    MemoryStream _image = new();
    AdapterNet? _net;
    bool OnNet => !Silent && Now is Runs.Door or Runs.Full;
    /// <summary>Where it is on the network, and another adapter of ours there, which answers a search first.</summary>
    public string Host = "192.0.2.7";
    public volatile FakeAdapter? Neighbour;
    AdapterNet Net => _net ??= new(new HttpClient(new Web(this)), _ => Task.FromResult(OnNet ? Host : null));
    public async Task<AdapterState?> Find(CancellationToken ct, IReadOnlySet<string>? except = null) =>
        Neighbour is { } n && await n.Net.Find(ct, except) is { } s ? s : await Net.Find(ct, except);
    /// <summary>The chip's own number, 2 below its Bluetooth address; null: its answer never arrives. Only the first program says it.</summary>
    public ulong? Number = Id - 2;
    public Task<ulong?> Who(string host, CancellationToken ct) => Task.FromResult(new[] { this, Neighbour }.FirstOrDefault(a => a?.Host == host && a.OnNet && a.Now == Runs.Door)?.Number);
    public Task<AdapterState?> Ask(string host, CancellationToken ct) => Net.Ask(host, ct);
    public Task<string?> Tell(string host, string what, CancellationToken ct) => Net.Tell(host, what, ct);
    public Task<string?> Give(string host, FullFirmware full, Action<long> at, CancellationToken ct) => Net.Give(host, full, at, ct);

    void Become(Runs next)
    {
        Now = Runs.Off;
        _ = Task.Run(async () => { await Task.Delay(Boot); Now = next; });
    }

    /// <summary>The web pages of the adapter's two programs. Every answer is one of theirs (RealAnswers) with other values in it, so
    /// nothing can be answered here that the real programs don't say.</summary>
    sealed class Web(FakeAdapter a) : HttpMessageHandler
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage q, CancellationToken ct)
        {
            await Task.Yield();
            if (q.RequestUri!.Host != a.Host && a.Neighbour is { } n && q.RequestUri.Host == n.Host) return await new Web(n).SendAsync(q, ct);
            if (q.RequestUri.Host != a.Host) throw new HttpRequestException("nobody there");
            if (!a.OnNet) await Task.Delay(a.NobodyAfter, ct);
            if (!a.OnNet) throw new HttpRequestException("nobody there");
            string what = q.RequestUri!.AbsolutePath.Replace("/api/", "");
            bool ours = q.Headers.Contains("X-Aether");
            byte[] body = q.Content == null ? [] : await q.Content.ReadAsByteArrayAsync(ct);
            if (q.Method == HttpMethod.Post && ours) a.Asked.Add(what);
            return a.Now == Runs.Door ? await Door(q, what, ours, body, ct) : Full(q, what, ours);
        }

        HttpResponseMessage Full(HttpRequestMessage q, string what, bool ours)
        {
            if (q.Method == HttpMethod.Get) return what == "status" ? RealAnswers.Say("full status", [("version", a.FullVersion), ("fw", JsonNode.Parse($"{{\"slot\":\"ota_0\",\"slot_size\":{(a.Beside ? 0 : 1966080)},\"image_size\":0}}")), .. a.Update == "" ? Array.Empty<(string, JsonNode?)>() : [("update", a.Update)]]) : RealAnswers.Say("full page");
            if (what != "door" || !a.Beside && !a.KnowsDoor) return RealAnswers.Say("full unknown");
            if (!ours) return RealAnswers.Say("full door, no header");
            if (a.Password) return RealAnswers.Say("full door, password");
            if (!a.Beside) return RealAnswers.Say("full door, no BlueRetro");
            if (a.Online) return RealAnswers.Say("full door, online");
            a.Silent = a.DoorIsLate;
            a.Become(Runs.Door);
            return RealAnswers.Say("full door");
        }

        async Task<HttpResponseMessage> Door(HttpRequestMessage q, string what, bool ours, byte[] body, CancellationToken ct)
        {
            if (q.Method == HttpMethod.Get)
                return what == "state" ? RealAnswers.Say("door state", ("ok", a.Why == ""), ("why", a.Why), ("full", a._full), ("kept", a._kept), ("start", a._start), ("busy", a._busy), ("have", a._have), ("total", a._busy ? Total : 0))
                                       : RealAnswers.Say("full page");
            if (!ours) return RealAnswers.Say("door, no header");
            if (a.Password) return RealAnswers.Say("door, password");
            switch (what)
            {
                case "fetch":
                    a.Fetches++;
                    a._busy = true;
                    _ = Task.Run(async () => { for (a._have = 0; a._have < Total; a._have = Math.Min(Total, a._have + 40_000)) await Task.Delay(a.FetchStep); a._busy = false; a._full = a.FullVersion; });
                    return RealAnswers.Say("door yes");
                case "signed":
                    a.Gives++;
                    a._image = new();
                    return a.Why == "" ? RealAnswers.Say("door yes") : RealAnswers.Say("door no", ("msg", "Not now."));
                case "image":
                    if (a.RefuseGives > 0) { a.RefuseGives--; return RealAnswers.Say("door no", ("msg", "Choose the file again.")); }
                    Assert.Equal("?off=" + a._image.Length, q.RequestUri!.Query);
                    await Task.Delay(a.FetchStep, ct);
                    a._image.Write(body);
                    if (body.Length == AdapterNet.Piece) return RealAnswers.Say("door yes", ("have", a._image.Length));
                    a.Given = a._image.ToArray();
                    a._full = a.FullVersion;
                    return RealAnswers.Say("door yes", ("have", 0), ("msg", "done"));
                case "keep":
                    a.AtKeep?.Invoke();
                    if (a._full == "" || a._kept) return RealAnswers.Say("door no", ("msg", "That did not work. BlueRetro comes back when you switch the power off and on."));
                    a._kept = true;
                    if (a.AfterKeep == Runs.Door) a._start = 5;
                    if (a.Instead != null) a.FullVersion = a.Instead;
                    a.Become(a.AfterKeep);
                    return RealAnswers.Say("door yes");
                case "back":
                    a.Backs++;
                    a._kept = false; a._start = 0;
                    a.Become(Runs.BlueRetro);
                    return RealAnswers.Say("door yes");
                default: return RealAnswers.Say("full unknown");
            }
        }
    }

    /// <summary>A file with everything DoorFile looks at and nothing in it that runs.</summary>
    public static DoorFile Door(int size = 0x5000)
    {
        var b = new byte[size];
        new Random(1).NextBytes(b);
        b.AsSpan(0, 288).Clear();
        b[0] = 0xE9;
        BinaryPrimitives.WriteUInt32LittleEndian(b.AsSpan(32), 0xABCD5432);
        Encoding.ASCII.GetBytes("0.1.0").CopyTo(b, 48);
        Encoding.ASCII.GetBytes("aether-wifi-adapter-door").CopyTo(b, 80);
        SHA256.HashData(b.AsSpan(0, size - 32)).CopyTo(b, size - 32);
        return DoorFile.Open(b, Convert.ToHexString(SHA256.HashData(b))) ?? throw new InvalidOperationException("door");
    }
}
