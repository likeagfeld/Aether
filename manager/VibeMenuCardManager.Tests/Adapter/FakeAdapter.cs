// Aether Card Manager, GPL-3.0-or-later.
// A stand-in for the adapter: BlueRetro over Bluetooth, our two programs on the network. It keeps to PROTOCOL's rules: only a
// whole file is started, a refused one is acknowledged all the same, and a broken link leaves BlueRetro as it was.
using System.Buffers.Binary;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Adapter;

namespace VibeMenuCardManager.Tests.Adapter;

public sealed class FakeAdapter : IBlueRetroRadio, IAdapterNet
{
    public enum Runs { Off, BlueRetro, Door, Full }

    public volatile Runs Now = Runs.Off;
    public RadioState Radio = RadioState.On;
    public string Version = "v1.8.3 hw1 saturn", Name = "";
    public List<Heard> Others = [];
    public int RefuseConnects, RefuseFiles;
    /// <summary>The link breaks at this byte of the next transfer; -1 = never.</summary>
    public int BreakAt = -1;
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
        foreach (var o in Others.ToArray()) Found?.Invoke(o);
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
        if (Now != Runs.BlueRetro) throw new LinkLostException("not there");
        return _link = new Link(this);
    }
    public void Drop() => _link?.Break();

    async Task Restart(byte[] file)
    {
        await Task.Delay(Boot);
        if (HandsBack) { Now = Runs.BlueRetro; return; }
        int at = file.Length - DoorFile.Sector;
        Assert.Equal("AETHWIFI", Encoding.ASCII.GetString(file, at, 8));
        WifiName = Encoding.UTF8.GetString(file, at + 10, file[at + 8]);
        _full = ""; _have = 0; _busy = false;
        Now = Runs.Door;
    }

    sealed class Link(FakeAdapter a) : IBlueRetroLink
    {
        readonly MemoryStream _file = new();
        bool _open;
        byte _asked;
        int _writes;
        public bool Up { get; private set; } = true;
        public int MaxWrite => 509;
        public void Break() => Up = false;
        void Need() { if (!Up || a.Now != Runs.BlueRetro) { Up = false; throw new LinkLostException("gone"); } }

        public Task<byte[]> Read(int place, CancellationToken ct)
        {
            Need();
            return Task.FromResult(place switch
            {
                BlueRetroService.Version => Encoding.ASCII.GetBytes(a.Version + "\0"),
                BlueRetroService.Address => [0x68, 0x55, 0x44, 0x33, 0x22, 0x11],
                BlueRetroService.Command when _asked == BlueRetroService.GetName => Encoding.ASCII.GetBytes(a.Name),
                _ => throw new InvalidOperationException("place " + place),
            });
        }

        public async Task Write(int place, ReadOnlyMemory<byte> data, CancellationToken ct)
        {
            Need();
            if (place == BlueRetroService.Firmware)
            {
                Assert.True(_open);
                Assert.InRange(data.Length, 1, 244);
                if (a.BreakAt >= 0 && _file.Length >= a.BreakAt) { a.BreakAt = -1; Up = false; throw new LinkLostException("broke off"); }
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

    AdapterState? Said() => Now switch
    {
        Runs.Door => new("192.0.2.7", true, "0.1.0", Full: _full, Busy: _busy, Have: _have, Total: _busy ? Total : 0, CanGoBack: true),
        Runs.Full => new("192.0.2.7", false, "0.1.1", CanGoBack: true),
        _ => null,
    };
    public Task<AdapterState?> Find(CancellationToken ct) => Task.FromResult(Said());
    public Task<AdapterState?> Ask(string host, CancellationToken ct) => Task.FromResult(Said());
    public Task<string?> Tell(string host, string what, CancellationToken ct)
    {
        switch (what)
        {
            case "fetch":
                Fetches++;
                _busy = true;
                _ = Task.Run(async () => { for (_have = 0; _have < Total; _have = Math.Min(Total, _have + 40_000)) await Task.Delay(FetchStep); _busy = false; _full = "0.1.1"; });
                break;
            case "keep": Now = Runs.Off; _ = Task.Run(async () => { await Task.Delay(Boot); Now = Runs.Full; }); break;
            case "back": Backs++; Now = Runs.Off; _ = Task.Run(async () => { await Task.Delay(Boot); Now = Runs.BlueRetro; }); break;
            default: throw new InvalidOperationException(what);
        }
        return Task.FromResult<string?>(null);
    }

    public async Task<string?> Give(string host, FullFirmware full, Action<long> at, CancellationToken ct)
    {
        Gives++;
        at(full.Image.Length / 2);
        await Task.Delay(FetchStep, ct);
        if (RefuseGives > 0) { RefuseGives--; return "broke off"; }
        Given = full.Image;
        _full = "0.1.2";
        return null;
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
