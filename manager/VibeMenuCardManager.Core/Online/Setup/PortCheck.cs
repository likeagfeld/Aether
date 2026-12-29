// Aether Card Manager, GPL-3.0-or-later.
// Decides which UDP port the helper should use for other players, and what to tell the player about the router. Changes nothing.
using System.Net;
using System.Net.NetworkInformation;

namespace VibeMenuCardManager.Core.Online.Setup;

public enum PortAdvice
{
    /// <summary>The router made the forward.</summary>
    RouterSetUp,
    /// <summary>The router forwards the port here already.</summary>
    RouterAlreadySetUp,
    /// <summary>No router answered, or it refused: the player must do it.</summary>
    ByHand,
    /// <summary>The router has no public address of its own.</summary>
    NoPublicAddress,
    /// <summary>Every port of the range is in use.</summary>
    NoFreePort,
}

/// <param name="First">The usual port, when `Port` is another one.</param>
/// <param name="Address">This machine's address at home, for a forward made by hand.</param>
/// <param name="BusyHere">The usual port is taken on this machine.</param>
/// <param name="BusyOnNetwork">The router forwards the usual port to another machine.</param>
/// <param name="OtherIsAether">Another Aether helper made that forward.</param>
public sealed record PortPlan(PortAdvice Advice, int Port, int First, string? Address, bool BusyHere, bool BusyOnNetwork, bool OtherIsAether)
{
    public bool Moved => Port != First;
}

public static class PortCheck
{
    /// <summary>The first and last port of the helpers' shared range.</summary>
    public const int First = SetupChecks.HelperPort, Last = 20019;

    /// <summary>True when a program on this computer has this UDP port; nothing is sent or opened.</summary>
    public static bool UdpTaken(int port)
    {
        try { return IPGlobalProperties.GetIPGlobalProperties().GetActiveUdpListeners().Any(e => e.Port == port); }
        catch (NetworkInformationException) { return false; }
    }

    /// <summary>The first port that is not taken; null when all are.</summary>
    public static int? NextFree(int from, Func<int, bool> taken, int last = Last)
    {
        for (int p = from; p <= last && p <= 65535; p++)
            if (p > 0 && !taken(p)) return p;
        return null;
    }

    /// <summary>What to do and say. `router` answers for a port and is null when no router answered; `mapped` is null when
    /// the router was not asked for the forward.</summary>
    public static PortPlan Plan(Func<int, bool> takenHere, Func<int, RouterPort?>? router, string? address, IPAddress? external = null, bool? mapped = null,
                                int first = First, int last = Last)
    {
        bool busyHere = takenHere(first);
        var usual = router?.Invoke(first);
        bool busyNet = usual is { Owner: PortOwner.Other };
        bool aether = busyNet && (usual!.Description ?? "").StartsWith(PortText.MappingName, StringComparison.OrdinalIgnoreCase);
        int? port = NextFree(first, p => takenHere(p) || router?.Invoke(p) is { Owner: PortOwner.Other }, last);
        if (port == null) return new(PortAdvice.NoFreePort, first, first, address, busyHere, busyNet, aether);
        PortAdvice advice =
            external != null && !RouterProbe.IsPublic(external) ? PortAdvice.NoPublicAddress
            : router?.Invoke(port.Value) is { Owner: PortOwner.Ours } ? PortAdvice.RouterAlreadySetUp
            : mapped == true ? PortAdvice.RouterSetUp
            : PortAdvice.ByHand;
        return new(advice, port.Value, first, address, busyHere, busyNet, aether);
    }
}
