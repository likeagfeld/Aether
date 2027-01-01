// Aether Card Manager, GPL-3.0-or-later.
// A set of programs that fits one adapter only. Its first program knows that adapter's own layout; on any other one BlueRetro would not
// come back without a cable. So such a set names its adapter, and nothing at all is written to another.
using System.Globalization;

namespace VibeMenuCardManager.Core.Adapter;

/// <param name="Id">The adapter's Bluetooth address; null when the set doesn't say it, or not in the right form: then no adapter is the one.</param>
public sealed record OneAdapter(ulong? Id)
{
    /// <summary>The name of the full firmware in such a set.</summary>
    public const string Project = "aether-wifi-adapter-one";

    /// <summary>Null for the set that is for everybody.</summary>
    public static OneAdapter? For(FullFirmware? full, string? address) => full?.Project == Project || address != null ? new(Parse(address)) : null;

    public static OneAdapter? Shipped(FullFirmware? full)
    {
        using var s = typeof(OneAdapter).Assembly.GetManifestResourceStream("adapter/address.txt");
        return For(full, s == null ? null : new StreamReader(s).ReadToEnd());
    }

    /// <summary>Six pairs with colons, as the window shows it.</summary>
    public static ulong? Parse(string? text)
    {
        var p = (text ?? "").Trim().Split(':');
        if (p.Length != 6 || p.Any(x => x.Length != 2 || !x.All(char.IsAsciiHexDigit))) return null;
        ulong id = ulong.Parse(string.Concat(p), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
        return id is 0 or 0xFFFFFFFFFFFF ? null : id;
    }

    /// <summary>The chip's own number, as its WiFi has it: Bluetooth is 2 above it (ESP-IDF, mac_addr.c; BlueRetro changes nothing about that).</summary>
    public bool IsChip(ulong number) => Id is { } one && one == number + 2;
    public bool Is(ulong id) => Id is { } one && one == id;
    /// <summary>What it says of itself has to be the same.</summary>
    public bool Is(BlueRetroSelf self) => Id is { } one && Parse(self.Address) == one;

    public string Refusal => Id == null
        ? "This Card Manager is made for one adapter, but it doesn't say which. Nothing can be installed with it."
        : "This Card Manager is made for another adapter. Nothing was written to this one.";
}

/// <summary>The one way to an adapter for everything that is written over Bluetooth.</summary>
sealed class OnlyOne(IBlueRetroRadio radio, OneAdapter one) : IBlueRetroRadio
{
    public Task<RadioState> State(CancellationToken ct) => radio.State(ct);
    public event Action<Heard>? Found { add => radio.Found += value; remove => radio.Found -= value; }
    public void Listen() => radio.Listen();
    public void Quiet() => radio.Quiet();
    public async Task<IBlueRetroLink> Connect(ulong id, CancellationToken ct) => new Link(await radio.Connect(id, ct), one);

    sealed class Link(IBlueRetroLink link, OneAdapter one) : IBlueRetroLink
    {
        public ulong Id => link.Id;
        public bool Up => link.Up;
        public int MaxWrite => link.MaxWrite;
        public Task<byte[]> Read(int place, CancellationToken ct) => link.Read(place, ct);
        public Task Write(int place, ReadOnlyMemory<byte> data, CancellationToken ct) =>
            one.Is(link.Id) ? link.Write(place, data, ct) : throw new InvalidOperationException("not the adapter this set is for");
        public ValueTask DisposeAsync() => link.DisposeAsync();
    }
}

/// <summary>And over the network. The small first program says the chip's number: the firmware and the order to start it go to this adapter's alone, and another
/// one's is not even seen. The full firmware says no number; all it is ever told is to start its first program.</summary>
sealed class OnlyOneNet(IAdapterNet net, OneAdapter one) : IAdapterNet
{
    const string Other = "That is another adapter than the one this Card Manager is made for.", Unknown = "The adapter doesn't say which one it is.";

    public async Task<AdapterState?> Find(CancellationToken ct, IReadOnlySet<string>? except = null)
    {
        HashSet<string> not = [.. except ?? new HashSet<string>()];
        while (await net.Find(ct, not) is { } s)
        {
            if (!s.Door || await net.Who(s.Host, ct) is not { } n || one.IsChip(n)) return s;
            if (!not.Add(s.Host)) return null;
        }
        return null;
    }
    public Task<AdapterState?> Ask(string host, CancellationToken ct) => net.Ask(host, ct);
    public async Task<string?> Tell(string host, string what, CancellationToken ct)
    {
        if (what == "door") return await net.Tell(host, what, ct);
        var n = await net.Who(host, ct);
        // BlueRetro may always come back where nobody says a number: that writes nothing of this set
        return n is { } x && !one.IsChip(x) ? Other : n == null && what != "back" ? Unknown : await net.Tell(host, what, ct);
    }
    public async Task<string?> Give(string host, FullFirmware full, Action<long> at, CancellationToken ct) =>
        await net.Who(host, ct) is not { } n ? Unknown : one.IsChip(n) ? await net.Give(host, full, at, ct) : Other;
    public Task<ulong?> Who(string host, CancellationToken ct) => net.Who(host, ct);
}
