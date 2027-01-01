// Aether Card Manager, GPL-3.0-or-later.
// What the adapter window needs of Bluetooth: hearing BlueRetros, connecting to one, reading and writing its places.
namespace VibeMenuCardManager.Core.Adapter;

public enum RadioState { On, Off, None, NotWindows }

/// <summary>A BlueRetro that was heard just now.</summary>
public sealed record Heard(ulong Id, string Name, int Signal);

/// <summary>A connection that was refused, broke off or never came up. Always worth another try.</summary>
public sealed class LinkLostException(string why) : Exception(why);

public interface IBlueRetroRadio
{
    Task<RadioState> State(CancellationToken ct);
    /// <summary>Called for every announcement of a BlueRetro. May come from any thread.</summary>
    event Action<Heard>? Found;
    /// <summary>Listens until Quiet. Calling it while it listens does nothing. It sends nothing.</summary>
    void Listen();
    void Quiet();
    /// <summary>Throws LinkLostException when it does not come up.</summary>
    Task<IBlueRetroLink> Connect(ulong id, CancellationToken ct);
}

public interface IBlueRetroLink : IAsyncDisposable
{
    /// <summary>Whom it was made to.</summary>
    ulong Id { get; }
    bool Up { get; }
    /// <summary>The most bytes one write can take.</summary>
    int MaxWrite { get; }
    Task<byte[]> Read(int place, CancellationToken ct);
    Task Write(int place, ReadOnlyMemory<byte> data, CancellationToken ct);
}

/// <summary>BlueRetro's Bluetooth service, from its source (main/bluetooth/att_cfg.c, Jacques Gagnon, Apache-2.0).</summary>
public static class BlueRetroService
{
    /// <summary>The service's id; a place has the same id with its number as the last byte.</summary>
    public static readonly Guid Id = new("56830f56-5180-fab0-314b-2fa176799a00");
    public static Guid Place(int n) => new("56830f56-5180-fab0-314b-2fa176799a" + n.ToString("x2"));

    public const int Command = 7, Firmware = 8, Version = 9, Address = 12;
    public const byte GetName = 0x07, UpdateEnd = 0x5A, UpdateStart = 0xA5, UpdateAbort = 0xDE;
}

/// <summary>On a Mac or Linux: no Bluetooth of ours, only the adapters already on the network.</summary>
public sealed class NoBlueRetroRadio : IBlueRetroRadio
{
    public Task<RadioState> State(CancellationToken ct) => Task.FromResult(RadioState.NotWindows);
    public event Action<Heard>? Found { add { } remove { } }
    public void Listen() { }
    public void Quiet() { }
    public Task<IBlueRetroLink> Connect(ulong id, CancellationToken ct) => throw new LinkLostException("no Bluetooth here");
}
